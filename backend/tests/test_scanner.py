import pytest

from app.scanner import scan_page

EXPECTED_RULES = [
    "image-alt",
    "button-name",
    "label",
    "html-has-lang",
    "document-title",
    "color-contrast",
]


@pytest.fixture(scope="module")
def result(fixture_url, settings):
    return scan_page(f"{fixture_url}/bad_page.html", settings)


@pytest.mark.parametrize("rule_id", EXPECTED_RULES)
def test_detects_rule(result, rule_id):
    violation = next((v for v in result.violations if v.rule_id == rule_id), None)

    assert violation is not None
    assert violation.impact
    assert violation.wcag_tags
    assert violation.help
    assert violation.help_url.startswith("https://")
    assert all(n.selector and n.html and n.failure_summary for n in violation.nodes)


def test_reports_nothing_unexpected(result):
    assert sorted(v.rule_id for v in result.violations) == sorted(EXPECTED_RULES)
    assert result.warnings == []


def test_scans_inside_iframes(fixture_url, settings):
    result = scan_page(f"{fixture_url}/framed_page.html", settings)

    selectors = [n.selector for v in result.violations for n in v.nodes]
    assert any(s.startswith("#child >>> ") for s in selectors)


def test_scrolls_to_the_bottom_so_lazy_content_is_scanned(fixture_url, settings):
    result = scan_page(f"{fixture_url}/lazy_page.html", settings)

    image_alt = next(v for v in result.violations if v.rule_id == "image-alt")
    assert [n.selector for n in image_alt.nodes] == ["#late"]
    assert result.warnings == []


def test_scrolling_an_endless_page_stops_with_a_warning(fixture_url, settings, monkeypatch):
    from app.scanner import session

    monkeypatch.setattr(session, "SCROLL_MAX_STEPS", 5)
    result = scan_page(f"{fixture_url}/endless_page.html", settings)

    assert any("Stopped scrolling after 5 screens" in w for w in result.warnings)
