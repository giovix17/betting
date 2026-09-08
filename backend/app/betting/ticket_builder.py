from typing import List, Dict, Any
from itertools import combinations

class TicketOptimizer:
    @staticmethod
    def evaluate_combination(selections: List[Dict[str, Any]], profile: str = "VALUE") -> Dict[str, Any]:
        total_odds = 1.0
        joint_probability = 1.0
        
        matches_seen = set()
        correlation_penalty = 1.0

        for sel in selections:
            total_odds *= sel["bookmaker_odds"]
            joint_probability *= sel["model_probability"]
            
            if sel["match_id"] in matches_seen:
                correlation_penalty *= 0.88
            matches_seen.add(sel["match_id"])

        adjusted_joint_prob = joint_probability * correlation_penalty
        expected_payout = adjusted_joint_prob * total_odds
        ticket_ev = round(expected_payout - 1.0, 4)
        fair_odds = round(1.0 / adjusted_joint_prob, 2) if adjusted_joint_prob > 0 else 999.0

        risk_score = min(10.0, round(1.0 + (total_odds / 2.5), 1))
        quality = max(0.0, min(100.0, round((ticket_ev * 150) + (adjusted_joint_prob * 100), 1)))

        return {
            "profile": profile,
            "selections": selections,
            "selections_count": len(selections),
            "total_odds": round(total_odds, 2),
            "joint_probability": round(adjusted_joint_prob, 4),
            "fair_odds": fair_odds,
            "ev": ticket_ev,
            "risk": risk_score,
            "quality": quality,
            "has_value": ticket_ev > 0.03
        }

    @classmethod
    def build_optimal_tickets(cls, candidate_bets: List[Dict[str, Any]]) -> Dict[str, Any]:
        if len(candidate_bets) < 2:
            return {"status": "NO_TICKETS_AVAILABLE", "reason": "Insufficient value candidates"}

        positive_bets = [b for b in candidate_bets if b.get("ev", 0) > 0]
        if not positive_bets:
            return {"status": "NO_TICKETS_AVAILABLE", "reason": "No positive EV bets found"}

        results = {}
        conservative_candidates = sorted(positive_bets, key=lambda x: x["model_probability"], reverse=True)[:4]
        if len(conservative_candidates) >= 2:
            best_cons = max([cls.evaluate_combination(list(c), "CONSERVATIVE") for c in combinations(conservative_candidates, 2)], key=lambda x: x["quality"])
            results["conservative"] = best_cons

        best_val = max([cls.evaluate_combination(list(c), "VALUE") for k in (2, 3) for c in combinations(positive_bets[:6], k)], key=lambda x: x["ev"])
        results["value"] = best_val

        return results
