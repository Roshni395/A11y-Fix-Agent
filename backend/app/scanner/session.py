"""Opens a page safely. Shared by the scanner and the fixer."""

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from playwright.sync_api import Error, Page, Response, TimeoutError, sync_playwright

from app.config import Settings
from app.errors import (
    PageBlocked,
    PageHTTPError,
    PageUnreachable,
    ScanError,
    ScanTimeout,
    TLSError,
)
from app.scanner.botcheck import has_challenge_title, is_bot_check
from app.scanner.guard import host_and_port, validate_url
from app.scanner.proxy import FilteringProxy

# Stop WebRTC and QUIC from sending traffic around the proxy.
BROWSER_ARGS = [
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--disable-quic",
]
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36"
)
VIEWPORT = {"width": 1366, "height": 768}
LOCALE = "en-IN"


@dataclass
class PageSession:
    page: Page
    proxy: FilteringProxy
    warnings: list[str] = field(default_factory=list)
    # Image responses by URL, so their bytes can be read without a second request.
    images: dict[str, Response] = field(default_factory=dict)


@contextmanager
def open_page(url: str, settings: Settings) -> Iterator[PageSession]:
    validate_url(url, settings.allow_private_urls)
    try:
        with (
            FilteringProxy(settings.allow_private_urls) as proxy,
            sync_playwright() as playwright,
        ):
            browser = playwright.chromium.launch(
                proxy={"server": proxy.url, "bypass": "<-loopback>"},
                args=BROWSER_ARGS,
            )
            try:
                context = browser.new_context(
                    user_agent=USER_AGENT.format(major=browser.version.split(".")[0]),
                    viewport=VIEWPORT,
                    locale=LOCALE,
                    bypass_csp=True,
                    service_workers="block",
                )
                session = PageSession(context.new_page(), proxy)
                _load(session, url, settings)
                yield session
            finally:
                browser.close()
    except TimeoutError:
        raise ScanTimeout(
            f"The scan timed out after {settings.scan_timeout_seconds:g}s."
        ) from None
    except Error as error:
        raise ScanError(f"The browser failed: {error.message.splitlines()[0]}") from error


def _load(session: PageSession, url: str, settings: Settings) -> None:
    page, proxy, warnings = session.page, session.proxy, session.warnings
    timeout_ms = settings.scan_timeout_seconds * 1000
    navigations = [url]

    def track(request):
        if request.is_navigation_request() and request.frame == page.main_frame:
            navigations.append(request.url)

    def keep_image(response):
        if response.request.resource_type == "image":
            session.images[response.url] = response

    def check_destination():
        # Covers redirects and script-driven navigation, not just the first URL.
        failure = proxy.failures.get(host_and_port(navigations[-1]))
        if failure:
            raise failure

    page.on("request", track)
    page.on("response", keep_image)
    started = time.monotonic()
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    except TimeoutError:
        raise ScanTimeout(
            f"The page did not load within {settings.scan_timeout_seconds:g}s."
        ) from None
    except Error as error:
        check_destination()
        raise _navigation_error(error) from error

    check_destination()
    _check_response(response, page)

    # A timeout of 0 would mean "wait forever".
    remaining_ms = max(timeout_ms - (time.monotonic() - started) * 1000, 1)
    try:
        page.wait_for_load_state("load", timeout=remaining_ms)
    except TimeoutError:
        warnings.append(
            "The load event did not fire within "
            f"{settings.scan_timeout_seconds:g}s; scanned the partially loaded page."
        )
    else:
        try:
            page.wait_for_load_state(
                "networkidle", timeout=settings.network_idle_timeout_seconds * 1000
            )
        except TimeoutError:
            warnings.append(
                "Network did not become idle within "
                f"{settings.network_idle_timeout_seconds:g}s; scanned the page as it was."
            )

    check_destination()
    # Checked after waiting, so a check that clears by itself is not reported.
    if is_bot_check(page):
        raise PageBlocked(
            "The site returned a bot-check page instead of its content, "
            "so it was not scanned."
        )


def _navigation_error(error: Error) -> ScanError:
    match = re.search(r"net::(ERR_\w+)", error.message)
    reason = match.group(1) if match else error.message.splitlines()[0]
    if reason.startswith("ERR_CERT_"):
        return TLSError(
            f"The site's TLS certificate could not be verified ({reason}), "
            "so it was not scanned."
        )
    if reason == "ERR_HTTP2_PROTOCOL_ERROR":
        return PageBlocked(
            f"The site cut off the connection ({reason}), which usually means it "
            "blocks automated browsers, so it was not scanned."
        )
    return PageUnreachable(
        f"Could not load the page ({reason}). The site may be down "
        "or may be refusing automated browsers."
    )


def _check_response(response: Response | None, page: Page) -> None:
    status = response.status if response else 200
    if status in (403, 429) or (status >= 400 and has_challenge_title(page)):
        raise PageBlocked(
            f"The site appears to block automated browsers (HTTP {status}), "
            "so it was not scanned."
        )
    if status >= 400:
        raise PageHTTPError(f"The page returned HTTP {status}.")


SCROLL_STEP_MS = 250
SCROLL_MAX_STEPS = 40
SCROLL_SETTLE_MS = 3000

# Scrolls a screen at a time until the page stops moving, then back to the top.
SCROLL_THROUGH = """async ({ stepMs, maxSteps }) => {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const root = document.scrollingElement || document.documentElement;
  let steps = 0;
  let reachedEnd = false;
  while (steps < maxSteps) {
    const before = root.scrollTop;
    window.scrollBy(0, window.innerHeight);
    await sleep(stepMs);
    steps++;
    if (root.scrollTop === before) {
      reachedEnd = true;
      break;
    }
  }
  window.scrollTo(0, 0);
  return { steps, reachedEnd };
}"""


def scroll_through(page: Page) -> str | None:
    """Scrolls to the bottom so lazy-loaded content appears. Returns a warning, if any.

    Bounded: a page that keeps growing, such as an infinite feed, stops after
    SCROLL_MAX_STEPS screens.
    """
    try:
        result = page.evaluate(
            SCROLL_THROUGH, {"stepMs": SCROLL_STEP_MS, "maxSteps": SCROLL_MAX_STEPS}
        )
    except Error as error:
        return f"Could not scroll the page: {error.message.splitlines()[0]}"
    try:
        page.wait_for_load_state("networkidle", timeout=SCROLL_SETTLE_MS)
    except (Error, TimeoutError):
        pass
    if not result["reachedEnd"]:
        return (
            f"Stopped scrolling after {SCROLL_MAX_STEPS} screens; "
            "the page may load more content further down."
        )
    return None
