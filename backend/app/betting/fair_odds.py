"""Validated pricing primitives for decimal-odds markets."""
import math


def _validate_probability(probability: float) -> None:
    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("probability must be between 0 and 1")


def _validate_odds(odds: float) -> None:
    if not math.isfinite(odds) or odds <= 1:
        raise ValueError("decimal odds must be greater than 1")


def implied_probability(odds: float) -> float:
    _validate_odds(odds)
    return 1.0 / odds


def fair_odds(probability: float) -> float:
    _validate_probability(probability)
    return 1.0 / probability if probability > 0 else float("inf")


def ev(probability: float, odds: float) -> float:
    """Expected net return per unit staked, before any commission/tax."""
    _validate_probability(probability)
    _validate_odds(odds)
    return probability * odds - 1.0


def edge(probability: float, implied_prob: float) -> float:
    _validate_probability(probability)
    _validate_probability(implied_prob)
    return probability - implied_prob


def remove_overround(implied_probabilities: list[float]) -> list[float]:
    """Proportional normalization of a complete mutually-exclusive market."""
    if not implied_probabilities or any(not math.isfinite(p) or p < 0 or p > 1 for p in implied_probabilities):
        raise ValueError("probabilities must be a non-empty list in [0, 1]")
    total = sum(implied_probabilities)
    if total <= 0:
        raise ValueError("market implied probability sum must be positive")
    return [p / total for p in implied_probabilities]
