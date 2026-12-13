"""Collects what a person would look at before writing a text alternative."""

import base64
import hashlib
import json
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from urllib.parse import unquote, unquote_to_bytes, urlsplit

from playwright.sync_api import ElementHandle, Error

from app.fixer.rules import VISUAL_RULES
from app.fixer.links import LinkFacts, link_facts
from app.fixer.third_party import is_ad_element
from app.llm.base import image_type
from app.scanner.session import PageSession

HTML_LIMIT = 1500
SHORT_TIMEOUT_MS = 3000

DESCRIBE = """(element) => {
  const clean = (text) => (text || "").replace(/\\s+/g, " ").trim();
  const root = element === document.documentElement;
  const parent = element.parentElement?.closest("a[href], button");

  let heading = "";
  for (const h of document.querySelectorAll("h1,h2,h3,h4,h5,h6,[role=heading]")) {
    if (element.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_PRECEDING) {
      heading = clean(h.innerText) || heading;
    }
  }

  let surrounding = root ? clean(document.body?.innerText).slice(0, 600) : "";
  let node = element.parentElement;
  while (!root && node && node !== document.body) {
    surrounding = clean(node.innerText);
    if (surrounding.length >= 30) break;
    node = node.parentElement;
  }

  const size = (name) => parseFloat(element.getAttribute(name));
  const box = element.getBoundingClientRect();
  const tiny = element.tagName === "IMG" && (
    (size("width") <= 2 && size("height") <= 2) ||
    (box.width > 0 && box.height > 0 && box.width <= 2 && box.height <= 2));

  // Only a lone h1 is the page's heading; several are usually item headlines.
  const tops = document.querySelectorAll("h1");

  const source = element.currentSrc || element.src || "";
  return {
    tracking_pixel: tiny,
    placeholder: element.naturalWidth <= 1 && element.naturalHeight <= 1,
    outer_html: root ? element.cloneNode(false).outerHTML : element.outerHTML,
    parent_interactive: parent ? parent.outerHTML : "",
    parent_text: parent ? clean(parent.innerText) : "",
    nearest_heading: heading,
    main_heading: tops.length === 1 ? clean(tops[0].innerText) : "",
    figcaption: clean(element.closest("figure")?.querySelector("figcaption")?.innerText),
    surrounding_text: surrounding.slice(0, root ? 600 : 300),
    source: typeof source === "string" ? source : "",
    page_title: clean(document.title),
  };
}"""

# True when something else, such as a popup, is drawn over the element.
IS_COVERED = """(element) => {
  const box = element.getBoundingClientRect();
  const top = element.getRootNode().elementFromPoint(
    box.x + box.width / 2, box.y + box.height / 2);
  return !top || !(element.contains(top) || top.contains(element));
}"""


@dataclass
class ElementContext:
    outer_html: str
    parent_interactive: str = ""
    parent_text: str = ""
    nearest_heading: str = ""
    figcaption: str = ""
    surrounding_text: str = ""
    file_name: str = ""
    source_url: str = ""
    page_title: str = ""
    main_heading: str = ""
    image: bytes | None = field(default=None, repr=False)
    source_bytes: bytes | None = field(default=None, repr=False)
    # A blank 1x1 stand-in, which many different images can share.
    placeholder: bool = False
    # What the link or button around the element says about its role.
    links: LinkFacts = field(default_factory=LinkFacts)
    # A 1x1 or similar image that only exists to count visits.
    tracking_pixel: bool = False
    # An ad network's image, or anything inside its iframe.
    third_party: bool = False

    def text_fields(self) -> dict[str, str]:
        values = asdict(self)
        for name in (
            "image",
            "source_bytes",
            "placeholder",
            "links",
            "tracking_pixel",
            "third_party",
        ):
            del values[name]
        return {name: value for name, value in values.items() if value}

    def content_hash(self) -> str:
        """Identifies the element itself: its image file, or else its HTML."""
        return hashlib.sha256(self.source_bytes or self.outer_html.encode()).hexdigest()

    def context_hash(self) -> str:
        values = self.text_fields()
        values.pop("outer_html", None)
        return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def gather_context(
    session: PageSession, element: ElementHandle, rule_id: str
) -> ElementContext:
    # Lazy images only get their real source once they are on screen.
    if rule_id in VISUAL_RULES:
        bring_into_view(element)
    found = element.evaluate(DESCRIBE)
    source = found.pop("source")
    is_data = source.startswith("data:")
    context = ElementContext(
        **{**found, "outer_html": found["outer_html"][:HTML_LIMIT]},
        file_name="" if is_data else unquote(urlsplit(source).path.rsplit("/", 1)[-1]),
        source_url="" if is_data else source[:300],
    )
    context.parent_interactive = context.parent_interactive[:HTML_LIMIT]
    context.links = link_facts(
        context.parent_interactive, context.parent_text, session.page.url
    )
    context.third_party = is_ad_element("" if is_data else source, element)
    context.source_bytes = _source_bytes(session, source)
    if rule_id in VISUAL_RULES:
        context.image = _picture(element, context.source_bytes)
    return context



def _source_bytes(session: PageSession, source: str) -> bytes | None:
    with suppress(Error, ValueError):
        if source.startswith("data:"):
            header, _, payload = source.partition(",")
            if header.endswith(";base64"):
                return base64.b64decode(payload)
            return unquote_to_bytes(payload)
        if response := session.images.get(source):
            return response.body()
    return None


def bring_into_view(element: ElementHandle) -> None:
    with suppress(Error):
        element.scroll_into_view_if_needed(timeout=SHORT_TIMEOUT_MS)
    with suppress(Error):
        element.owner_frame().wait_for_function(
            "e => e.complete !== false", arg=element, timeout=SHORT_TIMEOUT_MS
        )


def _picture(element: ElementHandle, source_bytes: bytes | None) -> bytes | None:
    with suppress(Error):
        if not element.evaluate(IS_COVERED):
            return element.screenshot(type="png", timeout=SHORT_TIMEOUT_MS)
    # A screenshot would show whatever covers it, so send the image file instead.
    if source_bytes and image_type(source_bytes):
        return source_bytes
    return None
