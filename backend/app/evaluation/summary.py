"""The report's figures as data, for the dashboard. Aggregates only; nothing is written."""

import json
from pathlib import Path

from app.config import Settings
from app.evaluation import DEFAULT_LABELLER, VARIANTS, eval_dir, model_id, run_dir
from app.evaluation.inputs import EvalImage, load_images
from app.evaluation.metrics import score
from app.evaluation.rate import rating_set_path, read_rating_set, summarise_ratings
from app.evaluation.report import NAMES, rated_count
from app.evaluation.runner import ResultStore
from app.evaluation.split import split_path
from app.gold.collect import gold_dir

ALL_VARIANTS = (*VARIANTS, "C2", "C3")
VARIANT_NAMES = {**NAMES, "C2": "C2 fixed pipeline", "C3": "C3 caption wording"}


def _label(variant: str) -> str:
    return VARIANT_NAMES[variant].removeprefix(variant).strip()


def _side(images: list[EvalImage], results: dict) -> dict:
    """Each variant over the images of this side that it has finished."""
    rows = []
    for variant in ALL_VARIANTS:
        done = [i for i in images if i.id in results[variant]]
        s = score(done, results[variant]) if done else None
        rows.append(
            {
                "id": variant,
                "name": _label(variant),
                "images": len(done),
                "accuracy": s.accuracy if s else None,
                "unanswered": s.n - s.answered if s else None,
                "tokens_per_image": s.tokens / s.n if s else None,
            }
        )
    return {"total": len(images), "variants": rows}


def _test_split(settings: Settings, root: Path, run: Path, labeller: str) -> dict | None:
    path = split_path(root)
    if not path.is_file():
        return None
    wanted = set(json.loads(path.read_text(encoding="utf-8"))["test"])
    images = load_images(gold_dir(settings), root, labeller, with_images=False, only=wanted)
    store = ResultStore(run)
    results = {variant: store.all(variant) for variant in ALL_VARIANTS}
    if not any(i.id in results[v] for v in ALL_VARIANTS for i in images):
        return None
    return {
        "content": _side([i for i in images if i.links.decided_role is None], results),
        "all": _side(images, results),
    }


def _ratings(root: Path, run_name: str) -> dict | None:
    allowed = set(read_rating_set(root) or [])
    summary = summarise_ratings(root / "ratings.jsonl", run_name, allowed)
    if not summary:
        return None
    return {
        "rated": rated_count(root, run_name),
        "set_size": len(allowed),
        "variants": [
            {"id": v, "name": _label(v), **summary[v]} for v in VARIANTS if v in summary
        ],
    }


def build_summary(settings: Settings) -> dict:
    root = eval_dir(settings)
    model = model_id(settings)
    run = run_dir(root, model)
    path = rating_set_path(root)
    labeller = (
        json.loads(path.read_text(encoding="utf-8"))["labeller"]
        if path.is_file()
        else DEFAULT_LABELLER
    )
    return {
        "model": model,
        "labeller": labeller,
        "test": _test_split(settings, root, run, labeller),
        "ratings": _ratings(root, run.name),
    }
