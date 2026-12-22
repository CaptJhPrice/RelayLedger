"""Metric definitions. All denominators and percentile sample counts are explicit."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable

from pydantic import BaseModel


class Distribution(BaseModel):
    samples: int
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None


def ratio(numerator: float, denominator: float, multiplier: float = 1) -> float | None:
    return multiplier * numerator / denominator if denominator else None


def distribution(values: Iterable[float]) -> Distribution:
    ordered = sorted(values)
    if any(not math.isfinite(value) or value < 0 for value in ordered):
        raise ValueError("Invalid duration sample")
    size = len(ordered)

    def nearest(p: float) -> float | None:
        return ordered[math.ceil(p * size) - 1] if size else None

    return Distribution(
        samples=size, p50_ms=nearest(0.5), p95_ms=nearest(0.95), p99_ms=nearest(0.99)
    )


class EffectCounts(BaseModel):
    expected: int
    identities_with_effect: int
    extra_effects: int
    duplicate_identities: int
    missing: int
    unexpected_effects: int


def reconcile_effects(expected: set[str], effect_events: Iterable[str]) -> EffectCounts:
    counts = Counter(effect_events)
    return EffectCounts(
        expected=len(expected),
        identities_with_effect=sum(counts[event] > 0 for event in expected),
        extra_effects=sum(max(0, counts[event] - 1) for event in expected),
        duplicate_identities=sum(counts[event] > 1 for event in expected),
        missing=sum(counts[event] == 0 for event in expected),
        unexpected_effects=sum(count for event, count in counts.items() if event not in expected),
    )


def jain_index(values: list[float]) -> float | None:
    if any(not math.isfinite(value) or value < 0 for value in values):
        raise ValueError("Invalid fairness sample")
    return ratio(sum(values) ** 2, len(values) * sum(value**2 for value in values))
