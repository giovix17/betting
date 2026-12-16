import json
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.historical_coverage import top_five_model_calibration
from app.database.models import Base, HistoricalBacktestRun, HistoricalModelRun


def test_top_five_calibration_uses_latest_saved_walk_forward_metrics_only():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalBacktestRun(
                competition="SA", season="all", training_matches=500,
                test_matches_available=200, test_matches_evaluated=180,
                cutoff_date=datetime(2026, 1, 1),
                metrics_json=json.dumps({
                    "aggregate_metrics": {
                        "log_loss": 0.98,
                        "brier_score": 0.19,
                        "brier_skill_vs_uniform": 0.12,
                        "top_class_expected_calibration_error": 0.04,
                    },
                    "fold_results": [{}, {}, {}, {}],
                }),
                status="walk_forward_completed",
            ),
            HistoricalBacktestRun(
                competition="SA", season="all", training_matches=550,
                test_matches_available=210, test_matches_evaluated=190,
                cutoff_date=datetime(2026, 6, 1),
                metrics_json=json.dumps({
                    "aggregate_metrics": {
                        "log_loss": 0.95,
                        "brier_score": 0.18,
                        "brier_skill_vs_uniform": 0.16,
                        "top_class_expected_calibration_error": 0.03,
                        "confidence_intervals_95": {
                            "log_loss": {"lower": 0.90, "upper": 1.00},
                            "brier_score": {"lower": 0.16, "upper": 0.20},
                        },
                    },
                    "fold_results": [{}, {}, {}, {}],
                }),
                status="walk_forward_completed",
            ),
            HistoricalModelRun(
                competition="SA", season="all", matches_used=700,
                first_match_date=datetime(2018, 8, 1),
                last_match_date=datetime(2026, 5, 1),
                model_json=json.dumps({"converged": True}),
                model_status="research_only_walk_forward_evaluated",
            ),
        ])
        db.commit()

        result = top_five_model_calibration(db)
        serie_a = next(item for item in result["leagues"] if item["competition"] == "SA")
        premier = next(item for item in result["leagues"] if item["competition"] == "PL")

        assert result["evaluated_leagues"] == 1
        assert serie_a["status"] == "evaluated"
        assert serie_a["validation"]["test_matches_evaluated"] == 190
        assert serie_a["validation"]["log_loss"] == 0.95
        assert serie_a["validation"]["folds_completed"] == 4
        assert serie_a["validation"]["confidence_intervals_95"]["log_loss"]["lower"] == 0.90
        assert serie_a["model"]["converged"] is True
        assert premier["status"] == "not_prepared"
        assert result["value_scanner_enabled"] is False
    engine.dispose()
