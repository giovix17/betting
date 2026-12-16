"""Transparent probability blending and calibration primitives.

These helpers never claim calibration by themselves. Blend weights and
temperature must be selected on a chronological validation partition.
"""
from math import isfinite

from app.models.poisson import match_probabilities, btts_probability, over_probability


def _finite_real(value, field):
    if isinstance(value, bool):
        raise ValueError(f"{field} must be numeric, not boolean")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def _validated_1x2(probabilities):
    if not isinstance(probabilities, dict):
        raise ValueError("1X2 probabilities must be an object")
    try:
        values = [_finite_real(probabilities[key], key) for key in ("home_win", "draw", "away_win")]
    except KeyError as exc:
        raise ValueError("1X2 probabilities must include home_win, draw and away_win") from exc
    if any(value < 0 or value > 1 for value in values):
        raise ValueError("1X2 probabilities must be between zero and one")
    total = sum(values)
    if total <= 0 or abs(total - 1.0) > 1e-6:
        raise ValueError("1X2 probabilities must sum to one")
    return values


def blend_1x2_probabilities(dixon_coles, poisson, dixon_coles_weight=0.5):
    """Blend two complete 1X2 distributions; weight belongs to Dixon-Coles."""
    weight = _finite_real(dixon_coles_weight, "Dixon-Coles ensemble weight")
    if not 0 <= weight <= 1:
        raise ValueError("Dixon-Coles ensemble weight must be between zero and one")
    dc = _validated_1x2(dixon_coles)
    independent = _validated_1x2(poisson)
    values = [weight * left + (1.0 - weight) * right for left, right in zip(dc, independent)]
    total = sum(values)
    return dict(zip(("home_win", "draw", "away_win"), [value / total for value in values]))


def temperature_scale_1x2(probabilities, temperature=1.0):
    """Apply multiclass temperature scaling to a normalized probability vector."""
    temperature = _finite_real(temperature, "temperature")
    if not 0.25 <= temperature <= 4.0:
        raise ValueError("temperature must be between 0.25 and 4")
    values = _validated_1x2(probabilities)
    scaled = [max(value, 1e-15) ** (1.0 / temperature) for value in values]
    total = sum(scaled)
    return dict(zip(("home_win", "draw", "away_win"), [value / total for value in scaled]))


def ensemble_predict(home_stats: dict, away_stats: dict, weights: dict = None) -> dict:
    """Independent-Poisson baseline; deliberately not advertised as an ensemble."""
    if weights is not None:
        raise ValueError("Custom ensemble weights are disabled until out-of-sample validation exists.")
    if not isinstance(home_stats, dict) or not isinstance(away_stats, dict):
        raise ValueError("home_stats and away_stats must be objects")
    try:
        home_xg = _finite_real(home_stats["xG"], "home xG")
        away_xg = _finite_real(away_stats["xG"], "away xG")
    except KeyError as exc:
        raise ValueError("both teams must provide xG") from exc
    if home_xg <= 0 or away_xg <= 0:
        raise ValueError("xG values must be strictly positive")
    p_home, p_draw, p_away = match_probabilities(home_xg, away_xg)
    p_over = over_probability(home_xg, away_xg, 2.5)
    result = {
        "home_win": p_home,
        "draw": p_draw,
        "away_win": p_away,
        "btts": btts_probability(home_xg, away_xg),
        "over_2_5": p_over,
        "under_2_5": 1.0 - p_over,
        "model": "independent_poisson_baseline",
        "calibrated": False,
    }
    for key in ("home_win", "draw", "away_win", "btts", "over_2_5", "under_2_5"):
        if not isfinite(result[key]) or not 0 <= result[key] <= 1:
            raise ArithmeticError(f"invalid model output for {key}")
    return result
