"""All the tables, as plain text for the terminal and as markdown for report.md."""

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from app.evaluation import VARIANTS
from app.evaluation.inputs import EvalImage
from app.evaluation.metrics import NONE, Scores, score
from app.evaluation.rate import rated_image_ids, read_rating_set, summarise_ratings
from app.evaluation.runner import ResultStore
from app.evaluation.variants import Result
from app.fixer.guardrails import check
from app.fixer.schemas import Attributes, FixDraft, Role
from app.gold import LABELS

NAMES = {
    "A": "A  image only",
    "B": "B  image + context",
    "C": "C  full pipeline",
}


@dataclass
class Table:
    title: str
    headers: list[str]
    rows: list[list[str]]
    note: str = ""


@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)

    def text(self) -> str:
        out = [*self.lines]
        for table in self.tables:
            out += ["", table.title, "=" * len(table.title)]
            widths = [
                max(len(str(row[i])) for row in [table.headers, *table.rows])
                for i in range(len(table.headers))
            ]
            for row in [table.headers, *table.rows]:
                cells = [str(c).ljust(w) if i == 0 else str(c).rjust(w) for i, (c, w) in enumerate(zip(row, widths))]
                out.append("  ".join(cells))
            if table.note:
                out.append(table.note)
        return "\n".join(out)

    def markdown(self) -> str:
        out = ["# Alt text evaluation", "", *self.lines]
        for table in self.tables:
            out += ["", f"## {table.title}", ""]
            out.append("| " + " | ".join(table.headers) + " |")
            out.append("|" + "|".join([" --- "] + [" ---: "] * (len(table.headers) - 1)) + "|")
            out += ["| " + " | ".join(str(c) for c in row) + " |" for row in table.rows]
            if table.note:
                out += ["", table.note]
        return "\n".join(out) + "\n"


def pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.1f}%"


def num(value: float | None, digits: int = 2) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def metrics_table(title: str, images: list[EvalImage], results: dict[str, dict[str, Result]], note: str = "") -> Table:
    rows = []
    for variant in VARIANTS:
        if not images:
            break
        s = score(images, results[variant])
        rows.append(
            [
                NAMES[variant], s.n, s.answered, pct(s.accuracy), pct(s.accuracy_answered),
                num(s.macro_f1, 3), pct(s.decorative_precision), pct(s.decorative_recall),
                sum(s.rejections.values()) if variant == "C" else "-", s.tokens,
                num(s.tokens / s.n, 0), num(s.seconds_per_image), num(s.calls_per_image),
            ]
        )  # fmt: skip
    headers = [
        "Variant", "Images", "Answered", "Role accuracy", "Acc. (answered)", "Macro-F1",
        "Decor. prec.", "Decor. recall", "Guardrail rejections", "Tokens", "Tokens/img",
        "Latency s/img", "Calls/img",
    ]  # fmt: skip
    return Table(title, headers, rows, note)


def confusion_table(variant: str, s: Scores) -> Table:
    columns = [*LABELS, NONE]
    rows = [
        [f"{true} (true)", *[s.confusion.get((true, pred), 0) for pred in columns]]
        for true in LABELS
    ]
    return Table(f"Confusion matrix, {NAMES[variant]} (rows: your label, columns: answer)",
                 ["", *columns], rows)  # fmt: skip


def would_be_rejected(image: EvalImage, result: Result) -> bool:
    if not (result.answered and result.role):
        return False
    draft = FixDraft(
        role=Role(result.role), attributes=Attributes(alt=result.alt), confidence=1, reasoning=""
    )
    return bool(check("image-alt", draft, image.context))


def pipeline_table(images: list[EvalImage], results: dict[str, dict[str, Result]]) -> Table:
    c = [results["C"][i.id] for i in images]
    status = Counter(r.status for r in c)
    kinds = Counter(kind for r in c for kind, _ in r.rejections or [])
    gates = Counter(r.gate for r in c if r.gate)
    rows = [
        ["Verified", status["verified"]],
        ["Held back for review", status["needs_review"]],
        ["Failed", status["failed"]],
        ["  of which low confidence", gates["low_confidence"]],
        ["  of which text only from nearby", gates["nearby_text"]],
        ["Decorative by the link rule (link has its own text, no model call)", sum(r.shortcut for r in c)],
        ["Rejected for breaking the link rule", kinds["link_rule"]],
        ["Rejected by guardrails (answers)", kinds["guardrail"]],
        ["Rejected as invalid model output", kinds["invalid_output"]],
        ["Mean attempts per image", num(sum(r.attempts for r in c) / len(c)) if c else "-"],
    ]
    for variant in ("A", "B"):
        rows.append(
            [
                f"{variant}: answers the guardrails would reject (not applied)",
                sum(would_be_rejected(i, results[variant][i.id]) for i in images),
            ]
        )
    return Table("Pipeline (C) and guardrails", ["", "Images"], rows)


def link_rule_table(images: list[EvalImage], results: dict[str, dict[str, Result]]) -> Table:
    """How often each answer matches the role the link settles, on the images it settles."""
    settled = [i for i in images if i.links.decided_role]
    by_role = Counter(i.links.decided_role for i in settled)
    rows = [["Your labels", sum(i.label == i.links.decided_role for i in settled)]]
    for variant in VARIANTS:
        rows.append(
            [
                NAMES[variant],
                sum(
                    results[variant][i.id].answered
                    and results[variant][i.id].role == i.links.decided_role
                    for i in settled
                ),
            ]
        )
    note = (
        f"Settled by the link rule: {len(settled)} of {len(images)} images "
        f"({by_role['decorative']} decorative, {by_role['functional']} functional). "
        "A never sees the link."
    )
    return Table("Agreement with the link rule", ["", f"Match (of {len(settled)})"], rows, note)


def rated_count(root: Path, run_name: str) -> int:
    return len(rated_image_ids(root / "ratings.jsonl", run_name, set(read_rating_set(root) or [])))


def ratings_table(root: Path, run_name: str) -> Table:
    allowed = set(read_rating_set(root) or [])
    summary = summarise_ratings(root / "ratings.jsonl", run_name, allowed)
    rows = [
        [NAMES[v], s["n"], num(s["accuracy"]), num(s["usefulness"]), pct(s["made_up"])]
        for v in VARIANTS
        if (s := summary.get(v))
    ]
    rated = rated_count(root, run_name)
    note = (
        f"Based only on the {rated} images that were rated, out of {len(allowed)} in the rating "
        "set; images not rated are left out. Ratings are unblinded here only. "
        "1 is worst, 5 is best."
    )
    if not rows:
        note = "No ratings yet. Rate at /rate. " + note
    return Table(
        f"Human ratings (blind, {rated} images rated; unblinded here)",
        ["Variant", "Ratings", "Accuracy", "Usefulness", "Made-up info"],
        rows,
        note,
    )


def read_manifest(run: Path) -> dict[str, dict]:
    path = run / "images.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def build_comparison(images: list[EvalImage], run: Path, sides: dict[str, list[str]]) -> Report:
    """Every variant on each side of the split, over the images all of them have finished."""
    names = {**NAMES, "C2": "C2 fixed pipeline", "C3": "C3 caption wording"}
    store = ResultStore(run)
    results = {variant: store.all(variant) for variant in names}
    report = Report(lines=["Role accuracy counts an unanswered image as wrong."])
    for side in ("test", "dev"):
        wanted = set(sides[side])
        here = [i for i in images if i.id in wanted]
        done = [i for i in here if all(i.id in results[v] for v in names)]
        report.lines.append(f"{side}: {len(done)} of {len(here)} images finished by all {len(names)}.")
        for title, chosen in (
            ("judged by content", [i for i in done if i.links.decided_role is None]),
            ("all images", done),
        ):
            rows = []
            for variant, name in names.items():
                if chosen:
                    s = score(chosen, results[variant])
                    rows.append([name, s.n, pct(s.accuracy), s.n - s.answered])
            headers = ["Variant", "Images", "Role accuracy", "Unanswered"]
            report.tables.append(Table(f"{side.upper()}, {title}", headers, rows))
    return report


def build_report(
    images: list[EvalImage], run: Path, root: Path, model: str, labeller: str
) -> Report:
    store = ResultStore(run)
    results = {variant: store.all(variant) for variant in VARIANTS}
    manifest = read_manifest(run)
    for image in images:
        image.image_source = manifest.get(image.id, {}).get("source", image.image_source)
    done = [i for i in images if all(i.id in results[v] for v in VARIANTS)]
    # The link rule settles some roles. Those say little about how well a model reads an
    # image, so the headline numbers use only the images judged by their content.
    content = [i for i in done if i.links.decided_role is None]
    settled = [i for i in done if i.links.decided_role]
    original = [i for i in content if i.image_source == "file"]
    converted = [i for i in content if i.image_source != "file"]

    report = Report(
        lines=[
            f"Model: {model}. Labels: {labeller}'s, skips left out.",
            f"Labelled images: {len(images)}. Finished by all three variants: {len(done)}; "
            f"still to run: {len(images) - len(done)}.",
            f"Headline numbers: the {len(content)} finished images judged by content, and the "
            f"blind ratings ({rated_count(root, run.name)} images rated). The other {len(settled)} are settled by the link rule and shown apart.",
            "Latency is wall time per image, including any waiting between retries.",
        ]
    )
    report.tables.append(
        metrics_table("Headline: role metrics, images judged by content", content, results)
    )
    report.tables.append(ratings_table(root, run.name))
    report.tables.append(
        metrics_table(
            "Judged by content, without converted images (original PNG, JPEG, WebP only)",
            original, results,
        )  # fmt: skip
    )
    report.tables.append(metrics_table("Judged by content, converted images only", converted, results))
    for variant in VARIANTS:
        if content:
            report.tables.append(confusion_table(variant, score(content, results[variant])))
    report.tables.append(
        metrics_table(
            "Settled by the link rule (not a headline number)",
            settled, results,
            "Your labels here come from the link rule. A never sees the link.",
        )  # fmt: skip
    )
    if settled:
        report.tables.append(link_rule_table(settled, results))
    sources = Counter((i.image_source, i.image_format) for i in done)
    report.tables.append(
        Table(
            "Where each image came from",
            ["Source", "Original format", "Images"],
            [[s, f, n] for (s, f), n in sorted(sources.items())],
            "file: sent as it is. converted: SVG drawn in a browser, AVIF/GIF first frame, "
            "as PNG on grey. screenshot: conversion failed.",
        )
    )
    if done:
        report.tables.append(pipeline_table(done, results))
        leaked = sum(bool(i.alt_in_context) for i in images)
        report.lines.append(
            f"The site's alt is hidden from every variant. In {leaked} images its words still "
            "appear in kept context text (a caption, link text or surrounding text)."
        )
    return report
