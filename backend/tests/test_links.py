"""The link rule: facts from saved HTML, what they settle, and where the audit disagrees."""

import json

import pytest

from app.fixer.links import LinkFacts, link_facts, points_to_self
from app.gold import audit
from app.gold.store import GoldStore, PassError
from test_gold import make_dataset

PAGE = "https://example.com/story"


def facts(link, text="", page=PAGE):
    return link_facts(link, text, page)


def test_not_in_a_link_means_judge_by_content():
    result = facts("")

    assert result == LinkFacts() and result.decided_role is None


def test_a_link_with_text_is_decorative():
    assert facts('<a href="/next"><img></a>', "Read more").decided_role == "decorative"


@pytest.mark.parametrize("attribute", ['aria-label="Next"', "aria-labelledby=\"t\""])
def test_a_name_counts_as_the_links_own(attribute):
    result = facts(f'<a href="/next" {attribute}><img></a>')

    assert result.link_has_own_text and result.decided_role == "decorative"


def test_a_title_alone_is_not_a_name():
    assert facts('<a href="/next" title="Next"><img></a>').decided_role == "functional"


def test_a_link_with_only_the_image_is_functional():
    result = facts('<a href="/cart"><img></a>')

    assert (result.in_link, result.link_has_own_text, result.decided_role) == (True, False, "functional")


def test_a_button_is_treated_like_a_link():
    assert facts("<button><img></button>").decided_role == "functional"
    assert facts("<button><img></button>", "Save").decided_role == "decorative"


@pytest.mark.parametrize(
    "href",
    [
        "#gallery-3",
        "#",
        "/images/big.JPG?w=1200",
        "https://cdn.example.com/a/b/photo.webp",
        "/wiki/File:Cat.jpg",
        "https://commons.wikimedia.org/wiki/Datei:Katze.jpg",
        "/wiki/Special:FilePath/Cat.jpg",
        f"{PAGE}#photo-2",
    ],
)
def test_links_to_the_image_its_file_page_or_a_gallery_are_to_self(href):
    assert points_to_self(href, PAGE)
    # Whatever text the link has, the link is ignored and the content decides.
    result = facts(f'<a href="{href}"><img></a>', "Enlarge")
    assert result.link_to_self and result.decided_role is None


@pytest.mark.parametrize("href", ["/next", "https://other.com/page", "/wiki/Cat", "", "/other#top"])
def test_other_links_are_not_to_self(href):
    assert not points_to_self(href, PAGE)


def test_a_link_with_no_href_is_not_to_self():
    assert facts("<button><img></button>").link_to_self is False


# --- the audit -------------------------------------------------------------------


def test_what_contradicts_the_link_facts():
    cases = [
        ("decorative", facts('<a href="/n"><img></a>', "More"), False),
        ("functional", facts('<a href="/n"><img></a>', "More"), True),
        ("functional", facts('<a href="/cart"><img></a>'), False),
        ("informative", facts('<a href="/cart"><img></a>'), True),
        ("functional", facts('<a href="#big"><img></a>', "Enlarge"), True),
        ("informative", facts('<a href="#big"><img></a>', "Enlarge"), False),
        ("functional", facts(""), True),
        ("complex", facts(""), False),
        ("skip", facts('<a href="/n"><img></a>', "More"), False),
    ]

    assert [audit.contradicts(label, f) for label, f, _ in cases] == [wrong for *_, wrong in cases]


@pytest.fixture
def labelled(tmp_path):
    root = tmp_path / "gold"
    ids = make_dataset(root, count=4)
    path = root / "index.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    records[0]["context"].update(parent_interactive='<a href="/n"><img></a>', parent_text="More")
    records[1]["context"].update(parent_interactive='<a href="/cart"><img></a>')
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    store = GoldStore(root)
    # 0: functional in a link with text (wrong); 1: functional alone in a link (right);
    # 2: functional with no link (wrong); 3: informative, no link (right).
    for image_id, label in zip(ids, ["functional", "functional", "functional", "informative"]):
        store.label(image_id, "Asha", label)
    return store, ids


def test_audit_lists_only_the_contradicted_labels(labelled):
    store, ids = labelled

    found = audit.audit(store, "Asha")

    assert [(f["id"], f["label"], f["expected"]) for f in found] == [
        (ids[0], "functional", "decorative"),
        (ids[2], "functional", "not functional"),
    ]
    assert "2 of 4 labels contradict" in audit.report(found, 4, "Asha")


def test_recheck_pass_holds_only_those_images_and_applies_new_labels_on_top(labelled):
    store, ids = labelled
    wrong = [f["id"] for f in audit.audit(store, "Asha")]
    store.create_recheck("Asha-recheck", "Asha", wrong)

    assert [c["id"] for c in store.queue("Asha-recheck")] == wrong
    with pytest.raises(PassError, match="0 of 2"):
        store.apply_recheck("Asha-recheck", "Asha")

    store.label(wrong[0], "Asha-recheck", "decorative")
    store.label(wrong[1], "Asha-recheck", "informative")
    changes = store.apply_recheck("Asha-recheck", "Asha")

    assert changes == [(wrong[0], "functional", "decorative"), (wrong[1], "functional", "informative")]
    mine = store.current()["Asha"]
    assert (mine[wrong[0]]["label"], mine[wrong[1]]["label"]) == ("decorative", "informative")
    assert mine[ids[1]]["label"] == "functional"  # not in the pass: untouched
    assert audit.audit(store, "Asha") == []
    # The old label is still in the log, and applying twice adds nothing.
    events = [json.loads(line) for line in store.labels_path.read_text().splitlines()]
    assert sum(e.get("replaces") == "functional" for e in events) == 2
    assert store.apply_recheck("Asha-recheck", "Asha") == []


def test_api_gives_the_card_its_link_facts(client, tmp_path):
    root = tmp_path / "data" / "gold"
    make_dataset(root, count=1)
    path = root / "index.jsonl"
    record = json.loads(path.read_text())
    record["context"].update(parent_interactive='<a href="/cart"><img></a>')
    path.write_text(json.dumps(record) + "\n")

    card = client.get("/gold/next", params={"labeller": "Asha"}).json()["candidate"]

    assert card["links"] == {
        "in_link": True, "link_has_own_text": False, "link_to_self": False,
        "decided_role": "functional",
    }


def test_kappa_split_by_the_link_rule(tmp_path):
    from app.gold.friend import agreement_by_link

    root = tmp_path / "gold"
    ids = make_dataset(root, count=4)
    path = root / "index.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for record in records[:2]:  # settled: decorative (text) and functional (bare)
        record["context"]["parent_interactive"] = '<a href="/n"><img></a>'
    records[0]["context"]["parent_text"] = "More"
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    store = GoldStore(root)
    for image_id, mine, theirs in zip(
        ids,
        ["decorative", "informative", "complex", "informative"],
        ["decorative", "functional", "complex", "decorative"],
    ):
        store.label(image_id, "Roshni", mine)
        store.label(image_id, "Ayush", theirs)

    text = agreement_by_link(root, "Ayush", "Roshni")

    assert "Images the link rule settles: 2" in text
    assert "Roshni matches the rule on 1 of 2" in text  # decorative yes, informative-for-functional no
    assert "Ayush matches the rule on 2 of 2" in text
    assert "Images judged by content (no link, or a link only to the image): 2" in text
    assert "Observed agreement:  1/2" in text
