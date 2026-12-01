import re
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import Error, Page, Response, TimeoutError, sync_playwright

from app.config import Settings
from app.errors import (
    PageBlocked,
    PageHTTPError,
    PageUnreachable,
    ScanError,
    ScanTimeout,
)
from app.models import Violation
from app.scanner.guard import host_and_port, validate_url
from app.scanner.proxy import FilteringProxy
from app.scanner.results import to_violations

AXE_SOURCE = (Path(__file__).parents[1] / "vendor" / "axe.min.js").read_text(
    encoding="utf-8"
)
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]

# Run through wait_for_function because, unlike evaluate, it accepts a timeout.
RUN_AXE = f"""async (tags) => {{
{AXE_SOURCE}
;const result = await window.axe.run(document, {{ runOnly: {{ type: "tag", values: tags }} }});
return {{
  violations: result.violations,
  incomplete: result.incomplete,
  passes_count: result.passes.length,
  axe_version: result.testEngine.version,
}};
}}"""

# Stop WebRTC and QUIC from sending traffic around the proxy.
BROWSER_ARGS = [
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--disable-quic",
]
CHALLENGE_TITLES = (
    "just a moment",
    "attention required",
    "access denied",
    "are you a robot",
    "verify you are human",
)


@dataclass
class ScanResult:
    final_url: str
    violations: list[Violation]
    incomplete: list[Violation]
    passes_count: int
    axe_version: str
    page_html: str
    screenshot: bytes | None
    warnings: list[str]


def scan_page(url: str, settings: Settings) -> ScanResult:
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
                context = browser.new_context(bypass_csp=True, service_workers="block")
                return _scan(context.new_page(), url, settings, proxy)
            finally:
                browser.close()
    except TimeoutError:
        raise ScanTimeout(
            f"The scan timed out after {settings.scan_timeout_seconds:g}s."
        ) from None
    except Error as error:
        raise ScanError(f"The browser failed: {error.message.splitlines()[0]}") from error


def _scan(page: Page, url: str, settings: Settings, proxy: FilteringProxy) -> ScanResult:
    timeout_ms = settings.scan_timeout_seconds * 1000
    warnings: list[str] = []
    navigations = [url]

    def track(request):
        if request.is_navigation_request() and request.frame == page.main_frame:
            navigations.append(request.url)

    def check_destination():
        # Covers redirects and script-driven navigation, not just the first URL.
        failure = proxy.failures.get(host_and_port(navigations[-1]))
        if failure:
            raise failure

    page.on("request", track)
    try:
        response = page.goto(url, wait_until="load", timeout=timeout_ms)
    except TimeoutError:
        raise ScanTimeout(
            f"The page did not finish loading within {settings.scan_timeout_seconds:g}s."
        ) from None
    except Error as error:
        check_destination()
        raise _navigation_error(error) from error

    check_destination()
    _check_response(response, page.title())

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
    page_html = page.content()
    axe = _run_axe(page, timeout_ms)
    # Taken after the audit because a full-page capture resizes the viewport.
    screenshot = None
    try:
        screenshot = page.screenshot(full_page=True, type="png", timeout=timeout_ms)
    except Error as error:
        warnings.append(f"Screenshot failed: {error.message.splitlines()[0]}")
    if blocked := proxy.blocked_hosts():
        warnings.append(
            f"Blocked requests to private network addresses: {', '.join(blocked)}"
        )
    return ScanResult(
        final_url=page.url,
        violations=to_violations(axe["violations"]),
        incomplete=to_violations(axe["incomplete"]),
        passes_count=axe["passes_count"],
        axe_version=axe["axe_version"],
        page_html=page_html,
        screenshot=screenshot,
        warnings=warnings,
    )


def _navigation_error(error: Error) -> ScanError:
    match = re.search(r"net::(ERR_\w+)", error.message)
    reason = match.group(1) if match else error.message.splitlines()[0]
    return PageUnreachable(
        f"Could not load the page ({reason}). The site may be down "
        "or may be refusing automated browsers."
    )


def _check_response(response: Response | None, title: str) -> None:
    status = response.status if response else 200
    if status in (403, 429) or title.strip().lower().startswith(CHALLENGE_TITLES):
        raise PageBlocked(
            f"The site appears to block automated browsers (HTTP {status}), "
            "so it was not scanned."
        )
    if status >= 400:
        raise PageHTTPError(f"The page returned HTTP {status}.")


def _run_axe(page: Page, timeout_ms: float) -> dict:
    for frame in page.frames[1:]:
        # A frame can detach while we are injecting into it.
        with suppress(Error):
            frame.evaluate(AXE_SOURCE)
    handle = page.wait_for_function(RUN_AXE, arg=WCAG_TAGS, timeout=timeout_ms)
    return handle.json_value()
