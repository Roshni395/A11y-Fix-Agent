"""Dev and test halves of the labelled images, stratified by label, made once and saved.

Debug on dev only. Test is for reporting.
"""

import json
import random
from collections import defaultdict
from pathlib import Path

from app.evaluation import SEED
from app.gold.collect import now

SPLITS = ("dev", "test")


def make_split(labels: dict[str, str], seed: int = SEED) -> dict[str, list[str]]:
    """Half of each label (within one) to each side, and the sides within one in size."""
    groups: dict[str, list[str]] = defaultdict(list)
    for image_id, label in sorted(labels.items()):
        groups[label].append(image_id)
    rng = random.Random(seed)
    order = []
    for label in sorted(groups):
        rng.shuffle(groups[label])
        order += groups[label]
    return {name: sorted(order[n::2]) for n, name in enumerate(SPLITS)}


def split_path(root: Path) -> Path:
    return root / "split.json"


def freeze_split(root: Path, labels: dict[str, str], labeller: str) -> dict[str, list[str]]:
    """The saved split, made from the labels the first time."""
    path = split_path(root)
    if path.is_file():
        saved = json.loads(path.read_text(encoding="utf-8"))
        return {name: saved[name] for name in SPLITS}
    sides = make_split(labels)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"seed": SEED, "labeller": labeller, "created_at": now(), **sides}, indent=2),
        encoding="utf-8",
    )
    return sides
