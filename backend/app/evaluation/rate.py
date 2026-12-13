"""Blind rating of alt texts, and the files that keep it blind.

The rating set is fixed once, from your labels alone: 60 non-decorative images, random
with seed 42. A rater sees an image, its context and the three alt texts in a random
order, with no variant names. The order is made and kept on the server, and the mapping
from slot to variant is written with each rating, so only the report can unblind.
"""

import json
import random
import threading
from collections import defaultdict
from pathlib import Path

from app.evaluation import RATING_COUNT, SEED, VARIANTS
from app.evaluation.runner import ResultStore
from app.gold.collect import append_jsonl, now, read_jsonl

_lock = threading.Lock()
SCALE = range(1, 6)


class RatingError(Exception):
    pass


def select_rating_set(labels: dict[str, str], seed: int = SEED, count: int = RATING_COUNT) -> list[str]:
    eligible = sorted(i for i, label in labels.items() if label != "decorative")
    return random.Random(seed).sample(eligible, min(count, len(eligible)))


def rating_set_path(root: Path) -> Path:
    return root / "rating_set.json"


def freeze_rating_set(
    root: Path, labels: dict[str, str], labeller: str, refresh: bool = False
) -> list[str]:
    """Made once and never again, so later label changes cannot move the set.

    refresh makes it again from the current labels, but not once anyone has rated."""
    path = rating_set_path(root)
    if refresh and read_jsonl(root / "ratings.jsonl"):
        raise RatingError("Ratings exist for the current set; it can no longer be changed.")
    if path.is_file() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))["image_ids"]
    ids = select_rating_set(labels)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"seed": SEED, "labeller": labeller, "created_at": now(), "image_ids": ids}, indent=2
        ),
        encoding="utf-8",
    )
    return ids


def read_rating_set(root: Path) -> list[str] | None:
    path = rating_set_path(root)
    return json.loads(path.read_text(encoding="utf-8"))["image_ids"] if path.is_file() else None


def slot_order(image_id: str, rater: str) -> list[str]:
    """The variants in the order this rater sees them. Stable between visits."""
    order = list(VARIANTS)
    random.Random(f"rate:{SEED}:{image_id}:{rater}").shuffle(order)
    return order


class RatingStore:
    def __init__(self, root: Path, run: Path):
        self.path = root / "ratings.jsonl"
        self.results = ResultStore(run)
        self.run_name = run.name
        self.ids = read_rating_set(root)

    def rated(self, rater: str) -> set[str]:
        return {r["image_id"] for r in read_jsonl(self.path) if r["rater"] == rater}

    def texts(self, image_id: str) -> dict[str, str | None] | None:
        """variant -> alt text (None for no text), or None until all three have run."""
        found = {}
        for variant in VARIANTS:
            result = self.results.load(variant, image_id)
            if result is None:
                return None
            found[variant] = result.alt or None
        return found

    def progress(self, rater: str) -> dict:
        assert self.ids is not None
        rated = self.rated(rater)
        pending = [i for i in self.ids if i not in rated]
        ready = [i for i in pending if self.texts(i)]
        return {
            "done": len(self.ids) - len(pending),
            "total": len(self.ids),
            "waiting": len(pending) - len(ready),
            "image_id": ready[0] if ready else None,
        }

    def view(self, image_id: str, rater: str) -> list[dict]:
        """What the rater sees: slots and texts, nothing that names a variant."""
        texts = self.texts(image_id)
        assert texts is not None
        return [
            {"slot": slot, "text": texts[variant]}
            for slot, variant in enumerate(slot_order(image_id, rater))
        ]

    def rate(self, image_id: str, rater: str, ratings: list[dict]) -> None:
        if self.ids is None or image_id not in self.ids or self.texts(image_id) is None:
            raise RatingError(f"{image_id} is not ready to be rated.")
        by_slot = {r["slot"]: r for r in ratings}
        if len(ratings) != len(VARIANTS) or set(by_slot) != set(range(len(VARIANTS))):
            raise RatingError("Rate each of the three texts once.")
        for given in ratings:
            if given["accuracy"] not in SCALE or given["usefulness"] not in SCALE:
                raise RatingError("Accuracy and usefulness are rated from 1 to 5.")
        with _lock:
            if image_id in self.rated(rater):
                raise RatingError(f"{rater} has already rated {image_id}.")
            order = slot_order(image_id, rater)
            append_jsonl(
                self.path,
                {
                    "image_id": image_id,
                    "rater": rater,
                    "run": self.run_name,
                    "at": now(),
                    "ratings": {
                        variant: {
                            "accuracy": by_slot[slot]["accuracy"],
                            "usefulness": by_slot[slot]["usefulness"],
                            "made_up": bool(by_slot[slot]["made_up"]),
                        }
                        for slot, variant in enumerate(order)
                    },
                },
            )


def rated_image_ids(path: Path, run_name: str, allowed: set[str] | None = None) -> set[str]:
    """Images with at least one blind rating in this run (only the rating set's, if given)."""
    return {
        e["image_id"]
        for e in read_jsonl(path)
        if e["run"] == run_name and (allowed is None or e["image_id"] in allowed)
    }


def summarise_ratings(path: Path, run_name: str, allowed: set[str] | None = None) -> dict[str, dict]:
    """variant -> n, mean accuracy, mean usefulness, share marked as made-up.

    Only images that were actually rated count (and, if allowed is given, only those in
    the rating set); an image rated twice by the same rater counts once, the latest."""
    latest: dict[tuple[str, str], dict] = {}
    for entry in read_jsonl(path):
        if entry["run"] == run_name and (allowed is None or entry["image_id"] in allowed):
            latest[(entry["image_id"], entry["rater"])] = entry
    rows: dict[str, list[dict]] = defaultdict(list)
    for entry in latest.values():
        for variant, rating in entry["ratings"].items():
            rows[variant].append(rating)
    return {
        variant: {
            "n": len(found),
            "accuracy": sum(r["accuracy"] for r in found) / len(found),
            "usefulness": sum(r["usefulness"] for r in found) / len(found),
            "made_up": sum(r["made_up"] for r in found) / len(found),
        }
        for variant, found in rows.items()
    }
