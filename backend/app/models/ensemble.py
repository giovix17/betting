"""Transparent probability blending and calibration primitives.

The functions here do not claim a model is calibrated by default. Blend weights
and temperature must be selected on a chronological validation partition.
"""
from math import isfinite

from app.models.poisson import match_probabilities, btts_probability, over_probability


def _validated_1x2(probabilities):
    values = [float(probabilities[key]) for key in ("home_win", "draw", "away_win")]
    if any(not isfinite(value) or value < 0 or value > 1 for value in values):
        raise ValueError("1X2 probabilities must be finite and between zero and one")
    total = sum(values)
    if total <= 0 or abs(total - 1.0) > 1e-6:
        raise ValueError("1X2 probabilities must sum to one")
    return values


def blend_1x2_probabilities(dixon_coles, poisson, dixon_coles_weight=0.5):
    """Blend two complete 1X2 distributions; weight belongs to Dixon-Coles."""
    weight = float(dixon_coles_weight)
    if not isfinite(weight) or not 0 <= weight <= 1:
        raise ValueError("Dixon-Coles ensemble weight must be between zero and one")
    dc = _validated_1x2(dixon_coles)
    independent = _validated_1x2(poisson)
    values = [weight * left + (1.0 - weight) * right for left, right in zip(dc, independent)]
    total = sum(values)
    return dict(zip(("home_win", "draw", "away_win"), [value / total for value in values]))


def temperature_scale_1x2(probabilities, temperature=1.0):
    """Apply multiclass temperature scaling to a normalized probability vector."""
    temperature = float(temperature)
    if not isfinite(temperature) or not 0.25 <= temperature <= 4.0:
        raise ValueError("temperature must be finite and between 0.25 and 4")
    values = _validated_1x2(probabilities)
    scaled = [max(value, 1e-15) ** (1.0 / temperature) for value in values]
    total = sum(scaled)
    return dict(zip(("home_win", "draw", "away_win"), [value / total for value in scaled]))


def ensemble_predict(home_stats: dict, away_stats: dict, weights: dict = None) -> dict:
    """Independent-Poisson baseline; deliberately not advertised as an ensemble."""
    if weights is not None:
        raise ValueError("Custom ensemble weights are disabled until out-of-sample validation exists.")

    home_xg = float(home_stats["xG"])
    away_xg = float(away_stats["xG"])
    if not isfinite(home_xg) or not isfinite(away_xg) or home_xg < 0 or away_xg < 0:
        raise ValueError("xG values must be finite and non-negative")

    p_home, p_draw, p_away = match_probabilities(home_xg, away_xg)
    p_over = over_probability(home_xg, away_xg, 2.5)
    return {
        "home_win": p_home,
        "draw": p_draw,
        "away_win": p_away,
        "btts": btts_probability(home_xg, away_xg),
        "over_2_5": p_over,
        "under_2_5": 1.0 - p_over,
        "model": "independent_poisson_baseline",
        "calibrated": False,
    }
