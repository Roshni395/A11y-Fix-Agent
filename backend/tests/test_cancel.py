"""Cancelling a job that is queued or running."""

import threading

from app.llm.fake import FakeProvider
from jobs_helpers import wait_for
from test_fixer import answer, scan_id, use  # noqa: F401


def blocked_provider():
    """Holds the first model call until released, so a job stays running."""
    entered, release = threading.Event(), threading.Event()

    def respond(call):
        entered.set()
        assert release.wait(60)
        return answer(call)

    return FakeProvider(respond), entered, release


def test_cancelling_a_running_job_keeps_what_was_done(client, scan_id):  # noqa: F811
    provider, entered, release = blocked_provider()
    use(provider)
    job_id = client.post(f"/scan/{scan_id}/fix").json()["job_id"]
    assert entered.wait(60)

    cancelled = client.post(f"/jobs/{job_id}/cancel")
    release.set()
    job = wait_for(client, job_id, until=("cancelled", "done", "failed"))

    assert cancelled.status_code == 200
    assert job["status"] == "cancelled"
    assert job["summary"]["stopped_reason"] == "Cancelled."
    fixes = client.get(f"/scan/{scan_id}/fixes").json()
    skipped = [f for f in fixes if f["status"] == "not_attempted"]
    assert skipped and {f["reason"] for f in skipped} == {"Cancelled."}
    assert job["progress"]["done"] < job["progress"]["total"]
    assert job["summary"]["statuses"]["verified"] >= 1


def test_cancelling_a_queued_job_is_immediate(client, scan_id, fixture_url):  # noqa: F811
    provider, entered, release = blocked_provider()
    use(provider)
    client.post(f"/scan/{scan_id}/fix")
    assert entered.wait(60)
    other = client.post("/scan", json={"url": f"{fixture_url}/small.html"}).json()["scan_id"]
    queued = client.post(f"/scan/{other}/fix").json()
    assert queued["status"] == "queued"

    response = client.post(f"/jobs/{queued['job_id']}/cancel")

    assert response.json()["status"] == "cancelled"
    assert client.get(f"/jobs/{queued['job_id']}").json()["status"] == "cancelled"
    release.set()
    wait_for(client, client.get(f"/scan/{scan_id}/job").json()["job_id"], until=("done", "cancelled"))
    assert client.get(f"/scan/{other}/fixes").json() == []
    assert client.post(f"/scan/{other}/fix").json()["job_id"] != queued["job_id"]


def test_finished_and_unknown_jobs_cannot_be_cancelled(client, scan_id):  # noqa: F811
    use(FakeProvider(answer))
    job_id = client.post(f"/scan/{scan_id}/fix").json()["job_id"]
    wait_for(client, job_id)

    finished = client.post(f"/jobs/{job_id}/cancel")

    assert finished.status_code == 409
    assert finished.json()["error"]["code"] == "job_finished"
    assert client.post("/jobs/nope/cancel").status_code == 404
