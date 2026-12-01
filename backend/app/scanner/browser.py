from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import Error, Page, TimeoutError, sync_playwright

from app.config import Settings
from app.models import Violation
from app.scanner.results import to_violations

AXE_SOURCE = (Path(__file__).parents[1] / "vendor" / "axe.min.js").read_text(
    encoding="utf-8"
)
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]

# Run through wait_for_function because, unlike evaluate, it accepts a timeout.
RUN_AXE = f"""async (tags) => {{
{AXE_SOURCE}
;const result = await window.axe.run(document, {{ runOnly: {{ type: "tag", values: tags }} }});
return result.violations;
}}"""


@dataclass
class ScanResult:
    final_url: str
    violations: list[Violation]
    warnings: list[str]


def scan_page(url: str, settings: Settings) -> ScanResult:
    timeout_ms = settings.scan_timeout_seconds * 1000
    warnings: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_context(bypass_csp=True).new_page()
            page.goto(url, wait_until="load", timeout=timeout_ms)
            try:
                page.wait_for_load_state(
                    "networkidle",
                    timeout=settings.network_idle_timeout_seconds * 1000,
                )
            except TimeoutError:
                warnings.append(
                    "Network did not become idle within "
                    f"{settings.network_idle_timeout_seconds:g}s; "
                    "scanned the page as it was."
                )
            violations = _run_axe(page, timeout_ms)
            return ScanResult(page.url, violations, warnings)
        finally:
            browser.close()


def _run_axe(page: Page, timeout_ms: float) -> list[Violation]:
    for frame in page.frames[1:]:
        # A frame can detach while we are injecting into it.
        with suppress(Error):
            frame.evaluate(AXE_SOURCE)
    handle = page.wait_for_function(RUN_AXE, arg=WCAG_TAGS, timeout=timeout_ms)
    return to_violations(handle.json_value())
