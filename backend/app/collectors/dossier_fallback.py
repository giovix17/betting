"""Honest partial dossier fallback using football-data.org's free-tier fields."""
from datetime import datetime, timezone
import re
import unicodedata

COMPETITION_CODES = {
    "seriea": "SA", "italianseriea": "SA", "italyseriea": "SA",
    "premierleague": "PL", "englishpremierleague": "PL",
    "bundesliga": "BL1", "germanbundesliga": "BL1",
    "laliga": "PD", "spanishlaliga": "PD", "primeradivision": "PD",
    "ligue1": "FL1", "frenchligue1": "FL1",
}

def _key(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    normalized = "".join(char for char in normalized if not unicodedata.combining(char)).lower()
    return re.sub(r"[^a-z0-9]", "", normalized)

def _team_key(value: str | None) -> str:
    key = _key(value)
    aliases = {
        "internazionalemilano": "inter", "internazionale": "inter",
        "intermilan": "inter", "acmilan": "milan", "asroma": "roma",
        "juventusfc": "juventus", "parmacalcio1913": "parma",
        "parmacalcio": "parma", "acffiorentina": "fiorentina",
        "bolognafc1909": "bologna", "bolognacf1909": "bologna",
        "como1907": "como", "comocalcio1907": "como",
        "atalantabc": "atalanta", "pisasportingclub": "pisa",
        "pisasc": "pisa", "hellasverona": "verona",
        "hellasveronafc": "verona", "veronafc": "verona",
        "torinofc": "torino", "genoacfc": "genoa",
        "udinesecalcio": "udinese", "cagliaricalcio": "cagliari",
        "sassuolocalcio": "sassuolo", "empolifc": "empoli",
        "uslecce": "lecce", "acmonza": "monza", "monza1912": "monza",
        "uscremonese": "cremonese",
        "frosinonecalcio": "frosinone", "sslazio": "lazio", "laziocalcio": "lazio",
    }
    if key in aliases:
        return aliases[key]
    for prefix in ("footballclub", "fc", "ac", "as", "ssc", "afc", "us"):
        if key.startswith(prefix) and len(key) > len(prefix) + 3:
            key = key[len(prefix):]
            break
    return aliases.get(key, key)

def competition_code(value: str | None) -> str | None:
    key = _key(value)
    if key in COMPETITION_CODES:
        return COMPETITION_CODES[key]
    return key.upper() if key in {"sa", "pl", "bl1", "pd", "fl1"} else None

def build_partial_dossier(
    match: dict,
    standings_payload: dict,
    *,
    fallback_reason: str,
    recent_results: dict[str, list[dict]] | None = None,
) -> dict:
    table = standings_payload.get("table") or []
    by_team = {_team_key(row.get("team")): row for row in table if row.get("team")}

    def form_block(row, results):
        completed = [
            item for item in (results or [])
            if item.get("result") in {"W", "D", "L"}
            and item.get("goals_for") is not None
            and item.get("goals_against") is not None
        ]
        completed.sort(key=lambda item: item.get("date") or "", reverse=True)

        def summarize(sample):
            count = len(sample)
            wins = sum(item["result"] == "W" for item in sample)
            draws = sum(item["result"] == "D" for item in sample)
            losses = sum(item["result"] == "L" for item in sample)
            goals_for = sum(int(item["goals_for"]) for item in sample)
            goals_against = sum(int(item["goals_against"]) for item in sample)
            return {
                "played": count, "wins": wins, "draws": draws, "losses": losses,
                "points": wins * 3 + draws, "goals_for": goals_for,
                "goals_against": goals_against,
                "avg_goals_for": round(goals_for / count, 2) if count else None,
                "avg_goals_against": round(goals_against / count, 2) if count else None,
                "over_15_pct": round(sum(int(x["goals_for"]) + int(x["goals_against"]) >= 2 for x in sample) / count * 100, 1) if count else None,
                "over_25_pct": round(sum(int(x["goals_for"]) + int(x["goals_against"]) >= 3 for x in sample) / count * 100, 1) if count else None,
                "over_35_pct": round(sum(int(x["goals_for"]) + int(x["goals_against"]) >= 4 for x in sample) / count * 100, 1) if count else None,
                "btts_pct": round(sum(int(x["goals_for"]) > 0 and int(x["goals_against"]) > 0 for x in sample) / count * 100, 1) if count else None,
                "clean_sheet_pct": round(sum(int(x["goals_against"]) == 0 for x in sample) / count * 100, 1) if count else None,
                "form": "".join(item["result"] for item in reversed(sample)),
            }

        if completed:
            last_5 = completed[:5]
            last_10 = completed[:10]
            return {
                "available": True,
                "last_5": summarize(last_5),
                "last_10": summarize(last_10),
                "matches": completed[:10],
            }

        # Some account tiers expose a form string in standings. Use it only
        # when actually returned; never infer goals or match-level metrics.
        raw = str((row or {}).get("form") or "")
        tokens = [token.strip().upper() for token in raw.replace(",", " ").split()]
        tokens = [token for token in tokens if token in {"W", "D", "L"}][-5:]
        wins, draws, losses = tokens.count("W"), tokens.count("D"), tokens.count("L")
        return {
            "available": bool(tokens),
            "last_5": {
                "played": len(tokens), "wins": wins, "draws": draws, "losses": losses,
                "points": wins * 3 + draws, "goals_for": None, "goals_against": None,
                "avg_goals_for": None, "avg_goals_against": None,
                "over_15_pct": None, "over_25_pct": None, "over_35_pct": None,
                "btts_pct": None, "clean_sheet_pct": None, "form": "".join(tokens),
            },
            "last_10": {
                "played": 0, "wins": 0, "draws": 0, "losses": 0, "points": 0,
                "goals_for": None, "goals_against": None, "avg_goals_for": None,
                "avg_goals_against": None, "over_15_pct": None, "over_25_pct": None,
                "over_35_pct": None, "btts_pct": None, "clean_sheet_pct": None, "form": "",
            },
            "matches": [],
        }

    recent_results = recent_results or {}
    home_form = form_block(by_team.get(_team_key(match.get("home_team"))), recent_results.get("home"))
    away_form = form_block(by_team.get(_team_key(match.get("away_team"))), recent_results.get("away"))
    warnings = [
        f"API-Football non disponibile: {fallback_reason}",
        "Fallback football-data.org: classifica ufficiale e forma recente ricostruita dai risultati conclusi disponibili per ciascuna squadra. La forma può essere parziale se il provider non restituisce abbastanza partite.",
        "Formazioni, indisponibili, xG, scontri diretti e statistiche avanzate non sono forniti da questa fonte e restano non disponibili.",
    ]
    standings = [{
        "rank": row.get("position"), "team": row.get("team"), "points": row.get("points"),
        "played": row.get("played"), "won": row.get("won"), "drawn": row.get("drawn"),
        "lost": row.get("lost"), "goals_for": row.get("goals_for"),
        "goals_against": row.get("goals_against"), "goal_difference": row.get("goal_difference"),
        "form": row.get("form"),
    } for row in table]

    return {
        "fixture": {
            "league": standings_payload.get("competition") or match.get("competition"),
            "season": standings_payload.get("season"), "status": match.get("status"),
            "referee": None, "venue": None, "city": None,
        },
        "lineups": {"status": "unavailable", "teams": {}, "note": "La fonte alternativa gratuita non fornisce formazioni."},
        "injuries": {"items": [], "count": None, "status": "unavailable", "note": "La fonte alternativa gratuita non fornisce dati sugli indisponibili."},
        "head_to_head": [], "standings": standings, "team_statistics": {},
        "recent_form": {"home": home_form, "away": away_form},
        "coverage": {
            "lineups": False, "head_to_head": False, "standings": bool(standings),
            "team_statistics": False,
            "recent_form": home_form["available"] and away_form["available"],
            "injuries": False, "xg": False, "warnings": warnings,
        },
        "source": "football-data.org (fallback parziale)",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "notice": "Dossier parziale: dati mancanti non stimati né generati dall'AI.",
        "fallback": {"active": True, "provider": "football-data.org", "reason": fallback_reason,
                     "coverage": "standings_and_recent_team_results"},
    }
