import numpy as np
from scipy.stats import poisson
from typing import Tuple


def poisson_goal_expectancy(home_xg: float, away_xg: float) -> Tuple[float, float]:
    if not np.isfinite(home_xg) or not np.isfinite(away_xg) or home_xg < 0 or away_xg < 0:
        raise ValueError("expected goals cannot be negative")
    return float(home_xg), float(away_xg)


def score_matrix(home_xg: float, away_xg: float, max_goals: int = 15) -> np.ndarray:
    """Joint independent-Poisson score matrix, normalized for finite truncation."""
    if not np.isfinite(home_xg) or not np.isfinite(away_xg) or home_xg < 0 or away_xg < 0:
        raise ValueError("expected goals must be finite and non-negative")
    if max_goals < 1:
        raise ValueError("max_goals must be positive")
    goals = np.arange(max_goals + 1)
    home = poisson.pmf(goals, home_xg)
    away = poisson.pmf(goals, away_xg)
    matrix = np.outer(home, away)
    mass = float(matrix.sum())
    if mass <= 0:
        raise ArithmeticError("score probability matrix has no probability mass")
    return matrix / mass


def match_probabilities(home_goals: float, away_goals: float, max_goals: int = 15):
    """Return home/draw/away probabilities from a truncated score matrix."""
    matrix = score_matrix(home_goals, away_goals, max_goals)
    home_win = float(np.tril(matrix, k=-1).sum())
    away_win = float(np.triu(matrix, k=1).sum())
    draw = float(np.trace(matrix))
    return home_win, draw, away_win


def btts_probability(home_goals: float, away_goals: float, max_goals: int = 15):
    matrix = score_matrix(home_goals, away_goals, max_goals)
    return float(matrix[1:, 1:].sum())


def over_probability(home_goals: float, away_goals: float, line: float, max_goals: int = 20):
    """Probability total goals exceed a line (push handling is market-specific)."""
    if not np.isfinite(line) or line < 0:
        raise ValueError("goal line cannot be negative")
    matrix = score_matrix(home_goals, away_goals, max_goals)
    scores = np.add.outer(np.arange(max_goals + 1), np.arange(max_goals + 1))
    return float(matrix[scores > line].sum())
