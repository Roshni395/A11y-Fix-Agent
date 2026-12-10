"""Runs the variants over the evaluation set, one call at a time, and keeps every result.

A result file exists for each (variant, image) that finished. Running again skips them,
and the call cache replays the model calls of one that was cut off. When the daily quota
runs out the run stops cleanly; the next run carries on.
"""

import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from app.evaluation import VARIANTS
from app.evaluation.calls import CachingProvider
from app.evaluation.inputs import EvalImage
from app.evaluation.variants import Result, run_variant
from app.llm.base import LLMUnavailableError


class ResultStore:
    def __init__(self, root: Path):
        self.root = root / "results"

    def path(self, variant: str, image_id: str) -> Path:
        return self.root / variant / f"{image_id}.json"

    def load(self, variant: str, image_id: str) -> Result | None:
        path = self.path(variant, image_id)
        return Result(**json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else None

    def save(self, result: Result) -> None:
        path = self.path(result.variant, result.image_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(result), ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)

    def all(self, variant: str) -> dict[str, Result]:
        folder = self.root / variant
        if not folder.is_dir():
            return {}
        return {
            p.stem: Result(**json.loads(p.read_text(encoding="utf-8")))
            for p in sorted(folder.glob("*.json"))
        }


@dataclass
class RunSummary:
    ran: int = 0
    already_done: int = 0
    no_image: int = 0
    total: int = 0
    stopped: str = ""


def ordered(images: list[EvalImage], first: list[str]) -> list[EvalImage]:
    """The images to rate come first, so a run that stops early can still be rated."""
    rank = {image_id: i for i, image_id in enumerate(first)}
    return sorted(images, key=lambda image: (rank.get(image.id, len(rank)), image.id))


def run(
    images: list[EvalImage],
    provider: CachingProvider,
    store: ResultStore,
    variants: tuple[str, ...] = VARIANTS,
    retry_failed: bool = False,
    limit: int | None = None,
    log: Callable[[str], None] = print,
) -> RunSummary:
    """limit is the most new model-calling results to make in this run."""
    summary = RunSummary(total=len(images) * len(variants))
    for image in images:
        for variant in variants:
            existing = store.load(variant, image.id)
            if existing and not (retry_failed and existing.status == "failed"):
                summary.already_done += 1
                continue
            if image.context.image is None:
                summary.no_image += 1
                continue
            if limit is not None and summary.ran >= limit:
                summary.stopped = f"Stopped at the limit of {limit}."
                return summary
            try:
                result = run_variant(variant, image, provider)
            except LLMUnavailableError as error:
                summary.stopped = f"{error} Run again later to continue."
                return summary
            store.save(result)
            summary.ran += 1
            log(
                f"[{summary.already_done + summary.ran}/{summary.total}] {variant} "
                f"{image.id}: {result.role} {result.status} ({result.tokens} tokens)"
            )
    return summary
