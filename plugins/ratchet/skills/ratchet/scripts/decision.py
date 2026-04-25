"""Pure decision logic: improve/regress, threshold, stop conditions."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class StopVerdict:
    should_stop: bool
    stop_reason: str | None


def is_improvement(
    current: float,
    best: float | None,
    direction: str,
    min_improvement: float,
) -> bool:
    """True iff `current` strictly beats `best` by at least `min_improvement`."""
    if best is None:
        return True
    if direction == "max":
        return current > best + min_improvement
    return current < best - min_improvement


def classify(
    current: float,
    best: float | None,
    direction: str,
    min_improvement: float,
) -> str:
    """Return 'improve' | 'regress' | 'no-change'."""
    if best is None:
        return "improve"
    if is_improvement(current, best, direction, min_improvement):
        return "improve"
    if current == best:
        return "no-change"
    if direction == "max":
        return "no-change" if current >= best - min_improvement else "regress"
    return "no-change" if current <= best + min_improvement else "regress"


def threshold_met(score: float, threshold: float | None, direction: str) -> bool:
    if threshold is None:
        return False
    return score >= threshold if direction == "max" else score <= threshold


def evaluate_stop(
    iteration: int,
    iterations_cap: int,
    best_score: float | None,
    threshold: float | None,
    direction: str,
    consecutive_crashes: int,
    max_consecutive_crashes: int,
    consecutive_no_improvement: int,
    patience: int,
) -> StopVerdict:
    if best_score is not None and threshold_met(best_score, threshold, direction):
        return StopVerdict(True, "threshold-met")
    if consecutive_crashes >= max_consecutive_crashes:
        return StopVerdict(True, "crash-budget-exceeded")
    if patience > 0 and consecutive_no_improvement >= patience:
        return StopVerdict(True, "patience-exhausted")
    if iteration >= iterations_cap:
        return StopVerdict(True, "max-iterations")
    return StopVerdict(False, None)
