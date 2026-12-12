"""Facts about the link or button around an image, and the role they settle.

Rules, applied the same way in the fixer, in the evaluation variants and in the label audit:
- the link only leads to the image itself, its File: page or a gallery anchor on the same
  page (link_to_self): the link is ignored and the role comes from the content
- in a link or button with text or a name of its own: decorative
- in a link or button with nothing but the image: functional
"""

import html
import re
from dataclasses import asdict, dataclass
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

IMAGE_FILE = re.compile(r"\.(?:jpe?g|png|gif|webp|avif|svg|bmp|tiff?)$", re.IGNORECASE)
# MediaWiki's file pages, in the common languages: /wiki/File:Cat.jpg
FILE_PAGE = re.compile(
    r"/(?:file|image|media|datei|fichier|archivo|immagine|special:filepath):", re.IGNORECASE
)
OPENING_TAG = re.compile(r"^\s*<[^>]*>")


def _attribute(tag: str, name: str) -> str:
    match = re.search(
        rf"""\s{name}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", tag, re.IGNORECASE
    )
    return html.unescape(next((g for g in match.groups() if g is not None), "")) if match else ""


@dataclass(frozen=True)
class LinkFacts:
    in_link: bool = False
    link_has_own_text: bool = False
    link_to_self: bool = False

    @property
    def decided_role(self) -> str | None:
        """decorative or functional if the link settles it; None to judge by content."""
        if not self.in_link or self.link_to_self:
            return None
        return "decorative" if self.link_has_own_text else "functional"

    def as_dict(self) -> dict:
        return {**asdict(self), "decided_role": self.decided_role}


def points_to_self(href: str, page_url: str = "") -> bool:
    href = href.strip()
    if not href:
        return False
    # A bare "#" or a javascript: URL is a script hook, not a link to anything: the link
    # says nothing about the image, so the content decides.
    if href == "#" or href.lower().startswith(("javascript:", "#!")):
        return False
    if href.startswith("#"):
        return True
    path = unquote(urlsplit(href).path)
    if IMAGE_FILE.search(path) or FILE_PAGE.search(path):
        return True
    if page_url and "#" in href:
        return urldefrag(urljoin(page_url, href))[0] == urldefrag(page_url)[0]
    return False


def link_facts(parent_interactive: str, parent_text: str, page_url: str = "") -> LinkFacts:
    """parent_interactive is the outer HTML of the closest link or button; parent_text is
    its text, which cannot include the image."""
    opening = OPENING_TAG.search(parent_interactive or "")
    if not opening:
        return LinkFacts()
    tag = opening.group(0)
    named = _attribute(tag, "aria-label").strip() or _attribute(tag, "aria-labelledby").strip()
    return LinkFacts(
        in_link=True,
        link_has_own_text=bool((parent_text or "").strip() or named),
        link_to_self=points_to_self(_attribute(tag, "href"), page_url),
    )
