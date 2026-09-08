import numpy as np
from typing import Dict, Any

class MonteCarloEngine:
    def __init__(self, simulations: int = 50000):
        self.simulations = simulations

    def simulate_match(self, lambda_home: float, mu_away: float, home_corner_l: float, away_corner_l: float) -> Dict[str, Any]:
        # Simulazione vettorizzata di 50.000 esiti
        home_goals = np.random.poisson(lam=lambda_home, size=self.simulations)
        away_goals = np.random.poisson(lam=mu_away, size=self.simulations)
        
        home_corners = np.random.poisson(lam=home_corner_l, size=self.simulations)
        away_corners = np.random.poisson(lam=away_corner_l, size=self.simulations)

        total_goals = home_goals + away_goals
        total_corners = home_corners + away_corners

        p_home_win = float(np.mean(home_goals > away_goals))
        p_draw = float(np.mean(home_goals == away_goals))
        p_away_win = float(np.mean(home_goals < away_goals))

        p_over_1_5 = float(np.mean(total_goals > 1.5))
        p_over_2_5 = float(np.mean(total_goals > 2.5))
        p_under_2_5 = float(np.mean(total_goals < 2.5))
        p_btts_yes = float(np.mean((home_goals > 0) & (away_goals > 0)))

        p_corner_over_8_5 = float(np.mean(total_corners > 8.5))
        p_corner_over_9_5 = float(np.mean(total_corners > 9.5))

        return {
            "simulations": self.simulations,
            "1X2": {"1": p_home_win, "X": p_draw, "2": p_away_win},
            "TOTAL_GOALS": {
                "OVER_1.5": p_over_1_5,
                "OVER_2.5": p_over_2_5,
                "UNDER_2.5": p_under_2_5
            },
            "BTTS": {"YES": p_btts_yes, "NO": 1.0 - p_btts_yes},
            "CORNERS": {
                "OVER_8.5": p_corner_over_8_5,
                "OVER_9.5": p_corner_over_9_5
            }
        }
