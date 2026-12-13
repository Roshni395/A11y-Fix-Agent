"""The read-only routes the dashboard adds: the scan list and the evaluation figures."""

from app.llm.base import LLMError
from app.llm.fake import FakeProvider
from app.llm.provider import get_provider
from app.main import app
from jobs_helpers import wait_for


def test_scans_are_listed_newest_first_with_before_and_after(client, fixture_url):
    assert client.get("/scans").json() == []
    url = f"{fixture_url}/bad_page.html"
    first = client.post("/scan", json={"url": url}).json()["scan_id"]
    second = client.post("/scan", json={"url": url}).json()["scan_id"]

    listed = client.get("/scans").json()

    assert [item["scan_id"] for item in listed] == [second, first]
    assert listed[0]["issues_before"] == 6
    assert listed[0]["issues_after"] is None
    assert listed[0]["fix_count"] == 0

    app.dependency_overrides[get_provider] = lambda: FakeProvider(lambda call: LLMError("no"))
    job = client.post(f"/scan/{first}/fix").json()
    done = wait_for(client, job["job_id"])

    assert done["statuses"] == done["summary"]["statuses"]
    assert sum(done["statuses"].values()) == 6
    after = client.get("/scans").json()[1]
    assert after["issues_after"] == done["summary"]["violations_after"]["elements"]
    assert after["fix_count"] == 6


def test_summary_without_data_has_no_figures(client):
    body = client.get("/eval/summary").json()

    assert body["test"] is None
    assert body["ratings"] is None
