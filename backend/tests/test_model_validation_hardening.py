import math

import pytest

from app.models.backtest import evaluate_1x2
from app.models.dixon_coles import predict_goals


def test_dixon_coles_log_effects_allow_negative_values_and_return_positive_rates():
    home_rate, away_rate = predict_goals(
        home_attack=-0.2,
        home_defence=0.1,
        away_attack=0.3,
        away_defence=-0.1,
    )
    assert home_rate == pytest.approx(math.exp(-0.1))
    assert away_rate == pytest.approx(math.exp(0.2))
    assert home_rate > 0
    assert away_rate > 0


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_dixon_coles_log_effects_reject_non_finite_values(value):
    with pytest.raises(ValueError, match="must be finite"):
        predict_goals(value, 0.0, 0.0, 0.0)


@pytest.mark.parametrize(
    "actual",
    [
        {"home_goals": -1, "away_goals": 0},
        {"home_goals": 1.5, "away_goals": 0},
        {"home_goals": float("nan"), "away_goals": 0},
        {"home_goals": 1, "away_goals": float("inf")},
    ],
)
def test_backtest_metrics_reject_invalid_actual_scorelines(actual):
    with pytest.raises(ValueError, match="actual goal counts"):
        evaluate_1x2(
            [actual],
            [{"home_win": 0.5, "draw": 0.3, "away_win": 0.2}],
        )


def test_backtest_metrics_reject_missing_outcome_probability():
    with pytest.raises(ValueError, match="must include"):
        evaluate_1x2(
            [{"home_goals": 1, "away_goals": 0}],
            [{"home_win": 0.6, "draw": 0.4}],
        )
