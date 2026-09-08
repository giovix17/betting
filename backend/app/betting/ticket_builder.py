from itertools import combinations
from typing import List, Dict, Any
import numpy as np

def build_smart_ticket(opportunities: List[Dict], mode: str = "VALUE") -> Dict:
    """
    Build a ticket from a list of opportunities.
    mode: "CONSERVATIVE", "VALUE", "AGGRESSIVE"
    """
    # Filter by minimum criteria
    filtered = [opp for opp in opportunities if opp.get("value_score", 0) > 70 and opp.get("ev", 0) > 0.05]
    
    if not filtered:
        return {"selections": [], "total_odds": 1.0, "estimated_prob": 0, "ev": 0, "risk": 10, "message": "No valid opportunities"}
    
    # Pick best opportunities based on value_score
    sorted_opps = sorted(filtered, key=lambda x: x["value_score"], reverse=True)
    
    if mode == "CONSERVATIVE":
        picks = sorted_opps[:2]
    elif mode == "VALUE":
        picks = sorted_opps[:4]
    else:  # AGGRESSIVE
        picks = sorted_opps[:6]
    
    # Compute combined probability (simple: assume independence for demonstration)
    combined_prob = np.prod([opp["probability"] for opp in picks])
    total_odds = 1.0 / combined_prob if combined_prob > 0 else 1.0
    combined_ev = (combined_prob * total_odds) - 1.0
    
    return {
        "selections": picks,
        "total_odds": round(total_odds, 2),
        "estimated_prob": round(combined_prob * 100, 2),
        "ev": round(combined_ev * 100, 2),
        "risk": int(np.mean([opp.get("risk", 5) for opp in picks])),
        "message": "Smart ticket built"
    }