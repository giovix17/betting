# Intelligence Center: integrity rules and API

All endpoints are private and registered under `/api/intelligence`.

## Fixture Matching Engine
- `POST /fixtures/match` compares competition, ordered home/away identity and kickoff.
- Team identity is resolved only by exact normalized canonical names or manually verified aliases from `/api/identity`.
- Evidence is returned per candidate with a deterministic 0–100 score.
- A candidate is selected only when exactly one candidate exists and the score is at least 95. Duplicate candidates remain `REVIEW_REQUIRED`, even when the response limit is one.
- Provider fixture IDs are retained as input context but are not treated as equivalent to local database IDs. Matching is read-only and never creates links.

## Prediction Archive
- `POST /predictions/archive-from-evaluation/{match_id}` captures the actual available research evaluation from the stored model and fixture, including model-run ID, model JSON digest, fixture source/timestamp and derived input hash. This is the preferred capture path; if the model evaluation is unavailable, the endpoint fails closed.\n- `POST /predictions/archive` remains available for explicitly documented external/manual model snapshots.
- Probabilities must be finite, in [0,1], and sum to 1 within 0.001.
- A deterministic fingerprint makes identical submissions idempotent.
- `GET /predictions/archive` is read-only.
- Outcomes are recorded separately via `POST /predictions/archive/{id}/outcome`; one sourced outcome per archived prediction is permitted. Neither snapshots nor outcomes can be overwritten through this API.
- Prediction archive records are research observations, not automatically generated betting advice.

## Data Quality Center
- `GET /quality/overview` reports fixture, historical-result and odds provenance/freshness dimensions separately.
- Empty datasets are marked `unavailable`; absent information is never counted as a pass or fabricated as a numeric quality score.
- Fixture freshness is evaluated only on upcoming fixtures and means source timestamp within 24 hours; this is a monitoring heuristic, not proof that the upstream feed itself is complete.

## Walk-forward comparisons
- `GET /validation/comparisons` returns persisted chronological runs with fold count, sample sizes and available aggregate metrics.
- Missing metrics are `null`. Comparisons must be interpreted within the same competition, period and validation protocol.

## Performance Center
- `GET /performance/overview` separates settled manual bets, Sisal CLV observations and archived prediction scores.
- ROI and drawdown use settled user-entered wagers only.
- CLV is computed only where the existing ledger can find a matching stored Sisal observation.
- Brier and Log Loss use archived 1X2 probabilities with a separately registered sourced outcome.
- No missing metric is imputed; small samples are not presented as evidence of predictive edge.

## Persistence and migration
The two new tables are created by the existing non-destructive `Base.metadata.create_all` startup path. Existing records are not rewritten. Production PostgreSQL migration/readiness must be confirmed by deployment health checks after an explicitly authorized release.


## Fixture discovery and top-five evaluation

The Intelligence Center now lists real upcoming fixtures already stored in the database through `GET /api/intelligence/fixtures/available`. Each row includes the competition, kickoff, source, model run and a readiness state:
- `READY_FOR_RESEARCH`: a model trained for that same competition and exact team mappings are available.
- `MODEL_NOT_TRAINED`: no dedicated model exists for the competition.
- `TEAM_MAPPING_UNAVAILABLE`: at least one team cannot be resolved exactly against the model's training set.
- `MODEL_INVALID`: the stored model snapshot cannot be read.

The existing research evaluator now resolves all five supported competitions (SA, PL, BL1, PD, FL1) and loads only the matching competition's `season=all` model. It never falls back to a model trained on another league. The selector in the Intelligence Center lets the user choose a real upcoming fixture and archive its actual model evaluation without manually looking up a local fixture ID.

The evaluator remains research-only. This extension does not enable the Value Scanner, create betting recommendations, fabricate predictions, or relax calibration requirements. A league is usable only after its own historical archive and model have been prepared and its team mappings are available.
