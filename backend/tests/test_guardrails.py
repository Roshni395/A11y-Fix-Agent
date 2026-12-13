from dataclasses import replace

import pytest
from pydantic import ValidationError
from sqlmodel import Session

from app.db import get_engine
from app.fixer import cache
from app.fixer.context import ElementContext
from app.fixer.guardrails import borrowed_from_nearby, check
from app.fixer.schemas import FixDraft

CONTEXT = ElementContext(
    outer_html='<img src="bottle.jpg">',
    figcaption="Steel water bottle, one litre",
    surrounding_text="Steel water bottle, one litre",
    nearest_heading="Kitchen",
    page_title="Acme store",
    file_name="bottle.jpg",
)


def draft(role="informative", confidence=0.9, **attributes):
    return FixDraft(
        role=role,
        attributes=attributes,
        confidence=confidence,
        reasoning="Because.",
    )


@pytest.mark.parametrize(
    ("rule_id", "proposal"),
    [
        ("image-alt", draft(alt="A dented metal flask")),
        ("image-alt", draft("decorative", alt="")),
        ("image-alt", draft(alt="Acme bottle in Kitchen")),
        ("role-img-alt", draft("decorative", aria_hidden="true")),
        ("button-name", draft(None, aria_label="Search")),
        ("html-has-lang", draft(None, lang="en-IN")),
        ("document-title", draft(None, text="Kitchen - Acme store")),
    ],
)
def test_accepts(rule_id, proposal):
    assert check(rule_id, proposal, CONTEXT) == ""


@pytest.mark.parametrize(
    ("rule_id", "proposal", "reason"),
    [
        ("image-alt", draft(alt="x" * 126), "limit is 125"),
        ("image-alt", draft(alt="Image of a flask"), "must not start"),
        ("image-alt", draft(alt="A picture of a flask"), "must not start"),
        ("image-alt", draft(alt="Steel water bottle, one litre"), "repeats text"),
        ("image-alt", draft(alt="Water bottle, one litre"), "repeats text"),
        ("image-alt", draft(alt="Flask held by Priya Sharma"), "Priya, Sharma"),
        ("image-alt", draft(alt="Priya Sharma with a flask"), "Priya, Sharma"),
        ("image-alt", draft(alt=""), "non-empty"),
        ("image-alt", draft("decorative", alt="Flask"), "decorative image needs"),
        ("image-alt", draft(None, alt="Flask"), "role is required"),
        ("image-alt", draft(title="Flask"), "may not be set"),
        ("button-name", draft(None, aria_label="  "), "must not be empty"),
        ("button-name", draft(None), "No attributes"),
        ("html-has-lang", draft(None, lang="English"), "language tag"),
    ],
)
def test_rejects(rule_id, proposal, reason):
    assert reason in check(rule_id, proposal, CONTEXT)


def test_text_seen_in_the_image_is_not_an_invented_name():
    proposal = draft("text-image", alt="Grand Winter Sale")

    assert check("image-alt", proposal, CONTEXT)
    assert check("image-alt", proposal, CONTEXT, "GRAND WINTER SALE") == ""


@pytest.mark.parametrize(
    "answer",
    [
        {"attributes": {"onclick": "steal()"}, "confidence": 0.9, "reasoning": "x"},
        {"attributes": {"alt": "a"}, "confidence": 1.5, "reasoning": "x"},
        {"attributes": {"alt": "a"}, "confidence": 0.9, "reasoning": "x", "extra": 1},
    ],
)
def test_output_schema_is_strict(answer):
    with pytest.raises(ValidationError):
        FixDraft.model_validate(answer)


def test_cache_round_trip(tmp_path):
    url = f"sqlite:///{(tmp_path / 'cache.db').as_posix()}"
    proposal = draft(alt="A dented metal flask")
    key = cache.draft_key("image-alt", CONTEXT)

    with Session(get_engine(url)) as session:
        assert cache.load_draft(session, key) is None
        cache.store_draft(session, key, proposal)
        assert cache.load_draft(session, key) == proposal
    get_engine(url).dispose()

    assert key != cache.draft_key("role-img-alt", CONTEXT)


def test_no_role_is_cached_without_identifying_bytes():
    photo = ElementContext(outer_html="<img>", source_bytes=b"photo")
    blank = ElementContext(outer_html="<img>", source_bytes=b"blank", placeholder=True)

    assert cache.classification_key(photo)
    assert cache.classification_key(blank) is None
    assert cache.classification_key(CONTEXT) is None


def test_ampersand_counts_as_and():
    context = ElementContext(outer_html="<img>", parent_text="Sports & fitness")

    assert "repeats text" in check("image-alt", draft(alt="Sports and fitness"), context)


CARD = ElementContext(
    outer_html='<img src="thumb.jpg">',
    parent_interactive='<a href="/author/anuj-kumar"><img src="thumb.jpg"></a>',
    nearest_heading="Why are churches coming under attack in West Bengal?",
    surrounding_text="Focus Tamil Nadu with G. Kubhendrakumar. Anuj Kumar",
)


@pytest.mark.parametrize(
    ("rule_id", "text", "borrowed"),
    [
        ("image-alt", "Video with G. Kubhendrakumar", "Kubhendrakumar"),
        ("image-alt", "Clip: why are churches coming under attack", "why are churches coming"),
        ("link-name", "Watch the West Bengal report", "West"),
        ("image-alt", "A man talking to the camera", ""),
        ("link-name", "Anuj Kumar", ""),
        ("button-name", "Open West Bengal", ""),
    ],
)
def test_names_and_headlines_borrowed_from_nearby(rule_id, text, borrowed):
    name = "alt" if rule_id == "image-alt" else "aria_label"

    assert borrowed_from_nearby(rule_id, draft(**{name: text}), CARD) == borrowed


@pytest.mark.parametrize("field", ["page_title", "main_heading", "figcaption"])
def test_a_name_from_the_title_heading_or_caption_is_the_images_own(field):
    context = replace(CARD, **{field: "Kubhendrakumar on the West Bengal report"})

    for text in ("Video with G. Kubhendrakumar", "Watch the West Bengal report"):
        assert borrowed_from_nearby("image-alt", draft(alt=text), context) == ""


def test_a_name_readable_in_the_image_is_not_borrowed():
    proposal = draft("text-image", alt="Focus Tamil Nadu")

    assert borrowed_from_nearby("image-alt", proposal, CARD)
    assert borrowed_from_nearby("image-alt", proposal, CARD, "FOCUS TAMIL NADU") == ""
