from datetime import datetime, timezone

from app.collectors.api_football_provider import ApiFootballProvider


def test_team_name_aliases_normalize_common_italian_club_names():
    assert ApiFootballProvider._norm("Internazionale Milano") == "inter"
    assert ApiFootballProvider._norm("Inter") == "inter"
    assert ApiFootballProvider._norm("Juventus FC") == "juventus"
    assert ApiFootballProvider._norm("AC Milan") == "milan"


def test_optional_normalizes_object_response_to_single_item(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: {"response": {"team": {"name": "Roma"}}})

    rows, error = provider._optional("teams/statistics", {"team": 1})

    assert rows == [{"team": {"name": "Roma"}}]
    assert error is None


def test_find_fixture_requires_exact_home_away_pair(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    kickoff = datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)
    payload = {
        "response": [{
            "fixture": {"id": 123, "date": "2026-12-12T20:00:00+01:00"},
            "teams": {"home": {"name": "Inter"}, "away": {"name": "Juventus"}},
        }, {
            "fixture": {"id": 456, "date": "2026-12-12T21:00:00+01:00"},
            "teams": {"home": {"name": "Juventus"}, "away": {"name": "Inter"}},
        }]
    }
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: payload)

    found = provider._find_fixture({
        "kickoff": kickoff,
        "home_team": "Internazionale Milano",
        "away_team": "Juventus FC",
    })

    assert found["fixture"]["id"] == 123


def test_find_fixture_does_not_guess_reversed_teams(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: {
        "response": [{
            "fixture": {"id": 456, "date": "2026-12-12T20:00:00+01:00"},
            "teams": {"home": {"name": "Juventus"}, "away": {"name": "Inter"}},
        }]
    })

    try:
        provider._find_fixture({
            "kickoff": datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc),
            "home_team": "Inter",
            "away_team": "Juventus",
        })
    except LookupError as exc:
        assert "squadre nello stesso ordine" in str(exc)
    else:
        raise AssertionError("A reversed fixture must not be matched")


def test_recent_form_uses_only_completed_matches_before_selected_fixture():
    provider = ApiFootballProvider("not-a-real-key")
    rows = [
        {"fixture": {"date": "2026-12-10T18:00:00+00:00", "status": {"short": "FT"}},
         "teams": {"home": {"id": 1, "name": "Roma"}, "away": {"id": 2, "name": "Milan"}},
         "goals": {"home": 2, "away": 1}},
        {"fixture": {"date": "2026-12-08T18:00:00+00:00", "status": {"short": "FT"}},
         "teams": {"home": {"id": 3, "name": "Inter"}, "away": {"id": 1, "name": "Roma"}},
         "goals": {"home": 0, "away": 0}},
        {"fixture": {"date": "2026-12-12T18:00:00+00:00", "status": {"short": "NS"}},
         "teams": {"home": {"id": 1, "name": "Roma"}, "away": {"id": 4, "name": "Lazio"}},
         "goals": {"home": None, "away": None}},
    ]

    result = provider._summarize_recent_fixtures(
        rows, 1, datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    )

    assert result["available"] is True
    assert result["last_5"]["played"] == 2
    assert result["last_5"]["wins"] == 1
    assert result["last_5"]["draws"] == 1
    assert result["last_5"]["points"] == 4
    assert result["last_5"]["form"] == "DW"  # oldest to newest, conventional form order
    assert result["last_5"]["btts_pct"] == 50.0
    assert len(result["matches"]) == 2


def test_recent_form_returns_unavailable_without_completed_results():
    provider = ApiFootballProvider("not-a-real-key")
    result = provider._summarize_recent_fixtures([], 1)
    assert result["available"] is False
    assert result["last_10"]["played"] == 0
    assert result["last_10"]["over_25_pct"] is None


def test_find_fixture_rejects_team_match_with_wrong_kickoff(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: {
        "response": [{
            "fixture": {"id": 789, "date": "2026-12-12T20:30:00+01:00"},
            "teams": {"home": {"name": "Inter"}, "away": {"name": "Juventus"}},
        }]
    })

    try:
        provider._find_fixture({
            "kickoff": datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc),
            "home_team": "Inter",
            "away_team": "Juventus",
        })
    except LookupError as exc:
        assert "orario non coincide" in str(exc)
    else:
        raise AssertionError("A fixture with a kickoff difference above 15 minutes must be rejected")


def test_find_fixture_respects_selected_competition(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    kickoff = datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)
    payload = {"response": [
        {
            "fixture": {"id": 900, "date": "2026-12-12T19:00:00+00:00"},
            "teams": {"home": {"name": "Inter"}, "away": {"name": "Juventus"}},
            "league": {"name": "UEFA Champions League"},
        },
        {
            "fixture": {"id": 901, "date": "2026-12-12T19:00:00+00:00"},
            "teams": {"home": {"name": "Inter"}, "away": {"name": "Juventus"}},
            "league": {"name": "Serie A"},
        },
    ]}
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: payload)

    found = provider._find_fixture({
        "kickoff": kickoff,
        "home_team": "Inter",
        "away_team": "Juventus",
        "competition": "Serie A",
    })

    assert found["fixture"]["id"] == 901



def test_team_name_aliases_match_football_data_names_to_api_football_names():
    assert ApiFootballProvider._norm("Parma Calcio 1913") == ApiFootballProvider._norm("Parma")
    assert ApiFootballProvider._norm("ACF Fiorentina") == ApiFootballProvider._norm("Fiorentina")


def test_find_fixture_matches_parma_fiorentina_with_calendar_provider_names(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    kickoff = datetime(2026, 12, 13, 16, 0, tzinfo=timezone.utc)
    payload = {
        "response": [{
            "fixture": {"id": 5584931, "date": "2026-12-13T17:00:00+01:00"},
            "teams": {
                "home": {"id":  101, "name": "Parma"},
                "away": {"id": 102, "name": "Fiorentina"},
            },
            "league": {"name": "Serie A"},
        }]
    }
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: payload)

    found = provider._find_fixture({
        "kickoff": kickoff,
        "home_team": "Parma Calcio 1913",
        "away_team": "ACF Fiorentina",
        "competition": "Serie A",
    })

    assert found["fixture"]["id"] == 5584931



def test_api_football_errors_preserve_endpoint_and_provider_reason(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"errors": {"plan": "Free plans do not have access to this season."}}

    monkeypatch.setattr("app.collectors.api_football_provider.httpx.get", lambda *args, **kwargs: Response())

    try:
        provider._get("fixtures", {"date": "2026-12-13", "timezone": "Europe/Rome"})
    except ValueError as exc:
        message = str(exc)
        assert "fixtures" in message
        assert "date=2026-12-13" in message
        assert "Free plans do not have access to this season." in message
    else:
        raise AssertionError("Provider errors must be surfaced with their diagnostic")


def test_api_football_error_diagnostic_does_not_expose_api_key(monkeypatch):
    secret = "top-secret-test-key"
    provider = ApiFootballProvider(secret)

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"errors": {"token": "Invalid token"}}

    monkeypatch.setattr("app.collectors.api_football_provider.httpx.get", lambda *args, **kwargs: Response())

    try:
        provider._get("fixtures", {"date": "2026-12-13"})
    except ValueError as exc:
        assert secret not in str(exc)
        assert "chiave configurata" in str(exc)
    else:
        raise AssertionError("Provider errors must be surfaced")


def test_optional_preserves_structured_api_football_error(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")

    def rejected(endpoint, params):
        raise ValueError(
            f"API-Football [{endpoint}] ha rifiutato la richiesta "
            "(fixture=123): Free plans do not have access to this season."
        )

    monkeypatch.setattr(provider, "_get", rejected)

    rows, error = provider._optional("fixtures/lineups", {"fixture": 123})

    assert rows == []
    assert error is not None
    assert "fixtures/lineups" in error
    assert "Free plans do not have access to this season." in error


def test_optional_reports_http_status_and_endpoint(monkeypatch):
    import httpx

    provider = ApiFootballProvider("not-a-real-key")
    request = httpx.Request("GET", "https://example.test/fixtures/lineups")
    response = httpx.Response(403, request=request)

    def rejected(endpoint, params):
        raise httpx.HTTPStatusError("forbidden", request=request, response=response)

    monkeypatch.setattr(provider, "_get", rejected)

    rows, error = provider._optional("fixtures/lineups", {"fixture": 123})

    assert rows == []
    assert error == "API-Football [fixtures/lineups]: errore HTTP 403."


def test_suspended_account_opens_circuit_and_prevents_repeated_provider_calls(monkeypatch):
    from app.collectors.api_football_provider import ApiFootballAccountSuspended

    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(ApiFootballProvider, "_suspended_until", 0.0)
    monkeypatch.setattr(ApiFootballProvider, "_suspension_message", "Account API-Football sospeso.")
    calls = {"count": 0}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"errors": {"access": "Your account is suspended, check on https://dashboard.api-football.com."}}

    def request(*args, **kwargs):
        calls["count"] += 1
        return Response()

    monkeypatch.setattr("app.collectors.api_football_provider.httpx.get", request)

    try:
        provider._get("fixtures", {"date": "2026-12-13"})
    except ApiFootballAccountSuspended as exc:
        assert "sospeso" in str(exc).lower()
    else:
        raise AssertionError("A suspended API-Football account must raise a dedicated exception")

    try:
        ApiFootballProvider("not-a-real-key")._get("fixtures/lineups", {"fixture": 123})
    except ApiFootballAccountSuspended:
        pass
    else:
        raise AssertionError("The suspension circuit must block subsequent endpoint calls")

    assert calls["count"] == 1


def test_optional_propagates_account_suspension_to_dossier_fallback(monkeypatch):
    from app.collectors.api_football_provider import ApiFootballAccountSuspended

    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(
        provider, "_get",
        lambda endpoint, params: (_ for _ in ()).throw(ApiFootballAccountSuspended("account sospeso")),
    )
    try:
        provider._optional("fixtures/lineups", {"fixture": 123})
    except ApiFootballAccountSuspended as exc:
        assert "sospeso" in str(exc)
    else:
        raise AssertionError("Account suspension must not be swallowed as an optional-section warning")


def test_suspension_state_reports_open_circuit(monkeypatch):
    from time import monotonic

    monkeypatch.setattr(ApiFootballProvider, "_suspended_until", monotonic() + 60)
    monkeypatch.setattr(ApiFootballProvider, "_suspension_message", "Account sospeso")
    active, message = ApiFootballProvider.suspension_state()
    assert active is True
    assert message == "Account sospeso"


def test_api_football_invalid_application_key_is_classified(monkeypatch):
    from app.collectors.api_football_provider import ApiFootballInvalidKey

    provider = ApiFootballProvider("not-a-real-key")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"errors": {"token": "Error/Missing application key."}, "response": []}

    monkeypatch.setattr("app.collectors.api_football_provider.httpx.get", lambda *args, **kwargs: Response())
    try:
        provider.validate_credentials()
    except ApiFootballInvalidKey as exc:
        assert "API_FOOTBALL_KEY" in str(exc)
        assert "RapidAPI" in str(exc)
    else:
        raise AssertionError("Invalid API-Football application keys must fail the no-quota preflight")


def test_api_football_valid_status_preflight(monkeypatch):
    provider = ApiFootballProvider("valid-test-key")
    monkeypatch.setattr(
        provider, "_get",
        lambda endpoint, params: {"response": {"account": {"email": "test@example.com"}, "requests": {}}},
    )
    provider.validate_credentials()



def test_find_fixture_queries_adjacent_local_dates_for_timezone_boundary(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    kickoff = datetime(2026, 12, 13, 23, 30, tzinfo=timezone.utc)
    calls = []

    def get(endpoint, params):
        calls.append((endpoint, params))
        return {"response": [{
            "fixture": {"id": 789, "date": "2026-12-14T00:30:00+01:00"},
            "teams": {"home": {"name": "Bologna FC 1909"}, "away": {"name": "Como 1907"}},
            "league": {"name": "Serie A"},
        }]}

    monkeypatch.setattr(provider, "_get", get)
    found = provider._find_fixture({
        "kickoff": kickoff, "home_team": "Bologna", "away_team": "Como",
        "competition": "Serie A",
    })

    assert found["fixture"]["id"] == 789
    assert calls[0][1]["from"] == "2026-12-13"
    assert calls[0][1]["to"] == "2026-12-15"
    assert "date" not in calls[0][1]


def test_team_name_aliases_cover_common_calendar_provider_variants():
    assert ApiFootballProvider._norm("Bologna FC 1909") == ApiFootballProvider._norm("Bologna")
    assert ApiFootballProvider._norm("Como 1907") == ApiFootballProvider._norm("Como")
    assert ApiFootballProvider._norm("Atalanta BC") == ApiFootballProvider._norm("Atalanta")
    assert ApiFootballProvider._norm("Pisa Sporting Club") == ApiFootballProvider._norm("Pisa")


def test_find_fixture_explains_competition_mismatch_separately(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: {"response": [{
        "fixture": {"id": 789, "date": "2026-12-12T20:00:00+01:00"},
        "teams": {"home": {"name": "Inter"}, "away": {"name": "Juventus"}},
        "league": {"name": "UEFA Champions League"},
    }]})
    try:
        provider._find_fixture({
            "kickoff": datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc),
            "home_team": "Inter", "away_team": "Juventus", "competition": "Serie A",
        })
    except LookupError as exc:
        assert "competizione non coincide" in str(exc)
        assert "UEFA Champions League" in str(exc)
    else:
        raise AssertionError("A fixture from a different competition must not be accepted")



def test_lineup_coverage_requires_eleven_starters_for_both_teams(monkeypatch):
    """Team placeholders or partial XIs must never appear as confirmed lineups."""
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_find_fixture", lambda match: {
        "fixture": {"id": 123, "date": "2026-12-15T20:00:00+01:00", "status": {"long": "Not Started"}},
        "league": {"id": 135, "name": "Serie A", "season": 2026},
        "teams": {"home": {"id": 1, "name": "Roma"}, "away": {"id": 2, "name": "Milan"}},
    })
    def optional(endpoint, params):
        if endpoint == "fixtures/lineups":
            return [
                {"team": {"id": 1, "name": "Roma"}, "formation": "4-3-3",
                 "startXI": [{"player": {"name": f"Roma {i}", "pos": "D"}} for i in range(11)]},
                {"team": {"id": 2, "name": "Milan"}, "formation": "4-2-3-1",
                 "startXI": [{"player": {"name": f"Milan {i}", "pos": "D"}} for i in range(10)]},
            ], None
        if endpoint == "fixtures":
            return [], None
        return [], None
    monkeypatch.setattr(provider, "_optional", optional)
    result = provider.get_dossier({
        "kickoff": "2026-12-15T19:00:00+00:00",
        "home_team": "Roma", "away_team": "Milan", "competition": "Serie A",
    })
    assert result["lineups"]["status"] == "partial"
    assert result["coverage"]["lineups"] is True
    assert result["lineups"]["teams"]["home"]["confirmed"] is True
    assert result["lineups"]["teams"]["away"]["confirmed"] is False


def test_lineup_team_placeholders_without_starters_are_not_available(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_find_fixture", lambda match: {
        "fixture": {"id": 123, "date": "2026-12-15T20:00:00+01:00", "status": {"long": "Not Started"}},
        "league": {"id": 135, "name": "Serie A", "season": 2026},
        "teams": {"home": {"id": 1, "name": "Roma"}, "away": {"id": 2, "name": "Milan"}},
    })
    def optional(endpoint, params):
        if endpoint == "fixtures/lineups":
            return [
                {"team": {"id": 1, "name": "Roma"}, "formation": None, "startXI": []},
                {"team": {"id": 2, "name": "Milan"}, "formation": None, "startXI": []},
            ], None
        return [], None
    monkeypatch.setattr(provider, "_optional", optional)
    result = provider.get_dossier({
        "kickoff": "2026-12-15T19:00:00+00:00",
        "home_team": "Roma", "away_team": "Milan", "competition": "Serie A",
    })
    assert result["lineups"]["status"] == "not_returned"
    assert result["coverage"]["lineups"] is False
    assert not any(team["confirmed"] for team in result["lineups"]["teams"].values())


def test_api_football_team_normalization_handles_frosinone_and_lazio_variants():
    assert ApiFootballProvider._norm("Frosinone Calcio") == ApiFootballProvider._norm("Frosinone")
    assert ApiFootballProvider._norm("SS Lazio") == ApiFootballProvider._norm("Lazio")
    assert ApiFootballProvider._norm("Lazio Calcio") == ApiFootballProvider._norm("Lazio")
