from app.betting.engine import BettingEngine
from app.models.monte_carlo import MonteCarloEngine

def test_ev_calculation():
    ev = BettingEngine.calculate_ev(0.60, 2.00)
    assert ev == 0.20

def test_fair_odds():
    fair = BettingEngine.calculate_fair_odds(0.50)
    assert fair == 2.00

def test_robustness_classification():
    status = BettingEngine.test_robustness(0.60, 2.00)
    assert status == "ROBUST"

def test_monte_carlo_law_of_large_numbers():
    mc = MonteCarloEngine(simulations=50000)
    res = mc.simulate_match(1.5, 1.0, 5.0, 4.0)
    p_sum = res["1X2"]["1"] + res["1X2"]["X"] + res["1X2"]["2"]
    assert abs(p_sum - 1.0) < 1e-4


def test_invalid_decimal_odds_are_rejected_instead_of_becoming_certain_probability():
    import pytest

    for odds in (1.0, 0.0, -2.0, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            BettingEngine.calculate_implied_probability(odds)
        with pytest.raises(ValueError):
            BettingEngine.calculate_ev(0.5, odds)


def test_fair_odds_reject_invalid_probabilities_and_zero_is_infinite():
    import math
    import pytest

    assert math.isinf(BettingEngine.calculate_fair_odds(0.0))
    for probability in (-0.1, 1.1, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            BettingEngine.calculate_fair_odds(probability)


def test_ev_and_edge_reject_invalid_probabilities():
    import pytest

    with pytest.raises(ValueError):
        BettingEngine.calculate_ev(1.2, 2.0)
    with pytest.raises(ValueError):
        BettingEngine.calculate_edge(0.5, -0.1)


def test_robustness_handles_low_probabilities_without_invalid_stress_inputs():
    assert BettingEngine.test_robustness(0.02, 10.0) == "FRAGILE"


def test_value_score_rejects_non_finite_or_out_of_range_inputs():
    import pytest

    with pytest.raises(ValueError):
        BettingEngine.compute_value_score(float("nan"), 0.1, 80, "ROBUST")
    with pytest.raises(ValueError):
        BettingEngine.compute_value_score(0.1, 1.5, 80, "ROBUST")
    with pytest.raises(ValueError):
        BettingEngine.compute_value_score(0.1, 0.1, 101, "ROBUST")
