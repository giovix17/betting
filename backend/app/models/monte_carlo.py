import numpy as np
from typing import Dict


def monte_carlo_simulations(
    home_goals: float,
    away_goals: float,
    n_sims: int = 50_000,
    seed: int | None = None,
) -> Dict[str, float]:
    """Reproducible independent-Poisson simulation of core full-time markets."""
    if not np.isfinite(home_goals) or not np.isfinite(away_goals) or home_goals < 0 or away_goals < 0:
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


class MonteCarloEngine:
    """Compatibility wrapper for the original application interface."""

    def __init__(self, simulations: int = 50_000, seed: int | None = None):
        if simulations < 1:
            raise ValueError("simulations must be positive")
        self.simulations = simulations
        self.seed = seed

    def simulate_match(
        self,
        home_goals: float,
        away_goals: float,
        home_corners: float = 5.0,
        away_corners: float = 4.0,
    ) -> Dict[str, Dict[str, float]]:
        if not np.isfinite(home_corners) or not np.isfinite(away_corners) or home_corners < 0 or away_corners < 0:
            raise ValueError("expected corners cannot be negative or non-finite")
        result = monte_carlo_simulations(
            home_goals,
            away_goals,
            n_sims=self.simulations,
            seed=self.seed,
        )
        corner_rng = np.random.default_rng(np.random.SeedSequence(self.seed).spawn(1)[0])
        home_corner_samples = corner_rng.poisson(home_corners, self.simulations)
        away_corner_samples = corner_rng.poisson(away_corners, self.simulations)
        return {
            "1X2": {
                "1": result["home_win"],
                "X": result["draw"],
                "2": result["away_win"],
            },
            "goals": {
                "over_2_5": result["over_2_5"],
                "under_2_5": result["under_2_5"],
            },
            "btts": {"yes": result["btts"]},
            "corners": {
                "home_mean": float(np.mean(home_corner_samples)),
                "away_mean": float(np.mean(away_corner_samples)),
                "over_9_5": float(np.mean(home_corner_samples + away_corner_samples >= 10)),
            },
        }
