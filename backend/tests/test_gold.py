"""The gold dataset: the collector, the labelling API and Cohen's kappa."""

import json
from pathlib import Path

import pytest

from app.fixer import third_party
from app.gold import collect as collector
from app.gold import LABELS
from app.gold.collect import collect, is_generic_alt, read_jsonl, report
from app.gold.kappa import cohen_kappa, paired_labels
from app.gold.store import GoldStore


@pytest.fixture(autouse=True)
def local_ad_network(monkeypatch):
    monkeypatch.setattr(third_party, "ad_domains", lambda: ("localhost",))


def run(urls, settings, out, **options):
    collect(urls, settings, out, delay=(0, 0), log=lambda _: None, **options)
    return read_jsonl(out / "index.jsonl"), read_jsonl(out / "pages.jsonl")


def ids_in(records):
    return {r["context"]["outer_html"].split('id="')[1].split('"')[0] for r in records}


# --- collector -----------------------------------------------------------------


class PageOrder:
    """No shuffle, so a test can say which of two identical images comes first."""

    def shuffle(self, items):
        pass


@pytest.fixture
def page_order(monkeypatch):
    monkeypatch.setattr(collector, "page_rng", lambda seed, url: PageOrder())


def test_keeps_all_three_alt_groups_and_says_why_others_were_skipped(
    fixture_url, settings, tmp_path, page_order
):
    records, pages = run([f"{fixture_url}/gold_page.html"], settings, tmp_path)

    assert ids_in(records) == {"text", "empty", "missing"}
    skipped = pages[0]["skipped"]
    assert skipped == {
        collector.TRACKING_PIXEL: 1,
        collector.TOO_SMALL: 1,
        collector.GENERIC: 2,
        collector.NOT_DISPLAYED: 1,
        collector.DUPLICATE: 1,
        collector.AD_NETWORK: 1,
    }
    assert pages[0]["status"] == "ok" and pages[0]["kept"] == 3


def test_record_has_files_alt_and_the_fixers_context(
    fixture_url, settings, tmp_path, page_order
):
    url = f"{fixture_url}/gold_page.html"
    records, _ = run([url], settings, tmp_path)
    text = next(r for r in records if r["alt_kind"] == "text")
    empty = next(r for r in records if r["alt_kind"] == "empty")
    missing = next(r for r in records if r["alt_kind"] == "missing")

    assert text["alt"] == "Two kayaks on a calm river"
    assert empty["alt"] == ""
    assert missing["alt"] is None and 'id="missing"' in missing["context"]["outer_html"]
    assert text["page_url"] == url and text["site"] == "127.0.0.1"
    assert (text["width"], text["height"]) == (80, 80)
    assert text["context"]["figcaption"] == "Day one on the water."
    assert text["context"]["nearest_heading"] == "Our river trip"
    assert text["context"]["page_title"] == "River trip"
    assert "six hours" in empty["context"]["surrounding_text"]
    assert b"fill='red'" in (tmp_path / text["image"]).read_bytes()
    assert text["image"].endswith(".svg")
    assert (tmp_path / text["screenshot"]).read_bytes().startswith(b"\x89PNG")


def test_images_from_the_network_duplicates_across_pages_and_resuming(
    fixture_url, settings, tmp_path
):
    urls = [f"{fixture_url}/gold_page.html", f"{fixture_url}/gold_page_b.html"]
    records, pages = run(urls, settings, tmp_path)

    served = next(r for r in records if r["alt"] == "Hire a kayak")
    assert b"purple" in (tmp_path / served["image"]).read_bytes()
    assert served["context"]["parent_interactive"].startswith("<a")
    assert pages[1]["skipped"] == {collector.DUPLICATE: 1}

    again, pages_again = run(urls, settings, tmp_path)
    assert again == records and pages_again == pages


def test_stops_at_the_target_and_the_per_page_limit(fixture_url, settings, tmp_path):
    urls = [f"{fixture_url}/gold_page.html", f"{fixture_url}/gold_page_b.html"]

    records, pages = run(urls, settings, tmp_path, per_page=1)
    assert len(records) == 2
    assert pages[0]["skipped"][collector.NOT_SAMPLED] >= 2

    target_dir = tmp_path / "target"
    records, pages = run(urls, settings, target_dir, target=1)
    assert len(records) == 1 and len(pages) == 1


def test_waits_between_pages_but_not_before_the_first(fixture_url, settings, tmp_path):
    waits = []
    urls = [f"{fixture_url}/gold_page.html", f"{fixture_url}/gold_page_b.html"]
    collect(urls, settings, tmp_path, delay=(3, 5), sleep=waits.append, log=lambda _: None)

    assert len(waits) == 1 and 3 <= waits[0] <= 5


def test_a_failed_page_is_recorded_and_reported(fixture_url, settings, tmp_path):
    _, pages = run([f"{fixture_url}/missing.html"], settings, tmp_path)

    assert pages[0]["status"] == "failed" and "404" in pages[0]["error"]
    text = report(tmp_path)
    assert "0 loaded, 1 failed" in text and "missing.html" in text


def test_report_counts_sites_alt_kinds_and_skips(fixture_url, settings, tmp_path):
    run([f"{fixture_url}/gold_page.html"], settings, tmp_path)

    text = report(tmp_path)
    assert "Candidates: 3" in text
    for group in ("no alt", "human alt", 'alt=""'):
        assert f"{group:<10}    1" in text
    assert "127.0.0.1" in text
    assert collector.TRACKING_PIXEL in text


def kept_ids(records):
    return [r["context"]["outer_html"].split('id="')[1].split('"')[0] for r in records]


def test_a_page_is_sampled_at_random_and_shared_between_groups(
    fixture_url, settings, tmp_path
):
    url = f"{fixture_url}/gold_many.html"
    records, pages = run([url], settings, tmp_path / "a", per_page=9)

    groups = [r["alt_kind"] for r in records]
    # alt="" has only 2, so its unused turns go to the other groups.
    # Turns go no alt, human alt, alt="": m t e m t e m t m.
    assert sorted(groups) == ["empty"] * 2 + ["missing"] * 4 + ["text"] * 3
    assert pages[0]["skipped"] == {collector.NOT_SAMPLED: 11}
    # Not simply the first images on the page.
    ids = kept_ids(records)
    assert {i for i in ids if i.startswith("missing")} != {f"missing-{n}" for n in range(4)}

    # The same seed picks the same images; another seed picks others.
    again, _ = run([url], settings, tmp_path / "b", per_page=9)
    assert kept_ids(again) == ids
    other, _ = run([url], settings, tmp_path / "c", per_page=9, seed=7)
    assert set(kept_ids(other)) != set(ids)


def test_each_group_is_capped_at_a_third_of_the_target(fixture_url, settings, tmp_path):
    records, pages = run([f"{fixture_url}/gold_many.html"], settings, tmp_path, target=9)

    counts = {g: sum(r["alt_kind"] == g for r in records) for g in ("missing", "text", "empty")}
    assert counts == {"missing": 3, "text": 3, "empty": 2}
    assert pages[0]["skipped"][collector.NOT_SAMPLED] >= 1


def test_a_full_group_is_skipped_on_later_pages(fixture_url, settings, tmp_path):
    urls = [f"{fixture_url}/gold_many.html", f"{fixture_url}/gold_page.html"]
    records, pages = run(urls, settings, tmp_path, target=12, per_page=10)

    # 4 per group at most; gold_many fills missing and text, gold_page adds alt="".
    counts = {g: sum(r["alt_kind"] == g for r in records) for g in ("missing", "text", "empty")}
    assert counts == {"missing": 4, "text": 4, "empty": 3}
    assert pages[1]["skipped"][collector.GROUP_FULL] >= 2


@pytest.mark.parametrize(
    ("alt", "file_name", "generic"),
    [
        ("image", "", True),
        ("  Photo ", "", True),
        ("DSC_0042", "", True),
        ("hero-banner.png", "", True),
        ("team", "team.jpg", True),
        ("Our team at the 2024 meet", "team.jpg", False),
        ("Logo of the Indian Red Cross", "", False),
    ],
)
def test_generic_alt(alt, file_name, generic):
    assert is_generic_alt(alt, file_name) is generic


# --- labelling API -------------------------------------------------------------


def make_dataset(root: Path, count: int = 3) -> list[str]:
    (root / "images").mkdir(parents=True)
    (root / "screenshots").mkdir()
    ids = []
    for number in range(count):
        image_id = f"{number:016x}"
        ids.append(image_id)
        (root / "images" / f"{image_id}.png").write_bytes(b"\x89PNG image")
        (root / "screenshots" / f"{image_id}.png").write_bytes(b"\x89PNG shot")
        record = {
            "id": image_id,
            "page_url": "https://example.com/a",
            "site": "example.com",
            "alt": "" if number == 0 else f"Picture {number}",
            "alt_kind": "empty" if number == 0 else "text",
            "image": f"images/{image_id}.png",
            "screenshot": None if number == 2 else f"screenshots/{image_id}.png",
            "width": 80,
            "height": 60,
            "context": {"outer_html": "<img>", "nearest_heading": "Heading"},
        }
        with (root / "index.jsonl").open("a") as file:
            file.write(json.dumps(record) + "\n")
    return ids


@pytest.fixture
def gold(client, tmp_path):
    return make_dataset(tmp_path / "data" / "gold")


def label(client, image_id, labeller, value):
    return client.post(
        "/gold/labels", json={"image_id": image_id, "labeller": labeller, "label": value}
    )


def test_next_gives_images_in_order_with_progress(client, gold):
    body = client.get("/gold/next", params={"labeller": "Asha"}).json()

    assert (body["done"], body["total"]) == (0, 3)
    candidate = body["candidate"]
    assert candidate["id"] == gold[0] and candidate["alt_kind"] == "empty"
    assert candidate["image_url"] == f"/gold/files/{gold[0]}/image"
    assert candidate["context"]["nearest_heading"] == "Heading"
    assert not {"suggestion", "role", "confidence", "proposed"} & candidate.keys()


def test_label_skip_and_undo(client, gold, tmp_path):
    body = label(client, gold[0], "Asha", "decorative").json()
    assert body["candidate"]["id"] == gold[1] and body["done"] == 1

    body = label(client, gold[1], "Asha", "skip").json()
    assert body["candidate"]["id"] == gold[2] and body["done"] == 2

    body = client.post("/gold/undo", json={"labeller": "Asha"}).json()
    assert body["candidate"]["id"] == gold[1] and body["done"] == 1

    body = label(client, gold[1], "Asha", "informative").json()
    body = label(client, gold[2], "Asha", "complex").json()
    assert body["candidate"] is None and body["done"] == 3

    events = read_jsonl(tmp_path / "data" / "gold" / "labels.jsonl")
    assert {e["labeller"] for e in events} == {"Asha"}
    assert all(e["at"] for e in events)
    current = GoldStore(tmp_path / "data" / "gold").current()["Asha"]
    assert {k: v["label"] for k, v in current.items()} == {
        gold[0]: "decorative",
        gold[1]: "informative",
        gold[2]: "complex",
    }


def test_labellers_have_their_own_queues(client, gold):
    label(client, gold[0], "Asha", "decorative")

    body = client.get("/gold/next", params={"labeller": "Ravi"}).json()
    assert body["candidate"]["id"] == gold[0] and body["done"] == 0
    assert client.post("/gold/undo", json={"labeller": "Ravi"}).status_code == 409


def test_bad_requests(client, gold):
    assert label(client, "nope", "Asha", "decorative").status_code == 404
    assert label(client, gold[0], "Asha", "pretty").status_code == 422
    assert label(client, gold[0], "  ", "decorative").status_code == 422
    assert label(client, gold[0], "Asha", "decorative").status_code == 200
    assert label(client, gold[0], "Asha", "functional").status_code == 409
    assert client.get("/gold/next").status_code == 422


def test_files_are_served_without_running_scripts(client, gold):
    response = client.get(f"/gold/files/{gold[0]}/image")
    assert response.status_code == 200 and response.content == b"\x89PNG image"
    assert "sandbox" in response.headers["content-security-policy"]

    assert client.get(f"/gold/files/{gold[2]}/screenshot").status_code == 404
    assert client.get("/gold/files/..%2Findex/image").status_code == 404
    assert client.get(f"/gold/files/{gold[0]}/index").status_code == 422


def test_next_with_no_dataset(client):
    body = client.get("/gold/next", params={"labeller": "Asha"}).json()
    assert body == {"candidate": None, "done": 0, "total": 0, "choices": list(LABELS)}


# --- kappa ---------------------------------------------------------------------


def test_kappa_textbook_example():
    # 50 items: both yes 20, both no 15, a yes/b no 5, a no/b yes 10 -> kappa 0.4
    pairs = (
        [("informative", "informative")] * 20
        + [("decorative", "decorative")] * 15
        + [("informative", "decorative")] * 5
        + [("decorative", "informative")] * 10
    )
    assert cohen_kappa(pairs) == pytest.approx(0.4)


def test_kappa_edge_cases():
    assert cohen_kappa([("complex", "complex"), ("functional", "functional")]) == 1
    assert cohen_kappa([]) is None
    assert cohen_kappa([("decorative", "decorative")] * 4) is None
    # Agreement no better than chance.
    pairs = [("decorative", "decorative"), ("decorative", "informative"),
             ("informative", "decorative"), ("informative", "informative")]  # fmt: skip
    assert cohen_kappa(pairs) == pytest.approx(0)


def test_pairs_use_only_images_both_labelled_and_leave_out_skips():
    def labels(**by_image):
        return {image: {"label": value} for image, value in by_image.items()}

    current = {
        "Asha": labels(a="decorative", b="skip", c="complex", d="functional"),
        "Ravi": labels(a="decorative", b="informative", c="text-image"),
    }
    assert paired_labels(current, "Asha", "Ravi") == [
        ("decorative", "decorative"),
        ("complex", "text-image"),
    ]


def test_report_compares_site_alt_with_human_labels(tmp_path):
    root = tmp_path / "gold"
    ids = make_dataset(root)  # ids[0] has alt="", the others human alt
    store = GoldStore(root)
    assert "No labels yet." in report(root)

    store.label(ids[0], "Asha", "informative")
    store.label(ids[1], "Asha", "decorative")
    store.label(ids[2], "Asha", "skip")
    store.label(ids[0], "Ravi", "decorative")

    text = report(root)
    assert 'Asha: alt="" labelled non-decorative: 1 of 1 (informative 1)' in text
    assert "human alt labelled decorative: 1 of 1" in text
    assert 'Ravi: alt="" labelled non-decorative: 0 of 1' in text
    # The site's alt is never turned into a label.
    assert set(store.current()) == {"Asha", "Ravi"}


# --- repeat pass ---------------------------------------------------------------


def test_a_repeat_pass_has_its_own_images_in_a_new_order(client, tmp_path):
    root = tmp_path / "data" / "gold"
    ids = make_dataset(root, count=8)
    store = GoldStore(root)
    for image_id in ids[:6]:
        label(client, image_id, "roshni", "informative")
    label(client, ids[6], "roshni", "skip")

    chosen = store.create_pass("roshni-pass2", "roshni", count=4, seed=7)

    assert len(chosen) == 4 and set(chosen) <= set(ids[:6])
    assert chosen != sorted(chosen) or chosen != ids[: len(chosen)]
    body = client.get("/gold/next", params={"labeller": "roshni-pass2"}).json()
    assert (body["done"], body["total"]) == (0, 4)
    assert body["candidate"]["id"] == chosen[0]
    # The first-pass label is not in what the page receives.
    assert "informative" not in json.dumps({k: v for k, v in body.items() if k != "choices"})

    outside = next(i for i in ids if i not in chosen)
    assert label(client, outside, "roshni-pass2", "decorative").status_code == 404
    for image_id in chosen:
        body = label(client, image_id, "roshni-pass2", "informative").json()
    assert body["candidate"] is None and body["done"] == 4
    # The first labeller's queue is unchanged.
    first = client.get("/gold/next", params={"labeller": "roshni"}).json()
    assert first["total"] == 8 and first["done"] == 7

    current = store.current()
    assert paired_labels(current, "roshni", "roshni-pass2") == [("informative", "informative")] * 4


def test_a_repeat_pass_is_refused_when_it_cannot_be_made(tmp_path):
    from app.gold.store import PassError

    root = tmp_path / "gold"
    ids = make_dataset(root)
    store = GoldStore(root)
    store.label(ids[0], "roshni", "decorative")

    with pytest.raises(PassError, match="1 images; 2 are needed"):
        store.create_pass("roshni-pass2", "roshni", count=2, seed=7)
    with pytest.raises(PassError):
        store.create_pass("roshni", "roshni", count=1, seed=7)
    with pytest.raises(PassError):
        store.create_pass("../escape", "roshni", count=1, seed=7)
    store.create_pass("roshni-pass2", "roshni", count=1, seed=7)
    with pytest.raises(PassError, match="already exists"):
        store.create_pass("roshni-pass2", "roshni", count=1, seed=7)


# --- scrolling, per-site cap, trim and revisit ----------------------------------


def test_lazy_loaded_images_are_collected(fixture_url, settings, tmp_path):
    records, pages = run([f"{fixture_url}/lazy_page.html"], settings, tmp_path)

    assert sorted(kept_ids(records)) == ["late", "late-alt"]
    assert "warning" not in pages[0]


def test_each_alt_group_is_capped_per_site(fixture_url, settings, tmp_path):
    urls = [f"{fixture_url}/gold_many.html", f"{fixture_url}/gold_page.html"]
    records, _ = run(urls, settings, tmp_path, per_site=2)

    # Both pages are on the same site, 127.0.0.1.
    counts = {g: sum(r["alt_kind"] == g for r in records) for g in ("missing", "text", "empty")}
    assert counts == {"missing": 2, "text": 2, "empty": 2}


def test_revisit_looks_at_pages_again_without_duplicates(fixture_url, settings, tmp_path):
    url = f"{fixture_url}/gold_many.html"
    first, _ = run([url], settings, tmp_path, per_page=3)

    records, pages = run([url], settings, tmp_path, per_page=3, revisit=True)

    assert len(pages) == 2 and len(records) == 6
    assert len({r["id"] for r in records}) == 6
    assert pages[1]["skipped"][collector.DUPLICATE] >= 1
    assert records[:3] == first


def test_trim_keeps_a_random_few_per_site_and_group(tmp_path):
    from app.gold.collect import trim_to_site_cap

    root = tmp_path / "gold"
    ids = make_dataset(root, count=8)  # example.com: 1 alt="", 7 human alt

    removed = trim_to_site_cap(root, per_site=3, seed=42)

    kept = read_jsonl(root / "index.jsonl")
    assert len(removed) == 4 and len(kept) == 4
    assert sum(r["alt_kind"] == "text" for r in kept) == 3
    for record in removed:
        assert not (root / record["image"]).exists()
    assert all((root / r["image"]).exists() for r in kept)
    assert "trimmed to the per-site cap" in report(root)

    # The same seed trims the same way.
    other = tmp_path / "other"
    make_dataset(other, count=8)
    trim_to_site_cap(other, per_site=3, seed=42)
    assert [r["id"] for r in read_jsonl(other / "index.jsonl")] == [r["id"] for r in kept]
    assert trim_to_site_cap(root, per_site=3, seed=42) == []
    assert set(ids) >= {r["id"] for r in kept}


def test_trim_refuses_to_remove_labelled_images(tmp_path):
    from app.gold.collect import trim_to_site_cap

    root = tmp_path / "gold"
    ids = make_dataset(root, count=8)
    store = GoldStore(root)
    for image_id in ids:
        store.label(image_id, "roshni", "informative")

    with pytest.raises(ValueError, match="already labelled"):
        trim_to_site_cap(root, per_site=3)
    assert len(read_jsonl(root / "index.jsonl")) == 8


def test_only_one_collector_at_a_time(fixture_url, settings, tmp_path):
    from app.gold.collect import CollectorBusy, collect_lock

    with collect_lock(tmp_path):
        with pytest.raises(CollectorBusy):
            run([f"{fixture_url}/gold_page.html"], settings, tmp_path)
    assert not (tmp_path / "index.jsonl").exists()

    # Free again once the first one is done.
    records, _ = run([f"{fixture_url}/gold_page.html"], settings, tmp_path)
    assert records


# --- invisible placeholders ----------------------------------------------------


def test_invisible_placeholders_are_skipped(fixture_url, settings, tmp_path, page_order):
    records, pages = run([f"{fixture_url}/gold_invisible.html"], settings, tmp_path)

    assert ids_in(records) == {"drawn"}
    # The blank SVG, the clear one, the huge overlay and the click-through image.
    assert pages[0]["skipped"] == {collector.INVISIBLE: 4}
    assert collector.INVISIBLE in report(tmp_path)


SVG = "<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'>{}</svg>"


@pytest.mark.parametrize(
    ("body", "blank"),
    [
        ("", True),
        ("<rect width='9' height='9'/>", False),  # filled black by default
        ("<g fill='none' fill-opacity='0'><rect width='9' height='9'/></g>", True),
        ("<rect width='9' height='9' fill='none' stroke='red'/>", False),
        ("<rect width='9' height='9' style='fill: transparent'/>", True),
        ("<rect width='9' height='9' fill='red' fill-opacity='0'/>", True),
        ("<g opacity='0'><rect width='9' height='9' fill='red'/></g>", True),
        ("<g display='none'><circle r='4' fill='red'/></g>", True),
        ("<defs><rect id='r' width='9' height='9' fill='red'/></defs>", True),
        ("<defs><rect id='r' width='9' height='9'/></defs><use href='#r'/>", False),
        ("<g fill='none'><text fill='blue'>Hi</text></g>", False),
    ],
)
def test_svg_is_blank(body, blank):
    assert collector.svg_is_blank(SVG.format(body).encode()) is blank


def test_unclear_svg_counts_as_visible():
    assert collector.svg_is_blank(b"not xml") is False
    assert collector.svg_is_blank(b"<!DOCTYPE svg [<!ENTITY a 'b'>]><svg/>") is False
    assert collector.svg_is_blank(b"<html></html>") is False
    big = SVG.format(" " * collector.SVG_LIMIT).encode()
    assert collector.svg_is_blank(big) is False


def test_report_counts_each_persons_roles_and_skips(tmp_path):
    root = tmp_path / "gold"
    ids = make_dataset(root, count=4)
    store = GoldStore(root)
    for image_id, value in zip(ids, ["decorative", "decorative", "complex", "skip"]):
        store.label(image_id, "Asha", value)
    store.label(ids[0], "Ravi", "informative")

    lines = [" ".join(line.split()) for line in report(root).splitlines()]
    asha = lines.index("Asha: 4 of 4 images")
    assert lines[asha + 1 : asha + 7] == [
        "decorative 2 66.7%",
        "informative 0 0.0%",
        "functional 0 0.0%",
        "text-image 0 0.0%",
        "complex 1 33.3%",
        "skip 1",
    ]
    assert "Ravi: 1 of 4 images" in lines
