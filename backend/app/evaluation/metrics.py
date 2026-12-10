"""Scores each variant's roles against your labels."""

from collections import Counter
from dataclasses import dataclass

from app.evaluation.inputs import EvalImage
from app.evaluation.variants import Result
from app.gold import LABELS

NONE = "none"


@dataclass
class Scores:
    n: int
    answered: int
    accuracy: float | None
    accuracy_answered: float | None
    macro_f1: float | None
    confusion: dict[tuple[str, str], int]
    decorative_precision: float | None
    decorative_recall: float | None
    rejections: Counter
    tokens: int
    seconds_per_image: float | None
    calls_per_image: float | None


def _ratio(top: int, bottom: int) -> float | None:
    return top / bottom if bottom else None


def macro_f1(confusion: Counter) -> float | None:
    """Mean F1 over the roles that were given or expected at least once."""
    scores = []
    for role in LABELS:
        expected = sum(c for (true, _), c in confusion.items() if true == role)
        given = sum(c for (_, pred), c in confusion.items() if pred == role)
        if not expected and not given:
            continue
        hit = confusion[(role, role)]
        precision, recall = _ratio(hit, given), _ratio(hit, expected)
        both = (precision or 0) + (recall or 0)
        scores.append(2 * (precision or 0) * (recall or 0) / both if both else 0.0)
    return sum(scores) / len(scores) if scores else None


def score(images: list[EvalImage], results: dict[str, Result]) -> Scores:
    """Images with no usable answer count as wrong. Every image must have a result."""
    confusion: Counter = Counter()
    rejections: Counter = Counter()
    answered_hits = answered = 0
    for image in images:
        result = results[image.id]
        # A draft that was held back or failed is not an answer.
        predicted = result.role if result.answered and result.role else NONE
        confusion[(image.label, predicted)] += 1
        if result.answered:
            answered += 1
            answered_hits += predicted == image.label
        for kind, _ in result.rejections or []:
            rejections[kind] += 1
    n = len(images)
    hits = sum(c for (true, pred), c in confusion.items() if true == pred)
    decorative_hit = confusion[("decorative", "decorative")]
    given = sum(c for (_, pred), c in confusion.items() if pred == "decorative")
    expected = sum(c for (true, _), c in confusion.items() if true == "decorative")
    spent = [results[image.id] for image in images]
    return Scores(
        n=n,
        answered=answered,
        accuracy=_ratio(hits, n),
        accuracy_answered=_ratio(answered_hits, answered),
        macro_f1=macro_f1(confusion),
        confusion=dict(confusion),
        decorative_precision=_ratio(decorative_hit, given),
        decorative_recall=_ratio(decorative_hit, expected),
        rejections=rejections,
        tokens=sum(r.tokens for r in spent),
        seconds_per_image=_ratio(sum(r.seconds for r in spent), n),
        calls_per_image=_ratio(sum(r.calls for r in spent), n),
    )
