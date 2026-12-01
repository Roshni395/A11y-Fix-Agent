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
