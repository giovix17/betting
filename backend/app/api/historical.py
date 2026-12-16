"""Historical result import, model fitting and research-only predictions."""
import asyncio
import hashlib
import json
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import HistoricalMatch, HistoricalModelRun, HistoricalBacktestRun
from app.models.dixon_coles import fit_dixon_coles, predict_match_probabilities
from app.collectors.historical_data import parse_results_csv, parse_openfootball_json, match_fingerprint
from app.models.backtest import run_chronological_backtest, run_walk_forward_backtest

router = APIRouter()
MAX_CSV_BYTES = 10 * 1024 * 1024


def _persist_historical_rows(db: Session, competition: str, season: str, rows: list[dict], source: str) -> tuple[int, int]:
    """Bulk-deduplicate an import against both the database and the current file."""
    fingerprints = [match_fingerprint(competition, season, row) for row in rows]
    if not fingerprints:
        return 0, 0
    # Keep each IN clause below conservative SQLite/PostgreSQL bind limits,
    # including large but valid 10 MB imports.
    unique_fingerprints = list(set(fingerprints))
    existing = set()
    for offset in range(0, len(unique_fingerprints), 500):
        chunk = unique_fingerprints[offset:offset + 500]
        existing.update(
            value for (value,) in db.query(HistoricalMatch.fingerprint)
            .filter(HistoricalMatch.fingerprint.in_(chunk)).all()
        )
    seen = set()
    pending = []
    duplicates = 0
    for row, fingerprint in zip(rows, fingerprints):
        if fingerprint in existing or fingerprint in seen:
            duplicates += 1
            continue
        seen.add(fingerprint)
        pending.append(HistoricalMatch(
            fingerprint=fingerprint,
            competition=competition.strip().upper(),
            season=season.strip(),
            match_date=row["date"],
            home_team=row["home_team"],
            away_team=row["away_team"],
            home_goals=row["home_goals"],
            away_goals=row["away_goals"],
            source=source,
        ))
    if pending:
        db.add_all(pending)
    return len(pending), duplicates


@router.post("/import")
async def import_historical_results(
    request: Request,
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=4, max_length=20),
    db: Session = Depends(get_db),
):
    """Import a user-supplied football-data-style CSV; no scraping or mock rows."""
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="CSV body is empty")
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 10 MB import limit")
    try:
        csv_text = raw.decode("utf-8-sig")
        rows, errors = parse_results_csv(csv_text)
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not rows:
        raise HTTPException(status_code=422, detail={"message": "No valid result rows found", "errors": errors[:20]})

    source = "user_import:football-data-csv"
    inserted, duplicates = _persist_historical_rows(db, competition, season, rows, source)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="Import conflicted with another concurrent import; retry safely.")
    return {
        "competition": competition.strip().upper(),
        "season": season.strip(),
        "valid_rows": len(rows),
        "inserted": inserted,
        "duplicates": duplicates,
        "rejected_rows": len(errors),
        "errors": errors[:20],
        "source": source,
        "message": "Imported results are historical observations, not live fixtures or betting recommendations.",
    }



@router.post("/import-openfootball")
async def import_openfootball_results(
    request: Request,
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=4, max_length=20),
    db: Session = Depends(get_db),
):
    """Import public-domain OpenFootball JSON results; unplayed fixtures are skipped."""
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="JSON body is empty")
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="JSON exceeds the 10 MB import limit")
    try:
        json_text = raw.decode("utf-8")
        rows, errors, skipped = parse_openfootball_json(json_text)
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="JSON must be UTF-8 encoded") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not rows:
        raise HTTPException(
            status_code=422,
            detail={"message": "No completed results found", "errors": errors[:20], "skipped_fixtures": skipped},
        )

    source = "openfootball/football.json (CC0-1.0)"
    inserted = 0
    duplicates = 0
    for row in rows:
        fingerprint = match_fingerprint(competition, season, row)
        exists = db.query(HistoricalMatch.id).filter(HistoricalMatch.fingerprint == fingerprint).first()
        if exists:
            duplicates += 1
            continue
        db.add(HistoricalMatch(
            fingerprint=fingerprint,
            competition=competition.strip().upper(),
            season=season.strip(),
            match_date=row["date"],
            home_team=row["home_team"],
            away_team=row["away_team"],
            home_goals=row["home_goals"],
            away_goals=row["away_goals"],
            source=source,
        ))
        inserted += 1
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Import conflicted with another concurrent import; retry safely.") from exc
    return {
        "competition": competition.strip().upper(),
        "season": season.strip(),
        "valid_rows": len(rows),
        "inserted": inserted,
        "duplicates": duplicates,
        "rejected_rows": len(errors),
        "skipped_unplayed_fixtures": skipped,
        "errors": errors[:20],
        "source": source,
        "license": "CC0-1.0",
        "message": "OpenFootball results imported as historical observations, not live fixtures or betting recommendations.",
    }



def _openfootball_season_folder(season):
    """Validate a season label and convert 2025-2026 or 2025-26 to 2025-26."""
    value = season.strip()
    if len(value) == 9 and value[4] == "-" and value[:4].isdigit() and value[5:].isdigit():
        start, end = value[:4], value[5:]
        expected_end = str(int(start) + 1)
        if end != expected_end:
            raise HTTPException(status_code=422, detail="Season must span two consecutive calendar years.")
        return start + "-" + end[-2:]
    if len(value) == 7 and value[4] == "-" and value[:4].isdigit() and value[5:].isdigit():
        start, end = value[:4], value[5:]
        if int(end) != (int(start[2:]) + 1) % 100:
            raise HTTPException(status_code=422, detail="Season must span two consecutive calendar years.")
        return value
    raise HTTPException(status_code=422, detail="Use a season such as 2025-2026 or 2025-26.")


@router.post("/import-openfootball-serie-a")
async def sync_openfootball_serie_a(
    season: str = Query(..., min_length=7, max_length=9),
    db: Session = Depends(get_db),
):
    """Fetch a fixed CC0 OpenFootball Serie A season from its public raw GitHub file."""
    season_folder = _openfootball_season_folder(season)
    source_url = (
        "https://raw.githubusercontent.com/openfootball/football.json/master/"
        + season_folder
        + "/it.1.json"
    )
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(source_url)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(status_code=404, detail="OpenFootball has no Serie A dataset for this season.") from exc
        raise HTTPException(status_code=502, detail="OpenFootball returned an upstream error.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="OpenFootball could not be reached.") from exc

    try:
        rows, errors, skipped = parse_openfootball_json(response.text)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"OpenFootball dataset format was invalid: {exc}") from exc
    if not rows:
        raise HTTPException(
            status_code=422,
            detail={"message": "No completed results found in the selected season.", "errors": errors[:20]},
        )

    season_label = season_folder[:4] + "-" + str(int(season_folder[:4]) + 1)
    content_hash = hashlib.sha256(response.content).hexdigest()
    source = "openfootball/football.json CC0-1.0 sha256:" + content_hash
    inserted = 0
    duplicates = 0
    for row in rows:
        fingerprint = match_fingerprint("SA", season_label, row)
        exists = db.query(HistoricalMatch.id).filter(HistoricalMatch.fingerprint == fingerprint).first()
        if exists:
            duplicates += 1
            continue
        db.add(HistoricalMatch(
            fingerprint=fingerprint,
            competition="SA",
            season=season_label,
            match_date=row["date"],
            home_team=row["home_team"],
            away_team=row["away_team"],
            home_goals=row["home_goals"],
            away_goals=row["away_goals"],
            source=source,
        ))
        inserted += 1
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Import conflicted with another concurrent import; retry safely.") from exc

    return {
        "competition": "SA",
        "season": season_label,
        "source_season_folder": season_folder,
        "valid_rows": len(rows),
        "inserted": inserted,
        "duplicates": duplicates,
        "rejected_rows": len(errors),
        "skipped_unplayed_fixtures": skipped,
        "source": "openfootball/football.json",
        "license": "CC0-1.0",
        "source_url": source_url,
        "sha256": content_hash,
        "message": "OpenFootball Serie A results synchronized; only completed full-time scores were imported.",
    }



@router.post("/import-openfootball-serie-a-archive")
async def sync_openfootball_serie_a_archive(db: Session = Depends(get_db)):
    """Import eight completed Serie A seasons from the fixed CC0 OpenFootball source."""
    season_folders = [str(year) + "-" + str(year + 1)[-2:] for year in range(2018, 2026)]
    urls = [
        "https://raw.githubusercontent.com/openfootball/football.json/master/"
        + folder
        + "/it.1.json"
        for folder in season_folders
    ]
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            responses = await asyncio.gather(*(client.get(url) for url in urls), return_exceptions=True)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="OpenFootball could not be reached.") from exc

    total_inserted = 0
    total_duplicates = 0
    total_rejected = 0
    total_skipped = 0
    imported_seasons = []
    unavailable_seasons = []

    for folder, url, response in zip(season_folders, urls, responses):
        if isinstance(response, Exception):
            unavailable_seasons.append({"season": folder, "reason": "upstream request failed"})
            continue
        if response.status_code == 404:
            unavailable_seasons.append({"season": folder, "reason": "source file not found"})
            continue
        if response.status_code >= 400:
            unavailable_seasons.append({"season": folder, "reason": "upstream HTTP " + str(response.status_code)})
            continue
        try:
            rows, errors, skipped = parse_openfootball_json(response.text)
        except ValueError:
            unavailable_seasons.append({"season": folder, "reason": "invalid source JSON"})
            continue

        season_label = folder[:4] + "-" + str(int(folder[:4]) + 1)
        content_hash = hashlib.sha256(response.content).hexdigest()
        source = "openfootball/football.json CC0-1.0 sha256:" + content_hash
        inserted = 0
        duplicates = 0
        for row in rows:
            fingerprint = match_fingerprint("SA", season_label, row)
            exists = db.query(HistoricalMatch.id).filter(HistoricalMatch.fingerprint == fingerprint).first()
            if exists:
                duplicates += 1
                continue
            db.add(HistoricalMatch(
                fingerprint=fingerprint,
                competition="SA",
                season=season_label,
                match_date=row["date"],
                home_team=row["home_team"],
                away_team=row["away_team"],
                home_goals=row["home_goals"],
                away_goals=row["away_goals"],
                source=source,
            ))
            inserted += 1

        total_inserted += inserted
        total_duplicates += duplicates
        total_rejected += len(errors)
        total_skipped += skipped
        imported_seasons.append({
            "season": season_label,
            "matches_in_source": len(rows),
            "inserted": inserted,
            "duplicates": duplicates,
            "rejected_rows": len(errors),
            "unplayed_fixtures_skipped": skipped,
            "sha256": content_hash,
            "source_url": url,
        })

    if not imported_seasons:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail={"message": "No OpenFootball Serie A seasons could be imported.", "unavailable_seasons": unavailable_seasons},
        )
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Archive import conflicted with another import; retry safely.") from exc

    return {
        "competition": "SA",
        "source": "openfootball/football.json",
        "license": "CC0-1.0",
        "seasons_requested": len(season_folders),
        "seasons_imported": len(imported_seasons),
        "total_inserted": total_inserted,
        "total_duplicates": total_duplicates,
        "total_rejected_rows": total_rejected,
        "total_unplayed_fixtures_skipped": total_skipped,
        "seasons": imported_seasons,
        "unavailable_seasons": unavailable_seasons,
        "message": "Completed Serie A historical results imported from the public-domain source; no synthetic scores were generated.",
    }



OPENFOOTBALL_TOP_FIVE_FILES = {
    "SA": "it.1.json",
    "PL": "en.1.json",
    "BL1": "de.1.json",
    "PD": "es.1.json",
    "FL1": "fr.1.json",
}


@router.post("/import-openfootball-top-five-archive")
async def sync_openfootball_top_five_archive(
    start_year: int = Query(2018, ge=2000, le=2100),
    end_year: int | None = Query(None, ge=2000, le=2100),
    db: Session = Depends(get_db),
):
    """Import CC0 completed results for the five major European leagues.

    Downloads one compact football.json file per league and season, limits
    concurrency, fingerprints sources, and bulk-deduplicates before one commit.
    Missing source seasons are reported instead of being silently fabricated.
    """
    final_year = end_year if end_year is not None else datetime.utcnow().year
    if final_year < start_year or final_year > datetime.utcnow().year:
        raise HTTPException(status_code=422, detail="end_year must be between start_year and the current year.")
    if final_year - start_year > 14:
        raise HTTPException(status_code=422, detail="A single archive import is limited to 15 seasons to protect the service and upstream source.")

    jobs = []
    for year in range(start_year, final_year + 1):
        folder = f"{year}-{str(year + 1)[-2:]}"
        season_label = f"{year}-{year + 1}"
        for competition, filename in OPENFOOTBALL_TOP_FIVE_FILES.items():
            url = (
                "https://raw.githubusercontent.com/openfootball/football.json/master/"
                + folder + "/" + filename
            )
            jobs.append((competition, season_label, folder, url))

    semaphore = asyncio.Semaphore(8)

    async def fetch_one(client, job):
        async with semaphore:
            try:
                response = await client.get(job[3])
                return response
            except httpx.HTTPError as exc:
                return exc

    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            responses = await asyncio.gather(
                *(fetch_one(client, job) for job in jobs)
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="OpenFootball could not be reached.") from exc

    season_labels = {job[1] for job in jobs}
    existing = {
        row[0] for row in db.query(HistoricalMatch.fingerprint).filter(
            HistoricalMatch.competition.in_(list(OPENFOOTBALL_TOP_FIVE_FILES)),
            HistoricalMatch.season.in_(season_labels),
        ).all()
    }

    pending = []
    imported = []
    unavailable = []
    total_valid = 0
    total_skipped = 0
    total_rejected = 0
    total_duplicates = 0

    for job, response in zip(jobs, responses):
        competition, season_label, folder, url = job
        if isinstance(response, Exception):
            unavailable.append({"competition": competition, "season": season_label, "reason": "upstream request failed"})
            continue
        if response.status_code == 404:
            unavailable.append({"competition": competition, "season": season_label, "reason": "source file not found"})
            continue
        if response.status_code >= 400:
            unavailable.append({"competition": competition, "season": season_label, "reason": f"upstream HTTP {response.status_code}"})
            continue
        if len(response.content) > MAX_CSV_BYTES:
            unavailable.append({"competition": competition, "season": season_label, "reason": "source file exceeds 10 MB safety limit"})
            continue
        try:
            rows, errors, skipped = parse_openfootball_json(response.text)
        except ValueError:
            unavailable.append({"competition": competition, "season": season_label, "reason": "invalid source JSON"})
            continue
        if not rows:
            unavailable.append({"competition": competition, "season": season_label, "reason": "no completed results in source"})
            continue

        content_hash = hashlib.sha256(response.content).hexdigest()
        source = f"openfootball/football.json CC0-1.0 sha256:{content_hash}"
        inserted = 0
        duplicates = 0
        for row in rows:
            fingerprint = match_fingerprint(competition, season_label, row)
            if fingerprint in existing:
                duplicates += 1
                continue
            existing.add(fingerprint)
            pending.append(HistoricalMatch(
                fingerprint=fingerprint,
                competition=competition,
                season=season_label,
                match_date=row["date"],
                home_team=row["home_team"],
                away_team=row["away_team"],
                home_goals=row["home_goals"],
                away_goals=row["away_goals"],
                source=source,
            ))
            inserted += 1

        total_valid += len(rows)
        total_skipped += skipped
        total_rejected += len(errors)
        total_duplicates += duplicates
        imported.append({
            "competition": competition,
            "season": season_label,
            "source_season_folder": folder,
            "valid_rows": len(rows),
            "inserted": inserted,
            "duplicates": duplicates,
            "rejected_rows": len(errors),
            "unplayed_fixtures_skipped": skipped,
            "sha256": content_hash,
            "source_url": url,
        })

    if not imported:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail={
                "message": "No top-five OpenFootball datasets could be imported.",
                "unavailable_datasets": unavailable,
            },
        )

    try:
        if pending:
            db.add_all(pending)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Top-five archive import conflicted with another import; retry safely.") from exc

    return {
        "competitions_requested": list(OPENFOOTBALL_TOP_FIVE_FILES),
        "seasons_requested": final_year - start_year + 1,
        "datasets_requested": len(jobs),
        "datasets_imported": len(imported),
        "total_valid_rows": total_valid,
        "total_inserted": len(pending),
        "total_duplicates": total_duplicates,
        "total_rejected_rows": total_rejected,
        "total_unplayed_fixtures_skipped": total_skipped,
        "datasets": imported,
        "unavailable_datasets": unavailable,
        "source": "openfootball/football.json",
        "license": "CC0-1.0",
        "message": "Only completed full-time scores were imported. Coverage is reported per competition and season; no missing results were synthesized.",
    }


@router.get("/summary")
def historical_summary(db: Session = Depends(get_db)):
    grouped = (
        db.query(
            HistoricalMatch.competition,
            HistoricalMatch.season,
            func.count(HistoricalMatch.id),
            func.min(HistoricalMatch.match_date),
            func.max(HistoricalMatch.match_date),
        )
        .group_by(HistoricalMatch.competition, HistoricalMatch.season)
        .order_by(HistoricalMatch.competition, HistoricalMatch.season)
        .all()
    )
    return {
        "datasets": [
            {
                "competition": row[0],
                "season": row[1],
                "matches": row[2],
                "from": row[3].date().isoformat(),
                "to": row[4].date().isoformat(),
            }
            for row in grouped
        ],
        "total_matches": sum(row[2] for row in grouped),
    }


@router.post("/fit")
def fit_historical_model(
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=3, max_length=20),
    db: Session = Depends(get_db),
):
    rows_query = db.query(HistoricalMatch).filter(
        HistoricalMatch.competition == competition.strip().upper()
    )
    if season.strip().lower() != "all":
        rows_query = rows_query.filter(HistoricalMatch.season == season.strip())
    rows = rows_query.order_by(HistoricalMatch.match_date.asc(), HistoricalMatch.id.asc()).all()
    if len(rows) < 20:
        raise HTTPException(status_code=422, detail=f"At least 20 imported matches are required; found {len(rows)}.")
    observations = [{
        "date": row.match_date.date().isoformat(),
        "home_team": row.home_team,
        "away_team": row.away_team,
        "home_goals": row.home_goals,
        "away_goals": row.away_goals,
    } for row in rows]
    try:
        fitted = fit_dixon_coles(observations)
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail=f"Model fitting failed: {exc}") from exc
    if not fitted.get("converged"):
        raise HTTPException(status_code=422, detail="Optimizer did not converge; model was not saved.")
    run = HistoricalModelRun(
        competition=competition.strip().upper(),
        season="all" if season.strip().lower() == "all" else season.strip(),
        matches_used=len(rows),
        first_match_date=rows[0].match_date,
        last_match_date=rows[-1].match_date,
        model_json=json.dumps(fitted, separators=(",", ":")),
        model_status="research_only_in_sample",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {
        "model_run_id": run.id,
        "competition": run.competition,
        "season": run.season,
        "matches_used": run.matches_used,
        "date_range": [run.first_match_date.date().isoformat(), run.last_match_date.date().isoformat()],
        "converged": fitted["converged"],
        "rho": fitted["rho"],
        "team_count": len(fitted["teams"]),
        "status": run.model_status,
        "warning": "In-sample research fit only. Do not interpret these probabilities as validated betting edges.",
    }


@router.get("/predict")
def predict_from_latest_model(
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=3, max_length=20),
    home_team: str = Query(..., min_length=1, max_length=120),
    away_team: str = Query(..., min_length=1, max_length=120),
    db: Session = Depends(get_db),
):
    normalized_season = "all" if season.strip().lower() == "all" else season.strip()
    run_query = db.query(HistoricalModelRun).filter(
        HistoricalModelRun.competition == competition.strip().upper(),
        HistoricalModelRun.season == normalized_season,
    )
    run = run_query.order_by(HistoricalModelRun.trained_at.desc(), HistoricalModelRun.id.desc()).first()
    if run is None:
        raise HTTPException(status_code=404, detail="No fitted historical model exists for this competition and season.")
    fitted = json.loads(run.model_json)
    try:
        probabilities = predict_match_probabilities(fitted, home_team.strip(), away_team.strip())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Team not present in fitted dataset: {exc.args[0]}") from exc
    return {
        "model_run_id": run.id,
        "competition": run.competition,
        "season": run.season,
        "home_team": home_team.strip(),
        "away_team": away_team.strip(),
        "probabilities": {key: value for key, value in probabilities.items() if key != "score_matrix"},
        "score_matrix": probabilities["score_matrix"],
        "status": run.model_status,
        "warning": "Exploratory in-sample model output. No out-of-sample validation or calibration has been applied.",
    }



@router.post("/backtest")
def run_historical_backtest(
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=3, max_length=20),
    test_fraction: float = Query(0.2, gt=0.05, le=0.4),
    db: Session = Depends(get_db),
):
    """Evaluate Dixon-Coles on a later date partition not used for fitting."""
    rows_query = db.query(HistoricalMatch).filter(
        HistoricalMatch.competition == competition.strip().upper()
    )
    if season.strip().lower() != "all":
        rows_query = rows_query.filter(HistoricalMatch.season == season.strip())
    rows = rows_query.order_by(HistoricalMatch.match_date.asc(), HistoricalMatch.id.asc()).all()
    observations = [{
        "date": row.match_date.date().isoformat(),
        "home_team": row.home_team,
        "away_team": row.away_team,
        "home_goals": row.home_goals,
        "away_goals": row.away_goals,
    } for row in rows]
    try:
        result = run_chronological_backtest(observations, test_fraction=test_fraction)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Backtest unavailable: {exc}") from exc

    run = HistoricalBacktestRun(
        competition=competition.strip().upper(),
        season="all" if season.strip().lower() == "all" else season.strip(),
        training_matches=result["training_matches"],
        test_matches_available=result["test_matches_available"],
        test_matches_evaluated=result["test_matches_evaluated"],
        cutoff_date=datetime.fromisoformat(result["cutoff_date"]),
        metrics_json=json.dumps(result, separators=(",", ":")),
        status=result["status"],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"backtest_run_id": run.id, **result}



@router.post("/prepare-serie-a")
async def prepare_serie_a_research_engine(db: Session = Depends(get_db)):
    """One-click, reproducible free-data setup: CC0 archive, walk-forward validation and final fit.

    This does not enable the Value Scanner. It prepares a research model and stores
    honest out-of-sample diagnostics; live signals remain gated on odds-aware validation.
    """
    existing_count = db.query(func.count(HistoricalMatch.id)).filter(
        HistoricalMatch.competition == "SA"
    ).scalar() or 0
    archive_result = None
    if existing_count < 900:
        archive_result = await sync_openfootball_serie_a_archive(db)

    rows = (
        db.query(HistoricalMatch)
        .filter(HistoricalMatch.competition == "SA")
        .order_by(HistoricalMatch.match_date.asc(), HistoricalMatch.id.asc())
        .all()
    )
    if len(rows) < 250:
        raise HTTPException(
            status_code=422,
            detail=f"Archivio Serie A insufficiente: {len(rows)} risultati. Servono almeno 250 partite reali.",
        )
    observations = [{
        "date": row.match_date.date().isoformat(),
        "home_team": row.home_team,
        "away_team": row.away_team,
        "home_goals": row.home_goals,
        "away_goals": row.away_goals,
    } for row in rows]

    try:
        validation = run_walk_forward_backtest(
            observations,
            n_splits=4,
            initial_train_fraction=0.6,
        )
        fitted = fit_dixon_coles(observations)
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail=f"Preparazione modello non riuscita: {exc}") from exc

    if not fitted.get("converged"):
        raise HTTPException(status_code=422, detail="Il modello finale non converge: nessun modello è stato pubblicato.")

    validation_run = HistoricalBacktestRun(
        competition="SA",
        season="all",
        training_matches=validation["training_matches_first_fold"],
        test_matches_available=sum(x["test_matches_available"] for x in validation["fold_results"]),
        test_matches_evaluated=validation["test_matches_evaluated"],
        cutoff_date=datetime.fromisoformat(validation["fold_results"][0]["cutoff_date"]),
        metrics_json=json.dumps(validation, separators=(",", ":")),
        status=validation["status"],
    )
    model_run = HistoricalModelRun(
        competition="SA",
        season="all",
        matches_used=len(rows),
        first_match_date=rows[0].match_date,
        last_match_date=rows[-1].match_date,
        model_json=json.dumps(fitted, separators=(",", ":")),
        model_status="research_only_walk_forward_evaluated",
    )
    db.add(validation_run)
    db.add(model_run)
    db.commit()
    db.refresh(validation_run)
    db.refresh(model_run)

    metrics = validation["aggregate_metrics"]
    return {
        "status": "RESEARCH_MODEL_READY",
        "competition": "SA",
        "dataset": {
            "matches": len(rows),
            "from": rows[0].match_date.date().isoformat(),
            "to": rows[-1].match_date.date().isoformat(),
            "seasons": len({row.season for row in rows}),
            "source": "OpenFootball football.json · CC0-1.0",
        },
        "archive_sync": archive_result,
        "validation": {
            "run_id": validation_run.id,
            "folds_completed": validation["folds_completed"],
            "matches_evaluated": validation["test_matches_evaluated"],
            "accuracy": metrics["accuracy"],
            "log_loss": metrics["log_loss"],
            "brier_score": metrics["brier_score"],
            "brier_skill_vs_uniform": metrics["brier_skill_vs_uniform"],
            "calibration_error": metrics["top_class_expected_calibration_error"],
            "date_range": validation["date_range"],
        },
        "model": {
            "run_id": model_run.id,
            "matches_used": model_run.matches_used,
            "teams": len(fitted["teams"]),
            "converged": fitted["converged"],
            "status": model_run.model_status,
        },
        "capabilities": {
            "historical_1x2_probabilities": True,
            "live_odds_expected_value": False,
            "value_scanner_enabled": False,
            "reason": "Il backtest attuale valida le probabilità 1X2, ma non include quote storiche, closing line, ROI o simulazione staking. Nessun segnale di valore viene quindi abilitato.",
        },
        "warning": validation["warning"],
    }


@router.post("/prepare-top-five")
def prepare_top_five_research_models(
    min_matches: int = Query(250, ge=250, le=5000),
    db: Session = Depends(get_db),
):
    """Run independent past-only validation and research fitting for each top-five league.

    Each league is isolated: insufficient data or optimizer failures never prevent
    other competitions from being evaluated. The fitted model remains research-only.
    """
    results = []
    for competition in OPENFOOTBALL_TOP_FIVE_FILES:
        rows = (
            db.query(HistoricalMatch)
            .filter(HistoricalMatch.competition == competition)
            .order_by(HistoricalMatch.match_date.asc(), HistoricalMatch.id.asc())
            .all()
        )
        if len(rows) < min_matches:
            results.append({
                "competition": competition,
                "status": "INSUFFICIENT_DATA",
                "matches_available": len(rows),
                "minimum_required": min_matches,
                "message": "Importare altri risultati reali prima di addestrare il modello.",
            })
            continue

        observations = [{
            "date": row.match_date.date().isoformat(),
            "home_team": row.home_team,
            "away_team": row.away_team,
            "home_goals": row.home_goals,
            "away_goals": row.away_goals,
        } for row in rows]
        try:
            validation = run_walk_forward_backtest(
                observations,
                n_splits=4,
                initial_train_fraction=0.6,
            )
            fitted = fit_dixon_coles(observations)
            if not fitted.get("converged"):
                raise ValueError("Dixon-Coles optimizer did not converge.")
        except (ValueError, ArithmeticError) as exc:
            results.append({
                "competition": competition,
                "status": "MODEL_UNAVAILABLE",
                "matches_available": len(rows),
                "reason": str(exc)[:240],
            })
            continue

        validation_run = HistoricalBacktestRun(
            competition=competition,
            season="all",
            training_matches=validation["training_matches_first_fold"],
            test_matches_available=sum(
                fold["test_matches_available"] for fold in validation["fold_results"]
            ),
            test_matches_evaluated=validation["test_matches_evaluated"],
            cutoff_date=datetime.fromisoformat(validation["fold_results"][0]["cutoff_date"]),
            metrics_json=json.dumps(validation, separators=(",", ":")),
            status=validation["status"],
        )
        model_run = HistoricalModelRun(
            competition=competition,
            season="all",
            matches_used=len(rows),
            first_match_date=rows[0].match_date,
            last_match_date=rows[-1].match_date,
            model_json=json.dumps(fitted, separators=(",", ":")),
            model_status="research_only_walk_forward_evaluated",
        )
        db.add(validation_run)
        db.add(model_run)
        try:
            db.commit()
            db.refresh(validation_run)
            db.refresh(model_run)
        except Exception:
            db.rollback()
            results.append({
                "competition": competition,
                "status": "PERSISTENCE_FAILED",
                "matches_available": len(rows),
                "reason": "Could not persist model and validation run.",
            })
            continue

        metrics = validation["aggregate_metrics"]
        results.append({
            "competition": competition,
            "status": "RESEARCH_MODEL_READY",
            "dataset": {
                "matches": len(rows),
                "seasons": len({row.season for row in rows}),
                "from": rows[0].match_date.date().isoformat(),
                "to": rows[-1].match_date.date().isoformat(),
            },
            "validation": {
                "run_id": validation_run.id,
                "folds_completed": validation["folds_completed"],
                "matches_evaluated": validation["test_matches_evaluated"],
                "log_loss": metrics["log_loss"],
                "brier_score": metrics["brier_score"],
                "brier_skill_vs_uniform": metrics["brier_skill_vs_uniform"],
                "calibration_error": metrics["top_class_expected_calibration_error"],
            },
            "model": {
                "run_id": model_run.id,
                "teams": len(fitted["teams"]),
                "converged": fitted["converged"],
                "status": model_run.model_status,
            },
            "value_scanner_enabled": False,
        })

    ready = sum(item["status"] == "RESEARCH_MODEL_READY" for item in results)
    return {
        "status": "COMPLETED_WITH_RESEARCH_GATES",
        "competitions_ready": ready,
        "competitions_blocked": len(results) - ready,
        "minimum_matches_per_competition": min_matches,
        "results": results,
        "policy": "Ogni campionato è addestrato e validato separatamente. I modelli restano research-only; nessuna probabilità abilita da sola il Value Scanner.",
    }
