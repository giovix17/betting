import numpy as np
from scipy.stats import poisson
from typing import Tuple

def poisson_goal_expectancy(home_xg: float, away_xg: float) -> Tuple[float, float]:
    """Return expected goals for home and away."""
    return home_xg, away_xg

def match_probabilities(home_goals: float, away_goals: float, max_goals: int = 10):
    """Compute probabilities of home win, draw, away win and exact scores."""
    home_probs = poisson.pmf(np.arange(max_goals+1), home_goals)
    away_probs = poisson.pmf(np.arange(max_goals+1), away_goals)
    
    p_home = np.sum(home_probs[i] * np.sum(away_probs[:i]) for i in range(1, max_goals+1))
    p_draw = np.sum(home_probs[i] * away_probs[i] for i in range(max_goals+1))
    p_away = 1 - p_home - p_draw
    
    return p_home, p_draw, p_away

def btts_probability(home_goals: float, away_goals: float, max_goals: int = 10):
    """Probability both teams score at least one goal."""
    home_probs = poisson.pmf(np.arange(max_goals+1), home_goals)
    away_probs = poisson.pmf(np.arange(max_goals+1), away_goals)
    p_btts = 1 - (home_probs[0] + away_probs[0] - home_probs[0]*away_probs[0])
    return p_btts

def over_probability(home_goals: float, away_goals: float, line: float, max_goals: int = 15):
    """Probability total goals > line."""
    total_probs = np.convolve(poisson.pmf(np.arange(max_goals+1), home_goals),
                              poisson.pmf(np.arange(max_goals+1), away_goals))[:max_goals+1]
    return 1 - np.sum(total_probs[:int(np.floor(line))+1])