def implied_probability(odds: float) -> float:
    return 1.0 / odds

def fair_odds(probability: float) -> float:
    return 1.0 / probability if probability > 0 else float('inf')

def ev(probability: float, odds: float) -> float:
    return probability * odds - 1.0

def edge(probability: float, implied_prob: float) -> float:
    return probability - implied_prob