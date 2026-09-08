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
