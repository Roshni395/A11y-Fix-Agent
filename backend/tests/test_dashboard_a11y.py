"""The built dashboard in a real browser, light and dark: axe with contrast and target size,
and reflow.

jsdom has no layout, so these cannot be checked by the frontend tests. The API is faked
from the same answers those tests use. Skipped when npm or node_modules is missing.
Set DASHBOARD_SCREENSHOTS to a folder to keep a picture of every page.
"""

import base64
import json
import os
import shutil
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
AXE = ROOT / "backend" / "app" / "vendor" / "axe.min.js"
API = "http://dashboard-api.test"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWpUGQAAAABJRU5ErkJggg=="
)

# name, path, text that shows the page is ready, whether a name has to be typed first
PAGES = [
    ("home", "/", "All scans", False),
    ("scan", "/scan/1", "Show selectors", False),
    ("fix", "/scan/1/fix", "Review fixes", False),
    ("fix-running", "/scan/2/fix", "Cancel", False),
    ("review", "/scan/1/review", "Proposed:", False),
    ("review-picker", "/review", "scanned", False),
    ("history", "/history", "Issues before", False),
    ("evaluation", "/evaluation", "Role accuracy", False),
    ("label-name", "/label", "Your name", False),
    ("label", "/label", "Day one", True),
    ("rate-name", "/rate", "Your name", False),
    ("rate", "/rate", "Two kayaks", True),
]


class SpaHandler(SimpleHTTPRequestHandler):
    """Serves the built app, with index.html for every route the app owns."""

    def log_message(self, *args):
        pass

    def send_head(self):
        if not Path(self.translate_path(self.path)).is_file():
            self.path = "/index.html"
        return super().send_head()


@pytest.fixture(scope="module")
def dashboard(tmp_path_factory):
    npm = shutil.which("npm")
    if not npm or not (FRONTEND / "node_modules").is_dir():
        pytest.skip("The dashboard needs npm and frontend/node_modules.")
    built = tmp_path_factory.mktemp("dashboard")
    subprocess.run(
        [npm, "exec", "--", "vite", "build", "--outDir", str(built), "--emptyOutDir"],
        cwd=FRONTEND,
        env={**os.environ, "VITE_API_URL": API},
        check=True,
        capture_output=True,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SpaHandler, directory=str(built)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


def answer(route):
    fixtures = json.loads((FRONTEND / "src" / "test" / "api-fixtures.json").read_text("utf-8"))
    path = urlparse(route.request.url).path
    cors = {"Access-Control-Allow-Origin": "*"}
    if path in fixtures:
        route.fulfill(json=fixtures[path], headers=cors)
    elif path.endswith(("/image", "/screenshot")):
        route.fulfill(body=PIXEL, content_type="image/png", headers=cors)
    else:
        route.fulfill(status=404, json={"error": {"code": "not_found", "message": "Not found"}}, headers=cors)


def open_context(browser, width, theme, motion="reduce"):
    # Reduced motion also means axe never measures text half way through a fade.
    context = browser.new_context(
        viewport={"width": width, "height": 900}, color_scheme=theme, reduced_motion=motion
    )
    context.route(f"{API}/**", answer)
    return context


def axe_violations(page):
    page.add_script_tag(path=str(AXE))
    # The colour samples show the scanned page's own colours, which may well fail.
    return page.evaluate(
        """tags => axe.run({ exclude: [['[data-sample]']] }, { runOnly: tags })
               .then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', ')))""",
        TAGS,
    )


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 320])
@pytest.mark.parametrize("name, path, ready, named", PAGES, ids=[p[0] for p in PAGES])
def test_page_passes_axe_and_reflows(dashboard, browser, name, path, ready, named, width, theme):
    context = open_context(browser, width, theme)
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(dashboard + path)
        if named:
            page.get_by_label("Your name").fill("Asha")
            page.get_by_role("button", name="Start").click()
        page.get_by_text(ready).first.wait_for()

        assert page.evaluate("document.documentElement.classList.contains('dark')") == (theme == "dark")
        found = axe_violations(page)
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if folder := os.environ.get("DASHBOARD_SCREENSHOTS"):
            page.screenshot(path=str(Path(folder) / f"{name}-{width}-{theme}.png"), full_page=True)

        assert errors == []
        assert found == []
        assert overflow <= 0, "the page scrolls sideways"
        assert page.evaluate("document.getAnimations().length") == 0, "something is still moving"

        # Every stop in the tab order shows where the focus is.
        for _ in range(12):
            page.keyboard.press("Tab")
            outline = page.evaluate(
                "document.activeElement === document.body ? 'none-focused'"
                " : getComputedStyle(document.activeElement).outlineStyle"
            )
            assert outline != "none", page.evaluate("document.activeElement.outerHTML.slice(0, 200)")
    finally:
        context.close()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_opened_parts_and_hover_states_keep_contrast(dashboard, browser, theme):
    """What a first look does not show: a filter, an open section, an editor, a toast."""
    context = open_context(browser, 1280, theme)
    try:
        page = context.new_page()
        page.goto(dashboard + "/scan/1")
        page.get_by_role("button", name="heading-order").click()
        page.get_by_role("button", name="Clear filter").hover()
        assert axe_violations(page) == []

        page.goto(dashboard + "/scan/1/review")
        card = page.get_by_role("article").first
        card.get_by_role("button", name="Reasoning").click()
        card.get_by_role("button", name="After").click()
        card.focus()
        page.keyboard.press("a")  # the fake API has no such route: an error and a toast
        page.get_by_role("alert").wait_for()
        card.get_by_role("button", name="Edit").click()
        page.get_by_role("button", name="Save and re-verify").hover()
        assert axe_violations(page) == []
    finally:
        context.close()


def test_with_motion_allowed_the_scan_page_settles_and_passes(dashboard, browser):
    context = open_context(browser, 1280, "light", motion="no-preference")
    try:
        page = context.new_page()
        page.goto(dashboard + "/scan/1")
        page.get_by_role("img", name="Accessibility score").get_by_text("70").wait_for()
        page.wait_for_timeout(2000)
        assert axe_violations(page) == []
    finally:
        context.close()


def test_the_chosen_theme_outlasts_a_reload(dashboard, browser):
    context = open_context(browser, 1280, "light")
    try:
        page = context.new_page()
        page.goto(dashboard + "/")
        page.get_by_role("button", name="Dark mode").click()
        page.reload()
        page.get_by_role("button", name="Dark mode").wait_for()
        assert page.evaluate("document.documentElement.classList.contains('dark')")
    finally:
        context.close()
