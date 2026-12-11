import numpy as np
from typing import Dict


def monte_carlo_simulations(
    home_goals: float,
    away_goals: float,
    n_sims: int = 50_000,
    seed: int | None = None,
) -> Dict[str, float]:
    """Reproducible independent-Poisson simulation of core full-time markets."""
    if home_goals < 0 or away_goals < 0:
        raise ValueError("expected goals cannot be negative")
    if n_sims < 1:
        raise ValueError("n_sims must be positive")

    rng = np.random.default_rng(seed)
    home_scores = rng.poisson(home_goals, n_sims)
    away_scores = rng.poisson(away_goals, n_sims)
    total_goals = home_scores + away_scores

    return {
        "home_win": float(np.mean(home_scores > away_scores)),
        "draw": float(np.mean(home_scores == away_scores)),
        "away_win": float(np.mean(home_scores < away_scores)),
        "over_2_5": float(np.mean(total_goals >= 3)),
        "under_2_5": float(np.mean(total_goals <= 2)),
        "btts": float(np.mean((home_scores > 0) & (away_scores > 0))),
        "simulations": int(n_sims),
        "seed": seed,
    }
