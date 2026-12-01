import pytest

from app.fixer.context import gather_context
from app.fixer.dom import apply_fix, check_element, find_element, identity
from app.scanner.session import open_page


@pytest.fixture(scope="module")
def session(fixture_url, settings):
    with open_page(f"{fixture_url}/fixable_page.html", settings) as session:
        yield session


def test_context_describes_an_image(session):
    context = gather_context(session, find_element(session.page, "#photo"), "image-alt")

    assert context.figcaption == "Steel water bottle, one litre"
    assert context.nearest_heading == "Kitchen"
    assert "Steel water bottle" in context.surrounding_text
    assert context.image.startswith(b"\x89PNG")
    assert context.source_bytes.startswith(b"<svg")
    assert context.file_name == ""


def test_context_includes_the_surrounding_link(session):
    element = find_element(session.page, "#cart-icon")

    context = gather_context(session, element, "image-alt")

    assert 'href="/cart"' in context.parent_interactive


def test_hashes_follow_the_image_and_its_context(session):
    photo = gather_context(session, find_element(session.page, "#photo"), "image-alt")
    again = gather_context(session, find_element(session.page, "#photo"), "image-alt")
    icon = gather_context(session, find_element(session.page, "#cart-icon"), "image-alt")

    assert photo.content_hash() == again.content_hash()
    assert photo.context_hash() == again.context_hash()
    assert photo.content_hash() != icon.content_hash()


@pytest.mark.parametrize(
    "selector", ["html", "#map >>> p", "#host >>> #shadowed", "#email"]
)
def test_finds_elements_across_frames_and_shadow_roots(session, selector):
    assert find_element(session.page, selector) is not None


def test_missing_element(session):
    assert find_element(session.page, "#gone") is None
    assert find_element(session.page, "#gone >>> p") is None


def test_identity_ignores_styling():
    assert identity('<img class="a" src="x.png">') == identity('<img src="x.png">')
    assert identity('<img src="x.png">') != identity('<img src="y.png">')


@pytest.mark.parametrize(
    ("selector", "rule_id", "attributes"),
    [
        ("#photo", "image-alt", {"alt": "Steel bottle"}),
        ("#search", "button-name", {"aria-label": "Search"}),
        ("#host >>> #shadowed", "button-name", {"aria-label": "Close"}),
        ("#email", "label", {"aria-label": "Email"}),
        ("#map", "frame-title", {"title": "Store location"}),
        ("html", "html-has-lang", {"lang": "en"}),
        ("html", "document-title", {"text": "Shop"}),
    ],
)
def test_apply_check_and_revert(session, selector, rule_id, attributes):
    element = find_element(session.page, selector)
    assert check_element(element, rule_id)

    revert = apply_fix(element, attributes)
    assert check_element(element, rule_id) == ""

    revert()
    assert check_element(element, rule_id)


def test_empty_alt_on_a_links_only_image_does_not_pass(session):
    icon = find_element(session.page, "#cart-icon")

    revert = apply_fix(icon, {"alt": ""})
    failure = check_element(icon, "image-alt")
    revert()

    assert "link or button containing this image has no name" in failure
