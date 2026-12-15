import pytest

import app.models.backtest as backtest
from app.models.backtest import (
    calculate_clv,
    chronological_train_validation_test_split,
    run_calibrated_ensemble_backtest,
)
from app.models.ensemble import blend_1x2_probabilities, temperature_scale_1x2


def _dated_rows(days=15):
    teams = [f"Team{i}" for i in range(10)]
    rows = []
    for day in range(days):
        for index in range(10):
            rows.append({
                "date": f"2025-01-{day + 1:02d}",
                "home_team": teams[index],
                "away_team": teams[(index + 1) % len(teams)],
                "home_goals": 2 if index % 3 == 0 else 1,
                "away_goals": 0 if index % 3 == 0 else 1,
            })
    return rows


def test_three_way_split_is_chronological_and_never_splits_a_matchday():
    train, validation, test = chronological_train_validation_test_split(_dated_rows())
    train_dates = {row["date"] for row in train}
    validation_dates = {row["date"] for row in validation}
    test_dates = {row["date"] for row in test}
    assert train_dates.isdisjoint(validation_dates)
    assert train_dates.isdisjoint(test_dates)
    assert validation_dates.isdisjoint(test_dates)
    assert max(train_dates) < min(validation_dates) < max(validation_dates) < min(test_dates)
    assert len(train) + len(validation) + len(test) == 150


def test_ensemble_blending_and_temperature_scaling_preserve_probability_mass():
    dc = {"home_win": 0.6, "draw": 0.2, "away_win": 0.2}
    poisson = {"home_win": 0.3, "draw": 0.4, "away_win": 0.3}
    blended = blend_1x2_probabilities(dc, poisson, 0.75)
    scaled = temperature_scale_1x2(blended, 0.8)
    assert blended["home_win"] == pytest.approx(0.525)
    assert sum(scaled.values()) == pytest.approx(1.0)
    assert scaled["home_win"] > scaled["draw"]


def test_ensemble_rejects_invalid_weights_and_temperature():
    valid = {"home_win": 0.4, "draw": 0.3, "away_win": 0.3}
    with pytest.raises(ValueError, match="weight"):
        blend_1x2_probabilities(valid, valid, 1.1)
    with pytest.raises(ValueError, match="temperature"):
        temperature_scale_1x2(valid, 0)


def test_calibrated_ensemble_tunes_on_validation_and_scores_untouched_test(monkeypatch):
    teams = {f"Team{i}": {"attack": 0.0, "defence": 0.0} for i in range(10)}
    fitted = {
        "converged": True, "teams": teams, "home_advantage": 0.1,
        "rho": -0.05, "optimizer_message": "converged", "matches_used": 90,
    }
    fit_calls = []

    def fake_fit(rows):
        fit_calls.append(rows)
        assert max(row["date"] for row in rows) == "2025-01-09"
        return fitted

    monkeypatch.setattr(backtest, "fit_dixon_coles", fake_fit)
    monkeypatch.setattr(backtest, "predict_match_probabilities", lambda *args: {
        "home_win": 0.62, "draw": 0.23, "away_win": 0.15,
    })

    result = run_calibrated_ensemble_backtest(_dated_rows())

    assert len(fit_calls) == 1
    assert result["calibrated"] is True
    assert result["partitions"]["training"]["matches"] == 90
    assert result["partitions"]["validation"]["matches_evaluated"] == 30
    assert result["partitions"]["test"]["matches_evaluated"] == 30
    assert result["partitions"]["test"]["metrics"]["matches_evaluated"] == 30
    assert 0 <= result["selected_parameters"]["dixon_coles_weight"] <= 1
    assert 0.65 <= result["selected_parameters"]["temperature"] <= 1.4
    assert result["value_scanner_enabled"] is False


def test_calibrated_ensemble_refuses_non_converged_training_fit(monkeypatch):
    monkeypatch.setattr(backtest, "fit_dixon_coles", lambda rows: {
        "converged": False, "teams": {}, "optimizer_message": "iteration limit",
    })
    with pytest.raises(ValueError, match="did not converge"):
        run_calibrated_ensemble_backtest(_dated_rows())


def test_clv_is_positive_when_taken_price_beats_closing_price():
    assert calculate_clv(2.2, 2.0) == 10.0
    assert calculate_clv(1.9, 2.0) == -5.0


@pytest.mark.parametrize("taken,closing", [
    (1, 2), (2, 1), (float("nan"), 2), (2, float("inf")), ("bad", 2),
])
def test_clv_rejects_invalid_or_missing_prices(taken, closing):
    with pytest.raises(ValueError):
        calculate_clv(taken, closing)
