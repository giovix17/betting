import pytest

from app.models.dixon_coles import fit_dixon_coles


def _matches_with_partial_dates():
    rows = []
    for index in range(20):
        row = {
            "home_team": "Alpha",
            "away_team": "Beta",
            "home_goals": index % 3,
            "away_goals": (index + 1) % 2,
        }
        if index < 19:
            row["date"] = f"2025-01-{(index % 28) + 1:02d}"
        rows.append(row)
    return rows


def test_dixon_coles_rejects_partially_dated_training_data():
    with pytest.raises(ValueError, match="dates must be supplied for every match"):
        fit_dixon_coles(_matches_with_partial_dates())
