from contextlib import suppress
from dataclasses import dataclass

from playwright.sync_api import Error, Page

from app.config import Settings
from app.models import Violation
from app.scanner.axe import FRAME_TIMEOUT_MS, INJECT_AXE, RUN_AXE, WCAG_TAGS
from app.scanner.results import to_violations
from app.scanner.session import open_page, scroll_through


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
    timeout_ms = settings.scan_timeout_seconds * 1000
    with open_page(url, settings) as session:
        page, warnings = session.page, session.warnings
        # Lazy-loaded images and sections only exist once scrolled to.
        if warning := scroll_through(page):
            warnings.append(warning)
        page_html = page.content()
        axe = run_axe(page, timeout_ms)
        # Taken after the audit because a full-page capture resizes the viewport.
        screenshot = None
        try:
            screenshot = page.screenshot(full_page=True, type="png", timeout=timeout_ms)
        except Error as error:
            warnings.append(f"Screenshot failed: {error.message.splitlines()[0]}")
        if blocked := session.proxy.blocked_hosts():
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


def run_axe(page: Page, timeout_ms: float) -> dict:
    for frame in page.frames[1:]:
        # A frame can detach or still be loading; neither should stall the scan.
        with suppress(Error):
            frame.wait_for_function(INJECT_AXE, timeout=FRAME_TIMEOUT_MS)
    handle = page.wait_for_function(RUN_AXE, arg=WCAG_TAGS, timeout=timeout_ms)
    return handle.json_value()
