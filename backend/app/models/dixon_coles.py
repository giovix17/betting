import numpy as np
from scipy.stats import poisson

def tau_correction(x: int, y: int, lambda_: float, mu: float, rho: float) -> float:
    if x == 0 and y == 0:
        return 1.0 - (lambda_ * mu * rho)
    elif x == 0 and y == 1:
        return 1.0 + (lambda_ * rho)
    elif x == 1 and y == 0:
        return 1.0 + (mu * rho)
    elif x == 1 and y == 1:
        return 1.0 - rho
    return 1.0

def build_score_matrix(lambda_home: float, mu_away: float, rho: float = -0.04, max_goals: int = 10) -> np.ndarray:
    matrix = np.zeros((max_goals, max_goals))
    for x in range(max_goals):
        for y in range(max_goals):
            p_x = poisson.pmf(x, lambda_home)
            p_y = poisson.pmf(y, mu_away)
            adj = tau_correction(x, y, lambda_home, mu_away, rho)
            matrix[x, y] = p_x * p_y * max(adj, 0.0)
    total = np.sum(matrix)
    if total > 0:
        matrix /= total
    return matrix
