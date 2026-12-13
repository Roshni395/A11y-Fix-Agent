"""Reopens a scanned page, fixes what it can, and records every element."""

import logging
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from playwright.sync_api import ElementHandle, Error
from sqlmodel import Session, delete, select

from app.config import Settings
from app.fixer import cache
from app.fixer.colors import fix_contrast
from app.fixer.dom import PLACE, apply_fix, check_element, find_element, identity
from app.fixer.graph import Tools, build_graph
from app.fixer.rules import ALLOWED_ATTRIBUTES, IMAGE_RULES
from app.fixer.schemas import Status
from app.fixer.third_party import is_ad_element
from app.llm.base import LLMProvider, LLMUnavailableError, image_type
from app.models import Fix, FixSummary, Scan, Violation, ViolationCount
from app.scanner.browser import run_axe
from app.scanner.results import to_violations
from app.scanner.session import open_page
from app.snapshots import save_screenshot

IMAGE_SUFFIXES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}

logger = logging.getLogger(__name__)


class _Unavailable(LLMProvider):
    """Stands in once the real provider gives up; cached answers still work."""

    def __init__(self, reason: str):
        self.reason = reason

    def generate(self, prompt, schema, image=None):
        raise LLMUnavailableError(self.reason)


def elements_to_process(rule_ids: list[str], max_elements: int | None) -> int:
    """Unsupported elements are only recorded; the limit applies to fixable ones."""
    fixable = sum(rule_id in ALLOWED_ATTRIBUTES for rule_id in rule_ids)
    skipped = 0 if max_elements is None else max(fixable - max_elements, 0)
    return len(rule_ids) - skipped


def fix_scan(
    scan: Scan,
    db: Session,
    provider: LLMProvider,
    settings: Settings,
    on_progress: Callable[[int, dict[str, int]], None] = lambda done, statuses: None,
    max_elements: int | None = None,
    cancelled: Callable[[], bool] = lambda: False,
) -> FixSummary:
    timeout_ms = settings.scan_timeout_seconds * 1000
    with open_page(scan.url, settings) as page_session:
        page, warnings = page_session.page, page_session.warnings
        before = to_violations(run_axe(page, timeout_ms)["violations"])
        stored = [Violation.model_validate(v) for v in scan.violations]
        db.exec(delete(Fix).where(Fix.scan_id == scan.id))
        db.commit()

        nodes = [(v.rule_id, node) for v in stored for node in v.nodes]
        # Every element is located before any fix changes what selectors match.
        targets = _locate(page, nodes, before)
        nodes, targets = _in_order(nodes, targets)

        tools = Tools(page_session, db, provider)
        applied: list[tuple[Fix, ElementHandle]] = []
        done = 0
        statuses: Counter[str] = Counter()
        remaining = max_elements
        for (rule_id, node), (element, problem) in zip(nodes, targets):
            fix = Fix(
                scan_id=scan.id,
                rule_id=rule_id,
                selector=node.selector,
                original_html=node.html,
                status=Status.FAILED,
                reason=problem,
            )
            worked_on = True
            if rule_id not in ALLOWED_ATTRIBUTES:
                fix.status, fix.reason = Status.NOT_SUPPORTED, ""
            elif element is None:
                # Skipped: it neither counts as done nor uses up the limit.
                worked_on = False
            elif cancelled():
                fix.status, fix.reason = Status.NOT_ATTEMPTED, "Cancelled."
            elif remaining == 0:
                fix.status = Status.NOT_ATTEMPTED
                fix.reason = (
                    f"Beyond the limit of {max_elements} "
                    f"element{'' if max_elements == 1 else 's'}."
                )
            else:
                try:
                    _fix_element(fix, element, tools, settings)
                except LLMUnavailableError as error:
                    fix.status, fix.reason = Status.NOT_ATTEMPTED, str(error)
                    if not isinstance(tools.provider, _Unavailable):
                        # Later elements can still be answered from the cache.
                        tools.provider = _Unavailable(str(error))
                except Error as error:
                    fix.reason = f"Browser error: {error.message.splitlines()[0]}"
                if fix.status == Status.VERIFIED:
                    applied.append((fix, element))
            db.add(fix)
            db.commit()
            logger.info("Fix %s %s: %s", rule_id, fix.status, fix.reason or "ok")
            if worked_on and rule_id in ALLOWED_ATTRIBUTES and remaining:
                remaining -= 1
            done += worked_on and fix.status != Status.NOT_ATTEMPTED
            statuses[str(fix.status)] += 1
            on_progress(done, dict(statuses))

        _number_repeats(applied)
        _recheck(applied)
        db.commit()
        after = to_violations(run_axe(page, timeout_ms)["violations"])
        fixed_path = _save_page(page.content(), scan, settings)

    fixes = db.exec(select(Fix).where(Fix.scan_id == scan.id)).all()
    stopped = None
    total = elements_to_process([rule_id for rule_id, _ in nodes], max_elements)
    if not cancelled() and not isinstance(tools.provider, _Unavailable):
        # Elements that were not found on the page are not part of the job.
        total = done
    if cancelled():
        stopped = "Cancelled."
    elif isinstance(tools.provider, _Unavailable):
        stopped = tools.provider.reason
        warnings.append(
            f"{stopped} Stopped calling the model; {done} of {total} "
            f"element{'' if total == 1 else 's'} were done. Run again later to continue."
        )
    return FixSummary(
        scan_id=scan.id,
        statuses={s: Counter(f.status for f in fixes)[s] for s in Status},
        violations_in_stored_scan=_count(stored),
        violations_before=_count(before),
        violations_after=_count(after),
        total_tokens=sum(f.tokens for f in fixes),
        classification_cache_hits=sum(f.classification_cached for f in fixes),
        draft_cache_hits=sum(f.cached for f in fixes),
        elements_total=total,
        elements_done=done,
        stopped_reason=stopped,
        fixed_page_path=fixed_path,
        warnings=warnings,
    )


def _in_order(nodes: list, targets: list) -> tuple[list, list]:
    """The site's own images first, then other elements, ad network content last.

    Images go first as they can also name the link around them.
    """

    def rank(pair) -> tuple[bool, bool]:
        (rule_id, node), (element, _) = pair
        source = dict(identity(node.html)[1:]).get("src", "")
        # An element that is gone cannot be told from an ad, so it goes last too.
        return element is None or is_ad_element(source, element), rule_id not in IMAGE_RULES

    paired = sorted(zip(nodes, targets), key=rank)
    return [node for node, _ in paired], [target for _, target in paired]


def _locate(page, nodes, live: list[Violation]) -> list[tuple]:
    """Match each stored node to an element on the page as it is now.

    Returns (element, "") or (None, why not).
    """
    current = {(v.rule_id, n.selector): n for v in live for n in v.nodes}
    claimed: set[tuple[str, str]] = set()
    targets = []
    for rule_id, node in nodes:
        wanted = identity(node.html)
        key = (rule_id, node.selector)
        if key not in current or identity(current[key].html) != wanted:
            # The page moved things around; look for the same element elsewhere.
            key = next(
                (
                    other
                    for other, found in current.items()
                    if other[0] == rule_id
                    and other not in claimed
                    and len(wanted) > 1
                    and identity(found.html) == wanted
                ),
                None,
            )
        element = None
        if key and key not in claimed:
            claimed.add(key)
            with suppress(Error):
                element = find_element(page, key[1])
        problem = "" if element else "Not found failing on the live page; it changed."
        targets.append((element, problem))
    return targets


def _fix_element(
    fix: Fix, element: ElementHandle, tools: Tools, settings: Settings
) -> None:
    if not check_element(element, fix.rule_id):
        fix.status, fix.reason = Status.VERIFIED, "Resolved by an earlier fix."
        fix.resolved_by_other = True
        return
    if fix.rule_id == "color-contrast":
        fix_contrast(fix, element)
        return
    state = build_graph(tools).invoke({"rule_id": fix.rule_id, "element": element})
    draft = state.get("draft")
    if (image := state["context"].image) and (kind := image_type(image)):
        fix.screenshot_path = save_screenshot(
            image, settings.data_dir, IMAGE_SUFFIXES[kind]
        )
    fix.status = state["status"]
    fix.reason = state.get("reason", "")
    fix.attempts = state.get("attempts", 0)
    fix.tokens = state.get("tokens", 0)
    fix.cached = state.get("cached", False)
    fix.classification_cached = state.get("classification_cached", False)
    if draft:
        fix.role = draft.role
        fix.proposed_attributes = draft.attributes.to_dom()
        fix.confidence = draft.confidence
        fix.reasoning = " ".join(draft.reasoning.split())
        if not (fix.cached or state.get("shortcut")) and fix.status != Status.FAILED:
            key = cache.draft_key(fix.rule_id, state["context"])
            cache.store_draft(tools.db, key, draft)


def _number_repeats(applied: list[tuple[Fix, ElementHandle]]) -> None:
    """Tell apart buttons in one group that were given the same name."""
    groups = defaultdict(list)
    for fix, element in applied:
        label = (fix.proposed_attributes or {}).get("aria-label")
        if fix.rule_id != "button-name" or not label:
            continue
        with suppress(Error):
            place = element.evaluate(PLACE)
            base = re.sub(r"\s*\d+$", "", label)
            member = (fix, element, base, place["position"])
            groups[place["group"], base.casefold()].append(member)
    for members in groups.values():
        if len(members) < 2:
            continue
        for fix, element, base, position in members:
            attributes = {"aria-label": f"{base} {position}"}
            with suppress(Error):
                apply_fix(element, attributes)
                fix.proposed_attributes = attributes
                fix.reason = "Numbered to tell it apart from similar buttons."


def _recheck(applied: list[tuple[Fix, ElementHandle]]) -> None:
    """Page scripts can re-render and silently undo a fix."""
    for fix, element in applied:
        failure = "The page replaced the element after it was fixed."
        with suppress(Error):
            if element.evaluate("e => e.isConnected"):
                failure = check_element(element, fix.rule_id)
        if failure:
            fix.status, fix.reason = Status.FAILED, f"Undone by the page: {failure}"


def _count(violations: list[Violation]) -> ViolationCount:
    return ViolationCount(
        rules=len(violations), elements=sum(len(v.nodes) for v in violations)
    )


def _save_page(html: str, scan: Scan, settings: Settings) -> str:
    if scan.screenshot_path:
        path = Path(scan.screenshot_path).with_suffix(".fixed.html")
    else:
        path = Path(settings.data_dir) / "snapshots" / f"scan-{scan.id}.fixed.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path.as_posix()
