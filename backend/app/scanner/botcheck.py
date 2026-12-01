"""Recognises bot-check interstitials, so they are not reported as scanned pages.

Detection only: the scanner never tries to get past one.
"""

from contextlib import suppress

from playwright.sync_api import Error, Page

# A title like this is enough on its own.
CHALLENGE_TITLES = (
    "just a moment",
    "attention required",
    "access denied",
    "are you a robot",
    "verify you are human",
    "challenge validation",
)
# These count only on a page with little text, because real pages can mention them.
BODY_MARKERS = (
    "sec-if-container",
    "sec-cpt-if",
    "cp_clge_done",
    "powered and protected by",
    "cf_chl_opt",
    "cf-challenge",
    "px-captcha",
    "captcha-delivery.com",
    "_incapsula_resource",
    "verify you are human",
    "checking your browser",
    "unusual traffic from your",
)
SMALL_BODY_CHARS = 1000


def has_challenge_title(page: Page) -> bool:
    title = ""
    # The page can be navigating, in which case there is no title to read yet.
    with suppress(Error):
        title = page.title()
    return title.strip().lower().startswith(CHALLENGE_TITLES)


def is_bot_check(page: Page) -> bool:
    if has_challenge_title(page):
        return True
    # Challenge text often sits in an iframe, so every frame is read.
    texts = []
    for frame in page.frames:
        with suppress(Error):
            texts.append(frame.locator("body").inner_text(timeout=1000))
    text = " ".join(texts).strip()
    if len(text) >= SMALL_BODY_CHARS:
        return False
    content = f"{page.content()} {text}".lower()
    return any(marker in content for marker in BODY_MARKERS)
