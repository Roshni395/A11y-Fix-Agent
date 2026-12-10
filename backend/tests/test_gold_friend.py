"""The friend export: a self-contained labelling page, importing its labels, kappa."""

import base64
import hashlib
import json
import re
import zipfile

import pytest
from playwright.sync_api import sync_playwright
from test_gold import make_dataset

from app.gold import friend
from app.gold.friend import FriendError, agreement, export, import_labels, latest_import
from app.gold.store import GoldStore

LABELS = ["decorative", "informative", "functional", "text-image", "complex"]


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "gold"
    ids = make_dataset(root, count=60)
    store = GoldStore(root)
    for number, image_id in enumerate(ids):
        store.label(image_id, "Roshni", "skip" if number < 5 else LABELS[number % 5])
    return root


def page_data(html: str) -> dict:
    found = re.search(r'<script type="application/json" id="gold-data">(.*?)</script>', html, re.S)
    return json.loads(found.group(1))


def unzip(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


def test_export_picks_labelled_images_at_random_and_hides_the_labels(root):
    dest, record = export(root)
    files = unzip(dest)

    assert set(files) == {"index.html", "RULES.txt", "README.txt"}
    labelled = {i for i, e in GoldStore(root).current()["Roshni"].items() if e["label"] != "skip"}
    ids = record["image_ids"]
    assert len(ids) == 50 == len(set(ids)) and set(ids) <= labelled
    assert ids != sorted(ids)  # a random order, not the id order

    data = page_data(files["index.html"])
    assert [item["id"] for item in data["items"]] == ids
    for item in data["items"]:
        assert set(item) == {
            "id", "page_url", "alt", "alt_kind", "width", "height", "context", "links",
            "image", "screenshot",
        }
        assert item["image"].startswith("data:image/png;base64,")
    assert "Roshni" not in files["index.html"]
    assert '"label"' not in json.dumps(data)

    # Same seed, same export; another seed, other images.
    again, same = export(root, dest=root / "again.zip")
    assert same["image_ids"] == ids and same["export_id"] == record["export_id"]
    _, other = export(root, seed=7, dest=root / "other.zip")
    assert other["image_ids"] != ids


def test_the_page_is_self_contained_and_runs_only_its_own_script(root):
    files = unzip(export(root)[0])
    html = files["index.html"]

    script = (friend.HERE / "friend_page.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in html
    assert "default-src 'none'" in html and "img-src data:" in html
    assert not re.search(r"""(src|href)=["']https?:""", html)
    for key, name, text in friend.RULES:
        assert f"{key} {name}: {text}" in files["RULES.txt"]
    assert "ONLY content of a link/button" in html


def test_page_text_cannot_break_out_of_its_script(root):
    candidate = GoldStore(root).candidates()[10]
    candidate["context"]["outer_html"] = "</script><script>alert(1)</script>"
    html = friend.build_page("abc", [friend._item(root, candidate)])
    assert "</script><script>alert(1)" not in html
    assert page_data(html)["items"][0]["context"]["outer_html"].startswith("</script>")


def test_too_few_labelled_images(root):
    with pytest.raises(FriendError, match="55 images; 56 are needed"):
        export(root, count=56)


def test_friend_labels_on_the_page_then_import_and_kappa(root, tmp_path):
    dest, record = export(root, count=6)
    folder = tmp_path / "unzipped"
    zipfile.ZipFile(dest).extractall(folder)
    errors = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((folder / "index.html").as_uri())

        page.get_by_label("Your name").fill("Meera")
        page.get_by_role("button", name="Start").click()
        page.get_by_text("Meera · 0 of 6 done").wait_for()
        assert page.get_by_text("Site's alt (reference only)").is_visible()
        rules = page.locator("#rules li")
        assert rules.count() == 6
        assert rules.first.inner_text().startswith("1Decorative")

        for key in ["1", "2", "z", "3", "s", "5"]:
            page.keyboard.press(key)
        page.get_by_text("Meera · 4 of 6 done").wait_for()
        # Progress survives a reload.
        page.reload()
        page.get_by_text("Meera · 4 of 6 done").wait_for()
        page.keyboard.press("4")
        page.keyboard.press("2")
        page.get_by_text("All images are labelled").wait_for()

        with page.expect_download() as download:
            page.get_by_role("button", name="Download labels").click()
        assert download.value.suggested_filename == "labels.json"
        saved = tmp_path / "labels.json"
        download.value.save_as(saved)
        page.get_by_text("All labels downloaded.").wait_for()
        browser.close()

    assert errors == []
    payload = json.loads(saved.read_text(encoding="utf-8"))
    assert payload["labeller"] == "Meera" and payload["export_id"] == record["export_id"]
    assert [item["label"] for item in payload["labels"]] == [
        "decorative", "functional", "skip", "complex", "text-image", "informative",
    ]
    assert [item["image_id"] for item in payload["labels"]] == record["image_ids"]

    name, count, _ = import_labels(root, saved)
    assert (name, count) == ("Meera", 6)
    mine = GoldStore(root).current()["Meera"]
    assert {i: e["label"] for i, e in mine.items()} == {
        item["image_id"]: item["label"] for item in payload["labels"]
    }
    assert latest_import(root) == ("Meera", "Roshni")

    text = agreement(root, "Meera", "Roshni")
    assert "6 images both labelled, 1 left out for a skip" in text
    assert "Cohen's kappa" in text


def labels_file(tmp_path, record, **changes):
    payload = {
        "format": "gold-friend-labels",
        "version": 1,
        "export_id": record["export_id"],
        "labeller": "Meera",
        "labels": [
            {"image_id": i, "label": "decorative", "at": "2026-12-09T10:00:00.000Z"}
            for i in record["image_ids"][:3]
        ],
        **changes,
    }
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_import_checks_the_file(root, tmp_path):
    _, record = export(root, count=5)
    ids = record["image_ids"]
    at = "2026-12-09T10:00:00Z"
    bad = [
        ({"format": "other"}, "not a labels.json"),
        ({"export_id": "../../etc"}, "no valid export id"),
        ({"export_id": "0123456789ab"}, "was not made here"),
        ({"labeller": "  "}, "1 to 40 characters"),
        ({"labeller": "roshni"}, "source labeller"),
        ({"labels": []}, "no labels"),
        ({"labels": [{"image_id": "nope", "label": "complex", "at": at}]}, "not in this export"),
        ({"labels": [{"image_id": ids[0], "label": "complex", "at": at}] * 2}, "second time"),
        ({"labels": [{"image_id": ids[0], "label": "pretty", "at": at}]}, "unknown role"),
        ({"labels": [{"image_id": ids[0], "label": "complex", "at": "soon"}]}, "valid time"),
    ]
    for changes, message in bad:
        with pytest.raises(FriendError, match=message):
            import_labels(root, labels_file(tmp_path, record, **changes))
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(FriendError, match="Could not read"):
        import_labels(root, tmp_path / "broken.json")
    assert "Meera" not in GoldStore(root).current()

    path = labels_file(tmp_path, record)
    assert import_labels(root, path)[:2] == ("Meera", 3)
    with pytest.raises(FriendError, match="already has labels"):
        import_labels(root, path)
    assert import_labels(root, path, name="Meera K")[:2] == ("Meera K", 3)


def test_kappa_needs_the_friends_labels(root):
    with pytest.raises(FriendError, match="no labels"):
        agreement(root, "Meera", "Roshni")
    assert latest_import(root) is None


def test_blank_svg_stand_ins_are_left_out_of_the_export(root):
    store = GoldStore(root)
    blank = next(i for i, e in store.current()["Roshni"].items() if e["label"] != "skip")
    records = [json.loads(line) for line in (root / "index.jsonl").read_text().splitlines()]
    for record in records:
        if record["id"] == blank:
            record["image"] = f"images/{blank}.svg"
    (root / "index.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    (root / "images" / f"{blank}.svg").write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'></svg>"
    )

    _, record = export(root, count=54)
    assert blank not in record["image_ids"]
    with pytest.raises(FriendError, match="54 images; 55 are needed"):
        export(root, count=55)


# --- the content-only export -------------------------------------------------------


@pytest.fixture
def linked_root(root):
    """Every third image sits in a link with its own text, every third in a bare link."""
    path = root / "index.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for number, record in enumerate(records):
        if number % 3 == 1:
            record["context"]["parent_interactive"] = '<a href="/next"><img></a>'
            record["context"]["parent_text"] = "Read more"
        elif number % 3 == 2:
            record["context"]["parent_interactive"] = '<a href="/next"><img></a>'
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return root


def test_content_only_export_leaves_out_images_the_link_rule_settles(linked_root):
    from app.gold.links import candidate_links

    dest, record = export(linked_root, count=10, content_only=True)
    files = unzip(dest)
    data = page_data(files["index.html"])

    by_id = {c["id"]: c for c in GoldStore(linked_root).candidates()}
    assert all(candidate_links(by_id[i]).decided_role is None for i in record["image_ids"])
    assert record["roles"] == ["decorative", "informative", "text-image", "complex"]
    assert [rule["key"] for rule in data["rules"]] == ["1", "2", "3", "4", "S"]
    assert "Functional" not in files["RULES.txt"] and "Functional" not in files["index.html"]
    assert "1-4" in files["README.txt"] and "ignore it" in files["RULES.txt"]
    assert all(item["links"]["in_link"] is False for item in data["items"])


def test_content_only_export_can_leave_out_what_a_friend_already_labelled(linked_root):
    _, first = export(linked_root, count=8, content_only=True)
    _, second = export(
        linked_root, count=8, content_only=True, exclude=frozenset(first["image_ids"]), dest=linked_root / "b.zip"
    )

    assert not set(first["image_ids"]) & set(second["image_ids"])
    with pytest.raises(FriendError, match="images; 11 are needed"):
        export(linked_root, count=11, content_only=True, exclude=frozenset(first["image_ids"]))


def test_content_only_import_refuses_functional(linked_root, tmp_path):
    _, record = export(linked_root, count=5, content_only=True)
    ids = record["image_ids"]

    bad = labels_file(tmp_path, record, labels=[{"image_id": ids[0], "label": "functional", "at": "2026-12-09T10:00:00Z"}])
    with pytest.raises(FriendError, match="unknown role 'functional'"):
        import_labels(linked_root, bad)
    good = labels_file(tmp_path, record, labels=[{"image_id": ids[0], "label": "complex", "at": "2026-12-09T10:00:00Z"}])
    assert import_labels(linked_root, good)[:2] == ("Meera", 1)


def test_content_only_page_offers_four_roles_and_shows_link_facts(linked_root, tmp_path):
    dest, _ = export(linked_root, count=3, content_only=True)
    folder = tmp_path / "unzipped"
    zipfile.ZipFile(dest).extractall(folder)
    errors = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((folder / "index.html").as_uri())
        page.get_by_label("Your name").fill("Meera")
        page.get_by_role("button", name="Start").click()
        page.get_by_text("Meera · 0 of 3 done").wait_for()

        buttons = page.get_by_role("group", name="Labels").get_by_role("button").all_inner_texts()
        assert [b.replace("\n", "") for b in buttons][:4] == ["1decorative", "2informative", "3text-image", "4complex"]
        assert page.get_by_label("Link facts").inner_text().startswith("In a link or button: no")
        assert page.get_by_text("ignore it").is_visible()
        page.keyboard.press("3")
        page.keyboard.press("5")  # not a key here
        page.get_by_text("Meera · 1 of 3 done").wait_for()
        browser.close()

    assert errors == []
