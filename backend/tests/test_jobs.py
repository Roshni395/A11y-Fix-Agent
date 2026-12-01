import threading

import pytest
from sqlmodel import Session

from app.config import get_settings
from app.db import get_engine
from app.llm.base import LLMUnavailableError
from app.llm.fake import FakeProvider
from app.llm.provider import get_provider
from app.main import app
from app.models import Job
from jobs_helpers import wait_for


def scan(client, url):
    response = client.post("/scan", json={"url": url})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


def use(provider):
    app.dependency_overrides[get_provider] = lambda: provider


def start(client, scan_id):
    response = client.post(f"/scan/{scan_id}/fix")
    assert response.status_code == 202, response.text
    return response.json()


@pytest.fixture
def page_url(fixture_url):
    return f"{fixture_url}/bad_page.html"


def test_one_job_runs_at_a_time_with_progress(client, page_url):
    release = threading.Event()

    def blocked(call):
        assert release.wait(60)
        return LLMUnavailableError("stop here")

    use(FakeProvider(blocked))
    first_scan, second_scan = scan(client, page_url), scan(client, page_url)
    try:
        first = start(client, first_scan)
        second = start(client, second_scan)

        running = wait_for(client, first["job_id"], until=("running",))
        waiting = client.get(f"/jobs/{second['job_id']}").json()
        repeat = start(client, first_scan)
    finally:
        release.set()

    assert running["progress"]["total"] == 6
    assert running["summary"] is None
    assert waiting["status"] == "queued"
    assert waiting["progress"]["done"] == 0
    assert repeat["job_id"] == first["job_id"]

    for job_id in (first["job_id"], second["job_id"]):
        finished = wait_for(client, job_id)
        assert finished["status"] == "done"
        assert finished["progress"] == {"done": 6, "total": 6}
        assert finished["summary"]["scan_id"] == finished["scan_id"]


def test_job_fails_when_the_page_cannot_be_opened(client, page_url):
    use(FakeProvider([]))
    scan_id = scan(client, page_url)
    settings = app.dependency_overrides[get_settings]()
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"allow_private_urls": False}
    )

    job = wait_for(client, start(client, scan_id)["job_id"])

    assert job["status"] == "failed"
    assert job["error"]["code"] == "blocked_address"
    assert job["summary"] is None


def test_unfinished_job_from_an_earlier_server_is_reported_failed(client, page_url):
    scan_id = scan(client, page_url)
    settings = app.dependency_overrides[get_settings]()
    with Session(get_engine(settings.database_url)) as db:
        db.add(Job(id="left-over", scan_id=scan_id, status="running", total=3))
        db.commit()

    job = client.get("/jobs/left-over").json()

    assert job["status"] == "failed"
    assert job["error"]["code"] == "interrupted"


def test_unknown_job(client):
    response = client.get("/jobs/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
