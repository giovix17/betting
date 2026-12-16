"""Single source of truth for external data-provider capabilities and runtime state.

Configuration is not reachability. A provider becomes reachable only after an
explicit successful request recorded in the latest probe result.
"""
from __future__ import annotations


_PROVIDER_DEFINITIONS = (
    {
        "id": "football_data",
        "name": "football-data.org v4",
        "category": "fixtures_results",
        "probe_key": "fixtures_and_results",
        "capabilities": ["fixtures", "final_results", "standings"],
        "limitations": "Piano gratuito: copertura e ritardo dipendono dal piano; niente xG, infortuni o formazioni confermate.",
    },
    {
        "id": "api_football",
        "name": "API-Football v3",
        "category": "dossier_enrichment",
        "probe_key": "api_football",
        "capabilities": ["team_statistics", "head_to_head", "injuries_when_available", "lineups_when_available"],
        "limitations": "Credenziale e account possono essere sospesi o limitati dal piano; nessun dato è garantito per ogni partita.",
    },
    {
        "id": "pitchapi",
        "name": "PitchAPI",
        "category": "dossier_enrichment",
        "probe_key": "pitchapi",
        "capabilities": ["lineups_when_covered", "shot_xg_when_covered", "competition_results_when_covered"],
        "limitations": "Provider opzionale; disponibilità per fixture da verificare. Non sostituisce un feed infortuni o quote.",
    },
    {
        "id": "odds_aggregator",
        "name": "odss-api.com",
        "category": "odds",
        "probe_key": "sisal_odds",
        "capabilities": ["bookmaker_odds_when_returned"],
        "limitations": "Aggregatore indipendente, non API ufficiale Sisal. Quote utilizzabili solo se bookmaker, paese, mercato e giocabilità sono verificati.",
    },
    {
        "id": "sisal_direct",
        "name": "Sisal API diretta",
        "category": "odds",
        "probe_key": None,
        "capabilities": [],
        "limitations": "Adattatore ufficiale non implementato: una chiave configurata non abilita l'integrazione.",
    },
    {
        "id": "thesportsdb_legacy",
        "name": "TheSportsDB (legacy)",
        "category": "legacy",
        "probe_key": None,
        "capabilities": ["legacy_public_events"],
        "limitations": "Collector non operativo nella pipeline principale; non usare per dati verificati o quote.",
    },
)


def build_provider_registry(config, last_probe: dict | None = None) -> list[dict]:
    """Return sanitized provider states derived from config and explicit probes."""
    probe = last_probe or {}
    settings_by_id = {
        "football_data": {
            "configured": bool(config.FOOTBALL_DATA_API_KEY),
            "enabled": config.DATA_MODE == "LIVE",
        },
        "api_football": {
            "configured": bool(config.API_FOOTBALL_KEY),
            "enabled": True,
        },
        "pitchapi": {
            "configured": bool(config.PITCHAPI_API_KEY),
            "enabled": True,
        },
        "odds_aggregator": {
            "configured": bool(config.ODDS_API_KEY),
            "enabled": True,
        },
        "sisal_direct": {
            "configured": bool(config.SISAL_API_KEY and config.SISAL_ENDPOINT),
            "enabled": False,
        },
        "thesportsdb_legacy": {"configured": False, "enabled": False},
    }
    registry = []
    for definition in _PROVIDER_DEFINITIONS:
        runtime = settings_by_id[definition["id"]]
        configured = runtime["configured"]
        enabled = runtime["enabled"]
        probe_result = probe.get(definition["probe_key"]) if definition["probe_key"] else None
        if definition["id"] == "sisal_direct":
            status = "not_implemented"
        elif not enabled:
            status = "disabled" if not configured else "configured_but_mode_disabled"
        elif not configured:
            status = "missing_credentials"
        elif probe_result and probe_result.get("status") == "reachable":
            status = "reachable"
        elif probe_result and probe_result.get("status") == "error":
            status = "error"
        else:
            status = "configured_not_probed"
        registry.append({
            "id": definition["id"],
            "name": definition["name"],
            "category": definition["category"],
            "status": status,
            "credential_configured": configured,
            "enabled": enabled,
            "last_checked_at": (probe.get("checked_at") if probe_result else None),
            "capabilities": list(definition["capabilities"]),
            "limitations": definition["limitations"],
        })
    return registry
