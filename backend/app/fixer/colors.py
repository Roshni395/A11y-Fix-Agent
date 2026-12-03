"""Fixes low text contrast by changing the text colour only. No model is involved."""

from playwright.sync_api import ElementHandle

from app.fixer.contrast import (
    closest_passing,
    color_difference,
    contrast_ratio,
    parse_color,
    to_hex,
)
from app.fixer.dom import apply_fix, check_element, contrast_data
from app.fixer.schemas import Status
from app.models import Fix


def fix_contrast(fix: Fix, element: ElementHandle) -> None:
    found = contrast_data(element)
    data = found["data"]
    if found["kind"] != "violation" or not data.get("bgColor") or not data.get("fgColor"):
        reason = found["message"] or "axe could not determine the colours."
        fix.status, fix.reason = Status.NOT_SUPPORTED, f"Background unknown: {reason}"
        return

    old, background = parse_color(data["fgColor"]), parse_color(data["bgColor"])
    required = float(str(data["expectedContrastRatio"]).split(":")[0])
    new = closest_passing(old, background, required)
    if new is None:
        fix.status = Status.FAILED
        fix.reason = f"No colour of this hue reaches {required:g}:1 on {to_hex(background)}."
        return

    # A page rule marked !important beats the inline colour, so try that once.
    failure = ""
    for important in (False, True):
        style = f"color: {to_hex(new)}{' !important' if important else ''}"
        revert = apply_fix(element, {"style": style})
        failure = check_element(element, fix.rule_id)
        if not failure:
            break
        revert()
    if failure:
        fix.status, fix.reason = Status.FAILED, f"axe still fails: {failure}"
        return

    fix.status, fix.reason = Status.VERIFIED, ""
    fix.proposed_attributes = {"style": style}
    fix.reasoning = (
        f"Changed the text colour from {to_hex(old)} to {to_hex(new)}, "
        f"keeping its hue, to reach {required:g}:1 on {to_hex(background)}."
    )
    fix.contrast = {
        "old_color": to_hex(old),
        "new_color": to_hex(new),
        "background": to_hex(background),
        "old_ratio": round(contrast_ratio(old, background), 2),
        "new_ratio": round(contrast_ratio(new, background), 2),
        "required_ratio": required,
        "delta_e": round(color_difference(old, new), 2),
        "important": important,
    }
