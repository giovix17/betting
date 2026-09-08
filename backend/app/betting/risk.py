def kelly_stake(probability: float, odds: float, fraction: float = 0.25) -> float:
    """Return fraction of bankroll to stake using fractional Kelly."""
    if odds <= 1:
        return 0
    f = (probability * odds - 1) / (odds - 1)
    return max(0, f * fraction)