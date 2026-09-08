from typing import Dict, Any

class BettingEngine:
    @staticmethod
    def calculate_implied_probability(odds: float) -> float:
        if odds <= 1.0:
            return 1.0
        return 1.0 / odds

    @staticmethod
    def calculate_fair_odds(model_prob: float) -> float:
        if model_prob <= 0.0:
            return 999.0
        return round(1.0 / model_prob, 3)

    @staticmethod
    def calculate_ev(model_prob: float, bookmaker_odds: float) -> float:
        return round((model_prob * bookmaker_odds) - 1.0, 4)

    @staticmethod
    def calculate_edge(model_prob: float, implied_prob: float) -> float:
        return round(model_prob - implied_prob, 4)

    @classmethod
    def test_robustness(cls, base_prob: float, odds: float) -> str:
        ev_stress_5 = cls.calculate_ev(base_prob - 0.05, odds)
        ev_stress_3 = cls.calculate_ev(base_prob - 0.03, odds)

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

        risk_score = 10.0 - (value_score / 10.0)
        risk_score = max(1.0, min(round(risk_score, 1), 10.0))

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
