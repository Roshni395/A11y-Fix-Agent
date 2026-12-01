import struct
from pathlib import Path

import pytest
from playwright.sync_api import Error, Page
from sqlmodel import Session

from app.config import get_settings
from app.db import get_engine
from app.main import app
from app.models import Scan


def create_scan(client, url):
    response = client.post("/scan", json={"url": url})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def scan(client, fixture_url):
    return create_scan(client, f"{fixture_url}/review_page.html")


def stored(scan_id):
    settings = app.dependency_overrides[get_settings]()
    with Session(get_engine(settings.database_url)) as session:
        return session.get(Scan, scan_id)


def test_page_html_is_stored_but_not_returned(scan):
    assert "Text over a gradient" in stored(scan["scan_id"]).page_html
    assert "page_html" not in scan


def test_full_page_screenshot_is_saved(scan):
    path = Path(scan["screenshot_path"])
    png = path.read_bytes()
    height = struct.unpack(">I", png[20:24])[0]

    assert path.parent.name == "snapshots"
    assert png.startswith(b"\x89PNG")
    assert height > 2000
    assert stored(scan["scan_id"]).screenshot_path == scan["screenshot_path"]


def test_incomplete_results_axe_version_and_passes(client, scan):
    contrast = next(v for v in scan["incomplete"] if v["rule_id"] == "color-contrast")

    assert "gradient" in contrast["nodes"][0]["failure_summary"]
    assert "color-contrast" not in [v["rule_id"] for v in scan["violations"]]
    assert scan["axe_version"] == "4.14.1"
    assert scan["passes_count"] > 0
    assert client.get(f"/scan/{scan['scan_id']}").json() == scan


def test_screenshot_failure_is_a_warning(client, fixture_url, monkeypatch):
    def fail(*args, **kwargs):
        raise Error("capture broke")

    monkeypatch.setattr(Page, "screenshot", fail)

    scan = create_scan(client, f"{fixture_url}/review_page.html")

    assert scan["screenshot_path"] is None
    assert scan["warnings"] == ["Screenshot failed: capture broke"]
