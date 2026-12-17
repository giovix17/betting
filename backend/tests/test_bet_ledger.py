from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.bet_ledger import BetCreate, BetSettlement, create_bet, settle_bet, bet_ledger_analytics
from app.database.models import Base, OddsSnapshot


def _snapshot(event_id, selection, odds, fetched_at, kickoff):
    return OddsSnapshot(
        event_id=event_id,
        event=f"{event_id} home vs away",
        league="Serie A",
        commence_time=kickoff,
        market="1x2",
        selection=selection,
        bookmaker="sisal",
        bookmaker_country="IT",
        scope="match",
        period="full_time",
        derived_from=None,
        playable_it=True,
        odds=odds,
        is_stale=False,
        source="odds-aggregator",
        fetched_at=fetched_at,
    )


def test_actual_bet_ledger_records_settlement_and_real_pre_kickoff_clv():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime.utcnow() - timedelta(days=1)
    placed_at = kickoff - timedelta(hours=5)
    with Session(engine) as db:
        db.add_all([
            _snapshot("evt-1", "HOME", 2.10, kickoff - timedelta(hours=4), kickoff),
            _snapshot("evt-1", "HOME", 1.90, kickoff - timedelta(minutes=5), kickoff),
            _snapshot("evt-1", "DRAW", 3.40, kickoff - timedelta(minutes=5), kickoff),
        ])
        db.commit()

        created = create_bet(BetCreate(
            event_id="evt-1",
            event="Home FC vs Away FC",
            league="Serie A",
            market="1X2",
            selection="HOME",
            odds=2.20,
            stake=10,
            placed_at=placed_at,
            kickoff=kickoff,
        ), db)
        bet = created["bet"]
        assert bet["bookmaker"] == "sisal"
        assert bet["status"] == "open"
        assert bet["clv"]["available"] is True
        assert bet["clv"]["closing_odds"] == 1.9
        assert bet["clv"]["clv_percent"] > 0

        settled = settle_bet(bet["id"], BetSettlement(result="won"), db)
        assert settled["bet"]["profit"] == 12.0
        assert settled["bet"]["status"] == "won"

        analytics = bet_ledger_analytics(db)
        assert analytics["bets_total"] == 1
        assert analytics["bets_settled"] == 1
        assert analytics["total_staked"] == 10.0
        assert analytics["net_profit"] == 12.0
        assert analytics["roi_percent"] == 120.0
        assert analytics["by_league"][0]["league"] == "Serie A"
        assert analytics["by_league"][0]["wins"] == 1
        assert analytics["by_league"][0]["net_profit"] == 12.0
        assert analytics["clv_observations"] == 1
    engine.dispose()


def test_clv_is_unavailable_without_matching_pre_kickoff_snapshot():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime.utcnow() - timedelta(days=1)
    with Session(engine) as db:
        created = create_bet(BetCreate(
            event_id="evt-no-history",
            event="Home FC vs Away FC",
            market="1x2",
            selection="HOME",
            odds=2.0,
            stake=5,
            placed_at=kickoff - timedelta(hours=2),
            kickoff=kickoff,
        ), db)
        assert created["bet"]["clv"]["available"] is False
        assert created["bet"]["clv"]["reason"] == "no_matching_sisal_observation_within_15m_after_placement"
    engine.dispose()


def test_settlement_is_idempotently_blocked():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime.utcnow() - timedelta(days=1)
    with Session(engine) as db:
        created = create_bet(BetCreate(
            event_id="evt-void",
            event="Home FC vs Away FC",
            market="1x2",
            selection="DRAW",
            odds=3.0,
            stake=4,
            placed_at=kickoff - timedelta(hours=2),
            kickoff=kickoff,
        ), db)
        settle_bet(created["bet"]["id"], BetSettlement(result="void"), db)
        try:
            settle_bet(created["bet"]["id"], BetSettlement(result="won"), db)
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 409
        else:
            raise AssertionError("A settled bet must not be settled a second time.")
    engine.dispose()

def test_bulk_clv_matches_each_bet_without_per_bet_query_logic():
    from app.api.bet_ledger import _clv_for_bets
    from app.database.models import BetPlacement

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime.utcnow()
    kickoff = now + timedelta(hours=2)
    placed_at = now - timedelta(hours=1)
    with Session(engine) as db:
        db.add_all([
            _snapshot("bulk-event", "HOME", 1.90, kickoff - timedelta(minutes=5), kickoff),
            _snapshot("bulk-event", "DRAW", 3.30, kickoff - timedelta(minutes=5), kickoff),
        ])
        bets = [
            BetPlacement(
                event_id="bulk-event", event="Roma vs Lazio", league="Serie A",
                market="1x2", selection="HOME", bookmaker="sisal", odds=2.2,
                stake=10, placed_at=placed_at, kickoff=kickoff, status="open",
            ),
            BetPlacement(
                event_id="bulk-event", event="Roma vs Lazio", league="Serie A",
                market="1x2", selection="DRAW", bookmaker="sisal", odds=3.5,
                stake=10, placed_at=placed_at, kickoff=kickoff, status="open",
            ),
        ]
        db.add_all(bets)
        db.commit()

        results = _clv_for_bets(db, bets)

        assert results[bets[0].id]["available"] is True
        assert results[bets[0].id]["closing_odds"] == 1.9
        assert results[bets[1].id]["available"] is True
        assert results[bets[1].id]["closing_odds"] == 3.3
    engine.dispose()
