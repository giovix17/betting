import pytest

from app.models.ensemble import (
    blend_1x2_probabilities,
    temperature_scale_1x2,
    ensemble_predict,
)
from app.betting.risk import kelly_stake


VALID = {"home_win": 0.4, "draw": 0.3, "away_win": 0.3}


@pytest.mark.parametrize("bad", [True, False, float("nan"), float("inf"), -0.1, 1.1, "bad", None])
def test_blend_rejects_invalid_weight_types_and_ranges(bad):
    with pytest.raises(ValueError):
        blend_1x2_probabilities(VALID, VALID, bad)


@pytest.mark.parametrize("bad", [
    {}, {"home_win": 0.4, "draw": 0.6}, {"home_win": 0.4, "draw": 0.3, "away_win": 0.2},
    {"home_win": True, "draw": 0.3, "away_win": 0.3},
    {"home_win": float("nan"), "draw": 0.3, "away_win": 0.7},
    {"home_win": -0.1, "draw": 0.5, "away_win": 0.6},
    {"home_win": 1.1, "draw": 0.0, "away_win": -0.1},
    [0.4, 0.3, 0.3],
])
def test_blend_rejects_incomplete_or_invalid_probability_distributions(bad):
    with pytest.raises(ValueError):
        blend_1x2_probabilities(bad, VALID)


@pytest.mark.parametrize("bad", [True, False, 0, -1, 4.1, float("nan"), float("inf"), "x", None])
def test_temperature_scaling_rejects_invalid_temperature(bad):
    with pytest.raises(ValueError):
        temperature_scale_1x2(VALID, bad)


@pytest.mark.parametrize("stats", [
    None, {},
    {"xG": True}, {"xG": float("nan")}, {"xG": float("inf")},
    {"xG": -0.1}, {"xG": "unknown"},
])
def test_independent_poisson_baseline_rejects_invalid_team_inputs(stats):
    with pytest.raises(ValueError):
        ensemble_predict(stats, {"xG": 1.0})


@pytest.mark.parametrize("probability,odds,fraction", [
    (True, 2.0, 0.25), (0.5, True, 0.25), (0.5, 2.0, True),
    (float("nan"), 2.0, 0.25), (0.5, float("inf"), 0.25),
    (0.5, 2.0, float("nan")), (-0.1, 2.0, 0.25),
    (1.1, 2.0, 0.25), (0.5, 1.0, 0.25),
    (0.5, 2.0, -0.1), (0.5, 2.0, 1.1),
])
def test_kelly_rejects_invalid_numeric_inputs(probability, odds, fraction):
    with pytest.raises(ValueError):
        kelly_stake(probability, odds, fraction)


def test_kelly_output_is_finite_nonnegative_and_capped_by_fraction():
    for probability in (0.0, 0.2, 0.5, 0.8, 1.0):
        result = kelly_stake(probability, 2.0, 0.25)
        assert 0.0 <= result <= 0.25


def test_independent_poisson_requires_both_home_and_away_xg():
    with pytest.raises(ValueError):
        ensemble_predict({"xG": 1.2}, {})
    with pytest.raises(ValueError):
        ensemble_predict({}, {"xG": 1.0})
