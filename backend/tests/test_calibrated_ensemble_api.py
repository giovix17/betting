from datetime import datetime

from app.api import historical_walkforward
from app.database.models import HistoricalMatch


class _Query:
    def __init__(self, rows):
        self.rows = rows
    def filter(self, *args, **kwargs):
        return self
    def order_by(self, *args, **kwargs):
        return self
    def all(self):
        return self.rows


class _Database:
    def __init__(self, rows):
        self.rows = rows
        self.saved = None
    def query(self, model):
        assert model is HistoricalMatch
        return _Query(self.rows)
    def add(self, item):
        self.saved = item
    def commit(self):
        pass
    def refresh(self, item):
        item.id = 42


def test_calibrated_ensemble_endpoint_persists_test_partition_metrics(monkeypatch):
    rows = [
        type("HistoricalRow", (), {
            "match_date": datetime(2025, 1, 1),
            "home_team": "Roma", "away_team": "Milan",
            "home_goals": 2, "away_goals": 1,
        })()
    ]
    db = _Database(rows)
    fake_result = {
        "status": "chronological_train_validation_test_research",
        "partitions": {
            "training": {"matches": 90},
            "validation": {"from": "2025-01-10"},
            "test": {"matches_available": 30, "matches_evaluated": 29},
        },
        "value_scanner_enabled": False,
    }
    monkeypatch.setattr(
        historical_walkforward, "run_calibrated_ensemble_backtest",
        lambda observations, **kwargs: fake_result,
    )

    result = historical_walkforward.run_historical_calibrated_ensemble(
        competition="SA", season="all", train_fraction=0.6,
        validation_fraction=0.2, db=db,
    )

    assert result["backtest_run_id"] == 42
    assert result["partitions"]["test"]["matches_evaluated"] == 29
    assert db.saved.training_matches == 90
    assert db.saved.test_matches_available == 30
    assert db.saved.test_matches_evaluated == 29
    assert db.saved.cutoff_date == datetime(2025, 1, 10)
    assert db.saved.status == "chronological_train_validation_test_research"


def test_calibrated_ensemble_route_is_registered_under_historical_api():
    from app.main import app

    assert any(
        route.path == "/api/historical/calibrated-ensemble"
        and "POST" in (getattr(route, "methods", None) or set())
        for route in app.routes
    )
