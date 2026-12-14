"""Optional free-tier PitchAPI enrichment for pre-match lineups and recent xG.

PitchAPI's documented free plan includes all competitions/endpoints, lineups,
and shot-level expected goals. The API key is optional and must remain server-side.
No undocumented endpoints or scraping are used.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import math
from typing import Any

import httpx

from app.collectors.dossier_fallback import _team_key


class PitchAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class PitchAPIProvider:
    BASE_URL = "https://api.pitchapi.dev/v1"
    KICKOFF_TOLERANCE_SECONDS = 15 * 60
    RECENT_MATCH_LIMIT = 5

    def __init__(self, api_key: str, *, client_factory=httpx.Client):
        if not api_key or not api_key.strip():
            raise ValueError("PitchAPI key is required.")
        self.api_key = api_key.strip()
        self.client_factory = client_factory

    @staticmethod
    def _as_datetime(value: Any) -> datetime | None:
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed

    @staticmethod
    def _team_id(team: dict | None) -> str | None:
        value = (team or {}).get("id")
        return str(value) if value is not None else None

    def _get(self, client: httpx.Client, path: str, params: dict | None = None) -> dict:
        response = client.get(f"{self.BASE_URL}{path}", params=params or {})
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            payload = {}
            try:
                payload = response.json()
            except ValueError:
                pass
            error = payload.get("error") if isinstance(payload, dict) else {}
            raise PitchAPIError(
                str((error or {}).get("message") or f"PitchAPI HTTP {response.status_code}"),
                status_code=response.status_code,
                code=(error or {}).get("code"),
            ) from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise PitchAPIError("PitchAPI ha restituito JSON non valido.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            error = payload.get("error") if isinstance(payload, dict) else {}
            raise PitchAPIError(
                str((error or {}).get("message") or "Formato risposta PitchAPI non riconosciuto."),
                code=(error or {}).get("code"),
            )
        return payload

    def _find_fixture(self, client: httpx.Client, match: dict) -> dict:
        kickoff = self._as_datetime(match.get("kickoff"))
        if kickoff is None:
            raise PitchAPIError("La partita non ha un orario valido per la ricerca PitchAPI.")
        target_home = _team_key(match.get("home_team"))
        target_away = _team_key(match.get("away_team"))
        utc_day = kickoff.astimezone(timezone.utc).date()
        candidates = []
        warnings = []

        # PitchAPI's date endpoint uses UTC, so inspect adjacent UTC dates too.
        for offset in (-1, 0, 1):
            day = (utc_day + timedelta(days=offset)).isoformat()
            try:
                payload = self._get(client, f"/date/{day}", {"status": "all"})
            except PitchAPIError as exc:
                warnings.append(str(exc))
                if exc.status_code in {401, 403, 429}:
                    raise
                continue
            for item in payload["data"].get("matches") or []:
                home = item.get("home_team") or {}
                away = item.get("away_team") or {}
                if _team_key(home.get("name")) != target_home or _team_key(away.get("name")) != target_away:
                    continue
                league_name = str((item.get("league") or {}).get("name") or "")
                expected_competition = str(match.get("competition") or "")
                if league_name and expected_competition:
                    league_key = _team_key(league_name)
                    competition_key = _team_key(expected_competition)
                    competition_aliases = {
                        "sa": "seriea", "pl": "premierleague", "bl1": "bundesliga",
                        "pd": "laliga", "fl1": "ligue1",
                    }
                    competition_key = competition_aliases.get(competition_key, competition_key)
                    # Allow harmless country/league prefixes while still rejecting
                    # a different competition for the same pair of teams.
                    if league_key != competition_key and league_key not in competition_key and competition_key not in league_key:
                        continue
                candidate_time = self._as_datetime(item.get("time_utc"))
                if candidate_time is None:
                    continue
                difference = abs((candidate_time - kickoff).total_seconds())
                if difference <= self.KICKOFF_TOLERANCE_SECONDS:
                    candidates.append((difference, item))

        candidates.sort(key=lambda pair: pair[0])
        if not candidates:
            detail = "; ".join(warnings[:2])
            suffix = f" Dettaglio: {detail}" if detail else ""
            raise PitchAPIError(
                f"PitchAPI non ha trovato una fixture univoca per {match.get('home_team')}–{match.get('away_team')} "
                f"entro 15 minuti dall'orario previsto.{suffix}"
            )
        if len(candidates) > 1 and abs(candidates[1][0] - candidates[0][0]) < 60:
            raise PitchAPIError("PitchAPI ha restituito più fixture compatibili: associazione ambigua.")
        return candidates[0][1]

    @staticmethod
    def _map_lineup_side(team: dict, side: dict) -> dict:
        return {
            "team": (team or {}).get("name"),
            "formation": side.get("formation"),
            "coach": (side.get("coach") or {}).get("name"),
            "confirmed": bool(side.get("confirmed")),
            "lineup_type": side.get("lineup_type"),
            "startXI": [
                {"number": player.get("shirt_number"), "name": player.get("name"),
                 "position": player.get("position_id"), "pitch_x": player.get("pitch_x"),
                 "pitch_y": player.get("pitch_y"), "captain": player.get("is_captain")}
                for player in side.get("starters") or []
            ],
            "substitutes": [
                {"number": player.get("shirt_number"), "name": player.get("name"),
                 "position": player.get("position_id")}
                for player in side.get("subs") or []
            ],
        }

    def _fetch_shots(self, client: httpx.Client, match_id: str) -> dict | None:
        try:
            return self._get(client, f"/matches/{match_id}/shots")["data"]
        except PitchAPIError as exc:
            if exc.status_code == 401:
                raise
            return None

    @staticmethod
    def _flatten_shots(payload: dict | None) -> list[dict]:
        if not payload:
            return []
        shots = []
        for period in payload.get("periods") or []:
            shots.extend(period.get("shots") or [])
        return shots

    @staticmethod
    def _season_summary(matches: list[dict], home: dict, away: dict, kickoff: datetime) -> dict:
        """Build transparent current-season form, splits, table and H2H from played results."""
        home_id, away_id = PitchAPIProvider._team_id(home), PitchAPIProvider._team_id(away)
        if not home_id or not away_id:
            return {}
        by_team: dict[str, list[dict]] = {home_id: [], away_id: []}
        table: dict[str, dict] = {}
        h2h = []
        normalized = []
        for item in matches:
            h, a = item.get('home_team') or {}, item.get('away_team') or {}
            hid, aid = PitchAPIProvider._team_id(h), PitchAPIProvider._team_id(a)
            played_at = PitchAPIProvider._as_datetime(item.get('time_utc') or item.get('date'))
            try:
                hg, ag = int(item.get('score_home')), int(item.get('score_away'))
            except (TypeError, ValueError):
                continue
            if not hid or not aid or played_at is None or played_at >= kickoff:
                continue
            if hg < 0 or ag < 0:
                continue
            normalized.append((played_at, item, hid, aid, hg, ag, h, a))
        normalized.sort(key=lambda row: row[0], reverse=True)
        for played_at, item, hid, aid, hg, ag, h, a in normalized:
            for team_id, team, opponent, gf, ga, venue in (
                (hid, h, a, hg, ag, 'Casa'), (aid, a, h, ag, hg, 'Trasferta'),
            ):
                if team_id not in by_team:
                    by_team[team_id] = []
                result = 'W' if gf > ga else 'D' if gf == ga else 'L'
                by_team[team_id].append({
                    'date': played_at.date().isoformat(), 'opponent': opponent.get('name'),
                    'venue': venue, 'goals_for': gf, 'goals_against': ga, 'result': result,
                })
                row = table.setdefault(team_id, {
                    'team': team.get('name'), 'team_id': team_id, 'played': 0, 'won': 0,
                    'drawn': 0, 'lost': 0, 'goals_for': 0, 'goals_against': 0,
                    'goal_difference': 0, 'points': 0, '_form': [],
                })
                row['played'] += 1
                row['goals_for'] += gf
                row['goals_against'] += ga
                row['won'] += int(result == 'W')
                row['drawn'] += int(result == 'D')
                row['lost'] += int(result == 'L')
                row['points'] += 3 if result == 'W' else 1 if result == 'D' else 0
                row['_form'].append(result)
            if {hid, aid} == {home_id, away_id}:
                h2h.append({
                    'date': played_at.date().isoformat(), 'home': h.get('name'), 'away': a.get('name'),
                    'home_goals': hg, 'away_goals': ag,
                })

        def summarize(rows: list[dict]) -> dict:
            count = len(rows)
            wins = sum(row['result'] == 'W' for row in rows)
            draws = sum(row['result'] == 'D' for row in rows)
            losses = sum(row['result'] == 'L' for row in rows)
            gf = sum(row['goals_for'] for row in rows)
            ga = sum(row['goals_against'] for row in rows)
            totals = [row['goals_for'] + row['goals_against'] for row in rows]
            pct = lambda n: round(n / count * 100, 1) if count else None
            return {
                'played': count, 'wins': wins, 'draws': draws, 'losses': losses,
                'points': wins * 3 + draws, 'goals_for': gf, 'goals_against': ga,
                'avg_goals_for': round(gf / count, 2) if count else None,
                'avg_goals_against': round(ga / count, 2) if count else None,
                'form': ''.join(row['result'] for row in reversed(rows)),
                'over_15_pct': pct(sum(value >= 2 for value in totals)),
                'over_25_pct': pct(sum(value >= 3 for value in totals)),
                'over_35_pct': pct(sum(value >= 4 for value in totals)),
                'btts_pct': pct(sum(row['goals_for'] > 0 and row['goals_against'] > 0 for row in rows)),
                'clean_sheet_pct': pct(sum(row['goals_against'] == 0 for row in rows)),
            }

        def team_stats(team_id: str) -> dict:
            rows = by_team.get(team_id, [])
            home_rows = [row for row in rows if row['venue'] == 'Casa']
            away_rows = [row for row in rows if row['venue'] == 'Trasferta']
            def counts(sample: list[dict], key: str) -> int:
                return sum(row['result'] == key for row in sample)
            def goals(sample: list[dict], key: str) -> int:
                return sum(row['goals_for' if key == 'for' else 'goals_against'] for row in sample)
            def avg(sample: list[dict], key: str) -> float | None:
                return round(goals(sample, key) / len(sample), 2) if sample else None
            return {
                'fixtures': {
                    'played': {'total': len(rows), 'home': len(home_rows), 'away': len(away_rows)},
                    'wins': {'total': counts(rows, 'W'), 'home': counts(home_rows, 'W'), 'away': counts(away_rows, 'W')},
                    'draws': {'total': counts(rows, 'D'), 'home': counts(home_rows, 'D'), 'away': counts(away_rows, 'D')},
                    'loses': {'total': counts(rows, 'L'), 'home': counts(home_rows, 'L'), 'away': counts(away_rows, 'L')},
                },
                'goals': {
                    'for': {'total': {'total': goals(rows, 'for')}, 'average': {'total': avg(rows, 'for'), 'home': avg(home_rows, 'for'), 'away': avg(away_rows, 'for')}},
                    'against': {'total': {'total': goals(rows, 'against')}, 'average': {'total': avg(rows, 'against'), 'home': avg(home_rows, 'against'), 'away': avg(away_rows, 'against')}},
                },
                'clean_sheet': {'total': sum(row['goals_against'] == 0 for row in rows)},
                'failed_to_score': {'total': sum(row['goals_for'] == 0 for row in rows)},
                'form': ''.join(row['result'] for row in reversed(rows[:5])),
            }

        standings = []
        for row in table.values():
            item = {key: value for key, value in row.items() if key != '_form'}
            item['form'] = ''.join(reversed(row['_form'][:5]))
            item['goal_difference'] = row['goals_for'] - row['goals_against']
            standings.append(item)
        standings.sort(key=lambda row: (-row['points'], -row['goal_difference'], -row['goals_for'], str(row['team'] or '')))
        for rank, row in enumerate(standings, start=1):
            row['rank'] = rank
        form = {}
        for side, team_id in (('home', home_id), ('away', away_id)):
            rows = by_team.get(team_id, [])
            form[side] = {
                'available': bool(rows), 'matches': rows[:10],
                'last_5': summarize(rows[:5]), 'last_10': summarize(rows[:10]),
            }
        h2h.sort(key=lambda row: row['date'], reverse=True)
        return {
            'team_statistics': {'home': team_stats(home_id), 'away': team_stats(away_id)},
            'recent_form': form, 'standings': standings, 'head_to_head': h2h[:10],
            'standings_methodology': 'Classifica ricostruita dai risultati disponibili della stagione corrente; ordinamento per punti, differenza reti e gol fatti. Non applica eventuali criteri ufficiali di spareggio.',
            'source': 'PitchAPI · risultati della stagione corrente e della stessa competizione',
        }
    def _recent_xg(self, client: httpx.Client, fixture: dict, kickoff: datetime) -> dict:
        league_id = (fixture.get("league") or {}).get("id")
        home = fixture.get("home_team") or {}
        away = fixture.get("away_team") or {}
        home_id, away_id = self._team_id(home), self._team_id(away)
        if not league_id or not home_id or not away_id:
            return {"source": "PitchAPI", "status": "unavailable", "teams": {},
                    "note": "ID della competizione o delle squadre non disponibile."}

        try:
            payload = self._get(client, f"/leagues/{league_id}/matches", {"status": "played"})
        except PitchAPIError as exc:
            return {"source": "PitchAPI", "status": "unavailable", "teams": {},
                    "note": f"Archivio partite PitchAPI non disponibile: {exc}"}

        all_matches = payload["data"].get("matches") or []
        season_data = self._season_summary(all_matches, home, away, kickoff)
        selected = {}
        for side, team_id in (("home", home_id), ("away", away_id)):
            rows = []
            for item in all_matches:
                item_home = item.get("home_team") or {}
                item_away = item.get("away_team") or {}
                if team_id not in {self._team_id(item_home), self._team_id(item_away)}:
                    continue
                played_at = self._as_datetime(item.get("time_utc") or item.get("date"))
                if played_at is None or played_at >= kickoff:
                    continue
                if item.get("score_home") is None or item.get("score_away") is None:
                    continue
                rows.append((played_at, item))
            rows.sort(key=lambda pair: pair[0], reverse=True)
            selected[side] = [item for _, item in rows[:self.RECENT_MATCH_LIMIT]]

        unique_matches = {}
        for rows in selected.values():
            for item in rows:
                if item.get("id"):
                    unique_matches[str(item["id"])] = item

        shot_payloads = {}
        if unique_matches:
            with ThreadPoolExecutor(max_workers=5) as executor:
                futures = {
                    executor.submit(self._fetch_shots, client, match_id): match_id
                    for match_id in unique_matches
                }
                for future in as_completed(futures):
                    match_id = futures[future]
                    try:
                        shot_payloads[match_id] = future.result()
                    except PitchAPIError as exc:
                        if exc.status_code in {401, 403, 429}:
                            raise
                        shot_payloads[match_id] = None

        team_results = {}
        for side, team_id in (("home", home_id), ("away", away_id)):
            rows = []
            for item in selected[side]:
                match_id = str(item.get("id") or "")
                shots = self._flatten_shots(shot_payloads.get(match_id))
                if not shots:
                    continue
                fixture_home_id = self._team_id(item.get("home_team"))
                fixture_away_id = self._team_id(item.get("away_team"))
                valid_shots = []
                complete_xg = True
                for shot in shots:
                    raw_xg = shot.get("expected_goals")
                    shot_team_id = str(shot.get("team_id") or "")
                    try:
                        shot_xg = float(raw_xg)
                    except (TypeError, ValueError):
                        complete_xg = False
                        break
                    if (not math.isfinite(shot_xg) or not 0 <= shot_xg <= 1
                            or shot_team_id not in {fixture_home_id, fixture_away_id}):
                        complete_xg = False
                        break
                    valid_shots.append((shot_team_id, shot_xg))
                # Never turn missing or malformed shot-level xG into a false zero.
                if not complete_xg or not valid_shots:
                    continue
                xg_for = sum(value for shot_team_id, value in valid_shots if shot_team_id == team_id)
                xg_against = sum(value for shot_team_id, value in valid_shots if shot_team_id != team_id)
                opponent_name = ((item.get("away_team") if str((item.get("home_team") or {}).get("id")) == team_id
                                  else item.get("home_team")) or {}).get("name")
                rows.append({
                    "date": item.get("time_utc") or item.get("date"),
                    "opponent": opponent_name,
                    "venue": "Casa" if str((item.get("home_team") or {}).get("id")) == team_id else "Trasferta",
                    "xg_for": round(xg_for, 3),
                    "xg_against": round(xg_against, 3),
                })
            count = len(rows)
            team_results[side] = {
                "team": (home if side == "home" else away).get("name"),
                "matches_available": count,
                "sample_requested": self.RECENT_MATCH_LIMIT,
                "avg_xg_for": round(sum(row["xg_for"] for row in rows) / count, 3) if count else None,
                "avg_xg_against": round(sum(row["xg_against"] for row in rows) / count, 3) if count else None,
                "matches": rows,
            }

        available = bool(team_results["home"]["matches_available"] and team_results["away"]["matches_available"])
        return {
            "source": "PitchAPI",
            "status": "available" if available else "partial" if any(
                team_results[side]["matches_available"] for side in ("home", "away")
            ) else "unavailable",
            "teams": team_results,
            "note": "Medie xG/xGA calcolate dai tiri delle ultime partite concluse disponibili. Il campione effettivo è indicato per squadra; non è una previsione del match.",
            "season_data": season_data,
        }

    def get_dossier(self, match: dict) -> dict:
        kickoff = self._as_datetime(match.get("kickoff"))
        if kickoff is None:
            raise PitchAPIError("Orario partita non valido.")
        with self.client_factory(
            timeout=httpx.Timeout(4.0, connect=2.0),
            follow_redirects=True,
            headers={"X-API-KEY": self.api_key, "Accept": "application/json"},
        ) as client:
            fixture = self._find_fixture(client, match)
            match_id = str(fixture.get("id") or "")
            if not match_id:
                raise PitchAPIError("PitchAPI non ha restituito un identificativo partita.")

            lineup_payload = None
            lineup_warning = None
            try:
                lineup_payload = self._get(client, f"/matches/{match_id}/lineups")["data"]
            except PitchAPIError as exc:
                if exc.status_code in {401, 403, 429}:
                    raise
                lineup_warning = str(exc)

            lineups = {"status": "unavailable", "teams": {}, "note": lineup_warning or "PitchAPI non ha ancora pubblicato le formazioni."}
            if lineup_payload:
                home_side = lineup_payload.get("home") or {}
                away_side = lineup_payload.get("away") or {}
                home_team = lineup_payload.get("home_team") or {}
                away_team = lineup_payload.get("away_team") or {}
                mapped = {
                    "home": self._map_lineup_side(home_team, home_side),
                    "away": self._map_lineup_side(away_team, away_side),
                }
                available_sides = sum(bool(mapped[side]["startXI"]) for side in ("home", "away"))
                if available_sides:
                    confirmed_sides = sum(bool(mapped[side]["confirmed"]) for side in ("home", "away") if mapped[side]["startXI"])
                    status = ("available" if available_sides == 2 and confirmed_sides == 2
                              else "predicted" if available_sides == 2 and confirmed_sides == 0
                              else "mixed" if available_sides == 2
                              else "partial")
                    lineups = {
                        "status": status, "teams": mapped,
                        "note": "Fonte PitchAPI. Ogni squadra riporta il flag confirmed: false indica formazione prevista, true indica formazione confermata.",
                    }

            xg_data = self._recent_xg(client, fixture, kickoff)
            return {
                "provider": "PitchAPI",
                "match_id": match_id,
                "lineups": lineups,
                "xg_data": xg_data,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
