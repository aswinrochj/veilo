"""Precision, recall and F1, counted from predicted and true spans."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from bench.samples import Sample, Span
from veilo.models import Entity


@dataclass
class Counts:
    tp: int = 0  # found and correct
    fp: int = 0  # reported, but wrong
    fn: int = 0  # missed

    @property
    def precision(self) -> float | None:
        """Of everything reported, how much was right? None if nothing was reported."""
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        """Of everything that was there, how much was found?"""
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def f1(self) -> float | None:
        total = 2 * self.tp + self.fp + self.fn
        return 2 * self.tp / total if total else None

    def add(self, other: "Counts") -> None:
        self.tp += other.tp
        self.fp += other.fp
        self.fn += other.fn


Match = Callable[[Span, Span], bool]


def exact(a: Span, b: Span) -> bool:
    return a == b


def overlap(a: Span, b: Span) -> bool:
    return a.entity == b.entity and a.start < b.end and b.start < a.end


def count(truth: Sequence[Span], predicted: Sequence[Span], match: Match) -> dict[Entity, Counts]:
    """Pair each true span with at most one prediction, then count per entity."""
    counts: dict[Entity, Counts] = defaultdict(Counts)
    unused = list(predicted)
    for span in truth:
        hit = next((p for p in unused if match(span, p)), None)
        if hit is None:
            counts[span.entity].fn += 1
        else:
            unused.remove(hit)
            counts[span.entity].tp += 1
    for extra in unused:
        counts[extra.entity].fp += 1
    return counts


def score(
    samples: Sequence[Sample], predictions: Sequence[Sequence[Span]], match: Match
) -> dict[Entity, Counts]:
    totals = {entity: Counts() for entity in Entity}
    for sample, predicted in zip(samples, predictions, strict=True):
        for entity, counts in count(sample.spans, predicted, match).items():
            totals[entity].add(counts)
    return totals


def total(per_entity: dict[Entity, Counts], only: Sequence[Entity] = tuple(Entity)) -> Counts:
    result = Counts()
    for entity in only:
        result.add(per_entity[entity])
    return result


def false_positive_rates(
    samples: Sequence[Sample], predictions: Sequence[Sequence[Span]]
) -> dict[str, tuple[int, int]]:
    """For each hard-negative category: (samples wrongly flagged, samples)."""
    rates: dict[str, tuple[int, int]] = {}
    for sample, predicted in zip(samples, predictions, strict=True):
        if sample.kind == "hard_negative":
            flagged, seen = rates.get(sample.category, (0, 0))
            rates[sample.category] = (flagged + bool(predicted), seen + 1)
    return dict(sorted(rates.items()))


def recall_by_context(
    samples: Sequence[Sample], predictions: Sequence[Sequence[Span]]
) -> dict[Entity, dict[bool, Counts]]:
    """Recall with and without a describing word, on samples holding a single value."""
    result = {entity: {True: Counts(), False: Counts()} for entity in Entity}
    for sample, predicted in zip(samples, predictions, strict=True):
        if len(sample.spans) == 1:
            entity = sample.spans[0].entity
            result[entity][sample.context].add(count(sample.spans, predicted, exact)[entity])
    return result
