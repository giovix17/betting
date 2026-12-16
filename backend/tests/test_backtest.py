import pytest

import app.models.backtest as backtest
from app.models.backtest import chronological_split, evaluate_1x2, walk_forward_splits, run_walk_forward_backtest


def _rows(days=10):
    rows = []
    for day in range(1, days + 1):
        for index in range(10):
            rows.append({
                "date": f"2025-01-{day:02d}",
                "home_team": f"Team{index}",
                "away_team": f"Team{(index + 1) % 10}",
                "home_goals": 2 if index % 3 == 0 else 1,
                "away_goals": 0 if index % 3 == 0 else 1,
            })
    return rows


def test_chronological_split_never_splits_same_matchday():
    train, test, cutoff = chronological_split(_rows(days=5), test_fraction=0.2)
    assert len(train) == 40
    assert len(test) == 10
    assert max(row["date"] for row in train) < cutoff.isoformat()
    assert min(row["date"] for row in test) >= cutoff.isoformat()


def test_chronological_split_rejects_insufficient_training_history():
    with pytest.raises(ValueError, match="training set is too small"):
        chronological_split(_rows(days=5), test_fraction=0.2, min_train_matches=50)


def test_multiclass_metrics_compare_against_uniform_baseline():
    actual = [{"home_goals": 2, "away_goals": 0}, {"home_goals": 0, "away_goals": 1}]
    predicted = [
        {"home_win": 0.8, "draw": 0.1, "away_win": 0.1},
        {"home_win": 0.1, "draw": 0.1, "away_win": 0.8},
    ]
    metrics = evaluate_1x2(actual, predicted)
    assert metrics["accuracy"] == 1.0
    assert metrics["log_loss"] < metrics["uniform_baseline_log_loss"]
    assert metrics["brier_score"] < metrics["uniform_baseline_brier"]
    assert metrics["brier_skill_vs_uniform"] > 0


def test_metrics_reject_probabilities_that_do_not_sum_to_one():
    with pytest.raises(ValueError, match="sum to one"):
        evaluate_1x2(
            [{"home_goals": 1, "away_goals": 0}],
            [{"home_win": 0.8, "draw": 0.2, "away_win": 0.2}],
        )


@pytest.mark.parametrize("probabilities", [
    {"home_win": float("nan"), "draw": 0.5, "away_win": 0.5},
    {"home_win": float("inf"), "draw": 0.0, "away_win": 0.0},
    {"home_win": -0.1, "draw": 0.6, "away_win": 0.5},
    {"home_win": 1.1, "draw": 0.0, "away_win": -0.1},
])
def test_metrics_reject_non_finite_or_out_of_range_probabilities(probabilities):
    with pytest.raises(ValueError, match="finite and bounded"):
        evaluate_1x2([{"home_goals": 1, "away_goals": 0}], [probabilities])


@pytest.mark.parametrize("bins", [0, -1, 1.5, True])
def test_metrics_reject_invalid_calibration_bin_count(bins):
    with pytest.raises(ValueError, match="positive integer"):
        evaluate_1x2(
            [{"home_goals": 1, "away_goals": 0}],
            [{"home_win": 0.5, "draw": 0.3, "away_win": 0.2}],
            bins=bins,
        )


def test_walk_forward_splits_are_expanding_and_never_split_matchdays():
    folds = walk_forward_splits(_rows(), n_splits=3, initial_train_fraction=0.5)
    assert len(folds) == 3
    assert [len(fold["train"]) for fold in folds] == [50, 60, 80]
    assert [len(fold["test"]) for fold in folds] == [10, 20, 20]
    for fold in folds:
        assert max(row["date"] for row in fold["train"]) < fold["cutoff_date"].isoformat()
        assert min(row["date"] for row in fold["test"]) == fold["cutoff_date"].isoformat()
    assert folds[0]["test"][-1]["date"] < folds[1]["cutoff_date"].isoformat()
    assert folds[1]["test"][-1]["date"] < folds[2]["cutoff_date"].isoformat()


@pytest.mark.parametrize("kwargs", [
    {"n_splits": 1, "initial_train_fraction": 0.6},
    {"n_splits": 9, "initial_train_fraction": 0.6},
    {"n_splits": 3, "initial_train_fraction": 0.2},
    {"n_splits": 3, "initial_train_fraction": 0.9},
])
def test_walk_forward_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        walk_forward_splits(_rows(), **kwargs)


def test_walk_forward_backtest_aggregates_out_of_sample_folds(monkeypatch):
    teams = {f"Team{index}": {"attack": 0.0, "defence": 0.0} for index in range(10)}
    fitted = {"converged": True, "teams": teams, "home_advantage": 0.1, "rho": -0.05}
    prediction_calls = []

    monkeypatch.setattr(backtest, "fit_dixon_coles", lambda rows: fitted)

    def fake_predict(*args):
        prediction_calls.append(args[1:])
        return {"home_win": 0.7, "draw": 0.2, "away_win": 0.1}

    monkeypatch.setattr(backtest, "predict_match_probabilities", fake_predict)

    result = run_walk_forward_backtest(_rows(), n_splits=3, initial_train_fraction=0.5)
    assert result["folds_completed"] == 3
    assert result["test_matches_evaluated"] == 50
    assert result["aggregate_metrics"]["matches_evaluated"] == 50
    assert result["status"] == "expanding_window_walk_forward_research"
    # Every evaluated fixture is predicted once and reused for pooled metrics.
    assert len(prediction_calls) == result["test_matches_evaluated"]


def test_metrics_include_95_percent_uncertainty_intervals():
    actual = [
        {"home_goals": 2, "away_goals": 0},
        {"home_goals": 0, "away_goals": 1},
        {"home_goals": 1, "away_goals": 1},
        {"home_goals": 1, "away_goals": 0},
    ]
    predicted = [
        {"home_win": 0.8, "draw": 0.1, "away_win": 0.1},
        {"home_win": 0.1, "draw": 0.1, "away_win": 0.8},
        {"home_win": 0.2, "draw": 0.6, "away_win": 0.2},
        {"home_win": 0.6, "draw": 0.2, "away_win": 0.2},
    ]

    metrics = evaluate_1x2(actual, predicted)
    intervals = metrics["confidence_intervals_95"]

    for key in ("accuracy", "brier_score", "log_loss"):
        interval = intervals[key]
        assert interval["lower"] <= metrics[key] <= interval["upper"]
        assert interval["sample_size"] == 4 if key != "accuracy" else interval["method"] == "wilson_score"

    assert all("accuracy_ci_95" in item for item in metrics["calibration_bins"])
    assert "Non correggono dipendenza temporale" in metrics["uncertainty_note"]


def test_mean_confidence_interval_is_unavailable_for_single_observation():
    metrics = evaluate_1x2(
        [{"home_goals": 1, "away_goals": 0}],
        [{"home_win": 0.6, "draw": 0.2, "away_win": 0.2}],
    )
    assert metrics["confidence_intervals_95"]["accuracy"]["lower"] is not None
    assert metrics["confidence_intervals_95"]["brier_score"]["lower"] is None
    assert metrics["confidence_intervals_95"]["log_loss"]["upper"] is None
