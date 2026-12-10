"""An image inside a link or button that already has a name is decorative."""

from test_fixer import by_selector, draft, run
from app.fixer.schemas import Classification
from app.llm.fake import FakeProvider


def only_the_bare_link_asks(call):
    assert 'id="cart"' in call.prompt, "the model was asked about a named link"
    if call.schema is Classification:
        return {"role": "functional", "visible_text": "", "reasoning": "A cart icon."}
    return draft({"alt": "View cart"}, "functional")


def test_images_in_named_links_are_decorative_without_the_model(client, fixture_url):
    scan = client.post("/scan", json={"url": f"{fixture_url}/named_link_page.html"})
    scan_id = scan.json()["scan_id"]
    provider = FakeProvider(only_the_bare_link_asks)

    summary, fixes = run(client, scan_id, provider)

    for selector in ("#house", "#tag"):
        fix = by_selector(fixes, selector)
        assert fix["status"] == "verified"
        assert fix["role"] == "decorative"
        assert fix["proposed_attributes"] == {"alt": ""}
        assert fix["tokens"] == 0
    bare = by_selector(fixes, "#cart")
    assert bare["proposed_attributes"] == {"alt": "View cart"}
    assert summary["violations_after"]["elements"] == 0
    assert all(call.prompt.count('id="cart"') for call in provider.calls)


def test_images_linked_only_to_themselves_are_judged_by_content(client, fixture_url):
    scan = client.post("/scan", json={"url": f"{fixture_url}/self_link_page.html"})
    scan_id = scan.json()["scan_id"]

    def answers(call):
        if call.schema is Classification:
            return {"role": "informative", "visible_text": "", "reasoning": "A photo."}
        return draft({"alt": "A blue lake"}, "informative")

    provider = FakeProvider(answers)
    summary, fixes = run(client, scan_id, provider)

    # "Enlarge" is text, but the link only opens the picture: no decorative shortcut.
    for selector in ("#lake", "#hill"):
        fix = by_selector(fixes, selector)
        assert fix["role"] == "informative" and fix["tokens"] > 0
        assert fix["proposed_attributes"] == {"alt": "A blue lake"}
    assert all("The link is ignored" in c.prompt for c in provider.calls)
    assert summary["violations_after"]["elements"] == 0
