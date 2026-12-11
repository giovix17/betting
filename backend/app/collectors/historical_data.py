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
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\\ufeff")), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("CSV header row is missing")
    columns = {name.strip().lower(): name for name in reader.fieldnames if name}
    missing = REQUIRED_COLUMNS - set(columns)
    if missing:
        raise ValueError("missing required columns: " + ", ".join(sorted(missing)))

    rows, errors = [], []
    for line_number, raw in enumerate(reader, start=2):
        try:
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
