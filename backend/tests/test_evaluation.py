"""The offline evaluation. Only FakeProvider and stubbed transports are used."""

import io
import json
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from app.config import Settings, get_settings
from app.evaluation import calls, inputs, metrics, model_id, rate, runner, split, variants
from app.evaluation.calls import CachingProvider
from app.evaluation.inputs import build_context, prepare_image, scrub_html
from app.evaluation.report import build_comparison, build_report
from app.evaluation.runner import ResultStore
from app.fixer.links import LinkFacts
from app.gold.store import GoldStore
from app.llm.base import LLMQuotaExhausted
from app.llm.fake import FakeProvider
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider
from app.main import app

ALT = "Suspended domestic LPG connections being unblocked"
PNG = b"\x89PNG image"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"><circle cx="12" cy="12" r="10"/></svg>'


def png_bytes(kind="PNG", size=(8, 6), mode="RGBA"):
    out = io.BytesIO()
    Image.new(mode, size, (255, 0, 0, 128) if mode == "RGBA" else "red").save(out, format=kind)
    return out.getvalue()


# --- the site's alt is hidden ----------------------------------------------------


def candidate(**changes):
    base = {
        "id": "abc",
        "page_url": "https://example.com/a",
        "alt": ALT,
        "alt_kind": "text",
        "context": {
            "outer_html": f'<img src="/pics/lpg.jpg" alt="{ALT}" class="t">',
            "parent_interactive": (
                f'<a href="/x" title="{ALT}" data-x=\'{ALT} - The Hindu\' aria-label="Read more">'
                f'<img src="/pics/lpg.jpg" alt="{ALT}"><h3>Other words</h3></a>'
            ),
            "parent_text": "Other words",
            "figcaption": "A caption",
            "file_name": "lpg.jpg",
            "surrounding_text": "Text beside it",
        },
    }
    return {**base, **changes}


def test_alt_is_removed_from_every_html_field_and_other_context_stays():
    context, _ = build_context(candidate(), PNG)

    for markup in (context.outer_html, context.parent_interactive):
        assert ALT not in markup and "alt=" not in markup
    # An attribute that repeats the alt goes; one that does not, stays.
    assert "title=" not in context.parent_interactive
    assert "data-x" not in context.parent_interactive
    assert 'aria-label="Read more"' in context.parent_interactive
    assert 'src="/pics/lpg.jpg"' in context.outer_html
    assert (context.figcaption, context.file_name) == ("A caption", "lpg.jpg")
    assert context.surrounding_text == "Text beside it"


def test_empty_and_bare_alt_are_removed_too():
    assert scrub_html('<img src="a.png" alt="">', "") == '<img src="a.png">'
    assert scrub_html("<img src='a.png' alt>", None) == "<img src='a.png'>"


def test_link_facts_are_worked_out_before_the_aria_label_is_removed():
    only_label = candidate()
    only_label["context"] = {
        "outer_html": f'<img alt="{ALT}">',
        "parent_interactive": f'<a href="/x" aria-label="{ALT}"><img alt="{ALT}"></a>',
    }
    context, _ = build_context(only_label, PNG)

    assert (context.links.in_link, context.links.link_has_own_text) == (True, True)
    assert context.links.decided_role == "decorative"
    assert "aria-label" not in context.parent_interactive


def test_says_where_the_alt_still_shows_in_kept_text():
    saved = candidate()
    saved["context"]["surrounding_text"] = f"Story: {ALT}."
    _, found = build_context(saved, PNG)

    assert found == ["surrounding_text"]


# --- images a model can read -----------------------------------------------------


def gold_root(tmp_path, name, data, shot=b"\x89PNG shot"):
    root = tmp_path / "gold"
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "screenshots").mkdir(exist_ok=True)
    (root / "images" / name).write_bytes(data)
    (root / "screenshots" / "x.png").write_bytes(shot)
    ext = name.rsplit(".", 1)[-1]
    return root, {"id": "x", "image": f"images/{name}", "screenshot": "screenshots/x.png", "ext": ext}


def test_png_is_sent_as_it_is(tmp_path):
    root, item = gold_root(tmp_path, "x.png", PNG)

    assert prepare_image(root, item, tmp_path / "c") == (PNG, "file", "png")


def test_gif_uses_its_first_frame_on_grey_and_is_kept(tmp_path):
    first = Image.new("RGBA", (10, 10), (255, 255, 255, 0))
    second = Image.new("RGBA", (10, 10), (0, 0, 255, 255))
    out = io.BytesIO()
    first.save(out, format="GIF", save_all=True, append_images=[second])
    root, item = gold_root(tmp_path, "x.gif", out.getvalue())

    data, source, fmt = prepare_image(root, item, tmp_path / "c")

    assert (source, fmt) == ("converted", "gif") and data.startswith(b"\x89PNG")
    pixel = Image.open(io.BytesIO(data)).convert("RGB").getpixel((5, 5))
    assert pixel != (0, 0, 255)  # the second frame was not used
    assert (tmp_path / "c" / "x.png").is_file()


def test_avif_is_converted(tmp_path):
    root, item = gold_root(tmp_path, "x.avif", png_bytes("AVIF"))

    data, source, fmt = prepare_image(root, item, tmp_path / "c")

    assert (source, fmt) == ("converted", "avif") and data.startswith(b"\x89PNG")


def test_svg_is_drawn_in_a_browser(tmp_path):
    root, item = gold_root(tmp_path, "x.svg", SVG)

    data, source, fmt = prepare_image(root, item, tmp_path / "c")

    assert (source, fmt) == ("converted", "svg")
    assert max(Image.open(io.BytesIO(data)).size) == inputs.RENDER_SIDE


def test_failed_conversion_falls_back_to_the_screenshot_then_to_nothing(tmp_path):
    root, item = gold_root(tmp_path, "x.avif", b"not an image")
    assert prepare_image(root, item, tmp_path / "c") == (b"\x89PNG shot", "screenshot", "avif")

    item["screenshot"] = None
    assert prepare_image(root, item, tmp_path / "c") == (None, "none", "avif")


# --- the dataset on disk ---------------------------------------------------------


def make_gold(root, labels, labeller="Roshni"):
    (root / "images").mkdir(parents=True)
    ids = []
    for number, value in enumerate(labels):
        image_id = f"{number:016x}"
        ids.append(image_id)
        (root / "images" / f"{image_id}.png").write_bytes(PNG + image_id.encode())
        record = {
            "id": image_id,
            "page_url": "https://example.com/a",
            "site": "example.com",
            "alt": f"Site alt {number}",
            "alt_kind": "text",
            "image": f"images/{image_id}.png",
            "screenshot": None,
            "width": 80,
            "height": 60,
            "context": {
                "outer_html": f'<img src="a.png" alt="Site alt {number}">',
                "nearest_heading": "Heading",
                "surrounding_text": "Some words around it",
            },
        }
        with (root / "index.jsonl").open("a") as file:
            file.write(json.dumps(record) + "\n")
        GoldStore(root).label(image_id, labeller, value)
    return ids


@pytest.fixture
def eval_setup(tmp_path):
    gold = tmp_path / "gold"
    labels = ["decorative", "informative", "functional", "skip", "complex", "informative"]
    ids = make_gold(gold, labels)
    return SimpleNamespace(gold=gold, root=tmp_path / "eval", ids=ids, tmp=tmp_path)


def images_of(setup, **options):
    return inputs.load_images(setup.gold, setup.root, "Roshni", **options)


def test_only_your_labels_are_used_and_skips_are_left_out(eval_setup):
    images = images_of(eval_setup)

    assert [i.id for i in images] == [i for n, i in enumerate(eval_setup.ids) if n != 3]
    assert [i.label for i in images] == [
        "decorative", "informative", "functional", "complex", "informative"
    ]  # fmt: skip
    assert all(i.image_source == "file" for i in images)


# --- variants --------------------------------------------------------------------


def answer(role="informative", alt="A red kettle"):
    return {"role": role, "alt": alt}


def cached(provider, tmp_path):
    return CachingProvider(provider, tmp_path / "calls", "fake:m:t0")


def test_a_has_no_page_context_and_b_has_context_but_never_the_site_alt(eval_setup):
    image = images_of(eval_setup)[1]
    fake = FakeProvider([answer(), answer()])
    provider = cached(fake, eval_setup.tmp)

    a = variants.run_variant("A", image, provider)
    b = variants.run_variant("B", image, provider)

    a_prompt, b_prompt = (call.prompt for call in fake.calls)
    assert "Heading" not in a_prompt and "Some words around it" in b_prompt
    assert "Heading" in b_prompt
    assert all("Site alt 1" not in call.prompt for call in fake.calls)
    assert all(call.image.startswith(PNG) for call in fake.calls)
    assert (a.role, a.alt, a.status, b.status) == ("informative", "A red kettle", "ok", "ok")


def test_decorative_answer_has_empty_alt(eval_setup):
    image = images_of(eval_setup)[0]
    result = variants.run_variant("A", image, cached(FakeProvider([answer("decorative", "x")]), eval_setup.tmp))

    assert (result.role, result.alt) == ("decorative", "")


def test_pipeline_classifies_drafts_and_records_guardrail_rejections(eval_setup):
    image = images_of(eval_setup)[1]
    classification = {"role": "informative", "visible_text": "", "reasoning": "adds info"}

    def draft(alt):
        return {
            "role": "informative", "attributes": {"alt": alt}, "visible_text": "",
            "confidence": 0.9, "reasoning": "r",
        }  # fmt: skip

    fake = FakeProvider([classification, draft("Image of a kettle"), draft("A red kettle")])
    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.status, result.role, result.alt) == ("verified", "informative", "A red kettle")
    assert result.rejections == [["guardrail", 'alt must not start with "image of" or "picture of".']]
    assert result.attempts == 2 and result.calls == 3 and result.tokens == 30
    assert "Site alt 1" not in "".join(call.prompt for call in fake.calls)


def test_pipeline_low_confidence_is_held_back_not_answered(eval_setup):
    image = images_of(eval_setup)[1]
    fake = FakeProvider(
        [
            {"role": "informative", "visible_text": "", "reasoning": "r"},
            {"role": "informative", "attributes": {"alt": "A kettle"}, "confidence": 0.3, "reasoning": "r"},
        ]
    )
    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.status, result.gate, result.answered) == ("needs_review", "low_confidence", False)


def test_pipeline_shortcut_for_a_named_link_makes_no_call(eval_setup):
    image = images_of(eval_setup)[1]
    image.context.links = LinkFacts(in_link=True, link_has_own_text=True)
    fake = FakeProvider([])
    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.role, result.alt, result.shortcut, result.calls) == ("decorative", "", True, 0)
    assert fake.calls == []


def pipeline_answers(role, *drafts):
    classification = {"role": role, "visible_text": "", "reasoning": "r"}
    return FakeProvider(
        [classification]
        + [
            {"role": as_role, "attributes": {"alt": alt}, "confidence": 0.9, "reasoning": "r"}
            for as_role, alt in drafts
        ]
    )


def test_draft_cannot_change_the_role_classify_chose(eval_setup):
    image = images_of(eval_setup)[1]
    fake = pipeline_answers("informative", ("decorative", ""), ("decorative", "A red kettle"))

    result = variants.run_variant("C2", image, cached(fake, eval_setup.tmp))

    assert (result.variant, result.role, result.alt) == ("C2", "informative", "A red kettle")
    assert result.status == "verified" and "non-empty" in result.rejections[0][1]
    assert "already decided" in fake.calls[1].prompt


def test_draft_cannot_give_a_decorative_image_a_text(eval_setup):
    image = images_of(eval_setup)[1]
    fake = pipeline_answers("decorative", ("informative", "A red kettle"))

    result = variants.run_variant("C2", image, cached(fake, eval_setup.tmp))

    assert (result.role, result.alt, result.status) == ("decorative", "", "verified")


def test_a_long_text_is_sent_back_once_to_be_shortened_even_on_the_last_attempt(eval_setup):
    image = images_of(eval_setup)[1]
    long = "A red kettle " * 12
    bad = ("informative", "Image of a kettle")
    fake = pipeline_answers("informative", bad, ("informative", ""), ("informative", long), ("informative", "A kettle"))

    result = variants.run_variant("C2", image, cached(fake, eval_setup.tmp))

    assert (result.status, result.alt, result.attempts) == ("verified", "A kettle", 4)
    assert "Shorten this text" in fake.calls[-1].prompt and long.strip() in fake.calls[-1].prompt


def test_a_text_still_too_long_after_shortening_fails(eval_setup):
    image = images_of(eval_setup)[1]
    fake = pipeline_answers("informative", *[("informative", "x" * n) for n in (130, 131, 132)])

    result = variants.run_variant("C2", image, cached(fake, eval_setup.tmp))

    assert (result.status, result.attempts) == ("failed", 3)


def test_split_is_half_of_each_label_repeatable_and_kept(tmp_path):
    labels = {f"{n:03}": ("complex" if n < 15 else "informative") for n in range(41)}

    sides = split.freeze_split(tmp_path, labels, "Roshni")

    assert sides == split.make_split(labels)
    assert sorted(sides["dev"] + sides["test"]) == sorted(labels)
    assert abs(len(sides["dev"]) - len(sides["test"])) <= 1
    for label in ("complex", "informative"):
        dev, test = (sum(labels[i] == label for i in sides[s]) for s in split.SPLITS)
        assert abs(dev - test) <= 1
    assert split.freeze_split(tmp_path, {}, "Roshni") == sides


def test_comparison_covers_every_variant_on_each_side(eval_setup):
    images = images_of(eval_setup)
    run_path = eval_setup.root / "runs" / "r"
    for image in images:
        for variant in ("A", "B", "C", "C2", "C3"):
            status = "needs_review" if variant == "C" else "ok"
            ResultStore(run_path).save(variants.Result(variant, image.id, image.label, "alt", status))
    ids = [i.id for i in images]

    report = build_comparison(images, run_path, {"dev": ids[:3], "test": ids[3:]})

    everything = next(t for t in report.tables if t.title == "DEV, all images")
    assert [row[1:] for row in everything.rows] == [
        [3, "100.0%", 0], [3, "100.0%", 0], [3, "0.0%", 3], [3, "100.0%", 0], [3, "100.0%", 0]
    ]  # fmt: skip


# --- calls are kept, runs resume -------------------------------------------------


def test_a_repeated_call_is_answered_from_disk(tmp_path):
    fake = FakeProvider([answer()])
    provider = cached(fake, tmp_path)

    first = provider.generate("p", variants.EvalAnswer, PNG)
    second = provider.generate("p", variants.EvalAnswer, PNG)
    other_image = cached(FakeProvider([answer()]), tmp_path)
    other_image.model = "another:model"
    other_image.generate("p", variants.EvalAnswer, PNG)

    assert first.data == second.data and len(fake.calls) == 1
    assert [c.cached for c in provider.log] == [False, True]
    assert other_image.log[0].cached is False


def test_run_stops_on_quota_and_continues_without_repeating_work(eval_setup):
    images = images_of(eval_setup)[:2]
    store = ResultStore(eval_setup.tmp / "run")
    first_fake = FakeProvider([answer(), answer(), LLMQuotaExhausted("Quota used up.")])

    first = runner.run(images, cached(first_fake, eval_setup.tmp), store, ("A", "B"), log=lambda _: None)

    assert first.ran == 2 and "Quota used up." in first.stopped
    assert store.load("A", images[0].id) and not store.load("A", images[1].id)

    second_fake = FakeProvider([answer(), answer()])
    second = runner.run(images, cached(second_fake, eval_setup.tmp), store, ("A", "B"), log=lambda _: None)

    assert (second.ran, second.already_done, second.stopped) == (2, 2, "")
    assert len(second_fake.calls) == 2


def test_cut_off_pipeline_resumes_from_its_cached_calls(eval_setup):
    image = images_of(eval_setup)[1]
    classification = {"role": "informative", "visible_text": "", "reasoning": "r"}
    draft = {"role": "informative", "attributes": {"alt": "A kettle"}, "confidence": 0.9, "reasoning": "r"}
    store = ResultStore(eval_setup.tmp / "run")

    cut = FakeProvider([classification, LLMQuotaExhausted("Quota.")])
    runner.run([image], cached(cut, eval_setup.tmp), store, ("C",), log=lambda _: None)
    assert store.load("C", image.id) is None

    rest = FakeProvider([draft])
    runner.run([image], cached(rest, eval_setup.tmp), store, ("C",), log=lambda _: None)

    assert len(rest.calls) == 1 and store.load("C", image.id).status == "verified"


def test_failed_results_are_kept_but_retried_on_request(eval_setup):
    image = images_of(eval_setup)[1]
    store = ResultStore(eval_setup.tmp / "run")
    bad = FakeProvider([{"role": "nonsense", "alt": ""}])
    runner.run([image], cached(bad, eval_setup.tmp), store, ("A",), log=lambda _: None)
    assert store.load("A", image.id).status == "failed"

    skipped = FakeProvider([answer()])
    runner.run([image], cached(skipped, eval_setup.tmp), store, ("A",), log=lambda _: None)
    assert skipped.calls == []

    runner.run([image], cached(skipped, eval_setup.tmp), store, ("A",), retry_failed=True, log=lambda _: None)
    assert store.load("A", image.id).status == "ok"


def test_rating_images_run_first(eval_setup):
    images = images_of(eval_setup)

    assert [i.id for i in runner.ordered(images, [images[3].id, images[1].id])][:2] == [images[3].id, images[1].id]


def test_temperature_reaches_both_providers():
    seen = {}

    class Models:
        def generate_content(self, model, contents, config):
            seen["temperature"] = config.temperature
            return SimpleNamespace(text='{"role": "decorative", "alt": ""}', usage_metadata=None)

    GeminiProvider("k", "m", client=SimpleNamespace(models=Models()), temperature=0).generate(
        "p", variants.EvalAnswer
    )
    assert seen["temperature"] == 0

    bodies = []

    def handle(request):
        bodies.append(json.loads(request.content))
        content = '{"role": "decorative", "alt": ""}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    GroqProvider("k", "m", client=client, temperature=0).generate("p", variants.EvalAnswer)
    assert bodies[0]["temperature"] == 0


# --- metrics ---------------------------------------------------------------------


def fake_image(image_id, label):
    return SimpleNamespace(id=image_id, label=label)


def result(role, status="ok", **fields):
    return variants.Result("A", "x", role, "", status, **fields)


def test_scores_on_a_small_example():
    images = [fake_image(str(n), label) for n, label in enumerate(
        ["decorative", "decorative", "informative", "functional"]
    )]
    results = {
        "0": result("decorative", tokens=10, seconds=2, calls=1),
        "1": result("informative", tokens=10, seconds=4, calls=1),
        "2": result("decorative", tokens=10, seconds=3, calls=1),
        # Held back, so it counts as wrong and as unanswered.
        "3": result("functional", status="needs_review", tokens=20, seconds=1, calls=2,
                    rejections=[["guardrail", "x"]]),
    }  # fmt: skip

    s = metrics.score(images, results)

    assert (s.n, s.answered, s.accuracy) == (4, 3, 0.25)
    assert s.accuracy_answered == pytest.approx(1 / 3)
    assert (s.decorative_precision, s.decorative_recall) == (0.5, 0.5)
    assert s.confusion[("functional", "none")] == 1
    assert (s.tokens, s.seconds_per_image, s.calls_per_image) == (50, 2.5, 1.25)
    assert s.rejections == {"guardrail": 1}
    # decorative F1 .5, informative 0, functional 0
    assert s.macro_f1 == pytest.approx(1 / 6)


# --- rating set, blind page, report ----------------------------------------------


def test_rating_set_is_non_decorative_and_repeatable():
    labels = {f"{n:02}": ("decorative" if n % 3 == 0 else "informative") for n in range(40)}

    first = rate.select_rating_set(labels, count=10)

    assert first == rate.select_rating_set(dict(reversed(labels.items())), count=10)
    assert len(set(first)) == 10 and all(labels[i] != "decorative" for i in first)
    assert len(rate.select_rating_set(labels)) == 26  # fewer than 60 exist


@pytest.fixture
def rating_client(client, tmp_path, eval_setup):
    # data_dir is tmp_path, so the fixture's gold folder (tmp/gold) is where the app looks.
    settings = Settings(_env_file=None, data_dir=str(tmp_path), llm_provider="gemini")
    app.dependency_overrides[get_settings] = lambda: settings
    root = tmp_path / "eval"
    labels = {i.id: i.label for i in images_of(eval_setup)}
    rate.freeze_rating_set(root, labels, "Roshni")
    run = root / "runs" / model_id(settings).replace(":", "_")
    return SimpleNamespace(http=client, root=root, run=run, ids=rate.read_rating_set(root), settings=settings)


def fill(setup, image_id, alts):
    store = ResultStore(setup.run)
    for variant, alt in alts.items():
        store.save(variants.Result(variant, image_id, "informative", alt, "ok"))


def test_page_says_to_make_the_rating_set_first(client, tmp_path):
    settings = Settings(_env_file=None, data_dir=str(tmp_path))
    app.dependency_overrides[get_settings] = lambda: settings

    assert client.get("/eval/next", params={"rater": "R"}).status_code == 409


def test_rating_page_is_blind_and_waits_for_all_three_answers(rating_client):
    first = rating_client.ids[0]
    fill(rating_client, first, {"A": "alpha text", "B": "bravo text"})

    body = rating_client.http.get("/eval/next", params={"rater": "R"}).json()
    assert (body["item"], body["waiting"], body["total"]) == (None, len(rating_client.ids), len(rating_client.ids))

    fill(rating_client, first, {"A": "alpha text", "B": "bravo text", "C": "charlie text"})
    body = rating_client.http.get("/eval/next", params={"rater": "R"}).json()
    item = body["item"]

    assert item["image_id"] == first
    assert {t["slot"] for t in item["texts"]} == {0, 1, 2}
    assert sorted(t["text"] for t in item["texts"]) == ["alpha text", "bravo text", "charlie text"]
    assert all(set(t) == {"slot", "text"} for t in item["texts"])
    shown = json.dumps(body).lower()
    assert "site alt" not in shown and "variant" not in shown and '"a"' not in shown
    assert body["item"] == rating_client.http.get("/eval/next", params={"rater": "R"}).json()["item"]


def test_rating_is_saved_unblinded_and_not_repeatable(rating_client):
    first = rating_client.ids[0]
    fill(rating_client, first, {"A": "alpha text", "B": "bravo text", "C": "charlie text"})
    item = rating_client.http.get("/eval/next", params={"rater": "R"}).json()["item"]
    by_text = {t["text"]: t["slot"] for t in item["texts"]}
    marks = {"alpha text": (5, 4, False), "bravo text": (3, 3, False), "charlie text": (1, 2, True)}
    ratings = [
        {"slot": by_text[text], "accuracy": a, "usefulness": u, "made_up": m}
        for text, (a, u, m) in marks.items()
    ]

    reply = rating_client.http.post("/eval/ratings", json={"rater": "R", "image_id": first, "ratings": ratings})
    again = rating_client.http.post("/eval/ratings", json={"rater": "R", "image_id": first, "ratings": ratings})

    assert reply.status_code == 200 and reply.json()["done"] == 1
    assert again.status_code == 409
    summary = rate.summarise_ratings(rating_client.root / "ratings.jsonl", rating_client.run.name)
    assert summary["A"] == {"n": 1, "accuracy": 5, "usefulness": 4, "made_up": 0}
    assert summary["C"]["made_up"] == 1 and summary["B"]["accuracy"] == 3


def test_rating_needs_all_three_slots(rating_client):
    first = rating_client.ids[0]
    fill(rating_client, first, {"A": "a", "B": "b", "C": "c"})
    one = [{"slot": 0, "accuracy": 3, "usefulness": 3, "made_up": False}]

    reply = rating_client.http.post("/eval/ratings", json={"rater": "R", "image_id": first, "ratings": one})

    assert reply.status_code == 409


def test_report_unblinds_ratings_and_shows_metrics_with_and_without_converted(rating_client, eval_setup):
    images = images_of(eval_setup)
    images[0].image_source = "file"
    store = ResultStore(rating_client.run)
    for image in images:
        for variant in "ABC":
            role = image.label if variant == "C" else "informative"
            store.save(variants.Result(variant, image.id, role, "alt", "ok", tokens=10, seconds=1, calls=1))
    rating_client.run.mkdir(parents=True, exist_ok=True)
    (rating_client.run / "images.json").write_text(
        json.dumps({i.id: {"source": "converted" if n == 1 else "file", "format": "svg" if n == 1 else "png"}
                    for n, i in enumerate(images)})
    )
    fill(rating_client, rating_client.ids[0], {"A": "a", "B": "b", "C": "c"})
    item = rating_client.http.get("/eval/next", params={"rater": "R"}).json()["item"]
    rating_client.http.post(
        "/eval/ratings",
        json={"rater": "R", "image_id": item["image_id"],
              "ratings": [{"slot": t["slot"], "accuracy": 4, "usefulness": 5, "made_up": False} for t in item["texts"]]},
    )

    report = build_report(images, rating_client.run, rating_client.root, "m", "Roshni")
    text, markdown = report.text(), report.markdown()

    assert "Headline: role metrics, images judged by content" in text
    assert "without converted images" in text and "converted images only" in text
    assert "A  image only" in text
    c_row = next(t for t in report.tables if t.title.startswith("Headline")).rows[2]
    assert c_row[3] == "100.0%"
    ratings = next(t for t in report.tables if t.title.startswith("Human ratings"))
    assert ratings.rows[0][2:] == ["4.00", "5.00", "0.0%"]
    assert "| Variant |" in markdown


# --- the link rule in B and C ----------------------------------------------------

CLASSIFY_INFORMATIVE = {"role": "informative", "visible_text": "", "reasoning": "adds info"}


def draft_answer(role, alt, confidence=0.9):
    return {"role": role, "attributes": {"alt": alt}, "visible_text": "",
            "confidence": confidence, "reasoning": "r"}  # fmt: skip


def with_links(eval_setup, **facts):
    image = images_of(eval_setup)[1]
    image.context.links = LinkFacts(**facts)
    return image


def test_link_with_its_own_text_makes_c_decorative_without_a_model_call(eval_setup):
    image = with_links(eval_setup, in_link=True, link_has_own_text=True)
    fake = FakeProvider([])

    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.role, result.alt, result.shortcut, result.calls) == ("decorative", "", True, 0)


def test_lone_image_in_a_link_is_functional_and_is_never_classified(eval_setup):
    image = with_links(eval_setup, in_link=True)
    fake = FakeProvider([draft_answer("informative", "A kettle"), draft_answer("functional", "Open the shop")])

    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.role, result.alt, result.status) == ("functional", "Open the shop", "verified")
    assert [call.schema.__name__ for call in fake.calls] == ["FixDraft", "FixDraft"]
    assert result.rejections == [["link_rule", "The image is all there is to its link, so its role is functional."]]
    assert "the role is functional" in fake.calls[0].prompt


def test_a_link_only_to_the_image_is_ignored_and_judged_by_content(eval_setup):
    image = with_links(eval_setup, in_link=True, link_has_own_text=True, link_to_self=True)
    fake = FakeProvider([CLASSIFY_INFORMATIVE, draft_answer("informative", "A red kettle")])

    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.role, result.shortcut, result.calls) == ("informative", False, 2)
    assert "The link is ignored" in fake.calls[0].prompt


@pytest.mark.parametrize("facts", [{}, {"in_link": True, "link_to_self": True}])
def test_functional_is_refused_where_no_link_makes_it_so(eval_setup, facts):
    image = with_links(eval_setup, **facts)
    functional = {"role": "functional", "visible_text": "", "reasoning": "r"}
    fake = FakeProvider([functional, CLASSIFY_INFORMATIVE, draft_answer("informative", "A kettle")])

    result = variants.run_variant("C", image, cached(fake, eval_setup.tmp))

    assert (result.role, result.status) == ("informative", "verified")
    assert result.rejections[0][0] == "link_rule"
    assert "was rejected: The role is not functional" in fake.calls[1].prompt


def test_b_is_told_the_link_facts_and_a_is_not(eval_setup):
    image = with_links(eval_setup, in_link=True)
    fake = FakeProvider([answer("functional", "Open the shop"), answer()])
    provider = cached(fake, eval_setup.tmp)

    variants.run_variant("B", image, provider)
    variants.run_variant("A", image, provider)

    b_prompt, a_prompt = (call.prompt for call in fake.calls)
    assert "the link has text or a name of its own besides the image: no" in b_prompt
    assert "the role is functional" in b_prompt
    assert "Link facts" not in a_prompt


def test_report_counts_agreement_with_the_link_rule(eval_setup):
    from app.evaluation.report import link_rule_table

    images = images_of(eval_setup)[:2]
    images[0].links = LinkFacts(in_link=True, link_has_own_text=True)  # decorative
    images[1].links = LinkFacts()  # settles nothing
    results = {
        v: {i.id: variants.Result(v, i.id, "decorative", "", "ok") for i in images} for v in "ABC"
    }

    table = link_rule_table(images, results)

    assert table.headers[1] == "Match (of 1)"
    assert [row[1] for row in table.rows] == [1, 1, 1, 1]  # labels, A, B, C: image 0 is decorative
    assert "1 of 2 images" in table.note


def test_rating_set_can_be_made_again_until_someone_has_rated(tmp_path):
    root = tmp_path / "eval"
    old = {f"{n:02}": "informative" for n in range(5)}
    first = rate.freeze_rating_set(root, old, "Roshni")
    changed = {**old, **{k: "decorative" for k in first}}

    assert rate.freeze_rating_set(root, changed, "Roshni") == first  # frozen
    assert rate.freeze_rating_set(root, changed, "Roshni", refresh=True) == []  # all decorative now

    (root / "ratings.jsonl").write_text('{"x": 1}\n')
    with pytest.raises(rate.RatingError, match="can no longer be changed"):
        rate.freeze_rating_set(root, old, "Roshni", refresh=True)


def test_headline_uses_only_images_judged_by_content(eval_setup):
    images = images_of(eval_setup)
    images[0].links = LinkFacts(in_link=True, link_has_own_text=True)  # decorative: settled
    images[1].links = LinkFacts(in_link=True)  # functional: settled
    store = ResultStore(eval_setup.tmp / "run")
    for image in images:
        for variant in "ABC":
            # Right on every settled image, wrong on every other one.
            role = image.links.decided_role or "complex"
            store.save(variants.Result(variant, image.id, role, "alt", "ok"))
    root = eval_setup.tmp / "eval"
    root.mkdir(exist_ok=True)

    report = build_report(images, eval_setup.tmp / "run", root, "m", "Roshni")
    by_title = {t.title: t for t in report.tables}

    headline = by_title["Headline: role metrics, images judged by content"]
    settled = by_title["Settled by the link rule (not a headline number)"]
    content_images = len(images) - 2
    assert [row[1] for row in headline.rows] == [content_images] * 3
    assert [row[1] for row in settled.rows] == [2] * 3
    # Wrong on every content image except those labelled complex.
    complex_images = sum(i.label == "complex" for i in images[2:])
    assert headline.rows[0][3] == f"{complex_images / content_images * 100:.1f}%"
    assert settled.rows[0][3] == "50.0%"  # labelled decorative/informative against the rule
    assert f"the {content_images} finished images judged by content" in report.text()


def test_after_recheck_applies_the_pass_refreshes_the_rating_set_and_runs(eval_setup, monkeypatch):
    import sys

    from app.evaluation import __main__ as cli

    ids = eval_setup.ids
    store = GoldStore(eval_setup.gold)
    store.create_recheck("Roshni-recheck", "Roshni", [ids[2]], ("decorative", "informative", "text-image", "complex"))
    settings = Settings(_env_file=None, data_dir=str(eval_setup.tmp))
    provider = FakeProvider(lambda call: answer())
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "build_provider", lambda *_: provider)

    argv = ["evaluation", "after-recheck", "--variants", "A", "--limit", "2"]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit, match="has labelled 0 of 1"):
        cli.main()  # not finished: nothing is changed and nothing is run
    assert provider.calls == []

    store.label(ids[2], "Roshni-recheck", "text-image")
    cli.main()

    assert store.current()["Roshni"][ids[2]]["label"] == "text-image"
    chosen = json.loads((eval_setup.root / "rating_set.json").read_text())["image_ids"]
    assert ids[2] in chosen  # no longer decorative-or-functional: eligible, and the set was remade
    assert len(provider.calls) == 2  # the limit
