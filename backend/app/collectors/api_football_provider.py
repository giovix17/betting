"""Quota-conscious API-Football v3 client for the pre-match dossier."""
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo
import re
import unicodedata

import httpx


class ApiFootballAccountSuspended(ValueError):
    """Raised when API-Football explicitly suspends the configured account."""


class ApiFootballInvalidKey(ValueError):
    """Raised when API-Football rejects the configured application key."""


class ApiFootballProvider:
    BASE_URL = "https://v3.football.api-sports.io"
    # A suspension is account-wide, not a fixture-level failure. Stop sending
    # requests for six hours (including optional dossier sections) to avoid
    # wasting quota and producing a cascade of misleading warnings.
    _suspension_lock = Lock()
    _suspended_until = 0.0
    _suspension_message = "Account API-Football sospeso. Verificare il dashboard del provider."
    SUSPENSION_COOLDOWN_SECONDS = 6 * 60 * 60
    COMPETITION_ALIASES = {
        "premierleague": "premierleague",
        "bundesliga": "bundesliga",
        "seriea": "seriea",
        "ligue1": "ligue1",
        "primeradivision": "laliga",
        "primeradivisiondeespana": "laliga",
        "laliga": "laliga",
    }
    TEAM_ALIASES = {
        "internazionalemilano": "inter",
        "internazionale": "inter",
        "intermilan": "inter",
        "juventusfc": "juventus",
        "acmilan": "milan",
        "asroma": "roma",
        "sslazio": "lazio",
        "sscnapoli": "napoli",
        # football-data.org names vs API-Football canonical club names
        "parmacalcio1913": "parma",
        "parmacalcio": "parma",
        "acffiorentina": "fiorentina",
        "acf": "acf",
        "hellasverona": "verona",
        "veronafc": "verona",
        "torinofc": "torino",
        "bolognafc1909": "bologna",
        "bolognacf1909": "bologna",
        "bolognfc1909": "bologna",
        "atalantabc": "atalanta",
        "comocalcio1907": "como",
        "como1907": "como",
        "pisasportingclub": "pisa",
        "pisasc": "pisa",
        "acmonza": "monza",
        "udinese calcio": "udinese",
        "udinesecalcio": "udinese",
        "cagliaricalcio": "cagliari",
        "genoa cfc": "genoa",
        "genoacfc": "genoa",
        "empolifc": "empoli",
        "uslecce": "lecce",
        "uscremonese": "cremonese",
        "sassuolocalcio": "sassuolo",
        "frosinonecalcio": "frosinone", "laziocalcio": "lazio",
    }

    @classmethod
    def suspension_state(cls) -> tuple[bool, str | None]:
        """Return the shared account circuit state without making a provider call."""
        with cls._suspension_lock:
            active = monotonic() < cls._suspended_until
            return active, cls._suspension_message if active else None

    def __init__(self, api_key: str, timeout: float = 12.0):
        if not api_key or not api_key.strip():
            raise ValueError("API_FOOTBALL_KEY is required")
        self.api_key = api_key.strip()
        self.timeout = timeout

    def validate_credentials(self) -> None:
        """Check the account key against the provider status endpoint before quota reservation."""
        payload = self._get("status", {})
        response = payload.get("response") or {}
        if not isinstance(response, dict) or not response:
            raise ValueError("API-Football status endpoint did not return account details.")

    def _get(self, endpoint: str, params: dict) -> dict:
        with self._suspension_lock:
            if monotonic() < self._suspended_until:
                raise ApiFootballAccountSuspended(self._suspension_message)
        response = httpx.get(
            f"{self.BASE_URL}/{endpoint.lstrip('/')}",
            params=params,
            headers={"x-apisports-key": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        errors = payload.get("errors")
        if errors:
            # API-Football returns structured validation/plan/quota errors here
            # even when the HTTP response itself is 200. Preserve the useful
            # diagnostic, but never include request headers or credentials.
            if isinstance(errors, dict):
                details = "; ".join(
                    f"{str(key)[:80]}: {str(value)[:300]}"
                    for key, value in errors.items()
                    if value not in (None, "", [], {})
                )
            elif isinstance(errors, (list, tuple)):
                details = "; ".join(str(value)[:300] for value in errors if value not in (None, ""))
            else:
                details = str(errors)[:500]
            safe_params = ", ".join(
                f"{key}={str(value)[:80]}" for key, value in params.items()
                if key not in {"timezone"} or str(value) == "Europe/Rome"
            )
            diagnostic = (
                f"API-Football [{endpoint}] ha rifiutato la richiesta"
                + (f" ({safe_params})" if safe_params else "")
                + (f": {details}" if details else ": risposta errors vuota.")
            )
            if "missing application key" in diagnostic.lower() or "error/missing application key" in diagnostic.lower() or "invalid token" in diagnostic.lower():
                raise ApiFootballInvalidKey(
                    "API-Football rifiuta la chiave configurata. Verifica che API_FOOTBALL_KEY contenga una chiave API-Sports valida generata dal dashboard API-Football, non una chiave RapidAPI o un valore segnaposto."
                )
            if "account is suspended" in diagnostic.lower() or "your account is suspended" in diagnostic.lower():
                with self._suspension_lock:
                    self.__class__._suspended_until = monotonic() + self.SUSPENSION_COOLDOWN_SECONDS
                    self.__class__._suspension_message = (
                        "Account API-Football sospeso. Le richieste al provider sono state messe in pausa "
                        "per 6 ore per evitare chiamate inutili. Verificare e riattivare l'account dal dashboard API-Football."
                    )
                raise ApiFootballAccountSuspended(self.__class__._suspension_message)
            raise ValueError(diagnostic)
        return payload

    @classmethod
    def _norm(cls, value: str) -> str:
        value = unicodedata.normalize("NFKD", value or "")
        value = "".join(ch for ch in value if not unicodedata.combining(ch)).lower()
        normalized = re.sub(r"[^a-z0-9]+", "", value)
        return cls.TEAM_ALIASES.get(normalized, normalized)

    def _find_fixture(self, match: dict) -> dict:
        """Reconcile fixtures conservatively across local-date boundaries."""
        kickoff = match.get("kickoff")
        if not kickoff:
            raise ValueError("La partita non ha un orario valido.")
        if isinstance(kickoff, str):
            kickoff = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)

        local_day = kickoff.astimezone(ZoneInfo("Europe/Rome")).date()
        from_day = (local_day - timedelta(days=1)).isoformat()
        to_day = (local_day + timedelta(days=1)).isoformat()
        payload = self._get("fixtures", {
            "from": from_day, "to": to_day, "timezone": "Europe/Rome"
        })
        home = self._norm(match["home_team"])
        away = self._norm(match["away_team"])
        raw_competition = re.sub(
            r"[^a-z0-9 ]+", "",
            unicodedata.normalize("NFKD", str(match.get("competition") or "")).lower(),
        )
        expected_competition = self.COMPETITION_ALIASES.get(raw_competition.replace(" ", ""))
        team_matches = []
        for item in payload.get("response") or []:
            teams = item.get("teams") or {}
            candidate_home = self._norm((teams.get("home") or {}).get("name", ""))
            candidate_away = self._norm((teams.get("away") or {}).get("name", ""))
            if candidate_home == home and candidate_away == away:
                team_matches.append(item)

        if not team_matches:
            raise LookupError(
                "API-Football non ha restituito la partita nel periodo "
                f"{from_day}–{to_day} con le squadre nello stesso ordine "
                f"({match['home_team']}–{match['away_team']}). "
                "Controllare copertura del campionato e nomi del calendario."
            )

        def competition_key(value: str) -> str:
            normalized = re.sub(
                r"[^a-z0-9]+", "",
                unicodedata.normalize("NFKD", str(value or "")).lower(),
            )
            return self.COMPETITION_ALIASES.get(normalized, normalized)

        candidates = team_matches
        if expected_competition:
            competition_matches = [
                item for item in team_matches
                if competition_key((item.get("league") or {}).get("name") or "") == expected_competition
            ]
            if not competition_matches:
                available = sorted({
                    str((item.get("league") or {}).get("name") or "competizione non indicata")
                    for item in team_matches
                })
                raise LookupError(
                    "Squadre trovate su API-Football, ma la competizione non coincide. "
                    f"Attesa: {match.get('competition')}; disponibili: {', '.join(available)}."
                )
            candidates = competition_matches

        ranked = []
        for item in candidates:
            raw_date = (item.get("fixture") or {}).get("date")
            if not raw_date:
                continue
            try:
                fixture_date = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                if fixture_date.tzinfo is None:
                    fixture_date = fixture_date.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                continue
            ranked.append((abs(fixture_date.timestamp() - kickoff.timestamp()), item))
        ranked.sort(key=lambda pair: pair[0])
        tolerance_seconds = 15 * 60
        if not ranked or ranked[0][0] > tolerance_seconds:
            nearest_minutes = round(ranked[0][0] / 60) if ranked else None
            raise LookupError(
                "Squadre e competizione trovate su API-Football, ma l'orario non coincide "
                f"(scostamento minimo: {nearest_minutes} minuti; tolleranza massima 15). "
                "Nessun dato è stato associato."
            )
        if len(ranked) > 1 and abs(ranked[1][0] - ranked[0][0]) < 60:
            raise LookupError(
                "Più fixture API-Football risultano ugualmente compatibili. "
                "Associazione ambigua: nessun dato è stato associato."
            )
        return ranked[0][1]

    def _optional(self, endpoint: str, params: dict) -> tuple[list, str | None]:
        """Fetch an optional dossier section without hiding the provider failure reason."""
        try:
            payload = self._get(endpoint, params)
            response = payload.get("response") or []
            if isinstance(response, dict):
                response = [response]
            if not isinstance(response, list):
                return [], f"API-Football [{endpoint}]: formato risposta non riconosciuto."
            return response, None
        except ApiFootballAccountSuspended:
            # Account suspension is global: let the dossier layer switch provider.
            raise
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else "sconosciuto"
            return [], f"API-Football [{endpoint}]: errore HTTP {status}."
        except httpx.TimeoutException:
            return [], f"API-Football [{endpoint}]: timeout del provider."
        except httpx.HTTPError as exc:
            return [], f"API-Football [{endpoint}]: errore di rete ({type(exc).__name__})."
        except ValueError as exc:
            # _get() includes API-Football's structured errors, but never its key.
            return [], str(exc)[:600]

    @staticmethod
    def _summarize_recent_fixtures(rows: list, team_id: int, before: datetime | None = None) -> dict:
        """Summarize only completed fixtures for one team, newest first."""
        completed = []
        finished_statuses = {"FT", "AET", "PEN"}
        for item in rows:
            fixture = item.get("fixture") or {}
            status = (fixture.get("status") or {}).get("short")
            if status not in finished_statuses:
                continue
            raw_date = fixture.get("date")
            if not raw_date:
                continue
            try:
                played_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if before is not None and played_at >= before:
                continue
            teams = item.get("teams") or {}
            goals = item.get("goals") or {}
            home, away = teams.get("home") or {}, teams.get("away") or {}
            home_goals, away_goals = goals.get("home"), goals.get("away")
            if home_goals is None or away_goals is None:
                continue
            is_home = str(home.get("id")) == str(team_id)
            is_away = str(away.get("id")) == str(team_id)
            if not (is_home or is_away):
                continue
            scored, conceded = (home_goals, away_goals) if is_home else (away_goals, home_goals)
            if scored > conceded:
                result = "W"
            elif scored == conceded:
                result = "D"
            else:
                result = "L"
            completed.append({
                "date": played_at.isoformat(),
                "opponent": (away if is_home else home).get("name"),
                "venue": "Casa" if is_home else "Trasferta",
                "result": result,
                "goals_for": int(scored),
                "goals_against": int(conceded),
            })
        completed.sort(key=lambda row: row["date"], reverse=True)

        def summarize(sample: list) -> dict:
            count = len(sample)
            if not count:
                return {
                    "played": 0, "wins": 0, "draws": 0, "losses": 0,
                    "points": 0, "goals_for": 0, "goals_against": 0,
                    "avg_goals_for": None, "avg_goals_against": None,
                    "over_15_pct": None, "over_25_pct": None, "over_35_pct": None,
                    "btts_pct": None, "clean_sheet_pct": None, "form": "",
                }
            total_for = sum(row["goals_for"] for row in sample)
            total_against = sum(row["goals_against"] for row in sample)
            return {
                "played": count,
                "wins": sum(row["result"] == "W" for row in sample),
                "draws": sum(row["result"] == "D" for row in sample),
                "losses": sum(row["result"] == "L" for row in sample),
                "points": sum(3 if row["result"] == "W" else 1 if row["result"] == "D" else 0 for row in sample),
                "goals_for": total_for,
                "goals_against": total_against,
                "avg_goals_for": round(total_for / count, 2),
                "avg_goals_against": round(total_against / count, 2),
                "over_15_pct": round(sum(row["goals_for"] + row["goals_against"] >= 2 for row in sample) / count * 100, 1),
                "over_25_pct": round(sum(row["goals_for"] + row["goals_against"] >= 3 for row in sample) / count * 100, 1),
                "over_35_pct": round(sum(row["goals_for"] + row["goals_against"] >= 4 for row in sample) / count * 100, 1),
                "btts_pct": round(sum(row["goals_for"] > 0 and row["goals_against"] > 0 for row in sample) / count * 100, 1),
                "clean_sheet_pct": round(sum(row["goals_against"] == 0 for row in sample) / count * 100, 1),
                "form": "".join(row["result"] for row in reversed(sample)),
            }

        return {
            "last_5": summarize(completed[:5]),
            "last_10": summarize(completed[:10]),
            "matches": completed[:10],
            "available": bool(completed),
        }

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

        kickoff = match.get("kickoff")
        if isinstance(kickoff, str):
            kickoff = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
        if kickoff and kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)
        recent_form = {}
        recent_form_errors = []
        for side, team in (("home", home), ("away", away)):
            if not team.get("id"):
                recent_form[side] = {"available": False, "last_5": {}, "last_10": {}, "matches": []}
                recent_form_errors.append(f"Forma recente {side}: identificativo squadra non disponibile.")
                continue
            params = {"team": team["id"], "last": 20}
            if season:
                params["season"] = season
            rows, error = self._optional("fixtures", params)
            recent_form[side] = self._summarize_recent_fixtures(rows, team["id"], kickoff)
            if error:
                recent_form_errors.append(f"Forma recente {side}: {error}")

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
            team_id = team.get("id")
            side = (
                "home" if team_id is not None and str(team_id) == str(home.get("id"))
                else "away" if team_id is not None and str(team_id) == str(away.get("id"))
                else None
            )
            # The dossier contract and frontend are keyed by home/away, never
            # by provider-specific numeric IDs. Ignore unrelated/ambiguous teams.
            if side is None:
                continue
            starters = [
                {"number": p.get("number"), "name": (p.get("player") or {}).get("name"),
                 "position": (p.get("player") or {}).get("pos")}
                for p in (item.get("startXI") or [])
            ]
            lineup_by_team[side] = {
                "team": team.get("name"),
                "formation": item.get("formation"),
                "coach": (item.get("coach") or {}).get("name"),
                # API-Football's fixtures/lineups endpoint contains published XIs.
                # Mark confirmation only when an actual starting XI is present.
                "confirmed": len(starters) == 11,
                "startXI": starters,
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

        starter_counts = [len((team_data or {}).get("startXI") or []) for team_data in lineup_by_team.values()]
        complete_lineups = len(lineup_by_team) == 2 and len(starter_counts) == 2 and all(count == 11 for count in starter_counts)
        has_any_starters = any(count > 0 for count in starter_counts)
        lineup_status = (
            "available" if complete_lineups
            else "partial" if has_any_starters
            else "unavailable" if lineups_error
            else "not_returned"
        )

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
                "status": lineup_status,
                "teams": lineup_by_team,
                "note": "API-Football restituisce le formazioni quando pubblicate; non sono probabili formazioni generate.",
            },
            "injuries": {
                "items": unavailable,
                "count": len(unavailable),
                "status": "reported" if unavailable else "unavailable" if injuries_error else "no_records_returned",
                "note": (
                    "Il provider ha restituito segnalazioni." if unavailable
                    else "La richiesta è riuscita ma il provider non ha restituito segnalazioni: non è una conferma che la rosa sia completa."
                    if not injuries_error
                    else "Informazioni sugli indisponibili non recuperabili."
                ),
            },
            "head_to_head": recent_h2h,
            "standings": standings_rows,
            "team_statistics": team_stats,
            "recent_form": recent_form,
            "coverage": {
                "lineups": has_any_starters,
                "head_to_head": bool(recent_h2h),
                "standings": bool(standings_rows),
                "team_statistics": bool(team_stats.get("home")) and bool(team_stats.get("away")),
                "recent_form": bool(recent_form.get("home", {}).get("available")) and bool(recent_form.get("away", {}).get("available")),
                "injuries": bool(unavailable),
                "xg": False,
                "warnings": [x for x in [lineups_error, injuries_error, h2h_error, standings_error, *stats_errors, *recent_form_errors] if x],
            },
            "source": "API-Football",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "notice": "Disponibilità e copertura variano per competizione e partita. I campi assenti non sono stimati.",
        }
