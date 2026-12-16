"""Legacy descriptive ranking score; never a betting signal."""
import math


def value_score(ev: float, confidence: int, risk: int, robustness: float = 1.0) -> int:
    """Return a bounded research-ranking score, not a recommendation."""
    values = {"ev": ev, "confidence": confidence, "risk": risk, "robustness": robustness}
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number")
    if not 0 <= confidence <= 100:
        raise ValueError("confidence must be between 0 and 100")
    if not isinstance(risk, int) or not 1 <= risk <= 10:
        raise ValueError("risk must be an integer between 1 and 10")
    if not 0 <= robustness <= 1:
        raise ValueError("robustness must be between 0 and 1")

    ev_norm = max(0.0, min(100.0, (float(ev) + 0.2) / 0.7 * 100.0))
    conf_factor = float(confidence) / 100.0
    risk_factor = 1.0 - (risk - 1) / 9.0
    score = (ev_norm * 0.5 + conf_factor * 30.0 + risk_factor * 20.0) * float(robustness)
    return int(round(max(0.0, min(100.0, score))))
