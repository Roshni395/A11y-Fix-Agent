"""Rules a proposed fix must meet before it touches the page.

The invented-name check is a rough one: it looks for capitalised words that appear
nowhere in the page context or in the text the model says it can see.
"""

import re

from app.fixer.context import ElementContext
from app.fixer.rules import ALLOWED_ATTRIBUTES, IMAGE_RULES
from app.fixer.schemas import FixDraft, Role

MAX_TEXT = 125
TEXT_ATTRIBUTES = ("alt", "aria-label", "title", "text")
REDUNDANT_START = re.compile(r"^(an? )?(image|picture) of\b", re.IGNORECASE)
LANGUAGE_TAG = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
COMMON_CAPITALS = {"I", "FAQ", "PDF", "QR"}


def check(
    rule_id: str, draft: FixDraft, context: ElementContext, seen_text: str = ""
) -> str:
    """Return why the draft is unacceptable, or "" if it is fine."""
    attributes = draft.attributes.to_dom()
    if not attributes:
        return "No attributes were proposed."
    if extra := set(attributes) - ALLOWED_ATTRIBUTES[rule_id]:
        allowed = ", ".join(sorted(ALLOWED_ATTRIBUTES[rule_id]))
        return f"{', '.join(sorted(extra))} may not be set for {rule_id}; use {allowed}."
    if rule_id in IMAGE_RULES:
        if problem := _check_image_role(rule_id, draft.role, attributes):
            return problem
    elif not all(attributes.values()):
        return "The value must not be empty."

    if "lang" in attributes and not LANGUAGE_TAG.match(attributes["lang"]):
        return "lang must be a language tag such as en or hi-IN."

    for name in TEXT_ATTRIBUTES:
        value = attributes.get(name)
        if not value:
            continue
        if len(value) > MAX_TEXT:
            return f"{name} is {len(value)} characters; the limit is {MAX_TEXT}."
        if REDUNDANT_START.match(value):
            return f'{name} must not start with "image of" or "picture of".'
        if rule_id in IMAGE_RULES and _repeats(value, context):
            return (
                f"{name} repeats text next to the image. If that text already says "
                "it, the image is decorative."
            )
        seen = f"{seen_text} {draft.visible_text}"
        if invented := _invented_names(value, context, seen):
            return (
                f"These names are not in the page context: {', '.join(invented)}. "
                "Use only names found there, and sentence case."
            )
    return ""


def _check_image_role(rule_id: str, role: Role | None, attributes: dict) -> str:
    if role is None:
        return "An image role is required."
    name = "alt" if rule_id == "image-alt" else "aria-label"
    if role == Role.DECORATIVE:
        expected = {"alt": ""} if rule_id == "image-alt" else {"aria-hidden": "true"}
        if attributes != expected:
            return f"A decorative image needs exactly {expected}."
    elif not attributes.get(name) or "aria-hidden" in attributes:
        return f"A {role} image needs a non-empty {name} and nothing hiding it."
    return ""


def _normalise(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def _repeats(value: str, context: ElementContext) -> bool:
    wanted = _normalise(value)
    if not wanted:
        return False
    for text in (context.figcaption, context.parent_text, context.surrounding_text):
        adjacent = _normalise(text)
        # One or two words often recur by chance; a whole phrase does not.
        if wanted == adjacent or (
            len(wanted.split()) >= 3 and f" {wanted} " in f" {adjacent} "
        ):
            return True
    return False


def _invented_names(value: str, context: ElementContext, seen_text: str) -> list[str]:
    known = f"{' '.join(context.text_fields().values())} {seen_text}".lower()
    invented = []
    for sentence in re.split(r"[.!?:|]\s+|\s[-–—|]\s", value):
        words = re.findall(r"[^\W\d_][\w'’]*", sentence)
        for position, word in enumerate(words):
            if not word[0].isupper() or word in COMMON_CAPITALS:
                continue
            # A sentence starts with a capital anyway, unless a name follows on.
            if position == 0 and not (len(words) > 1 and words[1][0].isupper()):
                continue
            if word.lower().removesuffix("'s") not in known:
                invented.append(word)
    return invented
