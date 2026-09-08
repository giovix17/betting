import numpy as np
from scipy.stats import poisson
from typing import Dict, Any

def monte_carlo_simulations(home_goals: float, away_goals: float, n_sims: int = 10000) -> Dict[str, float]:
    """Run Monte Carlo simulations to generate market probabilities."""
    home_scores = np.random.poisson(home_goals, n_sims)
    away_scores = np.random.poisson(away_goals, n_sims)
    
    total_goals = home_scores + away_scores
    
    results = {
        "home_win": np.mean(home_scores > away_scores),
        "draw": np.mean(home_scores == away_scores),
        "away_win": np.mean(home_scores < away_scores),
        "over_2_5": np.mean(total_goals > 2.5),
        "under_2_5": np.mean(total_goals <= 2.5),
        "btts": np.mean((home_scores > 0) & (away_scores > 0)),
    }
    return results