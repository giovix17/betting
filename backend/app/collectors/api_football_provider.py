"""Quota-conscious API-Football v3 client for the pre-match dossier."""
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo
import re
import unicodedata

import httpx


class ApiFootballProvider:
    BASE_URL = "https://v3.football.api-sports.io"
    TEAM_ALIASES = {
        "internazionalemilano": "inter",
        "internazionale": "inter",
        "intermilan": "inter",
        "juventusfc": "juventus",
        "acmilan": "milan",
        "asroma": "roma",
        "sslazio": "lazio",
        "sscnapoli": "napoli",
    }

    def __init__(self, api_key: str, timeout: float = 12.0):
        if not api_key or not api_key.strip():
            raise ValueError("API_FOOTBALL_KEY is required")
        self.api_key = api_key.strip()
        self.timeout = timeout

    def _get(self, endpoint: str, params: dict) -> dict:
        response = httpx.get(
            f"{self.BASE_URL}/{endpoint.lstrip('/')}",
            params=params,
            headers={"x-apisports-key": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("errors"):
            raise ValueError("API-Football ha restituito un errore: parametri o copertura non disponibili.")
        return payload

    @classmethod
    def _norm(cls, value: str) -> str:
        value = unicodedata.normalize("NFKD", value or "")
        value = "".join(ch for ch in value if not unicodedata.combining(ch)).lower()
        normalized = re.sub(r"[^a-z0-9]+", "", value)
        return cls.TEAM_ALIASES.get(normalized, normalized)

    def _find_fixture(self, match: dict) -> dict:
        kickoff = match.get("kickoff")
        if not kickoff:
            raise ValueError("La partita non ha un orario valido.")
        if isinstance(kickoff, str):
            kickoff = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)
        local_date = kickoff.astimezone(ZoneInfo("Europe/Rome")).date().isoformat()
        payload = self._get("fixtures", {"date": local_date, "timezone": "Europe/Rome"})
        home = self._norm(match["home_team"])
        away = self._norm(match["away_team"])
        exact = []
        for item in payload.get("response") or []:
            teams = item.get("teams") or {}
            candidate_home = self._norm((teams.get("home") or {}).get("name", ""))
            candidate_away = self._norm((teams.get("away") or {}).get("name", ""))
            if candidate_home == home and candidate_away == away:
                exact.append(item)
        if not exact:
            raise LookupError("Partita non trovata su API-Football con corrispondenza esatta delle squadre. Nessun dato è stato associato.")
        target = kickoff.timestamp()
        exact.sort(key=lambda item: abs(datetime.fromisoformat(item["fixture"]["date"].replace("Z", "+00:00")).timestamp() - target))
        return exact[0]

    def _optional(self, endpoint: str, params: dict) -> tuple[list, str | None]:
        try:
            response = self._get(endpoint, params).get("response") or []
            if isinstance(response, dict):
                response = [response]
            return response, None
        except (httpx.HTTPError, ValueError):
            return [], "Dati non restituiti dal provider per questo endpoint."

    def get_dossier(self, match: dict) -> dict:
        fixture = self._find_fixture(match)
        fixture_info = fixture.get("fixture") or {}
        fixture_id = fixture_info.get("id")
        teams = fixture.get("teams") or {}
        home = teams.get("home") or {}
        away = teams.get("away") or {}
        league = fixture.get("league") or {}
        season = league.get("season")
        if not fixture_id:
            raise LookupError("Identificativo API-Football della partita non disponibile.")

        lineups, lineups_error = self._optional("fixtures/lineups", {"fixture": fixture_id})
        injuries, injuries_error = self._optional("injuries", {"fixture": fixture_id})
        h2h, h2h_error = self._optional("fixtures/headtohead", {"h2h": f"{home.get('id')}-{away.get('id')}", "last": 5})
        standings_payload, standings_error = self._optional("standings", {"league": league.get("id"), "season": season}) if league.get("id") and season else ([], "Classifica non disponibile: lega o stagione non identificate.")

        team_stats = {}
        stats_errors = []
        if league.get("id") and season:
            for side, team in (("home", home), ("away", away)):
                if not team.get("id"):
                    continue
                rows, error = self._optional("teams/statistics", {"league": league["id"], "season": season, "team": team["id"]})
                team_stats[side] = rows[0] if rows else None
                if error:
                    stats_errors.append(error)
        else:
            stats_errors.append("Statistiche stagionali non disponibili: lega o stagione non identificate.")

        lineup_by_team = {}
        for item in lineups:
            team = item.get("team") or {}
            lineup_by_team[str(team.get("id"))] = {
                "team": team.get("name"),
                "formation": item.get("formation"),
                "coach": (item.get("coach") or {}).get("name"),
                "startXI": [{"number": p.get("number"), "name": (p.get("player") or {}).get("name"), "position": (p.get("player") or {}).get("pos")} for p in (item.get("startXI") or [])],
                "substitutes": [{"number": p.get("number"), "name": (p.get("player") or {}).get("name"), "position": (p.get("player") or {}).get("pos")} for p in (item.get("substitutes") or [])],
            }

        unavailable = []
        for item in injuries:
            player = item.get("player") or {}
            team = item.get("team") or {}
            unavailable.append({
                "player": player.get("name"),
                "team": team.get("name"),
                "type": player.get("type"),
                "reason": player.get("reason"),
                "status": "questionable" if "question" in str(player.get("type", "")).lower() else "unavailable",
            })

        recent_h2h = []
        for item in h2h:
            fx = item.get("fixture") or {}
            sides = item.get("teams") or {}
            goals = item.get("goals") or {}
            recent_h2h.append({
                "date": fx.get("date"),
                "home": (sides.get("home") or {}).get("name"),
                "away": (sides.get("away") or {}).get("name"),
                "home_goals": goals.get("home"),
                "away_goals": goals.get("away"),
                "status": (fx.get("status") or {}).get("long"),
            })

        standings_rows = []
        if standings_payload:
            league_payload = (standings_payload[0].get("league") or {})
            groups = league_payload.get("standings") or []
            for group in groups:
                for row in group:
                    team = row.get("team") or {}
                    all_stats = row.get("all") or {}
                    goals = all_stats.get("goals") or {}
                    standings_rows.append({
                        "rank": row.get("rank"),
                        "team": team.get("name"),
                        "points": row.get("points"),
                        "played": all_stats.get("played"),
                        "won": all_stats.get("win"),
                        "drawn": all_stats.get("draw"),
                        "lost": all_stats.get("lose"),
                        "goals_for": goals.get("for"),
                        "goals_against": goals.get("against"),
                        "goal_difference": row.get("goalsDiff"),
                        "form": row.get("form"),
                        "description": row.get("description"),
                    })

        return {
            "fixture": {
                "api_football_id": fixture_id,
                "league": league.get("name"),
                "season": season,
                "status": (fixture_info.get("status") or {}).get("long"),
                "referee": fixture_info.get("referee"),
                "venue": (fixture_info.get("venue") or {}).get("name"),
                "city": (fixture_info.get("venue") or {}).get("city"),
            },
            "lineups": {
                "status": "available" if lineup_by_team else "not_published",
                "teams": lineup_by_team,
                "note": "API-Football restituisce le formazioni quando pubblicate; non sono probabili formazioni generate.",
            },
            "injuries": {"items": unavailable, "count": len(unavailable)},
            "head_to_head": recent_h2h,
            "standings": standings_rows,
            "team_statistics": team_stats,
            "coverage": {
                "lineups": bool(lineup_by_team),
                "injuries": bool(injuries),
                "head_to_head": bool(recent_h2h),
                "standings": bool(standings_rows),
                "team_statistics": any(team_stats.values()),
                "xg": False,
                "warnings": [x for x in [lineups_error, injuries_error, h2h_error, standings_error, *stats_errors] if x],
            },
            "source": "API-Football",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "notice": "Disponibilità e copertura variano per competizione e partita. I campi assenti non sono stimati.",
        }
