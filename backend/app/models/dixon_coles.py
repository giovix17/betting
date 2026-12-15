"""Dixon-Coles football score model with weighted maximum-likelihood fitting.

Input observations must be historical results with home/away team names,
integer goals and an optional ISO date. The fitted attack/defence effects are
identified by zero-sum constraints. This model is not calibrated for betting
until it passes chronological out-of-sample validation.
"""
from datetime import date, datetime
from math import exp

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return None


def _tau(home_goals, away_goals, home_lambda, away_lambda, rho):
    correction = np.ones(len(home_goals), dtype=float)
    low = (home_goals == 0) & (away_goals == 0)
    home_zero = (home_goals == 0) & (away_goals == 1)
    away_zero = (home_goals == 1) & (away_goals == 0)
    both_one = (home_goals == 1) & (away_goals == 1)
    correction[low] = 1.0 - home_lambda[low] * away_lambda[low] * rho
    correction[home_zero] = 1.0 + home_lambda[home_zero] * rho
    correction[away_zero] = 1.0 + away_lambda[away_zero] * rho
    correction[both_one] = 1.0 - rho
    return correction


def fit_dixon_coles(matches, xi=0.0065, max_iterations=2_000):
    """Fit team attack/defence, home advantage and rho from dated score rows.

    Each row requires home_team, away_team, home_goals and away_goals.
    Dates are recommended; if omitted, observations receive equal weight.
    """
    if not np.isfinite(xi) or xi < 0:
        raise ValueError("xi must be a finite non-negative number")
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
        raise ValueError("max_iterations must be a positive integer")
    if len(matches) < 20:
        raise ValueError("at least 20 historical matches are required")

    rows = []
    teams = set()
    parsed_dates = []
    for row in matches:
        home = str(row["home_team"]).strip()
        away = str(row["away_team"]).strip()
        raw_hg, raw_ag = row["home_goals"], row["away_goals"]
        hg, ag = int(raw_hg), int(raw_ag)
        if float(raw_hg) != hg or float(raw_ag) != ag:
            raise ValueError("goal counts must be integers")
        if not home or not away or home == away or hg < 0 or ag < 0:
            raise ValueError("invalid historical match observation")
        played = _parse_date(row.get("date"))
        rows.append((home, away, hg, ag, played))
        teams.update((home, away))
        if played is not None:
            parsed_dates.append(played)

    if parsed_dates and len(parsed_dates) != len(rows):
        raise ValueError(
            "historical dates must be supplied for every match or omitted for every match; "
            "partially dated datasets are not safe to time-weight"
        )

    team_names = sorted(teams)
    if len(team_names) < 2:
        raise ValueError("at least two distinct teams are required")
    team_index = {name: index for index, name in enumerate(team_names)}
    home_idx = np.array([team_index[row[0]] for row in rows], dtype=int)
    away_idx = np.array([team_index[row[1]] for row in rows], dtype=int)
    home_goals = np.array([row[2] for row in rows], dtype=int)
    away_goals = np.array([row[3] for row in rows], dtype=int)

    if parsed_dates:
        latest = max(parsed_dates)
        weights = np.array([
            exp(-xi * (latest - row[4]).days) if row[4] is not None else 1.0
            for row in rows
        ], dtype=float)
    else:
        weights = np.ones(len(rows), dtype=float)

    team_count = len(team_names)

    def unpack(parameters):
        home_advantage, rho = parameters[:2]
        attack_free = parameters[2:2 + team_count - 1]
        defence_free = parameters[2 + team_count - 1:]
        attack = np.append(attack_free, -np.sum(attack_free))
        defence = np.append(defence_free, -np.sum(defence_free))
        return home_advantage, rho, attack, defence

    def negative_log_likelihood(parameters):
        home_advantage, rho, attack, defence = unpack(parameters)
        home_lambda = np.exp(np.clip(home_advantage + attack[home_idx] - defence[away_idx], -8, 8))
        away_lambda = np.exp(np.clip(attack[away_idx] - defence[home_idx], -8, 8))
        correction = _tau(home_goals, away_goals, home_lambda, away_lambda, rho)
        if np.any(correction <= 0) or not np.all(np.isfinite(correction)):
            return 1e12
        log_home = home_goals * np.log(home_lambda) - home_lambda - gammaln(home_goals + 1)
        log_away = away_goals * np.log(away_lambda) - away_lambda - gammaln(away_goals + 1)
        return float(-np.sum(weights * (log_home + log_away + np.log(correction))))

    bounds = [(-2, 2), (-0.2, 0.2)] + [(-4, 4)] * (2 * (team_count - 1))
    # Sparse/uneven seasons can leave the first L-BFGS-B line search at a
    # poor starting point. Retry deterministic, bounded starts and retain
    # the best finite solution; never mark a failed fit as converged.
    starts = []
    for rho_start in (-0.05, 0.0, 0.05):
        initial = np.zeros(2 * team_count, dtype=float)
        initial[0] = 0.15
        initial[1] = rho_start
        starts.append(initial)
    results = []
    for initial in starts:
        candidate = minimize(
            negative_log_likelihood,
            initial,
            method="L-BFGS-B",
            bounds=bounds,
            options={"maxiter": max(max_iterations, 5000), "ftol": 1e-9, "gtol": 1e-6, "maxls": 50},
        )
        if np.isfinite(candidate.fun) and np.all(np.isfinite(candidate.x)):
            results.append(candidate)
        if candidate.success:
            break
    if not results:
        raise ArithmeticError("Dixon-Coles optimizer produced no finite solution")
    result = min(results, key=lambda candidate: float(candidate.fun))
    home_advantage, rho, attack, defence = unpack(result.x)

    return {
        "home_advantage": float(home_advantage),
        "rho": float(rho),
        "teams": {
            team: {"attack": float(attack[i]), "defence": float(defence[i])}
            for i, team in enumerate(team_names)
        },
        "weighted_log_likelihood": float(-result.fun),
        "matches_used": len(rows),
        "decay_xi": float(xi),
        "converged": bool(result.success),
        "optimizer_message": str(result.message),
    }


def dixon_coles_parameters(home_goals, away_goals, home_team, away_team):
    """Legacy signature retained but disabled: it lacks dated match observations."""
    raise NotImplementedError(
        "Use fit_dixon_coles(matches) with historical team-level score observations."
    )


def predict_goals(home_attack, home_defence, away_attack, away_defence):
    """Return independent-Poisson goal rates from log-scale team effects.

    Dixon-Coles attack/defence parameters are additive log-rate effects and
    may legitimately be negative. Home advantage is omitted by this legacy
    helper; use predict_score_matrix for the fitted home-advantage model.
    """
    values = (home_attack, home_defence, away_attack, away_defence)
    if any(not np.isfinite(value) for value in values):
        raise ValueError("attack and defence parameters must be finite")
    home_rate = exp(float(home_attack) - float(away_defence))
    away_rate = exp(float(away_attack) - float(home_defence))
    if not np.isfinite(home_rate) or not np.isfinite(away_rate):
        raise ArithmeticError("goal-rate calculation overflowed")
    return home_rate, away_rate


def predict_score_matrix(fitted, home_team, away_team, max_goals=15):
    """Return a normalized Dixon-Coles scoreline probability matrix."""
    if home_team == away_team:
        raise ValueError("home and away teams must be different")
    if isinstance(max_goals, bool) or not isinstance(max_goals, int) or max_goals < 1:
        raise ValueError("max_goals must be a positive integer")
    teams = fitted.get("teams", {})
    if home_team not in teams or away_team not in teams:
        raise KeyError("both teams must exist in the fitted model")

    home_advantage = float(fitted["home_advantage"])
    rho = float(fitted["rho"])
    home_attack = float(teams[home_team]["attack"])
    home_defence = float(teams[home_team]["defence"])
    away_attack = float(teams[away_team]["attack"])
    away_defence = float(teams[away_team]["defence"])

    if not all(np.isfinite(value) for value in (home_advantage, rho, home_attack, home_defence, away_attack, away_defence)):
        raise ValueError("fitted model parameters must be finite")
    if not -0.2 <= rho <= 0.2:
        raise ValueError("Dixon-Coles rho is outside the fitted parameter bounds")
    home_lambda = exp(home_advantage + home_attack - away_defence)
    away_lambda = exp(away_attack - home_defence)
    if not np.isfinite(home_lambda) or not np.isfinite(away_lambda) or home_lambda <= 0 or away_lambda <= 0:
        raise ArithmeticError("invalid expected-goal rate in fitted model")
    goals = np.arange(max_goals + 1)
    home_pmf = np.exp(goals * np.log(home_lambda) - home_lambda - gammaln(goals + 1))
    away_pmf = np.exp(goals * np.log(away_lambda) - away_lambda - gammaln(goals + 1))
    matrix = np.outer(home_pmf, away_pmf)

    home_grid, away_grid = np.indices(matrix.shape)
    correction = np.ones(matrix.shape, dtype=float)
    low = (home_grid == 0) & (away_grid == 0)
    home_zero = (home_grid == 0) & (away_grid == 1)
    away_zero = (home_grid == 1) & (away_grid == 0)
    both_one = (home_grid == 1) & (away_grid == 1)
    correction[low] = 1.0 - home_lambda * away_lambda * rho
    correction[home_zero] = 1.0 + home_lambda * rho
    correction[away_zero] = 1.0 + away_lambda * rho
    correction[both_one] = 1.0 - rho
    matrix *= correction
    if np.any(matrix < 0) or matrix.sum() <= 0:
        raise ArithmeticError("invalid Dixon-Coles score probability matrix")
    return matrix / matrix.sum()


def predict_match_probabilities(fitted, home_team, away_team, max_goals=15):
    matrix = predict_score_matrix(fitted, home_team, away_team, max_goals)
    return {
        "home_win": float(np.tril(matrix, k=-1).sum()),
        "draw": float(np.trace(matrix)),
        "away_win": float(np.triu(matrix, k=1).sum()),
        "btts": float(matrix[1:, 1:].sum()),
        "score_matrix": matrix.tolist(),
    }
