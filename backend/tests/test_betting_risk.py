import pytest

from app.betting.risk import kelly_stake


def test_kelly_stake_returns_zero_when_no_positive_edge_exists():
    assert kelly_stake(0.4, 2.0) == 0.0


def test_kelly_stake_validates_probability_odds_and_fraction():
    for probability, odds, fraction in [
        (-0.1, 2.0, 0.25), (1.1, 2.0, 0.25),
        (0.5, 1.0, 0.25), (0.5, float("nan"), 0.25),
        (0.5, 2.0, -0.1), (0.5, 2.0, 1.1),
    ]:
        with pytest.raises(ValueError):
            kelly_stake(probability, odds, fraction)


def test_kelly_stake_never_exceeds_configured_fraction():
    assert 0.0 <= kelly_stake(0.8, 2.0, 0.25) <= 0.25
