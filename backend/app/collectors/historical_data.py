"""Strict CSV ingestion for historical football scorelines.

Supports the common football-data.co.uk CSV column convention. This module
never downloads data or invents missing results; callers must provide a
source-labelled CSV file.
"""
import csv
import hashlib
import io
from datetime import datetime


REQUIRED_COLUMNS = {"date", "hometeam", "awayteam", "fthg", "ftag"}


def _parse_match_date(value):
    value = (value or "").strip()
    if not value:
        raise ValueError("missing match date")
    for fmt in ("%d/%m/%y", "%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError as exc:
        raise ValueError(f"unsupported match date: {value}") from exc


def _parse_goals(value, field):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a non-negative integer") from exc
    if number < 0 or str(value).strip() != str(number):
        raise ValueError(f"{field} must be a non-negative integer")
    return number


def parse_results_csv(csv_text):
    """Return normalized result rows and row-level errors from a CSV string."""
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ValueError("CSV content is empty")
    sample = csv_text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("CSV header row is missing")
    normalized_headers = [(name or "").strip().lower() for name in reader.fieldnames]
    if any(not name for name in normalized_headers):
        raise ValueError("CSV contains an empty column name")
    duplicates = sorted({name for name in normalized_headers if normalized_headers.count(name) > 1})
    if duplicates:
        raise ValueError("CSV contains duplicate or ambiguous columns: " + ", ".join(duplicates))
    columns = dict(zip(normalized_headers, reader.fieldnames))
    missing = REQUIRED_COLUMNS - set(columns)
    if missing:
        raise ValueError("missing required columns: " + ", ".join(sorted(missing)))

    rows, errors = [], []
    for line_number, raw in enumerate(reader, start=2):
        try:
            if None in raw:
                raise ValueError("row contains more values than the header")
            home = (raw.get(columns["hometeam"]) or "").strip()
            away = (raw.get(columns["awayteam"]) or "").strip()
            if not home or not away or home.casefold() == away.casefold():
                raise ValueError("home and away team names must be distinct and non-empty")
            date = _parse_match_date(raw.get(columns["date"]))
            home_goals = _parse_goals(raw.get(columns["fthg"]), "FTHG")
            away_goals = _parse_goals(raw.get(columns["ftag"]), "FTAG")
            rows.append({
                "date": date,
                "home_team": home,
                "away_team": away,
                "home_goals": home_goals,
                "away_goals": away_goals,
            })
        except (ValueError, TypeError) as exc:
            errors.append({"line": line_number, "error": str(exc)})
    return rows, errors


def match_fingerprint(competition, season, row):
    canonical = "|".join((
        competition.strip().upper(),
        season.strip(),
        row["date"].date().isoformat(),
        row["home_team"].casefold(),
        row["away_team"].casefold(),
    ))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()



def parse_openfootball_json(json_text):
    """Parse OpenFootball football.json matches, skipping fixtures without FT scores."""
    import json

    if not isinstance(json_text, str) or not json_text.strip():
        raise ValueError("JSON content is empty")
    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        raise ValueError("JSON must contain a top-level matches array")

    rows, errors = [], []
    skipped_fixtures = 0
    for index, match in enumerate(payload["matches"], start=1):
        try:
            if not isinstance(match, dict):
                raise ValueError("match entry must be an object")
            score = match.get("score")
            full_time = score.get("ft") if isinstance(score, dict) else score
            if not isinstance(full_time, list) or len(full_time) != 2:
                skipped_fixtures += 1
                continue
            if full_time[0] is None or full_time[1] is None:
                skipped_fixtures += 1
                continue
            home = str(match.get("team1") or "").strip()
            away = str(match.get("team2") or "").strip()
            if not home or not away or home.casefold() == away.casefold():
                raise ValueError("team1 and team2 must be distinct and non-empty")
            rows.append({
                "date": _parse_match_date(match.get("date")),
                "home_team": home,
                "away_team": away,
                "home_goals": _parse_goals(full_time[0], "home full-time goals"),
                "away_goals": _parse_goals(full_time[1], "away full-time goals"),
            })
        except (ValueError, TypeError) as exc:
            errors.append({"match": index, "error": str(exc)})
    return rows, errors, skipped_fixtures
