"""Independent-Poisson baseline; not a trained or calibrated ensemble."""
from app.models.poisson import match_probabilities, btts_probability, over_probability


def ensemble_predict(home_stats: dict, away_stats: dict, weights: dict = None) -> dict:
    if weights is not None:
        raise ValueError("Custom ensemble weights are disabled until out-of-sample validation exists.")

    home_xg = float(home_stats["xG"])
    away_xg = float(away_stats["xG"])
    if home_xg < 0 or away_xg < 0:
        raise ValueError("xG values cannot be negative")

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
