"""Labelling by a friend, away from this app: export a page, import its labels, compare.

Usage:
  python -m app.gold.friend export [--from Roshni] [--count 50] [--seed 42]
  python -m app.gold.friend import PATH/labels.json [--name NAME]
  python -m app.gold.friend kappa [--friend NAME] [--with Roshni]

The export is a zip with one self-contained HTML page (images inside, no network, no
hints, the source labeller's labels left out), the rules sheet and a short readme. The
page saves the friend's labels as labels.json, which import adds under their name.
"""

import argparse
import base64
import hashlib
import io
import json
import random
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from app.config import get_settings
from app.gold import LABELS, SKIP
from app.gold.collect import gold_dir, now, svg_is_blank
from app.gold.kappa import paired_labels
from app.gold.kappa import report as kappa_report
from app.gold.links import candidate_links
from app.gold.store import AlreadyLabelled, GoldStore

SOURCE = "Roshni"
COUNT = 50
SEED = 42
FORMAT = "gold-friend-labels"
HERE = Path(__file__).parent
EXPORT_ID = re.compile(r"^[0-9a-f]{12}$")

RULES = [
    ("1", "Decorative",
     "Removing it loses nothing (background art, icons beside matching text, thumbnails "
     "inside links that already have text, author photo next to their name)."),
    ("2", "Informative",
     "Shows content the text doesn't (article photos of the topic, event photos, product "
     "shots). A link that only opens a bigger version of the same image doesn't count as "
     "a link."),
    ("3", "Functional",
     "The image is the ONLY content of a link/button (logos linking home, social icons, "
     "icon-only buttons)."),
    ("4", "Text-image",
     "Mostly words and not in a link (logos with text, badges, QR codes with text)."),
    ("5", "Complex", "Labelled diagrams, charts, maps meant to be read, docs screenshots."),
    ("S", "Skip", "Unsure or not a real image."),
]

# For images the link rule does not settle: only what the image shows counts. Keys are
# numbered 1-4 and "functional" is not offered.
CONTENT_RULES = [
    ("1", "Decorative",
     "Removing it loses nothing (background art, flourishes, icons beside matching text, "
     "a photo that only repeats the text next to it)."),
    ("2", "Informative",
     "Shows content the text doesn't (article photos of the topic, event photos, product "
     "shots). A link that only opens a bigger version of the same image, its file page or a "
     "gallery doesn't change this."),
    ("3", "Text-image", "Mostly words (logos with text, badges, banners, QR codes with text)."),
    ("4", "Complex", "Labelled diagrams, charts, maps meant to be read, docs screenshots."),
    ("S", "Skip", "Unsure or not a real image."),
]
CONTENT_NOTE = (
    "Judge only what the image shows. What any link around it does has already been "
    "settled, so ignore it."
)

README = """Image labelling

1. Unzip this folder and open index.html in Chrome, Edge or Firefox.
2. Type your name and press Start.
3. For each image press a key: __KEYS__ for its role, S to skip, Z to undo.
   RULES.txt (also shown on the page) says what each role means.
4. When you are done, press "Download labels" and send back the labels.json file.

Your progress is kept in this browser, so you can close the page and come back.
The page works offline and sends nothing anywhere.
"""

MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
    "avif": "image/avif",
    "svg": "image/svg+xml",
}


class FriendError(Exception):
    pass


def exports_dir(root: Path) -> Path:
    return root / "exports"


def rules_text(rules: list = RULES, note: str = "") -> str:
    lines = ["Rules", "", *([note, ""] if note else [])]
    lines += [f"{key} {name}: {text}" for key, name, text in rules]
    return "\n".join(lines) + "\n"


def readme_text(rules: list = RULES) -> str:
    keys = [key for key, _, _ in rules if key != "S"]
    return README.replace("__KEYS__", f"{keys[0]}-{keys[-1]}")


def pick(
    store: GoldStore, source: str, count: int, seed: int,
    content_only: bool = False, exclude: frozenset[str] = frozenset(),
) -> list[str]:
    """count images the source gave a role (skips left out), in a random order.

    content_only keeps the images the link rule leaves to their content. exclude is
    images to leave out, such as ones the friend has already labelled."""
    # Collected before the collector learned to skip blank stand-ins: leave them out.
    known = {
        c["id"]
        for c in store.candidates()
        if not (c["image"].endswith(".svg") and svg_is_blank((store.root / c["image"]).read_bytes()))
    }
    labelled = sorted(
        image_id
        for image_id, event in store.current().get(source, {}).items()
        if event["label"] != SKIP and image_id in known and image_id not in exclude
    )
    if content_only:
        by_id = {c["id"]: c for c in store.candidates()}
        labelled = [i for i in labelled if candidate_links(by_id[i]).decided_role is None]
    if len(labelled) < count:
        raise FriendError(f"{source} has given a role to {len(labelled)} images; {count} are needed.")
    return random.Random(seed).sample(labelled, count)


def _data_uri(path: Path) -> str:
    kind = MIME[path.suffix.lstrip(".").lower()]
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _item(root: Path, candidate: dict) -> dict:
    # Only what the labelling page in the app shows; never anyone's label.
    return {
        "id": candidate["id"],
        "page_url": candidate["page_url"],
        "alt": candidate["alt"],
        "alt_kind": candidate["alt_kind"],
        "width": candidate["width"],
        "height": candidate["height"],
        "context": candidate["context"],
        "links": candidate_links(candidate).as_dict(),
        "image": _data_uri(root / candidate["image"]),
        "screenshot": _data_uri(root / candidate["screenshot"]) if candidate["screenshot"] else None,
    }


def _script_json(value: object) -> str:
    # Safe inside a <script> element: nothing in it can close the element.
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_page(export_id: str, items: list[dict], rules: list = RULES, note: str = "") -> str:
    script = (HERE / "friend_page.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    data = {
        "export_id": export_id,
        "rules": [{"key": key, "name": name, "text": text} for key, name, text in rules],
        "note": note,
        "items": items,
    }
    page = (HERE / "friend_page.html").read_text(encoding="utf-8")
    return (
        page.replace("__SCRIPT_HASH__", f"sha256-{digest}")
        .replace("__DATA__", _script_json(data))
        .replace("__SCRIPT__", script)
    )


def export(root: Path, source: str = SOURCE, count: int = COUNT, seed: int = SEED,
           dest: Path | None = None, content_only: bool = False,
           exclude: frozenset[str] = frozenset()) -> tuple[Path, dict]:
    store = GoldStore(root)
    ids = pick(store, source, count, seed, content_only, exclude)
    rules, note = (CONTENT_RULES, CONTENT_NOTE) if content_only else (RULES, "")
    roles = [name.lower() for key, name, _ in rules if key != "S"]
    export_id = hashlib.sha256(json.dumps([source, ids]).encode()).hexdigest()[:12]
    by_id = {c["id"]: c for c in store.candidates()}
    page = build_page(export_id, [_item(root, by_id[i]) for i in ids], rules, note)

    record_path = exports_dir(root) / f"{export_id}.json"
    record = (
        json.loads(record_path.read_text(encoding="utf-8")) if record_path.is_file()
        else {"export_id": export_id, "source": source, "seed": seed, "count": count,
              "roles": roles, "content_only": content_only,
              "created_at": now(), "image_ids": ids, "imported": []}
    )
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(record, indent=2), encoding="utf-8")

    dest = dest or exports_dir(root) / f"friend-labelling-{export_id}.zip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("index.html", page)
        archive.writestr("RULES.txt", rules_text(rules, note))
        archive.writestr("README.txt", readme_text(rules))
    dest.write_bytes(buffer.getvalue())
    return dest, record


def _read_export(root: Path, export_id: object) -> dict:
    if not isinstance(export_id, str) or not EXPORT_ID.match(export_id):
        raise FriendError("This file has no valid export id.")
    path = exports_dir(root) / f"{export_id}.json"
    if not path.is_file():
        raise FriendError(f"Export {export_id} was not made here (no {path}).")
    return json.loads(path.read_text(encoding="utf-8"))


def _valid_time(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def import_labels(root: Path, path: Path, name: str | None = None) -> tuple[str, int, dict]:
    """Checks labels.json against its export and adds the labels under the friend's name."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FriendError(f"Could not read {path}: {error}") from error
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise FriendError(f"{path} is not a labels.json saved by the labelling page.")
    record = _read_export(root, payload.get("export_id"))

    labeller = (name if name is not None else payload.get("labeller")) or ""
    labeller = labeller.strip() if isinstance(labeller, str) else ""
    if not 1 <= len(labeller) <= 40:
        raise FriendError("The labeller needs a name of 1 to 40 characters (use --name).")
    if labeller.casefold() == record["source"].casefold():
        raise FriendError(f"{labeller!r} is the source labeller's name; use --name.")

    labels = payload.get("labels")
    if not isinstance(labels, list) or not labels:
        raise FriendError("The file has no labels.")
    allowed = set(record["image_ids"])
    seen: set[str] = set()
    for number, item in enumerate(labels, 1):
        if not isinstance(item, dict):
            raise FriendError(f"Label {number} is not a record.")
        image_id, label = item.get("image_id"), item.get("label")
        if image_id not in allowed:
            raise FriendError(f"Label {number} is for an image not in this export.")
        if image_id in seen:
            raise FriendError(f"Label {number} labels image {image_id} a second time.")
        if label not in (*record.get("roles", LABELS), SKIP):
            raise FriendError(f"Label {number} has an unknown role {label!r}.")
        if not _valid_time(item.get("at")):
            raise FriendError(f"Label {number} has no valid time.")
        seen.add(image_id)

    try:
        GoldStore(root).import_labels(
            labeller, [{k: item[k] for k in ("image_id", "label", "at")} for item in labels]
        )
    except AlreadyLabelled as error:
        raise FriendError(f"{error} Use --name to give the friend another name.") from error
    record["imported"] = [*record.get("imported", []), {"labeller": labeller, "count": len(labels), "at": now()}]
    (exports_dir(root) / f"{record['export_id']}.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8"
    )
    return labeller, len(labels), record


def latest_import(root: Path) -> tuple[str, str] | None:
    """(friend, source) of the most recent import, if any."""
    latest = None
    for path in exports_dir(root).glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        for entry in record.get("imported", []):
            if latest is None or entry["at"] > latest[0]:
                latest = (entry["at"], entry["labeller"], record["source"])
    return latest and latest[1:]


def agreement(root: Path, friend: str, source: str) -> str:
    current = GoldStore(root).current()
    if not current.get(friend):
        raise FriendError(f"{friend!r} has no labels; import their labels.json first.")
    both = current.get(source, {}).keys() & current[friend].keys()
    pairs = paired_labels(current, source, friend)
    lines = [f"{source} against {friend}: {len(both)} images both labelled, "
             f"{len(both) - len(pairs)} left out for a skip", ""]
    return "\n".join(lines) + kappa_report(pairs, source, friend)


def agreement_by_link(root: Path, friend: str, source: str) -> str:
    """The same comparison split by the link rule: images it settles, and images judged by
    content. On the first, each person is also checked against the rule itself."""
    store = GoldStore(root)
    current = store.current()
    both = current.get(source, {}).keys() & current.get(friend, {}).keys()
    settled, content = [], []
    for candidate in store.candidates():
        if candidate["id"] not in both:
            continue
        first = current[source][candidate["id"]]["label"]
        second = current[friend][candidate["id"]]["label"]
        if SKIP in (first, second):
            continue
        rule = candidate_links(candidate).decided_role
        (settled if rule else content).append((rule, first, second))
    lines = [f"Images the link rule settles: {len(settled)}"]
    if settled:
        for name, position in ((source, 1), (friend, 2)):
            hits = sum(row[position] == row[0] for row in settled)
            lines.append(f"  {name} matches the rule on {hits} of {len(settled)}")
        same = sum(first == second for _, first, second in settled)
        lines.append(f"  {source} and {friend} give the same role on {same} of {len(settled)}")
    pairs = [(first, second) for _, first, second in content]
    lines += ["", f"Images judged by content (no link, or a link only to the image): {len(pairs)}"]
    if pairs:
        lines += ["", kappa_report(pairs, source, friend)]
    return "\n".join(lines)


def main() -> None:
    root = gold_dir(get_settings())
    parser = argparse.ArgumentParser(description="Labelling by a friend, away from this app.")
    commands = parser.add_subparsers(dest="command", required=True)
    made = commands.add_parser("export", help="make the zip for the friend")
    made.add_argument("--from", dest="source", default=SOURCE)
    made.add_argument("--count", type=int, default=COUNT)
    made.add_argument("--seed", type=int, default=SEED)
    made.add_argument("--out", type=Path)
    made.add_argument("--content-only", action="store_true",
                      help="only images the link rule does not settle; no functional role")
    made.add_argument("--exclude-labelled-by", metavar="NAME",
                      help="leave out images this person has already labelled")
    taken = commands.add_parser("import", help="add the friend's labels.json")
    taken.add_argument("path", type=Path)
    taken.add_argument("--name", help="the friend's name, if not the one in the file")
    compared = commands.add_parser("kappa", help="Cohen's kappa between you and the friend")
    compared.add_argument("--friend")
    compared.add_argument("--with", dest="source")
    compared.add_argument("--by-link", action="store_true",
                          help="also split by what the link rule settles")
    args = parser.parse_args()

    try:
        if args.command == "export":
            done = GoldStore(root).current().get(args.exclude_labelled_by or "", {})
            dest, record = export(root, args.source, args.count, args.seed, args.out,
                                  args.content_only, frozenset(done))
            size = dest.stat().st_size / 1_000_000
            print(f"Wrote {dest} ({size:.1f} MB): {record['count']} images labelled by "
                  f"{record['source']}, seed {record['seed']}, export {record['export_id']}.")
        elif args.command == "import":
            labeller, count, record = import_labels(root, args.path, args.name)
            print(f"Imported {count} of {len(record['image_ids'])} labels as {labeller!r}.")
        else:
            found = latest_import(root)
            friend = args.friend or (found and found[0])
            source = args.source or (found and found[1]) or SOURCE
            if not friend:
                raise FriendError("No labels imported yet; give --friend.")
            print(agreement(root, friend, source))
            if args.by_link:
                print("\n" + "=" * 60 + "\nSplit by the link rule\n")
                print(agreement_by_link(root, friend, source))
    except FriendError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
