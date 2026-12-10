"""The evaluation set: every gold image you labelled (skips left out), with its saved
context and an image a model can read.

The site's own alt is never given to a model. It is removed from every HTML field of the
context, and so is any other attribute that repeats it. Captions, file names and
surrounding text stay, because the real tool sees those too.
"""

import base64
import html
import io
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.fixer.context import ElementContext
from app.gold import SKIP
from app.gold.store import GoldStore
from app.llm.base import image_type

logger = logging.getLogger(__name__)

# Transparent pixels are flattened onto this, so white and black artwork both show.
BACKGROUND = (200, 200, 200)
RENDER_SIDE = 512
MAX_SIDE = 1568

HTML_FIELDS = ("outer_html", "parent_interactive")
TEXT_FIELDS = (
    "page_title", "nearest_heading", "figcaption", "surrounding_text", "parent_text",
)  # fmt: skip
# Attributes that locate or style the element; they are context, not the answer.
KEEP_ATTRIBUTES = {"src", "srcset", "href", "class", "id", "style", "width", "height"}
ATTRIBUTE = re.compile(r"""(\s)([\w:.-]+)(\s*=\s*)("[^"]*"|'[^']*'|[^\s"'>]+)""")
BARE_ALT = re.compile(r"(\s)alt(?=[\s/>])", re.IGNORECASE)
TAG = re.compile(r"<[^>]*>")
OPENING_TAG = re.compile(r"^\s*<[^>]*>")
NAMING_ATTRIBUTE = re.compile(
    r"""\s(?:aria-label|aria-labelledby|title)\s*=\s*(?:"[^"]+"|'[^']+'|[^\s"'>]+)""",
    re.IGNORECASE,
)


@dataclass
class EvalImage:
    id: str
    label: str
    alt_kind: str
    site: str
    page_url: str
    context: ElementContext
    # file: sent as it is. converted: SVG, AVIF, GIF turned into PNG.
    # screenshot: conversion failed. none: nothing a model can read.
    image_source: str
    image_format: str
    # Where the site's alt phrase still appears: in context text the real tool also sees.
    alt_in_context: list[str] = field(default_factory=list)


def normalise(text: str) -> str:
    return " ".join(re.findall(r"\w+", html.unescape(text).lower()))


def scrub_html(markup: str, alt: str | None) -> str:
    """Drops every alt attribute, and any other attribute that repeats the site's alt."""
    wanted = normalise(alt or "")

    def drop(match: re.Match) -> str:
        name, value = match.group(2).lower(), normalise(match.group(4).strip("\"'"))
        if name == "alt":
            return ""
        if name in KEEP_ATTRIBUTES or not wanted:
            return match.group(0)
        if value == wanted or (len(wanted) >= 8 and wanted in value):
            return ""
        return match.group(0)

    return BARE_ALT.sub("", ATTRIBUTE.sub(drop, markup))


def parent_is_named(context: dict) -> bool:
    """What the fixer works out live: the link or button around the image has a name."""
    opening = OPENING_TAG.search(context.get("parent_interactive", ""))
    return bool(context.get("parent_text") or (opening and NAMING_ATTRIBUTE.search(opening.group(0))))


def alt_in_context(context: dict, alt: str | None) -> list[str]:
    wanted = normalise(alt or "")
    if len(wanted) < 3:
        return []
    found = []
    for name in (*HTML_FIELDS, *TEXT_FIELDS):
        text = TAG.sub(" ", context.get(name, "")) if name in HTML_FIELDS else context.get(name, "")
        if f" {wanted} " in f" {normalise(text)} ":
            found.append(name)
    return found


def build_context(candidate: dict, image: bytes | None) -> tuple[ElementContext, list[str]]:
    """The saved context with the site's alt removed. Returns it and where the alt
    phrase still shows in text that is kept."""
    saved = candidate["context"]
    alt = candidate["alt"]
    # Worked out before anything is removed, as the live tool does.
    named = parent_is_named(saved)
    scrubbed = {
        name: scrub_html(value, alt) if name in HTML_FIELDS else value
        for name, value in saved.items()
    }
    context = ElementContext(**scrubbed, image=image, parent_named=named)
    return context, alt_in_context(scrubbed, alt)


# --- images a model can read ----------------------------------------------------


def rasterise_svg(svg: bytes) -> bytes:
    """Draws an SVG in the browser, as an <img>, so its scripts and links stay inert."""
    from playwright.sync_api import sync_playwright

    uri = "data:image/svg+xml;base64," + base64.b64encode(svg).decode()
    page_html = (
        f'<body style="margin:0;background:rgb{BACKGROUND}"><img id="i" src="{uri}"></body>'
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1024, "height": 1024})
            page.set_content(page_html)
            page.wait_for_function("document.getElementById('i').complete")
            page.evaluate(
                """(side) => {
                  const i = document.getElementById('i');
                  if (!i.naturalWidth) throw new Error('The SVG did not draw.');
                  const k = side / Math.max(i.naturalWidth, i.naturalHeight);
                  i.style.width = i.naturalWidth * k + 'px';
                  i.style.height = i.naturalHeight * k + 'px';
                }""",
                RENDER_SIDE,
            )
            return page.locator("#i").screenshot(type="png")
        finally:
            browser.close()


def raster_to_png(data: bytes) -> bytes:
    """First frame of an AVIF, GIF or similar, flattened onto the background."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as source:
        source.seek(0)
        frame = source.convert("RGBA")
    flat = Image.new("RGBA", frame.size, (*BACKGROUND, 255))
    flat.alpha_composite(frame)
    flat = flat.convert("RGB")
    flat.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    flat.save(out, format="PNG")
    return out.getvalue()


def prepare_image(
    gold_root: Path,
    candidate: dict,
    cache: Path | None,
    rasterise: Callable[[bytes], bytes] = rasterise_svg,
) -> tuple[bytes | None, str, str]:
    """(image bytes, source, original format). A converted image is kept in cache."""
    data = (gold_root / candidate["image"]).read_bytes()
    fmt = candidate["image"].rsplit(".", 1)[-1].lower()
    if image_type(data):
        return data, "file", fmt
    converted = cache / f"{candidate['id']}.png" if cache else None
    if converted and converted.is_file():
        return converted.read_bytes(), "converted", fmt
    try:
        is_svg = fmt == "svg" or b"<svg" in data[:2000].lower()
        png = rasterise(data) if is_svg else raster_to_png(data)
    except Exception as error:  # noqa: BLE001 - any decoder or browser failure
        logger.warning("Could not convert %s (%s): %s", candidate["id"], fmt, error)
    else:
        if converted:
            converted.parent.mkdir(parents=True, exist_ok=True)
            converted.write_bytes(png)
        return png, "converted", fmt
    shot = candidate.get("screenshot")
    if shot and (gold_root / shot).is_file():
        return (gold_root / shot).read_bytes(), "screenshot", fmt
    return None, "none", fmt


def gold_labels(store: GoldStore, labeller: str) -> dict[str, str]:
    """image id -> your label, skips left out. The site's alt is never a label."""
    mine = store.current().get(labeller, {})
    return {i: e["label"] for i, e in mine.items() if e["label"] != SKIP}


def load_images(
    gold_root: Path,
    eval_root: Path,
    labeller: str,
    with_images: bool = True,
    only: set[str] | None = None,
    rasterise: Callable[[bytes], bytes] = rasterise_svg,
) -> list[EvalImage]:
    """Labelled images in id order. With with_images=False no image is read or converted."""
    store = GoldStore(gold_root)
    labels = gold_labels(store, labeller)
    images = []
    for candidate in store.candidates():
        if candidate["id"] not in labels or (only is not None and candidate["id"] not in only):
            continue
        data, source, fmt = (
            prepare_image(gold_root, candidate, eval_root / "images", rasterise)
            if with_images
            else (None, "unread", candidate["image"].rsplit(".", 1)[-1].lower())
        )
        context, in_context = build_context(candidate, data)
        images.append(
            EvalImage(
                id=candidate["id"],
                label=labels[candidate["id"]],
                alt_kind=candidate["alt_kind"],
                site=candidate["site"],
                page_url=candidate["page_url"],
                context=context,
                image_source=source,
                image_format=fmt,
                alt_in_context=in_context,
            )
        )
    return images
