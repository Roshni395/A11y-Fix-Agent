"""The colour fixer: no model, inline style, re-checked with axe."""

import re

import pytest

from app.fixer import colors
from app.fixer.contrast import contrast_ratio, luminance, parse_color
from app.llm.fake import FakeProvider
from app.models import Fix
from test_fixer import by_selector, run


def never_called(call):
    pytest.fail("The model must not be used for colour fixes.")


@pytest.fixture
def colour_run(client, fixture_url):
    scan = client.post("/scan", json={"url": f"{fixture_url}/contrast_page.html"})
    scan_id = scan.json()["scan_id"]
    summary, fixes = run(client, scan_id, FakeProvider(never_called))
    return summary, fixes


def test_text_colours_are_fixed_without_the_model(colour_run):
    summary, fixes = colour_run

    plain = by_selector(fixes, "#plain")
    assert (plain["status"], plain["tokens"], plain["rule_id"]) == ("verified", 0, "color-contrast")
    contrast = plain["contrast"]
    assert contrast["old_color"] == "#999999"
    assert contrast["background"] == "#ffffff"
    assert contrast["old_ratio"] == 2.85
    assert contrast["required_ratio"] == 4.5
    assert contrast["new_ratio"] >= 4.55
    assert contrast["delta_e"] > 0
    assert contrast["important"] is False
    assert plain["proposed_attributes"] == {"style": f"color: {contrast['new_color']}"}
    assert luminance(parse_color(contrast["new_color"])) < luminance(parse_color("#999999"))
    assert summary["total_tokens"] == 0
    assert summary["violations_after"] == {"rules": 0, "elements": 0}
    assert summary["statuses"]["verified"] == 4


def test_large_text_uses_the_lower_ratio_and_dark_backgrounds_get_lighter_text(colour_run):
    _, fixes = colour_run

    large = by_selector(fixes, "#large")["contrast"]
    assert large["required_ratio"] == 3
    assert 3.05 <= large["new_ratio"] < 4.5

    dark = by_selector(fixes, "#dark")["contrast"]
    assert dark["background"] == "#222222"
    assert luminance(parse_color(dark["new_color"])) > luminance(parse_color("#555555"))
    assert contrast_ratio(parse_color(dark["new_color"]), parse_color("#222222")) >= 4.55


def test_the_existing_inline_style_is_kept(colour_run):
    summary, fixes = colour_run

    html = open(summary["fixed_page_path"], encoding="utf-8").read()
    new = by_selector(fixes, "#plain")["contrast"]["new_color"]
    style = re.search(r'<p id="plain" style="([^"]*)"', html).group(1)
    assert "margin: 0" in style
    assert style.endswith(f"color: {new}")


def test_a_stylesheet_important_rule_gets_one_important_retry(colour_run):
    summary, fixes = colour_run

    locked = by_selector(fixes, "#locked")
    assert locked["status"] == "verified"
    assert locked["contrast"]["important"] is True
    assert locked["proposed_attributes"]["style"].endswith(" !important")
    html = open(summary["fixed_page_path"], encoding="utf-8").read()
    assert "!important" in re.search(r'<p id="locked"[^>]*>', html).group(0)


def test_review_actions_on_a_colour_fix(client, colour_run):
    _, fixes = colour_run
    plain = by_selector(fixes, "#plain")

    approved = client.post(f"/fixes/{plain['id']}/approve")
    refused = client.post(f"/fixes/{plain['id']}/edit", json={"text": "#000000"})

    assert approved.json()["review_decision"] == "approved"
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "cannot_review"


@pytest.mark.parametrize(
    "found",
    [
        {"kind": "incomplete", "data": {"bgColor": None}, "message": "Background image."},
        {"kind": "violation", "data": {"fgColor": "#777777", "bgColor": None}, "message": ""},
    ],
)
def test_an_unknown_background_is_not_supported(monkeypatch, found):
    monkeypatch.setattr(colors, "contrast_data", lambda element: found)
    fix = Fix(scan_id=1, rule_id="color-contrast", selector="p", original_html="<p>", status="failed")

    colors.fix_contrast(fix, element=None)

    assert fix.status == "not_supported"
    assert fix.reason.startswith("Background unknown:")
    assert fix.contrast is None
