"""Collects candidate images for the gold dataset from public pages.

Usage: python -m app.gold.collect [--urls FILE] [--target 300]

Each page in the URL file is opened like a scan, one at a time, with a pause between
pages. Every <img> with a human-written alt, or with alt="", is saved with its image
file, a screenshot of the element and the same context the fixer gathers. Results go
to data/gold/: images/, screenshots/, index.jsonl (one line per candidate) and
pages.jsonl (one line per page visited). Running it again carries on where it stopped.
"""

import argparse
import json
import random
import re
import time
from collections import Counter
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import ElementHandle, Error

from app.config import Settings, get_settings
from app.errors import ScanError
from app.fixer.context import IS_COVERED, SHORT_TIMEOUT_MS, bring_into_view, gather_context
from app.llm.base import image_type
from app.scanner.session import PageSession, open_page

MIN_SIZE = 20
PER_PAGE = 15
TARGET = 300
DELAY_SECONDS = (3.0, 5.0)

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
NO_ALT = "no alt attribute"
GENERIC = "generic or file-name alt"
NOT_DISPLAYED = "not displayed"
TOO_SMALL = f"smaller than {MIN_SIZE}px"
TRACKING_PIXEL = "tracking pixel"
PLACEHOLDER = "blank placeholder"
AD_NETWORK = "ad network"
NO_FILE = "image file unavailable"
DUPLICATE = "duplicate image"
OVER_LIMIT = "over the per-page limit"
BROWSER_ERROR = "browser error"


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


def is_generic_alt(alt: str, file_name: str) -> bool:
    text = alt.strip().lower()
    if text in GENERIC_ALT or FILE_LIKE_ALT.match(text):
        return True
    name = file_name.lower()
    return bool(name) and text in (name, name.rsplit(".", 1)[0])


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
class PageResult:
    records: list[dict] = field(default_factory=list)
    skipped: Counter = field(default_factory=Counter)


def collect_page(
    session: PageSession, page_url: str, out: Path, seen: set[str], limit: int
) -> PageResult:
    result = PageResult()
    elements = []
    for frame in session.page.frames:
        with suppress(Error):
            elements.extend(frame.query_selector_all("img"))
    for element in elements:
        try:
            alt = element.get_attribute("alt")
            if alt is None:
                outcome = NO_ALT
            elif len(result.records) >= limit:
                outcome = OVER_LIMIT
            else:
                outcome = _consider(session, element, alt, page_url, out, seen)
        except Error:
            outcome = BROWSER_ERROR
        if isinstance(outcome, str):
            result.skipped[outcome] += 1
        else:
            result.records.append(outcome)
    return result


def _consider(
    session: PageSession,
    element: ElementHandle,
    alt: str,
    page_url: str,
    out: Path,
    seen: set[str],
) -> dict | str:
    bring_into_view(element)
    context = gather_context(session, element, "gold")
    if alt.strip() and is_generic_alt(alt, context.file_name):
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
    if context.third_party:
        return AD_NETWORK
    data = context.source_bytes
    suffix = extension(data) if data else None
    if suffix is None:
        return NO_FILE
    image_id = context.content_hash()[:16]
    if image_id in seen:
        return DUPLICATE

    image_path = f"images/{image_id}.{suffix}"
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / image_path).write_bytes(data)
    screenshot_path = None
    if shot := _screenshot(element):
        screenshot_path = f"screenshots/{image_id}.png"
        (out / "screenshots").mkdir(parents=True, exist_ok=True)
        (out / screenshot_path).write_bytes(shot)

    seen.add(image_id)
    return {
        "id": image_id,
        "page_url": page_url,
        "final_url": session.page.url,
        "site": site_of(page_url),
        "alt": alt,
        "alt_kind": "text" if alt.strip() else "empty",
        "image": image_path,
        "screenshot": screenshot_path,
        "width": round(box["width"]),
        "height": round(box["height"]),
        "context": context.text_fields(),
        "collected_at": now(),
    }


def _screenshot(element: ElementHandle) -> bytes | None:
    """The element as shown, unless something such as a popup covers it."""
    with suppress(Error):
        if not element.evaluate(IS_COVERED):
            return element.screenshot(type="png", timeout=SHORT_TIMEOUT_MS)
    return None


def site_of(url: str) -> str:
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def collect(
    urls: list[str],
    settings: Settings,
    out: Path,
    target: int = TARGET,
    per_page: int = PER_PAGE,
    delay: tuple[float, float] = DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> None:
    index, pages = out / "index.jsonl", out / "pages.jsonl"
    seen = {record["id"] for record in read_jsonl(index)}
    visited = {page["url"] for page in read_jsonl(pages)}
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
        visit = {"url": url, "site": site_of(url), "at": now()}
        try:
            with open_page(url, settings) as session:
                limit = min(per_page, target - len(seen))
                result = collect_page(session, url, out, seen, limit)
        except ScanError as error:
            append_jsonl(pages, {**visit, "status": "failed", "error": str(error)})
            log(f"FAILED  {url}: {error}")
            continue
        for record in result.records:
            append_jsonl(index, record)
        append_jsonl(
            pages,
            {**visit, "status": "ok", "kept": len(result.records), "skipped": dict(result.skipped)},
        )
        log(f"kept {len(result.records):>3}  total {len(seen):>4}  {url}")


def report(out: Path) -> str:
    records = read_jsonl(out / "index.jsonl")
    pages = read_jsonl(out / "pages.jsonl")
    lines = [f"Candidates: {len(records)}"]
    kinds = Counter(record["alt_kind"] for record in records)
    lines.append(f"  human alt text: {kinds['text']}   alt=\"\": {kinds['empty']}")
    with_shot = sum(1 for record in records if record["screenshot"])
    lines.append(f"  with element screenshot: {with_shot}")

    lines += ["", f"{'Site':<40} {'cands':>5} {'text':>5} {'empty':>5}"]
    by_site: dict[str, Counter] = {}
    for record in records:
        by_site.setdefault(record["site"], Counter())[record["alt_kind"]] += 1
    for site, counts in sorted(by_site.items(), key=lambda item: -item[1].total()):
        lines.append(
            f"{site:<40} {counts.total():>5} {counts['text']:>5} {counts['empty']:>5}"
        )

    skipped: Counter = Counter()
    for page in pages:
        skipped.update(page.get("skipped", {}))
    lines += ["", f"Skipped images: {skipped.total()}"]
    for reason, count in skipped.most_common():
        lines.append(f"  {reason:<30} {count:>5}")

    failed = [page for page in pages if page["status"] == "failed"]
    ok = sum(1 for page in pages if page["status"] == "ok")
    lines += ["", f"Pages: {ok} loaded, {len(failed)} failed"]
    for page in failed:
        lines.append(f"  {page['url']}\n    {page['error']}")
    return "\n".join(lines + ["", *alt_against_labels(out, records)])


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
        empty = [label for i, label in given.items() if kind.get(i) == "empty"]
        text = [label for i, label in given.items() if kind.get(i) == "text"]
        not_decorative = Counter(label for label in empty if label != "decorative")
        detail = ", ".join(f"{label} {n}" for label, n in not_decorative.most_common())
        lines.append(
            f"  {labeller}: alt=\"\" labelled non-decorative: "
            f"{not_decorative.total()} of {len(empty)}" + (f" ({detail})" if detail else "")
        )
        decorative = sum(1 for label in text if label == "decorative")
        lines.append(
            f"  {' ' * len(labeller)}  human alt labelled decorative: {decorative} of {len(text)}"
        )
    return lines


def main() -> None:
    settings = get_settings()
    out = gold_dir(settings)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--urls", type=Path, default=out / "urls.txt")
    parser.add_argument("--target", type=int, default=TARGET)
    parser.add_argument("--per-page", type=int, default=PER_PAGE)
    parser.add_argument("--min-delay", type=float, default=DELAY_SECONDS[0])
    parser.add_argument("--max-delay", type=float, default=DELAY_SECONDS[1])
    parser.add_argument("--report", action="store_true", help="only print the report")
    args = parser.parse_args()
    if not args.report:
        collect(
            read_urls(args.urls),
            settings,
            out,
            target=args.target,
            per_page=args.per_page,
            delay=(args.min_delay, args.max_delay),
        )
    print(report(out))


if __name__ == "__main__":
    main()
