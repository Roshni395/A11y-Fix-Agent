"""Content inserted by ad networks, which the site's own code cannot fix."""

from contextlib import suppress
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import ElementHandle, Error

DOMAINS_FILE = Path(__file__).parent.parent / "ad_domains.txt"
REASON = "Inserted by an ad network; can't be fixed in the site's code"


@lru_cache
def ad_domains() -> tuple[str, ...]:
    lines = DOMAINS_FILE.read_text(encoding="utf-8").splitlines()
    return tuple(line.strip() for line in lines if line.strip() and line[0] != "#")


def is_ad_url(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    return any(host == domain or host.endswith(f".{domain}") for domain in ad_domains())


def is_ad_element(source: str, element: ElementHandle | None) -> bool:
    """True for an image from an ad host, or anything inside an ad iframe."""
    if is_ad_url(source):
        return True
    with suppress(Error):
        frame = element.owner_frame() if element else None
        # The page itself is never an ad, only frames inside it.
        while frame is not None and frame.parent_frame is not None:
            if is_ad_url(frame.url):
                return True
            frame = frame.parent_frame
    return False
