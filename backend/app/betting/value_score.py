import numpy as np

def value_score(ev: float, confidence: int, risk: int, robustness: float = 1.0) -> int:
    """Compute a 0-100 value score."""
    # Normalize EV to a 0-100 scale, assuming EV can range from -0.2 to 0.5
    ev_norm = max(0, min(100, (ev + 0.2) / 0.7 * 100))
    conf_factor = confidence / 100.0
    risk_factor = 1 - (risk - 1) / 9.0  # risk 1->1, risk 10->0
    score = ev_norm * 0.5 + conf_factor * 0.3 + risk_factor * 0.2
    return int(np.clip(score * robustness, 0, 100))