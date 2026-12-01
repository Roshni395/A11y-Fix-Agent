"""Review endpoints: decisions, screenshots, CORS and the running-job lock."""

import pytest

from app import jobs
from app.llm.fake import FakeProvider
from test_fixer import answer, by_selector, draft, overriding, run, scan_id  # noqa: F401


def post(client, fix, action, **body):
    return client.post(f"/fixes/{fix['id']}/{action}", json=body or None)


@pytest.fixture
def review_fixes(client, scan_id):  # noqa: F811
    provider = overriding("label", draft({"aria_label": "Email"}, confidence=0.5))
    _, fixes = run(client, scan_id, provider)
    return fixes


def test_fixes_start_pending_and_images_have_screenshots(client, review_fixes):
    photo = by_selector(review_fixes, "#photo")
    assert photo["review_decision"] == "pending"
    assert photo["reviewed_at"] is None
    assert photo["screenshot_url"] == f"/fixes/{photo['id']}/screenshot"

    shot = client.get(photo["screenshot_url"])
    assert shot.status_code == 200
    assert shot.content.startswith(b"\x89PNG")
    assert by_selector(review_fixes, "#email")["screenshot_url"] is None
    assert client.get("/fixes/9999/screenshot").status_code == 404


def test_approve_a_fix_needing_review_reverifies_it(client, review_fixes):
    email = by_selector(review_fixes, "#email")
    assert email["status"] == "needs_review"

    response = post(client, email, "approve")

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["review_decision"]) == ("needs_review", "approved")
    assert body["reviewed_at"].endswith("Z") or "+00:00" in body["reviewed_at"]
    assert body["edited_text"] is None


def test_edit_keeps_the_agents_proposal_and_stores_the_text(client, review_fixes):
    email = by_selector(review_fixes, "#email")

    response = post(client, email, "edit", text="  Your   email address ")

    body = response.json()
    assert response.status_code == 200, response.text
    assert body["review_decision"] == "edited"
    assert body["edited_text"] == "Your email address"
    assert body["proposed_attributes"] == {"aria-label": "Email"}


def test_edit_can_make_an_image_decorative(client, review_fixes):
    photo = by_selector(review_fixes, "#photo")

    response = post(client, photo, "edit", text="")

    assert response.status_code == 200, response.text
    assert response.json()["edited_text"] == ""


def test_reject_changes_only_the_decision(client, review_fixes):
    photo = by_selector(review_fixes, "#photo")

    body = post(client, photo, "reject").json()

    assert (body["status"], body["review_decision"]) == ("verified", "rejected")
    assert body["reviewed_at"]
    again = post(client, photo, "approve").json()
    assert again["review_decision"] == "approved"


@pytest.mark.parametrize("text", ["", "x" * 126])
def test_bad_edits_are_refused(client, review_fixes, text):
    email = by_selector(review_fixes, "#email")

    response = post(client, email, "edit", text=text)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "cannot_review"
    fixes = client.get(f"/scan/{email['scan_id']}/fixes").json()
    assert by_selector(fixes, "#email")["review_decision"] == "pending"


def test_unsupported_fixes_cannot_be_reviewed(client, review_fixes):
    contrast = next(f for f in review_fixes if f["rule_id"] == "color-contrast")

    for action in ("approve", "reject"):
        assert post(client, contrast, action).status_code == 422
    assert post(client, contrast, "edit", text="x").status_code == 422


def test_unknown_fix(client):
    assert client.post("/fixes/9999/approve").status_code == 404


def test_review_is_refused_while_a_job_runs(client, review_fixes, monkeypatch):
    monkeypatch.setattr(jobs.runner, "scan_is_active", lambda *args: True)

    response = post(client, review_fixes[0], "reject")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "job_running"


def test_latest_job(client, scan_id):  # noqa: F811
    assert client.get(f"/scan/{scan_id}/job").status_code == 404
    run(client, scan_id, FakeProvider(answer))

    job = client.get(f"/scan/{scan_id}/job").json()

    assert job["status"] == "done"
    assert job["scan_id"] == scan_id


def test_cors_allows_only_the_local_frontend(client):
    def preflight(origin):
        return client.options(
            "/scan",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )

    allowed = preflight("http://localhost:5173")
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in preflight("https://evil.example").headers
