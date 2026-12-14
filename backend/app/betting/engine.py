import math
from typing import Dict, Any


def _validate_probability(value: float, name: str = "probability") -> None:
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be finite and between 0 and 1")


def _validate_decimal_odds(value: float) -> None:
    if not math.isfinite(value) or value <= 1.0:
        raise ValueError("decimal odds must be finite and greater than 1")


class BettingEngine:
    """Legacy mathematical helpers with strict input validation.

    These functions do not establish that a model is calibrated or that a price
    is available to place. Production scanner gates live in the analysis API.
    """

    @staticmethod
    def calculate_implied_probability(odds: float) -> float:
        _validate_decimal_odds(odds)
        return 1.0 / odds

    @staticmethod
    def calculate_fair_odds(model_prob: float) -> float:
        _validate_probability(model_prob, "model probability")
        return 1.0 / model_prob if model_prob > 0 else float("inf")

    @staticmethod
    def calculate_ev(model_prob: float, bookmaker_odds: float) -> float:
        _validate_probability(model_prob, "model probability")
        _validate_decimal_odds(bookmaker_odds)
        return round((model_prob * bookmaker_odds) - 1.0, 4)

    @staticmethod
    def calculate_edge(model_prob: float, implied_prob: float) -> float:
        _validate_probability(model_prob, "model probability")
        _validate_probability(implied_prob, "implied probability")
        return round(model_prob - implied_prob, 4)

    @classmethod
    def test_robustness(cls, base_prob: float, odds: float) -> str:
        _validate_probability(base_prob, "base probability")
        _validate_decimal_odds(odds)
        ev_stress_5 = cls.calculate_ev(max(0.0, base_prob - 0.05), odds)
        ev_stress_3 = cls.calculate_ev(max(0.0, base_prob - 0.03), odds)

        if ev_stress_5 > 0:
            return "ROBUST"
        elif ev_stress_3 > 0:
            return "MODERATE"
        return "FRAGILE"

    @classmethod
    def compute_value_score(
        cls,
        ev: float,
        edge: float,
        data_confidence: float,
        robustness: str,
        sample_size: int = 38
    ) -> Dict[str, Any]:
        if not math.isfinite(ev):
            raise ValueError("expected value must be finite")
        if not math.isfinite(edge) or not -1.0 <= edge <= 1.0:
            raise ValueError("edge must be finite and between -1 and 1")
        if not math.isfinite(data_confidence) or not 0.0 <= data_confidence <= 100.0:
            raise ValueError("data confidence must be between 0 and 100")
        if isinstance(sample_size, bool) or not isinstance(sample_size, int) or sample_size < 0:
            raise ValueError("sample size must be a non-negative integer")
        if ev <= 0 or edge <= 0:
            return {
                "value_score": 0.0,
                "confidence_score": round(data_confidence, 1),
                "risk_score": 9.0,
                "verdict": "NO BET"
            }

        ev_component = min(max(ev / 0.20, 0.0), 1.0) * 40.0
        edge_component = min(max(edge / 0.10, 0.0), 1.0) * 25.0
        data_comp = (data_confidence / 100.0) * 20.0
        robustness_weights = {"ROBUST": 15.0, "MODERATE": 8.0, "FRAGILE": 0.0}
        rob_comp = robustness_weights.get(robustness, 0.0)
        sample_penalty = 1.0 if sample_size >= 25 else (sample_size / 25.0)
        raw_score = (ev_component + edge_component + data_comp + rob_comp) * sample_penalty
        value_score = round(min(max(raw_score, 0.0), 100.0), 1)
        risk_score = max(1.0, min(round(10.0 - (value_score / 10.0), 1), 10.0))

        if value_score >= 75.0 and robustness == "ROBUST":
            verdict = "BET"
        elif value_score >= 60.0:
            verdict = "SMALL BET"
        else:
            verdict = "NO BET"

        return {
            "value_score": value_score,
            "confidence_score": round(data_confidence, 1),
            "risk_score": risk_score,
            "verdict": verdict
        }
