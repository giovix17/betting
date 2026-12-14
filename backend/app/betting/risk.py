import math


def kelly_stake(probability: float, odds: float, fraction: float = 0.25) -> float:
    """Return a fractional-Kelly bankroll fraction after strict input checks.

    This is a mathematical sizing primitive, not a recommendation to stake.
    """
    if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
        raise ValueError("probability must be finite and between 0 and 1")
    if not math.isfinite(odds) or odds <= 1.0:
        raise ValueError("decimal odds must be finite and greater than 1")
    if not math.isfinite(fraction) or not 0.0 <= fraction <= 1.0:
        raise ValueError("Kelly fraction must be finite and between 0 and 1")
    full_kelly = (probability * odds - 1.0) / (odds - 1.0)
    return max(0.0, full_kelly * fraction)
