"""The optional limit on how many fixable elements one job processes."""

import pytest

from app.llm.fake import FakeProvider
from jobs_helpers import wait_for
from test_fixer import answer, scan_id, use  # noqa: F401


def run_limited(client, scan_id, max_elements):  # noqa: F811
    provider = use(FakeProvider(answer))
    body = None if max_elements is None else {"max_elements": max_elements}
    response = client.post(f"/scan/{scan_id}/fix", json=body)
    assert response.status_code == 202, response.text
    job = wait_for(client, response.json()["job_id"])
    assert job["status"] == "done", job
    return job, client.get(f"/scan/{scan_id}/fixes").json(), provider


def test_only_the_first_elements_are_processed_images_first(client, scan_id):  # noqa: F811
    job, fixes, provider = run_limited(client, scan_id, 2)

    done = [f for f in fixes if f["status"] == "verified"]
    assert {f["rule_id"] for f in done} == {"image-alt"}
    assert len(done) == 2
    skipped = [f for f in fixes if f["status"] == "not_attempted"]
    assert skipped
    assert all(f["reason"] == "Beyond the limit of 2 elements." for f in skipped)
    assert all(f["proposed_attributes"] is None for f in skipped)
    # Two images, both drafted; one classified (the other is alone in a link, so the
    # link makes it functional); nothing else reached the model.
    assert len(provider.calls) == 3


def test_progress_and_summary_count_what_was_processed(client, scan_id):  # noqa: F811
    job, fixes, _ = run_limited(client, scan_id, 2)

    unsupported = sum(f["status"] == "not_supported" for f in fixes)
    assert job["progress"] == {"done": 2 + unsupported, "total": 2 + unsupported}
    summary = job["summary"]
    assert summary["elements_total"] == summary["elements_done"] == 2 + unsupported
    assert summary["statuses"]["not_attempted"] == len(fixes) - 2 - unsupported


def test_no_limit_processes_everything(client, scan_id):  # noqa: F811
    job, fixes, _ = run_limited(client, scan_id, None)

    assert not [f for f in fixes if f["status"] == "not_attempted"]
    assert job["progress"]["done"] == job["progress"]["total"] == len(fixes)


def test_a_limit_above_the_count_changes_nothing(client, scan_id):  # noqa: F811
    job, fixes, _ = run_limited(client, scan_id, 500)

    assert not [f for f in fixes if f["status"] == "not_attempted"]


@pytest.mark.parametrize("value", [0, -1, "many"])
def test_invalid_limits_are_refused(client, scan_id, value):  # noqa: F811
    use(FakeProvider(answer))
    response = client.post(f"/scan/{scan_id}/fix", json={"max_elements": value})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
