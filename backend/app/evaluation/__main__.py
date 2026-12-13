"""Usage: python -m app.evaluation run [--labeller NAME] [--limit N] [--variants ABC]
                                      [--retry-failed]
       python -m app.evaluation rating-set [--labeller NAME]
       python -m app.evaluation report [--labeller NAME]
       python -m app.evaluation compare [--labeller NAME]
       python -m app.evaluation after-recheck [--pass-name NAME] [--labeller NAME]

run asks the model one call at a time and keeps every answer in data/eval/, so it can
be run again after the daily quota resets. report prints every table and writes
data/eval/report.md.

compare saves the dev and test split (once) and prints role accuracy and unanswered
counts for A, B, C, C2 and C3 on each. To make C3: run --variants C3.

after-recheck is for when the re-check pass is finished: it gives your labels the pass's
new ones, makes the rating set again from the labels, then runs everything (as run does,
stopping cleanly at the daily quota).
"""

import argparse
import json
import re
import sys

from app.config import get_settings
from app.errors import LLMNotConfigured
from app.evaluation import DEFAULT_LABELLER, TEMPERATURE, VARIANTS, eval_dir, model_id, run_dir
from app.evaluation.calls import CachingProvider
from app.evaluation.inputs import gold_labels, load_images
from app.evaluation.rate import RatingError, freeze_rating_set, rating_set_path
from app.evaluation.report import build_comparison, build_report
from app.evaluation.runner import ResultStore, ordered, run
from app.evaluation.split import freeze_split
from app.gold.collect import gold_dir
from app.gold.store import GoldStore, PassError
from app.llm.provider import build_provider


def frozen_labeller(root, given: str | None) -> str:
    path = rating_set_path(root)
    saved = json.loads(path.read_text(encoding="utf-8"))["labeller"] if path.is_file() else None
    if saved and given and saved != given:
        print(f"Note: the rating set was made from {saved}'s labels; keeping that for rating.")
    return given or saved or DEFAULT_LABELLER


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "rating-set", "report", "compare", "after-recheck"])
    parser.add_argument("--labeller", help=f"whose labels are the truth (default {DEFAULT_LABELLER})")
    parser.add_argument("--limit", type=int, help="most new results to make in this run")
    parser.add_argument("--variants", default="".join(VARIANTS))
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--pass-name", help="after-recheck: the pass to apply (default LABELLER-recheck)")
    parser.add_argument("--refresh", action="store_true",
                        help="rating-set: make the set again from the current labels")
    args = parser.parse_args()

    settings = get_settings()
    root, gold = eval_dir(settings), gold_dir(settings)
    model = model_id(settings)
    run_path = run_dir(root, model)
    labeller = frozen_labeller(root, args.labeller)
    if args.refresh and args.command == "rating-set":
        labeller = args.labeller or DEFAULT_LABELLER

    if args.command == "rating-set":
        try:
            ids = freeze_rating_set(root, gold_labels(GoldStore(gold), labeller), labeller, args.refresh)
        except RatingError as error:
            sys.exit(str(error))
        print(f"Rating set: {len(ids)} images, in {rating_set_path(root)}.")
        return

    if args.command == "report":
        images = load_images(gold, root, labeller, with_images=False)
        report = build_report(images, run_path, root, model, labeller)
        print(report.text())
        root.mkdir(parents=True, exist_ok=True)
        (root / "report.md").write_text(report.markdown(), encoding="utf-8")
        print(f"\nSaved {root / 'report.md'}")
        return

    if args.command == "compare":
        images = load_images(gold, root, labeller, with_images=False)
        sides = freeze_split(root, gold_labels(GoldStore(gold), labeller), labeller)
        comparison = build_comparison(images, run_path, sides)
        print(comparison.text())
        (root / "compare.md").write_text(comparison.markdown(), encoding="utf-8")
        print(f"\nSaved {root / 'compare.md'}")
        return

    if args.command == "after-recheck":
        name = args.pass_name or f"{labeller}-recheck"
        try:
            changes = GoldStore(gold).apply_recheck(name, labeller)
        except PassError as error:
            sys.exit(str(error))
        print(f"Applied {name}: {len(changes)} labels given to {labeller}, "
              f"{sum(old != new for _, old, new in changes)} of them changed.")
        try:
            freeze_rating_set(root, gold_labels(GoldStore(gold), labeller), labeller, refresh=True)
            print("Rating set made again from the new labels.")
        except RatingError as error:
            print(f"Rating set kept as it is: {error}")

    variants = tuple(re.findall(r"C[23]|[ABC]", args.variants.upper()))
    try:
        inner = build_provider(settings, TEMPERATURE)
    except LLMNotConfigured as error:
        sys.exit(str(error))
    print("Preparing images (SVG, AVIF and GIF are converted once)...")
    images = load_images(gold, root, labeller)
    rating_ids = freeze_rating_set(root, gold_labels(GoldStore(gold), labeller), labeller)
    images = ordered(images, rating_ids)
    run_path.mkdir(parents=True, exist_ok=True)
    (run_path / "images.json").write_text(
        json.dumps({i.id: {"source": i.image_source, "format": i.image_format} for i in images}),
        encoding="utf-8",
    )
    provider = CachingProvider(inner, root / "calls", model)
    summary = run(images, provider, ResultStore(run_path), variants, args.retry_failed, args.limit)
    print(
        f"\nModel {model}: {summary.ran} new, {summary.already_done} already done, "
        f"{summary.no_image} without a usable image, of {summary.total}."
    )
    if summary.stopped:
        print(summary.stopped)


if __name__ == "__main__":
    main()
