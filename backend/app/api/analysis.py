import math
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import HistoricalBacktestRun, HistoricalMatch, Match, HistoricalModelRun, OddsSnapshot
from app.collectors.sisal_odds_feed import _is_top_five_league
from app.api.odds import _snapshot_is_current
from app.models.dixon_coles import predict_match_probabilities

router = APIRouter()


def _parse_utc_timestamp(value):
    if not value:
        return None
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _complete_sisal_market_count(rows) -> int:
    """Count complete 1X2 triples only when scope, period and source timestamps agree."""
    grouped = {}
    for row in rows:
        if not str(getattr(row, "event_id", "") or "").strip():
            continue
        if getattr(row, "scope", "match") not in {None, "match"} or getattr(row, "period", "full_time") not in {None, "full_time"}:
            continue
        if str(getattr(row, "bookmaker", "sisal") or "").lower() != "sisal":
            continue
        if getattr(row, "playable_it", True) is not True or getattr(row, "is_stale", False):
            continue
        if getattr(row, "suspension_known", False) is not True:
            continue
        country = str(getattr(row, "bookmaker_country", "IT") or "").upper()
        if country not in {"IT", "ITALY"} or getattr(row, "derived_from", None) is not None:
            continue
        try:
            price = float(row.odds)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(price) or price <= 1 or row.line is not None:
            continue
        outcome = str(row.selection or "").strip().upper()
        outcome = {"1": "HOME", "X": "DRAW", "2": "AWAY"}.get(outcome, outcome)
        if outcome not in {"HOME", "DRAW", "AWAY"}:
            continue
        market = str(row.market or "").strip().lower()
        if market not in {"1x2", "h2h", "match_winner"}:
            continue
        key = (row.event_id, market, row.line, getattr(row, "bookmaker", "sisal"), getattr(row, "scope", "match") or "match", getattr(row, "period", "full_time") or "full_time")
        outcomes = grouped.setdefault(key, {})
        observed_at = _parse_utc_timestamp(row.last_update)
        if observed_at is None:
            continue
        previous = outcomes.get(outcome)
        if previous is None or observed_at > previous[0]:
            outcomes[outcome] = (observed_at, row)

    complete = 0
    for outcomes in grouped.values():
        if set(outcomes) != {"HOME", "DRAW", "AWAY"}:
            continue
        observed = [value[0] for value in outcomes.values()]
        if (max(observed) - min(observed)).total_seconds() <= 300:
            complete += 1
    return complete

def _canonical_competition(value: str | None) -> str | None:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()
    key = re.sub(r"[^a-z0-9]", "", normalized)
    aliases = {
        "sa": "SA", "seriea": "SA", "italyseriea": "SA", "italianseriea": "SA", "ita1": "SA",
        "pl": "PL", "premierleague": "PL", "englandpremierleague": "PL", "epl": "PL",
        "bl1": "BL1", "bundesliga": "BL1", "germanybundesliga": "BL1",
        "pd": "PD", "laliga": "PD", "spainlaliga": "PD", "primeradivision": "PD",
        "fl1": "FL1", "ligue1": "FL1", "franceligue1": "FL1",
    }
    return aliases.get(key)


def _quote_matches_fixture(row, fixtures: list[Match], now=None) -> bool:
    """Require the quote event to match a stored fixture by ordered teams, league and kickoff."""
    # OddsSnapshot stores the provider event label, not separate team columns.
    # Parse only an explicit team separator; ambiguous labels fail closed.
    home_value = getattr(row, "home_team", None)
    away_value = getattr(row, "away_team", None)
    if home_value and away_value:
        home, away = _team_key(home_value), _team_key(away_value)
    else:
        event_label = str(getattr(row, "event", None) or "")
        event_parts = re.split(r"\s+(?:vs\.?|v)\s+|\s+[–—-]\s+", event_label, maxsplit=1, flags=re.IGNORECASE)
        home = _team_key(event_parts[0]) if len(event_parts) == 2 else ""
        away = _team_key(event_parts[1]) if len(event_parts) == 2 else ""
    competition = _canonical_competition(getattr(row, "league", None))
    kickoff = _parse_utc_timestamp(getattr(row, "commence_time", None))
    now_utc = _parse_utc_timestamp(now or datetime.now(timezone.utc))
    if not home or not away or not competition or kickoff is None or now_utc is None or kickoff <= now_utc:
        return False
    matches = []
    for fixture in fixtures:
        if _canonical_competition(fixture.competition) != competition:
            continue
        if _team_key(fixture.home_team or "") != home or _team_key(fixture.away_team or "") != away:
            continue
        fixture_kickoff = _parse_utc_timestamp(fixture.kickoff or fixture.date)
        if fixture_kickoff is None or fixture_kickoff <= now_utc:
            continue
        if abs((fixture_kickoff - kickoff).total_seconds()) <= 900:
            matches.append(fixture)
    # Duplicate fixture rows are ambiguous; fail closed rather than choosing one.
    return len(matches) == 1


def _walk_forward_calibration_passes(validation: dict) -> bool:
    """Require robust chronological folds and positive skill against a simple baseline."""
    if not isinstance(validation, dict):
        return False
    metrics = validation.get("aggregate_metrics") or validation.get("metrics") or {}
    folds = validation.get("folds_completed", 1 if validation.get("status") == "chronological_holdout_research" else 0)
    evaluated = metrics.get("matches_evaluated", validation.get("test_matches_evaluated", 0))
    brier_skill = metrics.get("brier_skill_vs_uniform")
    log_loss = metrics.get("log_loss")
    baseline = metrics.get("uniform_baseline_log_loss")
    return (
        isinstance(folds, int) and not isinstance(folds, bool) and folds >= 3
        and isinstance(evaluated, int) and evaluated >= 100
        and isinstance(brier_skill, (int, float)) and brier_skill > 0
        and isinstance(log_loss, (int, float))
        and isinstance(baseline, (int, float)) and log_loss < baseline
    )


@router.get("/value-scanner")
def value_scanner(db: Session = Depends(get_db)):
    """Explain every scanner prerequisite using persisted evidence; never emit unvalidated signals."""
    now = datetime.utcnow()
    odds_cutoff = now - timedelta(minutes=15)
    historical_count_total = db.query(HistoricalMatch).count()
    match_count = db.query(Match).count()
    fresh_rows = (
        db.query(OddsSnapshot)
        .filter(
            OddsSnapshot.fetched_at >= odds_cutoff,
            OddsSnapshot.market.in_(["1x2", "h2h", "match_winner"]),
            OddsSnapshot.scope == "match",
            OddsSnapshot.period == "full_time",
            OddsSnapshot.bookmaker == "sisal",
            OddsSnapshot.derived_from.is_(None),
            OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
            OddsSnapshot.playable_it.is_(True),
            OddsSnapshot.suspension_known.is_(True),
            OddsSnapshot.odds > 1,
        )
        .all()
    )
    now_utc = datetime.now(timezone.utc)
    fresh_rows = [
        row for row in fresh_rows
        if _is_top_five_league(row.league)
        and _snapshot_is_current(row)
        and _parse_utc_timestamp(row.commence_time) is not None
        and _parse_utc_timestamp(row.commence_time) > now_utc
    ]
    # Sisal is the only supported bookmaker by design. Count complete 1X2
    # markets (one unique HOME/DRAW/AWAY triple), not isolated quote rows.
    fresh_quotes = len(fresh_rows)
    complete_sisal_markets = _complete_sisal_market_count(fresh_rows)
    latest_backtest = (
        db.query(HistoricalBacktestRun)
        .order_by(HistoricalBacktestRun.created_at.desc(), HistoricalBacktestRun.id.desc())
        .first()
    )
    model_query = db.query(HistoricalModelRun)
    if latest_backtest is not None:
        model_query = model_query.filter(
            HistoricalModelRun.competition == latest_backtest.competition,
            HistoricalModelRun.season == latest_backtest.season,
        )
    else:
        model_query = model_query.filter(HistoricalModelRun.id == -1)
    model_run = model_query.order_by(
        HistoricalModelRun.trained_at.desc(), HistoricalModelRun.id.desc()
    ).first()
    # Readiness is competition-scoped. A large archive from other leagues must
    # never satisfy the minimum sample for this model.
    historical_count = (
        db.query(HistoricalMatch)
        .filter(HistoricalMatch.competition == latest_backtest.competition)
        .count()
        if latest_backtest is not None else 0
    )
    try:
        fitted_model = json.loads(model_run.model_json) if model_run else {}
    except (TypeError, ValueError):
        fitted_model = {}
    model_converged = fitted_model.get("converged") is True
    model_competition = _canonical_competition(model_run.competition) if model_run else None
    model_competition_rows = [
        row for row in fresh_rows
        if model_competition is not None and _canonical_competition(row.league) == model_competition
    ]
    complete_markets_for_model = _complete_sisal_market_count(model_competition_rows)
    fixture_window_start = now
    fixture_window_end = now + timedelta(days=30)
    fixtures = db.query(Match).filter(
        Match.kickoff > fixture_window_start,
        Match.kickoff <= fixture_window_end,
    ).all()
    fixture_matched_model_rows = [
        row for row in model_competition_rows if _quote_matches_fixture(row, fixtures, now_utc)
    ]
    fixture_matched_markets_for_model = _complete_sisal_market_count(fixture_matched_model_rows)

    checks = [
        {
            "id": "historical_data",
            "label": "Archivio storico verificato per campionato",
            "status": "pass" if historical_count >= 500 else "fail",
            "observed": historical_count,
            "required": 500,
            "detail": "Partite storiche verificate per la stessa competizione del modello." if historical_count >= 500 else "Servono almeno 500 risultati storici verificati nella stessa competizione del modello. I dati degli altri campionati non vengono sommati.",
        },
        {
            "id": "fresh_odds",
            "label": "Quote 1X2 fresche",
            "status": "pass" if complete_markets_for_model >= 10 else "fail",
            "observed": complete_markets_for_model,
            "required": 10,
            "bookmaker": "sisal",
            "detail": "Mercati 1X2 Sisal completi e coerenti per lo stesso campionato del modello." if complete_markets_for_model >= 10 else "Servono almeno 10 mercati 1X2 Sisal completi, freschi e temporalmente coerenti nello stesso campionato del modello. Quote di campionati diversi non vengono sommate.",
        },
        {
            "id": "fixture_identity",
            "label": "Corrispondenza quote-partite verificata",
            "status": "pass" if fixture_matched_markets_for_model >= 10 else "fail",
            "observed": fixture_matched_markets_for_model,
            "required": 10,
            "detail": "Almeno 10 mercati completi associati a fixture con squadre, competizione e orario verificati." if fixture_matched_markets_for_model >= 10 else "Le quote non vengono associate a una partita solo dal nome evento: servono almeno 10 mercati completi con squadre, competizione e calcio d'inizio coerenti entro 15 minuti.",
        },
        {
            "id": "model",
            "label": "Modello statistico addestrato",
            "status": "pass" if model_run and model_run.matches_used >= 500 and model_run.model_status == "research_only_walk_forward_evaluated" and model_converged else "fail",
            "observed": model_run.matches_used if model_run else 0,
            "required": 500,
            "model_status": model_run.model_status if model_run else None,
            "detail": "Modello convergente e associato alla stessa validazione cronologica." if model_run and model_run.matches_used >= 500 and model_run.model_status == "research_only_walk_forward_evaluated" and model_converged else "Manca un modello convergente, validato e associato alla stessa competizione/stagione dell'ultimo backtest.",
        },
        {
            "id": "chronological_validation",
            "label": "Validazione cronologica out-of-sample",
            "status": "pass" if latest_backtest and latest_backtest.test_matches_evaluated >= 100 and latest_backtest.status in {"completed", "success", "chronological_holdout_research"} else "fail",
            "observed": latest_backtest.test_matches_evaluated if latest_backtest else 0,
            "required": 100,
            "detail": "Backtest cronologico disponibile; le metriche devono comunque essere esaminate." if latest_backtest and latest_backtest.test_matches_evaluated >= 100 else "Manca un holdout cronologico con almeno 100 partite valutate.",
        },
    ]
    # Walk-forward runs persist both metrics and fold coverage. Require multiple
    # chronological folds and performance better than the uniform 1X2 baseline.
    try:
        validation = json.loads(latest_backtest.metrics_json or "{}") if latest_backtest else {}
    except (TypeError, ValueError):
        validation = {}
    validation_metrics = (
        validation.get("aggregate_metrics") or validation.get("metrics") or {}
    ) if isinstance(validation, dict) else {}
    if not isinstance(validation_metrics, dict):
        validation_metrics = {}
    folds = validation.get("folds_completed", 0) if isinstance(validation, dict) else 0
    evaluated = latest_backtest.test_matches_evaluated if latest_backtest else 0
    brier_skill = validation_metrics.get("brier_skill_vs_uniform")
    log_loss = validation_metrics.get("log_loss")
    baseline_log_loss = validation_metrics.get("uniform_baseline_log_loss")
    calibration_pass = (
        latest_backtest is not None
        and latest_backtest.status == "expanding_window_walk_forward_research"
        and latest_backtest.test_matches_evaluated >= 100
        and _walk_forward_calibration_passes(validation)
    )
    checks.append({
        "id": "calibration",
        "label": "Validazione probabilistica walk-forward",
        "status": "pass" if calibration_pass else "fail",
        "observed": {
            "folds": folds,
            "matches_evaluated": evaluated,
            "brier_skill_vs_uniform": brier_skill,
            "log_loss": log_loss,
            "uniform_baseline_log_loss": baseline_log_loss,
        },
        "required": "Almeno 3 fold cronologici, 100 partite, Brier skill > 0 e log loss migliore della baseline uniforme",
        "detail": "Le metriche out-of-sample superano i controlli minimi di baseline; resta necessaria la validazione economica con quote storiche Sisal." if calibration_pass else "La validazione walk-forward non supera ancora i requisiti minimi. Il sistema può mostrare analisi esplorative, ma non deve emettere value bet.",
    })
    # A predictive backtest is not an economic betting backtest. Until the
    # platform stores chronologically aligned, executable Sisal prices for
    # every out-of-sample prediction and computes ROI/CLV after settlement,
    # technical readiness must never be confused with betting readiness.
    checks.append({
        "id": "economic_backtest",
        "label": "Backtest economico con quote Sisal storiche",
        "status": "fail",
        "observed": 0,
        "required": "Previsioni out-of-sample collegate a quote Sisal realmente osservate prima del calcio d'inizio, esiti verificati, ROI e CLV",
        "detail": "Non è ancora disponibile una validazione economica completa che colleghi ogni previsione out-of-sample a una quota Sisal eseguibile osservata al momento corretto e a un esito verificato. Brier e Log Loss, da soli, non dimostrano un vantaggio economico.",
    })
    ready = all(item["status"] == "pass" for item in checks)
    return {
        "items": [],
        "status": "READY_FOR_REVIEW" if ready else "DATA_PIPELINE_NOT_READY",
        "message": "Prerequisiti tecnici presenti; revisione quantitativa ancora necessaria prima di qualsiasi utilizzo." if ready else "Lo scanner resta disabilitato. Qui sotto trovi i prerequisiti mancanti e i conteggi realmente presenti nel database.",
        "generated_at": now.isoformat() + "Z",
        "checks": checks,
        "data": {
            "matches": match_count,
            "historical_matches": historical_count,
            "historical_matches_all_competitions": historical_count_total,
            "fresh_1x2_quotes_15m": fresh_quotes,
            "fresh_sisal_quotes_15m": fresh_quotes,
            "complete_sisal_1x2_markets_15m": complete_sisal_markets,
            "complete_sisal_1x2_markets_for_model_15m": complete_markets_for_model,
            "fixture_matched_sisal_1x2_markets_for_model_15m": fixture_matched_markets_for_model,
            "model_competition": model_competition or (model_run.competition if model_run else None),
            "model_converged": model_converged,
            "fresh_bookmakers_15m": 1 if fresh_quotes else 0,
            "latest_model_run_id": model_run.id if model_run else None,
            "latest_backtest_id": latest_backtest.id if latest_backtest else None,
        },
        "safety": {
            "signals_emitted": False,
            "model_calibration_confirmed": False,
            "economic_edge_confirmed": False,
            "note": "Nessun suggerimento di puntata viene generato da questa diagnostica.",
        },
    }



def _team_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()
    normalized = re.sub(r"\b(fc|cf|sc|calcio|club|ac|as|ss|ssc)\b", " ", normalized)
    return re.sub(r"[^a-z0-9]", "", normalized)


_TEAM_ALIASES = {
    "inter": {"inter", "internazionale", "intermilan", "internazionalemilano", "fcinternazionalemilano"},
    "milan": {"milan", "acmilan"},
    "roma": {"roma", "asroma"},
    "lazio": {"lazio", "sslazio"},
    "juventus": {"juventus", "juventusfc"},
    "napoli": {"napoli", "sscnapoli"},
    "atalanta": {"atalanta", "atalantabc"},
    "verona": {"verona", "hellasverona"},
    "torino": {"torino", "torinofc"},
    "bologna": {"bologna", "bolognafc"},
    "fiorentina": {"fiorentina", "acfiorentina"},
    "udinese": {"udinese", "udinesecalcio"},
    "genoa": {"genoa", "genoacf"},
    "cagliari": {"cagliari", "cagliaricalcio"},
    "parma": {"parma", "parmacalcio"},
    "como": {"como", "comocalcio"},
    "lecce": {"lecce", "uslecce"},
    "sassuolo": {"sassuolo", "ussassuolo"},
    "empoli": {"empoli", "empolifc"},
    "sampdoria": {"sampdoria", "ucsampdoria"},
}


def _canonical_team(value: str) -> str:
    key = _team_key(value)
    for canonical, aliases in _TEAM_ALIASES.items():
        if key in aliases:
            return canonical
    return key


def _resolve_model_team(team_name: str, fitted_teams: dict) -> str | None:
    """Resolve only exact or unique curated aliases; ambiguous mappings are rejected."""
    if team_name in fitted_teams:
        return team_name
    canonical = _canonical_team(team_name)
    candidates = [name for name in fitted_teams if _canonical_team(name) == canonical]
    return candidates[0] if len(candidates) == 1 else None

def _event_matches(home_team: str, away_team: str, event_label: str) -> bool:
    """Match an event only when both normalized participants match in home-away order."""
    label = str(event_label or "").strip()
    for separator in (" vs ", " v ", " - ", " @ ", " – ", " — "):
        if separator in label.lower():
            parts = re.split(re.escape(separator), label, maxsplit=1, flags=re.IGNORECASE)
            if len(parts) == 2:
                return _canonical_team(parts[0]) == _canonical_team(home_team) and _canonical_team(parts[1]) == _canonical_team(away_team)
    return False


def _market_price_assessment(best_odds: float, market_probability: float | None) -> dict:
    """Compare an observed price with the no-vig market consensus; this is not model EV."""
    if market_probability is None or not 0 < market_probability <= 1:
        return {
            "market_fair_odds": None,
            "price_vs_market_fair_pct": None,
            "market_price_status": "MARKET_REFERENCE_UNAVAILABLE",
        }
    fair_odds = 1.0 / market_probability
    price_delta = (best_odds / fair_odds - 1.0) * 100.0
    return {
        "market_fair_odds": round(fair_odds, 3),
        "price_vs_market_fair_pct": round(price_delta, 2),
        "market_price_status": "ABOVE_MARKET_FAIR" if price_delta > 0 else "AT_OR_BELOW_MARKET_FAIR",
    }


def _market_consensus_from_bookmaker_quotes(quotes_by_bookmaker: dict) -> tuple[dict, int]:
    """Average no-vig probabilities from complete, time-coherent bookmaker triples."""
    market_probabilities = {"HOME": [], "DRAW": [], "AWAY": []}
    complete_books = 0
    for bookmaker_quotes in quotes_by_bookmaker.values():
        if set(bookmaker_quotes) != {"HOME", "DRAW", "AWAY"}:
            continue
        observed_times = [
            quote.fetched_at.replace(tzinfo=None) if quote.fetched_at.tzinfo else quote.fetched_at
            for quote in bookmaker_quotes.values()
        ]
        if (max(observed_times) - min(observed_times)).total_seconds() > 300:
            continue
        implied = {key: 1.0 / float(bookmaker_quotes[key].odds) for key in ("HOME", "DRAW", "AWAY")}
        total_implied = sum(implied.values())
        if total_implied <= 0:
            continue
        complete_books += 1
        for key in market_probabilities:
            market_probabilities[key].append(implied[key] / total_implied)
    consensus = {key: (sum(values) / len(values)) if values else None for key, values in market_probabilities.items()}
    return consensus, complete_books


@router.get("/research-evaluation/{match_id}")
def research_evaluation(match_id: int, db: Session = Depends(get_db)):
    """Research-only Dixon-Coles probabilities versus fresh observed 1X2 prices."""
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Partita non trovata.")

    competition_code = _canonical_competition(match.competition)
    if not competition_code:
        return {
            "status": "MODEL_NOT_AVAILABLE_FOR_COMPETITION",
            "match": {"home_team": match.home_team, "away_team": match.away_team, "competition": match.competition},
            "message": "Competizione non riconosciuta tra i cinque campionati supportati. Non viene riutilizzato un modello di un altro campionato.",
            "probabilities": None,
            "market_comparison": [],
        }

    model_run = (
        db.query(HistoricalModelRun)
        .filter(
            HistoricalModelRun.competition == competition_code,
            HistoricalModelRun.season == "all",
        )
        .order_by(HistoricalModelRun.trained_at.desc(), HistoricalModelRun.id.desc())
        .first()
    )
    if model_run is None:
        return {
            "status": "MODEL_NOT_TRAINED",
            "message": f"Modello {competition_code} non addestrato. Importa risultati storici e prepara il modello dedicato a questo campionato nello Storico & Backtest.",
            "probabilities": None,
            "market_comparison": [],
        }

    fitted = json.loads(model_run.model_json)
    model_home = _resolve_model_team(match.home_team, fitted.get("teams", {}))
    model_away = _resolve_model_team(match.away_team, fitted.get("teams", {}))
    if not model_home or not model_away or model_home == model_away:
        return {
            "status": "TEAM_MAPPING_UNAVAILABLE",
            "model_run_id": model_run.id,
            "message": "Una o entrambe le squadre non hanno una corrispondenza esatta o univoca nel dataset storico. Nessun abbinamento approssimativo viene forzato.",
            "probabilities": None,
            "market_comparison": [],
        }
    probabilities = predict_match_probabilities(fitted, model_home, model_away)

    market_rows = []
    if match.kickoff:
        kickoff = match.kickoff
        if kickoff.tzinfo:
            kickoff = kickoff.replace(tzinfo=None)
        candidates = (
            db.query(OddsSnapshot)
            .filter(
                OddsSnapshot.commence_time >= kickoff - timedelta(minutes=15),
                OddsSnapshot.commence_time <= kickoff + timedelta(minutes=15),
                OddsSnapshot.market.in_(["1x2", "h2h", "match_winner"]),
                OddsSnapshot.bookmaker == "sisal",
                OddsSnapshot.playable_it.is_(True),
                OddsSnapshot.is_stale.is_(False),
                OddsSnapshot.age_seconds.isnot(None),
                OddsSnapshot.age_seconds <= 900,
            )
            .order_by(OddsSnapshot.fetched_at.desc())
            .limit(5000)
            .all()
        )
        best = {}
        quotes_by_bookmaker = {}
        for quote in candidates:
            observed_at = quote.fetched_at
            if observed_at is None:
                continue
            if observed_at.tzinfo is not None:
                observed_at = observed_at.replace(tzinfo=None)
            snapshot_age = max(0.0, (datetime.utcnow() - observed_at).total_seconds())
            if quote.is_stale or snapshot_age > 900 or quote.playable_it is not True:
                continue
            if not _is_top_five_league(quote.league) or not quote.last_update:
                continue
            try:
                source_updated = datetime.fromisoformat(str(quote.last_update).replace("Z", "+00:00"))
                if source_updated.tzinfo is None:
                    source_updated = source_updated.replace(tzinfo=timezone.utc)
                source_age = (datetime.now(timezone.utc) - source_updated.astimezone(timezone.utc)).total_seconds()
            except (TypeError, ValueError):
                continue
            if source_age < -120 or source_age > 900:
                continue
            if not _event_matches(match.home_team, match.away_team, quote.event):
                continue
            outcome = str(quote.selection or "").upper()
            outcome = {"1": "HOME", "X": "DRAW", "2": "AWAY"}.get(outcome, outcome)
            if outcome not in {"HOME", "DRAW", "AWAY"} or not quote.odds or quote.odds <= 1:
                continue
            bookmaker_quotes = quotes_by_bookmaker.setdefault(quote.bookmaker, {})
            bookmaker_quotes.setdefault(outcome, quote)
            if outcome not in best or quote.odds > best[outcome]["odds"]:
                best[outcome] = {
                    "selection": outcome,
                    "odds": float(quote.odds),
                    "bookmaker": quote.bookmaker,
                    "source": quote.source,
                    "fetched_at": quote.fetched_at.isoformat() if quote.fetched_at else None,
                    "playable_it": bool(quote.playable_it),
                    "snapshot_age_seconds": round(snapshot_age),
                }
        market_consensus, complete_books = _market_consensus_from_bookmaker_quotes(quotes_by_bookmaker)
        probability_by_outcome = {
            "HOME": probabilities["home_win"],
            "DRAW": probabilities["draw"],
            "AWAY": probabilities["away_win"],
        }
        for outcome, quote in best.items():
            probability = probability_by_outcome[outcome]
            market_probability = market_consensus[outcome]
            quote["model_probability"] = round(probability, 5)
            quote["model_fair_odds"] = round(1 / probability, 3) if probability > 0 else None
            quote["market_no_vig_probability"] = round(market_probability, 5) if market_probability is not None else None
            quote["model_vs_market_delta_pp"] = round((probability - market_probability) * 100, 2) if market_probability is not None else None
            quote.update(_market_price_assessment(quote["odds"], market_probability))
            quote["exploratory_expected_return"] = round(probability * quote["odds"] - 1, 5)
            quote["status"] = "RESEARCH_ONLY_NOT_A_BETTING_SIGNAL"
            market_rows.append(quote)

    return {
        "status": "RESEARCH_ONLY",
        "model_run_id": model_run.id,
        "model_status": model_run.model_status,
        "training_matches": model_run.matches_used,
        "trained_through": model_run.last_match_date.date().isoformat(),
        "match": {"home_team": match.home_team, "away_team": match.away_team, "competition": match.competition},
        "probabilities": {
            "home_win": round(probabilities["home_win"], 5),
            "draw": round(probabilities["draw"], 5),
            "away_win": round(probabilities["away_win"], 5),
            "btts": round(probabilities["btts"], 5),
        },
        "market_comparison": market_rows,
        "market_consensus": {"complete_bookmakers": complete_books if match.kickoff else 0, "method": "Mean no-vig probabilities from complete HOME/DRAW/AWAY triples per bookmaker, observed within five minutes."},
        "warning": "Stime esplorative da un modello storico non calibrato sulle quote correnti. Il rendimento atteso è solo un confronto matematico, NON una value bet o un consiglio. Nessuna puntata suggerita.",
    }
