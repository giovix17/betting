# Football Intelligence Upgrade — 20 improvement tracks

This upgrade is deliberately evidence-first. No paid provider is introduced, no missing market data is synthesized, and no model output is presented as a betting edge before validation.

## Product and reliability backlog

1. **Runtime readiness** — separate API liveness from database readiness; expose both in the control room.
2. **Data freshness** — show the latest quote observation and stale snapshot count next to total coverage.
3. **Provider truth labels** — distinguish credentials configured, provider reachable, and records persisted.
4. **Fixture coverage** — show competition/date coverage and explain free-plan restrictions instead of implying full-league coverage.
5. **Match search** — searchable fixtures with competition and date-window filters and stable kickoff sorting.
6. **Fixture cache provenance** — visibly mark locally cached fixtures as stale and retain the upstream failure reason.
7. **Odds provenance** — always expose feed source, bookmaker identity, country, observation timestamp and playability.
8. **Quote freshness** — exclude stale/invalid prices from best-price comparisons and make exclusions understandable.
9. **Event matching guardrails** — require normalized home/away identity and kickoff proximity before attaching a quote to a fixture.
10. **Market completeness** — distinguish complete 1X2 books from partial selections; never infer missing outcomes.
11. **Odds movement** — show opening/latest/min/max and observation count only when snapshots support the calculation.
12. **Pre-match dossier** — make provider coverage, cache status and missing fields explicit; request enriched data on demand only.
13. **Quota protection** — keep provider calls user-triggered, cached and bounded; expose cooldown and rate-limit errors.
14. **Historical data quality** — validate duplicate fixtures, score ranges, competition/season labels and chronological integrity on import.
15. **Walk-forward evaluation** — separate training and test periods; report sample size and out-of-sample metrics.
16. **Model convergence** — fail gracefully when Dixon–Coles optimization does not converge; do not silently substitute fitted parameters.
17. **Probability calibration** — require calibration diagnostics and benchmark metrics before enabling model probabilities.
18. **Value scanner gates** — require fresh real odds, verified event/market mapping, calibrated probabilities and configured thresholds.
19. **Ticket calculator safety** — present payout arithmetic as arithmetic only, with explicit stake/odds assumptions and no claim of profitability.
20. **Operational test suite** — CI checks frontend type/build, backend tests, provider contract tests, stale-data cases and disabled-mode safety.

## Implemented in this change

- The Dashboard now calls the public `/ready` endpoint separately from `/health`, so a live API with an unavailable database is no longer represented as fully operational.
- The coverage panel now includes stale quote count and the timestamp of the latest stored odds observation.
- The frontend API service exposes a typed-purpose readiness request and a demo-safe response.

## Acceptance criteria

- `/health` can be green while `/ready` is red; the UI must show these states independently.
- Missing credentials, an unreachable provider, stale cache and zero persisted records must remain distinguishable.
- No scanner signal may be produced from demo data, stale odds, incomplete markets or unvalidated model probabilities.
- Provider probes remain explicit and quota-conscious; no automatic polling is added by this upgrade.
- The production frontend must continue to use the configured Render API origin, never a browser-localhost fallback.

## Deployment note

This branch is not production until CI passes and the changes are merged. A GitHub push alone does not prove that the Render backend or static frontend deployment completed successfully.
