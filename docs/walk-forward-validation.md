# Walk-forward validation

The historical model exposes an expanding-window evaluation endpoint:

`POST /api/historical/walk-forward?competition=SA&season=all&n_splits=4&initial_train_fraction=0.6`

The endpoint:
- orders completed historical results by match date;
- keeps every match on a date in the same partition;
- starts with an initial training window;
- repeatedly refits Dixon–Coles using only results strictly earlier than each test block;
- evaluates the next non-overlapping date block;
- expands the training history before the next fold;
- skips test matches involving teams absent from that fold's training data;
- reports fold-level and pooled out-of-sample 1X2 metrics (log loss, Brier score, accuracy and top-class calibration error);
- persists the run in `historical_backtest_runs`.

Parameters:
- `competition`: required competition code, e.g. `SA`.
- `season`: required season such as `2025-2026`, or `all` to combine imported seasons.
- `n_splits`: number of future test blocks, integer from 2 to 8 (default 4).
- `initial_train_fraction`: share of unique match dates reserved for the first training window, from 0.4 to 0.8 (default 0.6).

The test windows are chronological, disjoint, and never split matches from the same date. The training window grows after each fold. Pooled metrics are calculated from all evaluated out-of-sample predictions, not by averaging fold metrics.

This is research validation, not a betting recommendation or proof of profitability. It does not yet include historical bookmaker prices, closing-line value, market-specific settlement, odds availability, or staking simulation. A single competition-season dataset may also be too small for the requested number of folds; the endpoint returns a validation error rather than silently weakening the minimum sample requirements.
