from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.historical_coverage import top_five_historical_coverage
from app.database.models import Base, HistoricalMatch


def test_top_five_coverage_reports_observed_rows_without_inventing_missing_leagues():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalMatch(
                fingerprint="a" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="Team A", away_team="Team B",
                home_goals=2, away_goals=1, source="openfootball/football.json CC0",
            ),
            HistoricalMatch(
                fingerprint="b" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 24), home_team="Team C", away_team="Team D",
                home_goals=0, away_goals=0, source="openfootball/football.json CC0",
            ),
        ])
        db.commit()

        result = top_five_historical_coverage(db)

        assert result["total_matches"] == 2
        assert result["seasons_available"] == 1
        serie_a = next(item for item in result["leagues"] if item["competition"] == "SA")
        premier_league = next(item for item in result["leagues"] if item["competition"] == "PL")
        assert serie_a["matches"] == 2
        assert serie_a["seasons"][0]["matches"] == 2
        assert serie_a["seasons"][0]["from"] == "2024-08-17"
        assert serie_a["seasons"][0]["to"] == "2024-08-24"
        assert serie_a["seasons"][0]["distinct_sources"] == 1
        assert premier_league["matches"] == 0
        assert premier_league["status"] == "no_data"
        assert premier_league["seasons"] == []
    engine.dispose()


def test_historical_archive_audit_flags_duplicates_name_variants_gaps_and_extreme_scores():
    from app.api.historical_coverage import historical_archive_audit

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalMatch(
                fingerprint="c" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="Inter", away_team="Juventus",
                home_goals=2, away_goals=1, source="source-a",
            ),
            HistoricalMatch(
                fingerprint="d" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="INTER", away_team="Juventus",
                home_goals=2, away_goals=1, source="source-b",
            ),
            HistoricalMatch(
                fingerprint="e" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 10, 1), home_team="AC Milan", away_team="Roma",
                home_goals=11, away_goals=0, source="source-a",
            ),
        ])
        db.commit()
        result = historical_archive_audit(db)
        checks = result["checks"]
        assert result["records_audited"] == 3
        assert checks["duplicate_fixture_identity"]["count"] == 1
        assert checks["conflicting_scorelines_for_same_fixture"]["count"] == 0
        assert checks["possible_home_away_reversals"]["count"] == 0
        assert checks["outcome_distribution"]["home_wins"] == 3
        assert checks["team_name_variants_after_basic_normalization"]["count"] >= 1
        assert checks["extreme_score_over_10_goals"]["count"] == 1
        assert checks["observed_date_gaps_over_21_days"]["count"] == 1
        assert len(checks["source_distribution"]) == 2
        assert "read-only" in result["policy"]
    engine.dispose()


def test_historical_audit_flags_season_label_outside_conventional_window():
    from app.api.historical_coverage import historical_archive_audit

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(HistoricalMatch(
            fingerprint="f" * 64, competition="PL", season="2024-2025",
            match_date=datetime(2025, 7, 10), home_team="Arsenal", away_team="Chelsea",
            home_goals=1, away_goals=0, source="test",
        ))
        db.commit()
        result = historical_archive_audit(db)
        assert result["checks"]["season_label_date_outliers"]["count"] == 1
    engine.dispose()


def test_historical_audit_separates_conflicting_results_from_reversed_fixtures():
    from app.api.historical_coverage import historical_archive_audit

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalMatch(
                fingerprint="1" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 9, 1), home_team="Inter", away_team="Milan",
                home_goals=2, away_goals=0, source="source-a",
            ),
            HistoricalMatch(
                fingerprint="2" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 9, 1), home_team="Inter", away_team="Milan",
                home_goals=1, away_goals=0, source="source-b",
            ),
            HistoricalMatch(
                fingerprint="3" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 9, 1), home_team="Milan", away_team="Inter",
                home_goals=0, away_goals=1, source="source-c",
            ),
        ])
        db.commit()
        checks = historical_archive_audit(db)["checks"]
        assert checks["conflicting_scorelines_for_same_fixture"]["count"] == 1
        assert checks["possible_home_away_reversals"]["count"] == 1
    engine.dispose()
