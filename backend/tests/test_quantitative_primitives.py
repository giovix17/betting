import pytest
import numpy as np

from app.betting.fair_odds import (
    edge,
    ev,
    fair_odds,
    implied_probability,
    remove_overround,
)
from app.models.dixon_coles import dixon_coles_parameters, fit_dixon_coles, predict_match_probabilities
from app.models.monte_carlo import monte_carlo_simulations
from app.models.poisson import btts_probability, match_probabilities, over_probability, score_matrix


def test_decimal_odds_primitives():
    assert implied_probability(2.0) == pytest.approx(0.5)
    assert fair_odds(0.5) == pytest.approx(2.0)
    assert ev(0.5, 2.2) == pytest.approx(0.1)
    assert edge(0.55, 0.5) == pytest.approx(0.05)


@pytest.mark.parametrize("odds", [0, 1, -2])
def test_invalid_decimal_odds_are_rejected(odds):
    with pytest.raises(ValueError):
        implied_probability(odds)


@pytest.mark.parametrize("probability", [-0.01, 1.01])
def test_invalid_probability_is_rejected(probability):
    with pytest.raises(ValueError):
        fair_odds(probability)


def test_non_finite_pricing_inputs_are_rejected():
    with pytest.raises(ValueError):
        fair_odds(float("nan"))
    with pytest.raises(ValueError):
        implied_probability(float("inf"))
    with pytest.raises(ValueError):
        remove_overround([0.5, float("nan")])


def test_overround_removal_normalizes_complete_market():
    normalized = remove_overround([0.52, 0.28, 0.25])
    assert sum(normalized) == pytest.approx(1.0)


def test_poisson_score_matrix_and_1x2_sum_to_one():
    matrix = score_matrix(1.45, 1.1, max_goals=20)
    assert matrix.sum() == pytest.approx(1.0)
    probabilities = match_probabilities(1.45, 1.1, max_goals=20)
    assert sum(probabilities) == pytest.approx(1.0)
    assert all(0 <= value <= 1 for value in probabilities)


def test_poisson_market_probabilities_are_bounded():
    assert 0 <= btts_probability(1.4, 1.0) <= 1
    assert 0 <= over_probability(1.4, 1.0, 2.5) <= 1
    with pytest.raises(ValueError):
        score_matrix(float("nan"), 1.0)


def test_monte_carlo_is_reproducible_with_seed():
    first = monte_carlo_simulations(1.4, 1.0, n_sims=20_000, seed=123)
    second = monte_carlo_simulations(1.4, 1.0, n_sims=20_000, seed=123)
    assert first == second
    assert first["simulations"] == 20_000


def test_dixon_coles_does_not_return_fake_parameters():
    with pytest.raises(NotImplementedError):
        dixon_coles_parameters([], [], "Home", "Away")


def test_dixon_coles_fits_parameters_from_historical_results():
    rng = np.random.default_rng(42)
    teams = ["A", "B", "C", "D"]
    observations = []
    for round_number in range(8):
        for home in teams:
            for away in teams:
                if home == away:
                    continue
                observations.append({
                    "home_team": home,
                    "away_team": away,
                    "home_goals": int(rng.poisson(1.45)),
                    "away_goals": int(rng.poisson(1.05)),
                    "date": f"2025-{1 + round_number // 3:02d}-{1 + (round_number % 3) * 7:02d}",
                })
    fitted = fit_dixon_coles(observations)
    assert fitted["matches_used"] == len(observations)
    assert set(fitted["teams"]) == set(teams)
    assert -0.2 <= fitted["rho"] <= 0.2
    assert np.isfinite(fitted["weighted_log_likelihood"])
    assert sum(team["attack"] for team in fitted["teams"].values()) == pytest.approx(0.0)
    assert sum(team["defence"] for team in fitted["teams"].values()) == pytest.approx(0.0)
    predicted = predict_match_probabilities(fitted, "A", "B")
    assert predicted["home_win"] + predicted["draw"] + predicted["away_win"] == pytest.approx(1.0)
    assert 0 <= predicted["btts"] <= 1


def test_dixon_coles_retries_deterministic_optimizer_starts_and_returns_finite_fit():
    from datetime import date, timedelta
    from app.models.dixon_coles import fit_dixon_coles

    teams = ["Atalanta", "Bologna", "Inter", "Roma"]
    rows = []
    start = date(2024, 8, 1)
    scores = [(2, 0), (1, 1), (0, 1), (2, 2), (3, 1), (0, 0), (1, 0), (1, 2)]
    for index in range(80):
        home = teams[index % len(teams)]
        away = teams[(index * 3 + 1) % len(teams)]
        if home == away:
            away = teams[(teams.index(away) + 1) % len(teams)]
        hg, ag = scores[index % len(scores)]
        rows.append({
            "date": (start + timedelta(days=index * 3)).isoformat(),
            "home_team": home,
            "away_team": away,
            "home_goals": hg,
            "away_goals": ag,
        })

    fitted = fit_dixon_coles(rows)

    assert fitted["converged"] is True
    assert len(fitted["teams"]) == 4
    assert fitted["optimizer_message"]
    assert fitted["weighted_log_likelihood"] == fitted["weighted_log_likelihood"]


def test_dixon_coles_optimizer_respects_configured_iteration_budget(monkeypatch):
    from types import SimpleNamespace
    import app.models.dixon_coles as model

    observed = []
    def fake_minimize(objective, initial, method, bounds, options):
        observed.append(options["maxiter"])
        return SimpleNamespace(
            fun=1.0, x=np.asarray(initial, dtype=float),
            success=True, message="test convergence",
        )
    monkeypatch.setattr(model, "minimize", fake_minimize)
    rows = [
        {"home_team": "A", "away_team": "B", "home_goals": 1, "away_goals": 0}
        for _ in range(20)
    ]
    fitted = model.fit_dixon_coles(rows, max_iterations=123)
    assert observed == [123]
    assert fitted["converged"] is True
