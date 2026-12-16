"""Stake-sizing mathematics with fail-closed input validation.

Kelly fractions are descriptive calculations, not staking recommendations.
"""
import math


def _finite_real(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    return float(value)


def kelly_stake(probability: float, odds: float, fraction: float = 0.25) -> float:
    """Return a fractional-Kelly bankroll fraction after strict input checks."""
    probability = _finite_real(probability, "probability")
    odds = _finite_real(odds, "odds")
    fraction = _finite_real(fraction, "Kelly fraction")
    if not 0.0 <= probability <= 1.0:
        raise ValueError("probability must be between 0 and 1")
    if odds <= 1.0:
        raise ValueError("decimal odds must be greater than 1")
    if not 0.0 <= fraction <= 1.0:
        raise ValueError("Kelly fraction must be between 0 and 1")
    if probability in (0.0, 1.0):
        # Boundary probabilities are mathematically valid but rarely empirical;
        # return the formula's bounded result without implying certainty.
        pass
    full_kelly = (probability * odds - 1.0) / (odds - 1.0)
    stake_fraction = max(0.0, full_kelly * fraction)
    if not math.isfinite(stake_fraction):
        raise ArithmeticError("Kelly calculation produced a non-finite result")
    return min(stake_fraction, fraction)
