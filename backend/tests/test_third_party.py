"""Tracking pixels, ad network content, ordering, and the limit with missing elements."""

import pytest

from app.fixer import third_party
from app.fixer.third_party import REASON, is_ad_element, is_ad_url
from app.llm.fake import FakeProvider
from app.scanner.session import open_page
from test_fixer import answer, by_selector, run


@pytest.fixture(autouse=True)
def local_ad_network(monkeypatch):
    monkeypatch.setattr(third_party, "ad_domains", lambda: ("localhost",))


@pytest.fixture
def ads_scan(client, fixture_url):
    response = client.post("/scan", json={"url": f"{fixture_url}/ads_page.html"})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


def test_domain_matching(monkeypatch):
    monkeypatch.undo()
    assert is_ad_url("https://ad.adsrvr.org/track?id=1")
    assert is_ad_url("https://adsrvr.org/x.gif")
    assert not is_ad_url("https://notadsrvr.org/x.gif")
    assert not is_ad_url("https://example.com/adsrvr.org")
    assert not is_ad_url("")


def test_tracking_pixels_get_an_empty_alt_without_the_model(client, ads_scan):
    provider = FakeProvider(answer)

    _, fixes = run(client, ads_scan, provider)

    for selector in ("#pixel", "#adpixel"):
        fix = by_selector(fixes, selector)
        assert (fix["status"], fix["proposed_attributes"], fix["tokens"]) == (
            "verified",
            {"alt": ""},
            0,
        )
    assert all("pixel" not in call.prompt for call in provider.calls)


def test_ad_network_content_is_third_party_and_never_sent(client, ads_scan):
    provider = FakeProvider(answer)

    summary, fixes = run(client, ads_scan, provider)

    fix = by_selector(fixes, "#banner")
    assert (fix["status"], fix["reason"]) == ("third_party", REASON)
    assert fix["proposed_attributes"] is None
    assert fix["tokens"] == 0
    assert summary["statuses"]["third_party"] == 1
    assert not any('id="banner"' in call.prompt for call in provider.calls)


def test_anything_inside_an_ad_iframe_is_ad_content(fixture_url, settings):
    with open_page(f"{fixture_url}/ads_page.html", settings) as session:
        frame = next(f for f in session.page.frames if f.url.endswith("ad_frame.html"))
        inside = frame.query_selector("#inner")
        outside = session.page.query_selector("#own")

        assert is_ad_element("", inside)
        assert not is_ad_element("", outside)


def test_site_content_first_then_other_elements_then_ads(client, ads_scan):
    _, fixes = run(client, ads_scan, FakeProvider(answer))

    order = [f["selector"] for f in fixes if f["status"] != "failed"]
    position = {selector: order.index(selector) for selector in order}
    own, menu = position["#own"], position["#menu"]
    ads = [position[s] for s in ("#adpixel", "#banner")]
    assert own < menu < min(ads)


def test_elements_missing_from_the_page_do_not_use_up_the_limit(client, ads_scan):
    provider = FakeProvider(answer)

    summary, fixes = run(client, ads_scan, provider, max_elements=1)

    flaky = by_selector(fixes, "#flaky")
    assert flaky["status"] == "failed"
    assert "Not found" in flaky["reason"]
    assert by_selector(fixes, "#own")["status"] == "verified"
    beyond = [f for f in fixes if f["status"] == "not_attempted"]
    assert beyond
    assert {f["reason"] for f in beyond} == {"Beyond the limit of 1 element."}
    assert summary["elements_done"] == summary["elements_total"]
    assert len(provider.calls) == 2
