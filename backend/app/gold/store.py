"""Labels for the gold dataset, kept as an append-only log in data/gold/labels.jsonl.

Each line is an event: a label (or skip) given by a labeller, or an undo of that
labeller's latest label. Replaying the log gives every labeller's current labels.
"""

import threading
from collections import defaultdict
from pathlib import Path

from app.gold import LABELS, SKIP
from app.gold.collect import append_jsonl, now, read_jsonl

_lock = threading.Lock()


class AlreadyLabelled(Exception):
    pass


class NothingToUndo(Exception):
    pass


class GoldStore:
    def __init__(self, root: Path):
        self.root = root
        self.labels_path = root / "labels.jsonl"

    def candidates(self) -> list[dict]:
        # Ids come from content hashes, so sorting by id mixes the sites together.
        return sorted(read_jsonl(self.root / "index.jsonl"), key=lambda r: r["id"])

    def candidate(self, image_id: str) -> dict | None:
        return next((c for c in self.candidates() if c["id"] == image_id), None)

    def _stacks(self) -> dict[str, list[dict]]:
        stacks: dict[str, list[dict]] = defaultdict(list)
        for event in read_jsonl(self.labels_path):
            stack = stacks[event["labeller"]]
            if event["type"] == "label":
                stack.append(event)
            elif event["type"] == "undo" and stack:
                stack.pop()
        return stacks

    def current(self) -> dict[str, dict[str, dict]]:
        """labeller -> image id -> the label event in force."""
        return {
            labeller: {event["image_id"]: event for event in stack}
            for labeller, stack in self._stacks().items()
        }

    def progress(self, labeller: str) -> dict:
        candidates = self.candidates()
        mine = self.current().get(labeller, {})
        pending = [c for c in candidates if c["id"] not in mine]
        return {
            "candidate": pending[0] if pending else None,
            "done": len(candidates) - len(pending),
            "total": len(candidates),
        }

    def label(self, image_id: str, labeller: str, label: str) -> None:
        assert label in (*LABELS, SKIP)
        with _lock:
            if image_id in self.current().get(labeller, {}):
                raise AlreadyLabelled(f"{labeller} has already labelled {image_id}.")
            append_jsonl(
                self.labels_path,
                {
                    "type": "label",
                    "image_id": image_id,
                    "labeller": labeller,
                    "label": label,
                    "at": now(),
                },
            )

    def undo(self, labeller: str) -> str:
        """Takes back the labeller's latest label; returns that image's id."""
        with _lock:
            stack = self._stacks().get(labeller)
            if not stack:
                raise NothingToUndo(f"{labeller} has nothing to undo.")
            image_id = stack[-1]["image_id"]
            append_jsonl(
                self.labels_path,
                {"type": "undo", "image_id": image_id, "labeller": labeller, "at": now()},
            )
            return image_id
