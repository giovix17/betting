from app.models.poisson import match_probabilities, btts_probability, over_probability
from app.models.monte_carlo import monte_carlo_simulations

def ensemble_predict(home_stats: dict, away_stats: dict, weights: dict = None) -> dict:
    """
    Combine multiple models with weights.
    weights: dict with keys 'poisson', 'dixon_coles', 'monte_carlo'
    """
    if weights is None:
        weights = {"poisson": 0.4, "monte_carlo": 0.6}
    
    # Poisson
    home_xg = home_stats.get("xG", 1.5)
    away_xg = away_stats.get("xG", 1.2)
    p_home, p_draw, p_away = match_probabilities(home_xg, away_xg)
    p_btts = btts_probability(home_xg, away_xg)
    p_over = over_probability(home_xg, away_xg, 2.5)
    
    poisson_probs = {"home_win": p_home, "draw": p_draw, "away_win": p_away, "btts": p_btts, "over_2_5": p_over}
    
    # Monte Carlo
    mc = monte_carlo_simulations(home_xg, away_xg)
    
    # Weighted average
    final = {}
    for key in poisson_probs:
        final[key] = weights["poisson"] * poisson_probs[key] + weights["monte_carlo"] * mc.get(key, 0)
    return final