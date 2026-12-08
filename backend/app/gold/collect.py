"""Collects candidate images for the gold dataset from public pages.

Usage: python -m app.gold.collect [--urls FILE] [--target 360] [--seed 42]
                                  [--trim] [--revisit]

Each page in the URL file is opened like a scan, one at a time, with a pause between
pages. Images fall into three alt groups: no alt attribute, human-written alt, and
alt="". The site's alt is kept only as reference; it is never a label. On each page up
to 15 eligible images are picked at random (fixed seed), shared out evenly between the
groups the page has. Each group is capped at a third of the target overall, and at
15 per site. Each page is scrolled to the bottom first, so lazy-loaded images appear.

Each candidate is saved with its image file, a screenshot of the element and the same
context the fixer gathers. Results go to data/gold/: images/, screenshots/, index.jsonl
(one line per candidate) and pages.jsonl (one line per page visited). Running it again
carries on where it stopped.
"""

import argparse
import json
import math
import os
import random
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import ElementHandle, Error

from app.config import Settings, get_settings
from app.errors import ScanError
from app.fixer.context import (
    IS_COVERED,
    SHORT_TIMEOUT_MS,
    ElementContext,
    bring_into_view,
    gather_context,
)
from app.llm.base import image_type
from app.scanner.session import PageSession, open_page, scroll_through

MIN_SIZE = 20
PER_PAGE = 15
PER_SITE = 15
TARGET = 360
SEED = 42
DELAY_SECONDS = (3.0, 5.0)

# Alt groups, in the order they take turns on a page.
MISSING, TEXT, EMPTY = "missing", "text", "empty"
GROUPS = (MISSING, TEXT, EMPTY)
GROUP_NAMES = {MISSING: "no alt", TEXT: "human alt", EMPTY: 'alt=""'}

# Alt text that a tool or a template filled in, not a person.
GENERIC_ALT = {
    "image", "img", "photo", "picture", "pic", "graphic", "icon", "untitled",
    "spacer", "placeholder", "alt", "null", "undefined", "none", "thumbnail",
}  # fmt: skip
FILE_LIKE_ALT = re.compile(
    r"^(?:[\w\-. ]+\.(?:jpe?g|png|gif|webp|svg|avif|bmp)|(?:img|dsc|dscn|pxl)[_\- ]?\d+)$",
    re.IGNORECASE,
)

# Why an image was not kept.
GENERIC = "generic or file-name alt"
NOT_DISPLAYED = "not displayed"
TOO_SMALL = f"smaller than {MIN_SIZE}px"
TRACKING_PIXEL = "tracking pixel"
PLACEHOLDER = "blank placeholder"
INVISIBLE = "invisible placeholder"
AD_NETWORK = "ad network"
NO_FILE = "image file unavailable"
DUPLICATE = "duplicate image"
NOT_SAMPLED = "not sampled (page has enough)"
GROUP_FULL = "alt group already full"
BROWSER_ERROR = "browser error"


class CollectorBusy(Exception):
    """Another collector is writing to the same folder."""


@contextmanager
def collect_lock(out: Path) -> Iterator[None]:
    """Only one collector per folder: two would each keep their own idea of what is
    collected and write duplicates. The OS drops the lock if the process dies."""
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".collect.lock").open("a+b") as file:
        try:
            _lock_file(file.fileno())
        except OSError:
            raise CollectorBusy(f"Another collector is running on {out}.") from None
        try:
            yield
        finally:
            _unlock_file(file.fileno())


if os.name == "nt":
    import msvcrt

    def _lock_file(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def _unlock_file(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock_file(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock_file(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


def gold_dir(settings: Settings) -> Path:
    return Path(settings.data_dir) / "gold"


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_urls(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def alt_group(alt: str | None) -> str:
    if alt is None:
        return MISSING
    return TEXT if alt.strip() else EMPTY


def is_generic_alt(alt: str, file_name: str) -> bool:
    text = alt.strip().lower()
    if text in GENERIC_ALT or FILE_LIKE_ALT.match(text):
        return True
    name = file_name.lower()
    return bool(name) and text in (name, name.rsplit(".", 1)[0])


# A declared size this big only fits an overlay, never a picture meant to be seen.
HUGE_SIZE = 10000

# Signs of an image that is on the page but never seen: a lazy-load stand-in, or a
# transparent sheet laid over the page.
INVISIBLE_SIGNS = """(element) => {
  const size = (name) => parseFloat(element.getAttribute(name));
  const source = element.currentSrc || element.src || "";
  return {
    huge: size("width") >= %d || size("height") >= %d,
    no_pointer: getComputedStyle(element).pointerEvents === "none",
    data_svg: typeof source === "string" && source.startsWith("data:image/svg"),
  };
}""" % (HUGE_SIZE, HUGE_SIZE)

SVG_DRAWN = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text",
             "image", "use", "foreignObject"}
SVG_NOT_RENDERED = {"defs", "clipPath", "mask", "symbol", "pattern", "marker",
                    "linearGradient", "radialGradient", "filter", "metadata", "title",
                    "desc", "style", "script"}
SVG_PAINT = ("fill", "stroke", "fill-opacity", "stroke-opacity", "opacity", "display",
             "visibility")
SVG_LIMIT = 64 * 1024


def _svg_paint(node: ET.Element, inherited: dict[str, str]) -> dict[str, str]:
    # Opacity is not inherited, but a parent at 0 stops the walk before its children.
    paint = {name: value for name, value in inherited.items() if name != "opacity"}
    for name in SVG_PAINT:
        if name in node.attrib:
            paint[name] = node.attrib[name].strip()
    for declaration in node.attrib.get("style", "").split(";"):
        name, _, value = declaration.partition(":")
        if name.strip() in SVG_PAINT:
            paint[name.strip()] = value.strip()
    return paint


def _amount(value: str) -> float:
    value = value.strip()
    try:
        return float(value[:-1]) / 100 if value.endswith("%") else float(value)
    except ValueError:
        return 1.0


def svg_is_blank(data: bytes) -> bool:
    """True when the SVG draws nothing that can be seen: no shapes, or only shapes with
    no fill and no stroke. Anything unclear counts as visible."""
    if len(data) > SVG_LIMIT or b"<!ENTITY" in data or b"<!DOCTYPE" in data:
        return False
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return False

    def tag(node: ET.Element) -> str:
        return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""

    def drawn(paint: dict[str, str], part: str, default: str) -> bool:
        colour = paint.get(part, default).lower()
        return colour not in ("none", "transparent") and _amount(
            paint.get(f"{part}-opacity", "1")
        ) > 0

    def visible(node: ET.Element, inherited: dict[str, str]) -> bool:
        name = tag(node)
        if name in SVG_NOT_RENDERED:
            return False
        paint = _svg_paint(node, inherited)
        if paint.get("display") == "none" or _amount(paint.get("opacity", "1")) == 0:
            return False
        if name in SVG_DRAWN and paint.get("visibility") not in ("hidden", "collapse"):
            if name in ("image", "use", "foreignObject"):
                return True
            if drawn(paint, "fill", "black") or drawn(paint, "stroke", "none"):
                return True
        return any(visible(child, paint) for child in node)

    return tag(root) == "svg" and not visible(root, {})


def is_invisible(signs: dict, data: bytes | None) -> bool:
    return bool(
        signs["huge"] or signs["no_pointer"] or (signs["data_svg"] and data and svg_is_blank(data))
    )


def extension(data: bytes) -> str | None:
    if kind := image_type(data):
        return kind.split("/")[1].replace("jpeg", "jpg")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return "avif"
    if b"<svg" in data[:2048].lower():
        return "svg"
    return None


@dataclass
class Eligible:
    element: ElementHandle
    alt: str | None
    group: str
    context: ElementContext
    box: dict
    image_id: str
    suffix: str


@dataclass
class PageResult:
    records: list[dict] = field(default_factory=list)
    skipped: Counter = field(default_factory=Counter)


def page_rng(seed: int, page_url: str) -> random.Random:
    # A string seed is hashed the same way on every run and machine.
    return random.Random(f"{seed}:{page_url}")


def collect_page(
    session: PageSession,
    page_url: str,
    out: Path,
    seen: set[str],
    limit: int,
    room: dict[str, int] | None = None,
    seed: int = SEED,
) -> PageResult:
    """Keeps up to limit images, picked at random and shared between the alt groups.

    room is how many more each group may take overall.
    """
    room = dict(room) if room is not None else {group: limit for group in GROUPS}
    result = PageResult()
    elements = []
    for frame in session.page.frames:
        with suppress(Error):
            elements.extend(frame.query_selector_all("img"))
    # Taking eligible images in a shuffled order is a random sample of them.
    page_rng(seed, page_url).shuffle(elements)

    pools: dict[str, list[Eligible]] = {group: [] for group in GROUPS}
    page_ids: set[str] = set()
    for element in elements:
        try:
            alt = element.get_attribute("alt")
            group = alt_group(alt)
            if room[group] <= 0:
                outcome = GROUP_FULL
            elif len(pools[group]) >= min(room[group], limit):
                # This group can never use more than it already has.
                outcome = NOT_SAMPLED
            else:
                outcome = _evaluate(session, element, alt, seen | page_ids)
        except Error:
            outcome = BROWSER_ERROR
        if isinstance(outcome, str):
            result.skipped[outcome] += 1
        else:
            pools[outcome.group].append(outcome)
            page_ids.add(outcome.image_id)

    chosen = take_turns(pools, room, limit)
    result.skipped[NOT_SAMPLED] += sum(map(len, pools.values())) - len(chosen)
    for eligible in chosen:
        result.records.append(_save(session, eligible, page_url, out))
        seen.add(eligible.image_id)
    result.skipped = +result.skipped
    return result


def take_turns(
    pools: dict[str, list[Eligible]], room: dict[str, int], limit: int
) -> list[Eligible]:
    """Groups take one image each in turn, so a page gives each group an equal share
    where it has them; a group that runs out leaves its turns to the others."""
    chosen: list[Eligible] = []
    taken = Counter()
    while len(chosen) < limit:
        before = len(chosen)
        for group in GROUPS:
            if len(chosen) < limit and taken[group] < min(len(pools[group]), room[group]):
                chosen.append(pools[group][taken[group]])
                taken[group] += 1
        if len(chosen) == before:
            break
    return chosen


def _evaluate(
    session: PageSession, element: ElementHandle, alt: str | None, seen: set[str]
) -> Eligible | str:
    bring_into_view(element)
    context = gather_context(session, element, "gold")
    group = alt_group(alt)
    if group == TEXT and is_generic_alt(alt, context.file_name):
        return GENERIC
    box = element.bounding_box()
    if not box or box["width"] == 0 or box["height"] == 0:
        return NOT_DISPLAYED
    if context.tracking_pixel:
        return TRACKING_PIXEL
    if box["width"] < MIN_SIZE or box["height"] < MIN_SIZE:
        return TOO_SMALL
    if context.placeholder:
        return PLACEHOLDER
    if is_invisible(element.evaluate(INVISIBLE_SIGNS), context.source_bytes):
        return INVISIBLE
    if context.third_party:
        return AD_NETWORK
    data = context.source_bytes
    suffix = extension(data) if data else None
    if suffix is None:
        return NO_FILE
    image_id = context.content_hash()[:16]
    if image_id in seen:
        return DUPLICATE
    return Eligible(element, alt, group, context, box, image_id, suffix)


def _save(session: PageSession, eligible: Eligible, page_url: str, out: Path) -> dict:
    image_id = eligible.image_id
    image_path = f"images/{image_id}.{eligible.suffix}"
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / image_path).write_bytes(eligible.context.source_bytes)
    screenshot_path = None
    if shot := _screenshot(eligible.element):
        screenshot_path = f"screenshots/{image_id}.png"
        (out / "screenshots").mkdir(parents=True, exist_ok=True)
        (out / screenshot_path).write_bytes(shot)
    return {
        "id": image_id,
        "page_url": page_url,
        "final_url": session.page.url,
        "site": site_of(page_url),
        "alt": eligible.alt,
        "alt_kind": eligible.group,
        "image": image_path,
        "screenshot": screenshot_path,
        "width": round(eligible.box["width"]),
        "height": round(eligible.box["height"]),
        "context": eligible.context.text_fields(),
        "collected_at": now(),
    }


def _screenshot(element: ElementHandle) -> bytes | None:
    """The element as shown, unless something such as a popup covers it."""
    with suppress(Error):
        # Other images were looked at since, so this one may be off screen again.
        bring_into_view(element)
        if not element.evaluate(IS_COVERED):
            return element.screenshot(type="png", timeout=SHORT_TIMEOUT_MS)
    return None


def site_of(url: str) -> str:
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def collect(*args, **kwargs) -> None:
    out = args[2] if len(args) > 2 else kwargs["out"]
    with collect_lock(out):
        _collect(*args, **kwargs)


def _collect(
    urls: list[str],
    settings: Settings,
    out: Path,
    target: int = TARGET,
    per_page: int = PER_PAGE,
    per_site: int = PER_SITE,
    seed: int = SEED,
    revisit: bool = False,
    delay: tuple[float, float] = DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> None:
    index, pages = out / "index.jsonl", out / "pages.jsonl"
    records = read_jsonl(index)
    seen = {record["id"] for record in records}
    counts = Counter(record["alt_kind"] for record in records)
    by_site = Counter((record["site"], record["alt_kind"]) for record in records)
    cap = math.ceil(target / len(GROUPS))
    # A revisit looks at every page again; images already kept count as duplicates.
    visited = set() if revisit else {page["url"] for page in read_jsonl(pages)}
    first = True
    for url in urls:
        if len(seen) >= target:
            log(f"Reached {len(seen)} candidates; stopping.")
            break
        if url in visited:
            continue
        if not first:
            sleep(random.uniform(*delay))
        first = False
        site = site_of(url)
        visit = {"url": url, "site": site, "at": now()}
        room = {
            group: min(cap - counts[group], per_site - by_site[(site, group)])
            for group in GROUPS
        }
        try:
            with open_page(url, settings) as session:
                if warning := scroll_through(session.page):
                    visit["warning"] = warning
                limit = min(per_page, target - len(seen))
                result = collect_page(session, url, out, seen, limit, room, seed)
        except ScanError as error:
            append_jsonl(pages, {**visit, "status": "failed", "error": str(error)})
            log(f"FAILED  {url}: {error}")
            continue
        for record in result.records:
            append_jsonl(index, record)
            counts[record["alt_kind"]] += 1
            by_site[(site, record["alt_kind"])] += 1
        append_jsonl(
            pages,
            {**visit, "status": "ok", "kept": len(result.records), "skipped": dict(result.skipped)},
        )
        groups = " ".join(f"{g}={counts[g]}" for g in GROUPS)
        log(f"kept {len(result.records):>3}  total {len(seen):>4} ({groups})  {url}")
    else:
        if len(seen) < target:
            log(f"Ran out of URLs at {len(seen)} candidates (target {target}).")


def trim_to_site_cap(out: Path, per_site: int = PER_SITE, seed: int = SEED) -> list[dict]:
    """Keeps a random per_site of each site's alt group, removing the rest and their
    files. Refused if a removed image has been labelled. Returns what was removed."""
    from app.gold.store import GoldStore

    index = out / "index.jsonl"
    records = read_jsonl(index)
    groups: dict[tuple[str, str], list[dict]] = {}
    for record in records:
        groups.setdefault((record["site"], record["alt_kind"]), []).append(record)
    removed = []
    for (site, group), members in sorted(groups.items()):
        if len(members) > per_site:
            rng = random.Random(f"{seed}:{site}:{group}")
            keep = {r["id"] for r in rng.sample(members, per_site)}
            removed += [r for r in members if r["id"] not in keep]
    if not removed:
        return []
    gone = {r["id"] for r in removed}
    labelled = {
        image_id for labels in GoldStore(out).current().values() for image_id in labels
    }
    if gone & labelled:
        raise ValueError(f"{len(gone & labelled)} of the images to trim are already labelled.")
    kept = [r for r in records if r["id"] not in gone]
    index.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8"
    )
    for record in removed:
        for key in ("image", "screenshot"):
            if record[key]:
                (out / record[key]).unlink(missing_ok=True)
        append_jsonl(
            out / "trimmed.jsonl",
            {"id": record["id"], "site": record["site"], "alt_kind": record["alt_kind"], "at": now()},
        )
    return removed


def report(out: Path) -> str:
    records = read_jsonl(out / "index.jsonl")
    pages = read_jsonl(out / "pages.jsonl")
    kinds = Counter(record["alt_kind"] for record in records)
    lines = [f"Candidates: {len(records)}", "  by alt group (reference only, not labels):"]
    for group in GROUPS:
        lines.append(f"    {GROUP_NAMES[group]:<10} {kinds[group]:>4}")
    with_shot = sum(1 for record in records if record["screenshot"])
    lines.append(f"  with element screenshot: {with_shot}")

    header = "".join(f"{GROUP_NAMES[g]:>10}" for g in GROUPS)
    lines += ["", f"{'Site':<34}{'cands':>6}{header}"]
    by_site: dict[str, Counter] = {}
    for record in records:
        by_site.setdefault(record["site"], Counter())[record["alt_kind"]] += 1
    for site, counts in sorted(by_site.items(), key=lambda item: -item[1].total()):
        cells = "".join(f"{counts[g]:>10}" for g in GROUPS)
        lines.append(f"{site:<34}{counts.total():>6}{cells}")

    skipped: Counter = Counter()
    for page in pages:
        skipped.update(page.get("skipped", {}))
    if trimmed := read_jsonl(out / "trimmed.jsonl"):
        skipped["trimmed to the per-site cap"] = len(trimmed)
    lines += ["", f"Skipped images: {skipped.total()}"]
    for reason, count in skipped.most_common():
        lines.append(f"  {reason:<32} {count:>5}")

    failed = [page for page in pages if page["status"] == "failed"]
    ok = sum(1 for page in pages if page["status"] == "ok")
    lines += ["", f"Page visits: {ok} loaded, {len(failed)} failed"]
    for page in pages:
        if page.get("warning"):
            lines.append(f"  {page['url']}: {page['warning']}")
    for page in failed:
        lines.append(f"  {page['url']}\n    {page['error']}")
    return "\n".join(
        lines + ["", *label_counts(out, records), "", *alt_against_labels(out, records)]
    )


def label_counts(out: Path, records: list[dict]) -> list[str]:
    """How many images each person gave each role, and how many they skipped."""
    from app.gold import LABELS, SKIP
    from app.gold.store import GoldStore

    ids = {record["id"] for record in records}
    lines = ["Labels by role"]
    current = {name: labels for name, labels in GoldStore(out).current().items() if labels}
    if not current:
        return [*lines, "  No labels yet."]
    for labeller, labels in sorted(current.items()):
        given = Counter(event["label"] for i, event in labels.items() if i in ids)
        roles = given.total() - given[SKIP]
        lines.append(f"  {labeller}: {given.total()} of {len(ids)} images")
        for label in LABELS:
            share = f"{given[label] / roles:6.1%}" if roles else ""
            lines.append(f"    {label:<12}{given[label]:>5}  {share}")
        lines.append(f"    {SKIP:<12}{given[SKIP]:>5}")
    return lines


def alt_against_labels(out: Path, records: list[dict]) -> list[str]:
    """How the site's alt compares with the role people gave. The alt is never a label."""
    from app.gold.store import GoldStore

    kind = {record["id"]: record["alt_kind"] for record in records}
    current = GoldStore(out).current()
    lines = ["Site alt against human labels (skips left out)"]
    if not any(current.values()):
        return [*lines, "  No labels yet."]
    for labeller, labels in sorted(current.items()):
        given = {i: e["label"] for i, e in labels.items() if e["label"] != "skip"}
        by_group = {g: [label for i, label in given.items() if kind.get(i) == g] for g in GROUPS}
        pad = " " * (len(labeller) + 2)

        not_decorative = Counter(label for label in by_group[EMPTY] if label != "decorative")
        detail = ", ".join(f"{label} {n}" for label, n in not_decorative.most_common())
        lines.append(
            f"  {labeller}: alt=\"\" labelled non-decorative: "
            f"{not_decorative.total()} of {len(by_group[EMPTY])}"
            + (f" ({detail})" if detail else "")
        )
        decorative = sum(1 for label in by_group[TEXT] if label == "decorative")
        lines.append(f"  {pad}human alt labelled decorative: {decorative} of {len(by_group[TEXT])}")
        missing = Counter(by_group[MISSING])
        spread = ", ".join(f"{label} {n}" for label, n in missing.most_common()) or "none yet"
        lines.append(f"  {pad}no alt labelled as: {spread}")
    return lines


def main() -> None:
    settings = get_settings()
    out = gold_dir(settings)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--urls", type=Path, default=out / "urls.txt")
    parser.add_argument("--target", type=int, default=TARGET)
    parser.add_argument("--per-page", type=int, default=PER_PAGE)
    parser.add_argument("--per-site", type=int, default=PER_SITE)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument(
        "--trim", action="store_true", help="first cut each site's alt groups to --per-site"
    )
    parser.add_argument(
        "--revisit", action="store_true", help="visit pages again, even ones already visited"
    )
    parser.add_argument("--min-delay", type=float, default=DELAY_SECONDS[0])
    parser.add_argument("--max-delay", type=float, default=DELAY_SECONDS[1])
    parser.add_argument("--report", action="store_true", help="only print the report")
    args = parser.parse_args()
    if args.trim:
        with collect_lock(out):
            removed = trim_to_site_cap(out, args.per_site, args.seed)
        print(f"Trimmed {len(removed)} candidates to {args.per_site} per site and alt group.")
    if not args.report:
        collect(
            read_urls(args.urls),
            settings,
            out,
            target=args.target,
            per_page=args.per_page,
            per_site=args.per_site,
            seed=args.seed,
            revisit=args.revisit,
            delay=(args.min_delay, args.max_delay),
        )
    print(report(out))


if __name__ == "__main__":
    main()
