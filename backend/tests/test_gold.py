"""The gold dataset: the collector, the labelling API and Cohen's kappa."""

import json
from pathlib import Path

import pytest

from app.fixer import third_party
from app.gold import collect as collector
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


def test_keeps_human_alt_and_empty_alt_and_says_why_others_were_skipped(
    fixture_url, settings, tmp_path
):
    records, pages = run([f"{fixture_url}/gold_page.html"], settings, tmp_path)

    assert ids_in(records) == {"text", "empty"}
    skipped = pages[0]["skipped"]
    assert skipped == {
        collector.NO_ALT: 1,
        collector.TRACKING_PIXEL: 1,
        collector.TOO_SMALL: 1,
        collector.GENERIC: 2,
        collector.NOT_DISPLAYED: 1,
        collector.DUPLICATE: 1,
        collector.AD_NETWORK: 1,
    }
    assert pages[0]["status"] == "ok" and pages[0]["kept"] == 2


def test_record_has_files_alt_and_the_fixers_context(fixture_url, settings, tmp_path):
    url = f"{fixture_url}/gold_page.html"
    records, _ = run([url], settings, tmp_path)
    text = next(r for r in records if r["alt_kind"] == "text")
    empty = next(r for r in records if r["alt_kind"] == "empty")

    assert text["alt"] == "Two kayaks on a calm river"
    assert empty["alt"] == ""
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
    assert pages[0]["skipped"][collector.OVER_LIMIT] >= 1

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
    assert "Candidates: 2" in text
    assert 'human alt text: 1   alt="": 1' in text
    assert "127.0.0.1" in text
    assert collector.TRACKING_PIXEL in text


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
    assert body == {"candidate": None, "done": 0, "total": 0}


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
