"""End to end through the API, with a scripted model. No real API calls."""

import re
from pathlib import Path

import pytest

from app.fixer.schemas import Classification
from app.llm.base import LLMQuotaExhausted
from app.llm.fake import FakeProvider
from app.llm.provider import get_provider
from app.main import app
from jobs_helpers import wait_for

GOOD = {
    "image-alt": {"alt": "A red drinking flask"},
    "button-name": {"aria_label": "Search"},
    "link-name": {"aria_label": "View cart"},
    "label": {"aria_label": "Email address"},
    "frame-title": {"title": "Store location"},
    "html-has-lang": {"lang": "en"},
    "document-title": {"text": "Shop"},
}


def draft(attributes, role=None, confidence=0.9):
    return {
        "role": role,
        "attributes": attributes,
        "confidence": confidence,
        "reasoning": "Matches the page.",
    }


def rule_of(call):
    return re.search(r"axe rule ([\w-]+)\.", call.prompt).group(1)


def answer(call):
    """A model that always gets it right."""
    is_cart = 'id="cart-icon"' in call.prompt
    if call.schema is Classification:
        role = "functional" if is_cart else "informative"
        return {"role": role, "visible_text": "", "reasoning": "From the context."}
    rule_id = rule_of(call)
    if rule_id == "image-alt":
        if is_cart:
            return draft({"alt": "View cart"}, "functional")
        return draft(GOOD[rule_id], "informative")
    return draft(GOOD[rule_id])


def use(provider):
    app.dependency_overrides[get_provider] = lambda: provider
    return provider


@pytest.fixture
def scan_id(client, fixture_url):
    response = client.post("/scan", json={"url": f"{fixture_url}/fixable_page.html"})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


def start(client, scan_id, max_elements=None):
    body = None if max_elements is None else {"max_elements": max_elements}
    response = client.post(f"/scan/{scan_id}/fix", json=body)
    assert response.status_code == 202, response.text
    return response.json()


def run(client, scan_id, provider, max_elements=None):
    use(provider)
    job = wait_for(client, start(client, scan_id, max_elements)["job_id"])
    assert job["status"] == "done", job
    fixes = client.get(f"/scan/{scan_id}/fixes").json()
    return job["summary"], fixes


def by_selector(fixes, selector, rule_id=None):
    return next(
        f
        for f in fixes
        if f["selector"] == selector and rule_id in (None, f["rule_id"])
    )


def overriding(rule_id, *answers):
    """Answer as usual, except for the given rule."""
    queue = list(answers)

    def respond(call):
        if call.schema is not Classification and rule_of(call) == rule_id and queue:
            return queue.pop(0)
        return answer(call)

    return FakeProvider(respond)


def test_verified_fixes(client, scan_id):
    summary, fixes = run(client, scan_id, FakeProvider(answer))

    email = by_selector(fixes, "#email")
    assert email["status"] == "verified"
    assert email["proposed_attributes"] == {"aria-label": "Email address"}
    assert email["attempts"] == 1
    assert email["tokens"] == 10
    assert email["cached"] is False
    assert email["original_html"].startswith("<input")
    photo = by_selector(fixes, "#photo")
    assert (photo["status"], photo["role"], photo["tokens"]) == ("verified", "informative", 20)

    supported = [f for f in fixes if f["status"] != "not_supported"]
    assert {f["status"] for f in supported} == {"verified"}, supported
    assert summary["statuses"]["verified"] == len(supported)
    assert summary["total_tokens"] == sum(f["tokens"] for f in fixes)
    assert summary["violations_after"]["elements"] < summary["violations_before"]["elements"]
    assert summary["violations_after"] == {"rules": 1, "elements": 1}

    fixed = Path(summary["fixed_page_path"])
    assert fixed.name.endswith(".fixed.html")
    assert 'aria-label="Email address"' in fixed.read_text(encoding="utf-8")


def test_image_fix_also_resolves_its_link(client, scan_id):
    provider = FakeProvider(answer)

    _, fixes = run(client, scan_id, provider)

    link = by_selector(fixes, "#cart", "link-name")
    assert link["status"] == "verified"
    assert link["reason"] == "Resolved by an earlier fix."
    assert link["attempts"] == 0


def test_unsupported_rule_is_skipped(client, scan_id):
    provider = FakeProvider(answer)

    summary, fixes = run(client, scan_id, provider)

    unsupported = next(f for f in fixes if f["rule_id"] == "list")
    assert unsupported["status"] == "not_supported"
    assert unsupported["tokens"] == 0
    assert summary["statuses"]["not_supported"] == 1
    assert not any("axe rule list." in call.prompt for call in provider.calls)


def test_retry_then_success_with_the_reason(client, scan_id):
    provider = overriding("html-has-lang", draft({"lang": "xx"}))

    _, fixes = run(client, scan_id, provider)

    lang = by_selector(fixes, "html", "html-has-lang")
    assert (lang["status"], lang["attempts"]) == ("verified", 2)
    assert any("axe still fails" in call.prompt for call in provider.calls)


def test_gives_up_after_two_retries(client, scan_id):
    provider = overriding("label", *[draft({"aria_label": " "})] * 3)

    summary, fixes = run(client, scan_id, provider)

    email = by_selector(fixes, "#email")
    assert (email["status"], email["attempts"]) == ("failed", 3)
    assert "must not be empty" in email["reason"]
    assert 'aria-label="' not in re.search(
        r'<input id="email"[^>]*>', Path(summary["fixed_page_path"]).read_text("utf-8")
    ).group(0)


def test_low_confidence_needs_review_and_is_not_applied(client, scan_id):
    provider = overriding("label", draft({"aria_label": "Email"}, confidence=0.5))

    summary, fixes = run(client, scan_id, provider)

    email = by_selector(fixes, "#email")
    assert (email["status"], email["attempts"]) == ("needs_review", 1)
    assert email["proposed_attributes"] == {"aria-label": "Email"}
    assert summary["statuses"]["needs_review"] == 1
    assert 'aria-label="Email"' not in Path(summary["fixed_page_path"]).read_text("utf-8")


def test_guardrail_rejection_is_retried(client, scan_id):
    provider = overriding("image-alt", draft({"alt": "Image of a flask"}, "informative"))

    _, fixes = run(client, scan_id, provider)

    retried = [f for f in fixes if f["rule_id"] == "image-alt" and f["attempts"] == 2]
    assert len(retried) == 1
    assert retried[0]["status"] == "verified"
    assert any("must not start with" in call.prompt for call in provider.calls)


def test_invalid_model_output_is_retried(client, scan_id):
    provider = overriding("label", {"nonsense": True})

    _, fixes = run(client, scan_id, provider)

    email = by_selector(fixes, "#email")
    assert (email["status"], email["attempts"], email["tokens"]) == ("verified", 2, 20)


def test_cache_hit_skips_the_model(client, scan_id):
    first = FakeProvider(answer)
    run(client, scan_id, first)
    second = FakeProvider(answer)

    summary, fixes = run(client, scan_id, second)

    assert first.calls
    assert second.calls == []
    assert summary["total_tokens"] == 0
    assert by_selector(fixes, "#email")["cached"] is True
    assert by_selector(fixes, "#email")["status"] == "verified"
    assert len(fixes) == len({(f["rule_id"], f["selector"]) for f in fixes})


def test_used_up_quota_stops_cleanly_and_reports_progress(client, scan_id):
    calls_allowed = 4

    def limited(call):
        if len(provider.calls) > calls_allowed:
            return LLMQuotaExhausted("daily quota is used up.")
        return answer(call)

    provider = use(FakeProvider(limited))

    job = wait_for(client, start(client, scan_id)["job_id"])
    summary = job["summary"]
    fixes = client.get(f"/scan/{scan_id}/fixes").json()

    assert job["status"] == "done"
    assert len(provider.calls) == calls_allowed + 1
    skipped = [f for f in fixes if f["status"] == "not_attempted"]
    assert summary["statuses"]["verified"] >= 2
    assert summary["statuses"]["failed"] == 0
    assert summary["elements_done"] == summary["elements_total"] - len(skipped)
    assert 0 < summary["elements_done"] < summary["elements_total"]
    assert job["progress"]["done"] == summary["elements_done"]
    assert summary["stopped_reason"] == "daily quota is used up."
    assert "elements were done" in summary["warnings"][-1]


def test_a_later_run_continues_where_the_quota_stopped(client, scan_id):
    run(client, scan_id, FakeProvider([LLMQuotaExhausted("used up")]))

    summary, _ = run(client, scan_id, FakeProvider(answer))

    assert summary["stopped_reason"] is None
    assert summary["elements_done"] == summary["elements_total"]
    assert summary["statuses"]["not_attempted"] == 0


def test_missing_api_key(client, scan_id):
    response = client.post(f"/scan/{scan_id}/fix")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_not_configured"


def test_unknown_scan(client):
    use(FakeProvider([]))

    assert client.post("/scan/999/fix").status_code == 404
    assert client.get("/scan/999/fixes").status_code == 404


def scan_page_named(client, fixture_url, name):
    response = client.post("/scan", json={"url": f"{fixture_url}/{name}.html"})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


def test_same_image_elsewhere_reuses_the_role_but_not_the_draft(client, fixture_url):
    first_id = scan_page_named(client, fixture_url, "same_image_a")
    second_id = scan_page_named(client, fixture_url, "same_image_b")
    first, _ = run(client, first_id, FakeProvider(answer))
    provider = FakeProvider(answer)

    summary, fixes = run(client, second_id, provider)

    assert (first["classification_cache_hits"], first["draft_cache_hits"]) == (0, 0)
    assert (summary["classification_cache_hits"], summary["draft_cache_hits"]) == (1, 0)
    assert [call.schema for call in provider.calls] != [Classification]
    assert len(provider.calls) == 1
    assert "An identical image was classified as informative" in provider.calls[0].prompt
    photo = by_selector(fixes, "#photo")
    assert (photo["classification_cached"], photo["cached"]) == (True, False)
    assert photo["status"] == "verified"


def test_rerun_hits_both_caches(client, scan_id):
    run(client, scan_id, FakeProvider(answer))

    summary, fixes = run(client, scan_id, FakeProvider(answer))

    images = [f for f in fixes if f["rule_id"] == "image-alt"]
    assert len(images) == 2
    # The cart icon is alone in a link, so its role is set by the link, not looked up.
    assert summary["classification_cache_hits"] == 1
    assert summary["draft_cache_hits"] == sum(f["cached"] for f in fixes) > len(images)


def carousel_answer(call):
    if call.schema is Classification:
        return {"role": "functional", "visible_text": "", "reasoning": "In a link."}
    if rule_of(call) == "image-alt":
        return draft({"alt": "Talk by Meera Nair"}, "functional")
    label = "Next" if 'id="next-' in call.prompt else "Go to slide"
    return draft({"aria_label": label})


def test_repeated_buttons_are_numbered_and_borrowed_names_held(client, fixture_url):
    scan_id = scan_page_named(client, fixture_url, "carousel_page")

    summary, fixes = run(client, scan_id, FakeProvider(carousel_answer))

    html = Path(summary["fixed_page_path"]).read_text(encoding="utf-8")
    for number in (1, 2, 3):
        dot = by_selector(fixes, f"#dot{number}")
        assert dot["proposed_attributes"] == {"aria-label": f"Go to slide {number}"}
        assert dot["status"] == "verified"
        assert f'aria-label="Go to slide {number}"' in html
    # Alike buttons in separate groups keep their names.
    for selector in ("#next-a", "#next-b"):
        assert by_selector(fixes, selector)["proposed_attributes"] == {"aria-label": "Next"}
    card = by_selector(fixes, "#card")
    assert card["status"] == "needs_review"
    assert "nearby text" in card["reason"]
    assert "Talk by Meera Nair" not in html
