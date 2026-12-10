"""Labels for the gold dataset, kept as an append-only log in data/gold/labels.jsonl.

Each line is an event: a label (or skip) given by a labeller, or an undo of that
labeller's latest label. Replaying the log gives every labeller's current labels.
"""

import json
import random
import re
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


class PassError(Exception):
    pass


# A pass name becomes a file name.
PASS_NAME = re.compile(r"^[\w-]{1,40}$")


class GoldStore:
    def __init__(self, root: Path):
        self.root = root
        self.labels_path = root / "labels.jsonl"

    def candidates(self) -> list[dict]:
        # Ids come from content hashes, so sorting by id mixes the sites together.
        return sorted(read_jsonl(self.root / "index.jsonl"), key=lambda r: r["id"])

    def candidate(self, image_id: str) -> dict | None:
        return next((c for c in self.candidates() if c["id"] == image_id), None)

    def pass_path(self, labeller: str) -> Path | None:
        return self.root / "passes" / f"{labeller}.json" if PASS_NAME.match(labeller) else None

    def queue(self, labeller: str) -> list[dict]:
        """What this labeller labels, in order: a pass's own list if one was made for
        that name, otherwise every candidate."""
        path = self.pass_path(labeller)
        if path is None or not path.is_file():
            return self.candidates()
        by_id = {c["id"]: c for c in self.candidates()}
        ids = json.loads(path.read_text(encoding="utf-8"))["image_ids"]
        return [by_id[image_id] for image_id in ids if image_id in by_id]

    def create_pass(self, name: str, source: str, count: int, seed: int) -> list[str]:
        """A repeat pass over count images that source labelled, in a new random order.

        The repeat labeller never sees the first labels: each labeller only ever
        sees their own.
        """
        path = self.pass_path(name)
        if path is None or name == source:
            raise PassError(f"Choose a pass name other than {source!r}: letters, digits, - or _.")
        if path.is_file():
            raise PassError(f"Pass {name!r} already exists; delete {path} to make it again.")
        if self.current().get(name):
            raise PassError(f"{name!r} has already labelled images under that name.")
        labelled = sorted(
            image_id
            for image_id, event in self.current().get(source, {}).items()
            if event["label"] != "skip"
        )
        if len(labelled) < count:
            raise PassError(f"{source} has labelled {len(labelled)} images; {count} are needed.")
        ids = random.Random(seed).sample(labelled, count)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"name": name, "source": source, "seed": seed, "created_at": now(), "image_ids": ids},
                indent=2,
            ),
            encoding="utf-8",
        )
        return ids

    def roles(self, labeller: str) -> tuple[str, ...]:
        """The roles this labeller may give: a pass can offer fewer than all five."""
        path = self.pass_path(labeller)
        if path is not None and path.is_file():
            return tuple(json.loads(path.read_text(encoding="utf-8")).get("roles", LABELS))
        return LABELS

    def create_recheck(
        self, name: str, source: str, image_ids: list[str],
        roles: tuple[str, ...] = LABELS, replace: bool = False,
    ) -> None:
        """A pass over chosen images, for looking at them again. Like any pass, it
        keeps its own labels; apply_recheck copies them over the source's.

        replace makes an existing pass again, but only before anything is labelled in it."""
        path = self.pass_path(name)
        if path is None or name == source:
            raise PassError(f"Choose a pass name other than {source!r}: letters, digits, - or _.")
        if path.is_file() and not replace:
            raise PassError(f"Pass {name!r} already exists; delete {path} to make it again.")
        if self.current().get(name):
            raise PassError(f"{name!r} has already labelled images under that name.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"name": name, "source": source, "kind": "recheck", "created_at": now(),
                 "roles": list(roles), "image_ids": image_ids},
                indent=2,
            ),
            encoding="utf-8",
        )

    def apply_recheck(self, name: str, into: str) -> list[tuple[str, str, str]]:
        """Gives `into` the labels made in the recheck pass `name`, for those images.

        The old labels stay in the log: each new line says what it replaced. Returns
        (image id, old label, new label). Refused until every image has been relabelled.
        """
        path = self.pass_path(name)
        if path is None or not path.is_file():
            raise PassError(f"No pass named {name!r}.")
        ids = json.loads(path.read_text(encoding="utf-8"))["image_ids"]
        with _lock:
            current = self.current()
            new, old = current.get(name, {}), current.get(into, {})
            missing = [i for i in ids if i not in new]
            if missing:
                raise PassError(f"{name} has labelled {len(ids) - len(missing)} of {len(ids)}; finish first.")
            changes = []
            for image_id in ids:
                before, after = old.get(image_id), new[image_id]["label"]
                if before is None:
                    raise PassError(f"{into} has no label for {image_id} to replace.")
                if before.get("recheck") == name:
                    continue  # already applied
                append_jsonl(
                    self.labels_path,
                    {"type": "label", "image_id": image_id, "labeller": into, "label": after,
                     "at": now(), "replaces": before["label"], "recheck": name},
                )
                changes.append((image_id, before["label"], after))
            return changes

    def auto_label(self, labeller: str, answers: dict[str, str], source: str) -> list[tuple[str, str, str]]:
        """Sets labels from a rule. Each new line says what it replaced and where it came
        from, and the old labels stay in the log. A skip is left alone, and so is a label
        that already agrees. Returns (image id, old label, new label)."""
        changes = []
        with _lock:
            mine = self.current().get(labeller, {})
            for image_id, new in sorted(answers.items()):
                before = mine.get(image_id)
                if before is None or before["label"] in (SKIP, new):
                    continue
                append_jsonl(
                    self.labels_path,
                    {"type": "label", "image_id": image_id, "labeller": labeller, "label": new,
                     "at": now(), "replaces": before["label"], "source": source},
                )
                changes.append((image_id, before["label"], new))
        return changes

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
        candidates = self.queue(labeller)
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

    def import_labels(self, labeller: str, labels: list[dict]) -> None:
        """Adds labels given elsewhere, such as on an exported page, in their order.
        Refused if the name already has labels, so an import is never merged."""
        for item in labels:
            assert item["label"] in (*LABELS, SKIP)
        with _lock:
            if self.current().get(labeller):
                raise AlreadyLabelled(f"{labeller!r} already has labels; choose another name.")
            for item in labels:
                append_jsonl(
                    self.labels_path,
                    {
                        "type": "label",
                        "image_id": item["image_id"],
                        "labeller": labeller,
                        "label": item["label"],
                        "at": item["at"],
                        "imported_at": now(),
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
