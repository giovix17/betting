"""Dixon-Coles estimation entry points.

The former implementation returned hard-coded attack/defence values. That is
not an estimate. Until a validated historical match dataset is supplied, fail
explicitly rather than presenting fabricated parameters as model output.
"""


def dixon_coles_parameters(home_goals, away_goals, home_team, away_team):
    raise NotImplementedError(
        "Dixon-Coles MLE requires historical, dated home/away score observations; "
        "no fitted parameters are available from the current data store."
    )


def predict_goals(home_attack, home_defence, away_attack, away_defence):
    values = (home_attack, home_defence, away_attack, away_defence)
    if any(value < 0 for value in values):
        raise ValueError("attack and defence parameters cannot be negative")
    return home_attack * away_defence, away_attack * home_defence
