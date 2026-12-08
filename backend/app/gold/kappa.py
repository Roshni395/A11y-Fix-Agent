"""Agreement between two labellers on the images both labelled.

Usage: python -m app.gold.kappa [--a NAME --b NAME]

Skips are left out. With no names given, there must be exactly two labellers.
"""

import argparse
import sys
from collections import Counter

from app.config import get_settings
from app.gold import LABELS, SKIP
from app.gold.collect import gold_dir
from app.gold.store import GoldStore


def paired_labels(
    current: dict[str, dict[str, dict]], a: str, b: str
) -> list[tuple[str, str]]:
    mine, theirs = current.get(a, {}), current.get(b, {})
    pairs = []
    for image_id in sorted(mine.keys() & theirs.keys()):
        first, second = mine[image_id]["label"], theirs[image_id]["label"]
        if SKIP not in (first, second):
            pairs.append((first, second))
    return pairs


def cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    """None when it is undefined: no pairs, or both always gave the same one label."""
    n = len(pairs)
    if n == 0:
        return None
    observed = sum(1 for first, second in pairs if first == second) / n
    firsts = Counter(first for first, _ in pairs)
    seconds = Counter(second for _, second in pairs)
    expected = sum(firsts[c] * seconds[c] for c in firsts) / (n * n)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def report(pairs: list[tuple[str, str]], a: str, b: str) -> str:
    n = len(pairs)
    if n == 0:
        return f"{a} and {b} have no labelled images in common (skips excluded)."
    agreed = sum(1 for first, second in pairs if first == second)
    kappa = cohen_kappa(pairs)
    lines = [
        f"Images both labelled: {n}",
        f"Observed agreement:  {agreed}/{n} = {agreed / n:.3f}",
        f"Cohen's kappa:       {'undefined' if kappa is None else f'{kappa:.3f}'}",
        "",
        f"Rows: {a}   Columns: {b}",
    ]
    width = max(len(label) for label in LABELS) + 1
    lines.append(" " * width + "".join(f"{label[:6]:>8}" for label in LABELS))
    matrix = Counter(pairs)
    for row in LABELS:
        cells = "".join(f"{matrix[(row, column)]:>8}" for column in LABELS)
        lines.append(f"{row:<{width}}{cells}")
    lines += ["", f"{'Per class':<{width}}{a[:10]:>12}{b[:10]:>12}"]
    firsts = Counter(first for first, _ in pairs)
    seconds = Counter(second for _, second in pairs)
    for label in LABELS:
        lines.append(f"{label:<{width}}{firsts[label]:>12}{seconds[label]:>12}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cohen's kappa between two labellers.")
    parser.add_argument("--a")
    parser.add_argument("--b")
    args = parser.parse_args()
    current = GoldStore(gold_dir(get_settings())).current()
    a, b = args.a, args.b
    if not (a and b):
        names = sorted(name for name, labels in current.items() if labels)
        if len(names) != 2:
            sys.exit(f"Give --a and --b; labellers found: {', '.join(names) or 'none'}.")
        a, b = names
    print(report(paired_labels(current, a, b), a, b))


if __name__ == "__main__":
    main()
