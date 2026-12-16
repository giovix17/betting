"""Chronological holdout and expanding-window walk-forward evaluation."""
from datetime import date, datetime
from math import exp, isfinite, log, sqrt

from app.models.dixon_coles import fit_dixon_coles, predict_match_probabilities
from app.models.ensemble import blend_1x2_probabilities, temperature_scale_1x2
from app.models.poisson import match_probabilities


OUTCOME_KEYS = ("home_win", "draw", "away_win")


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def chronological_split(matches, test_fraction=0.2, min_train_matches=30, min_test_matches=5):
    """Split by unique match dates so a matchday cannot leak across the boundary."""
    if not 0.05 <= test_fraction <= 0.4:
        raise ValueError("test_fraction must be between 0.05 and 0.4")
    ordered = sorted(matches, key=lambda row: (_as_date(row["date"]), row["home_team"], row["away_team"]))
    dates = sorted({_as_date(row["date"]) for row in ordered})
    if len(dates) < 3:
        raise ValueError("at least three distinct match dates are required")
    split_index = int(len(dates) * (1.0 - test_fraction))
    split_index = min(max(split_index, 1), len(dates) - 1)
    cutoff = dates[split_index]
    train = [row for row in ordered if _as_date(row["date"]) < cutoff]
    test = [row for row in ordered if _as_date(row["date"]) >= cutoff]
    if len(train) < min_train_matches:
        raise ValueError(f"chronological training set is too small: {len(train)} matches")
    if len(test) < min_test_matches:
        raise ValueError(f"chronological test set is too small: {len(test)} matches")
    return train, test, cutoff


def _wilson_interval(successes: int, total: int, z: float = 1.96):
    """Wilson score interval for a binomial proportion."""
    if total <= 0:
        return {"lower": None, "upper": None, "method": "wilson"}
    proportion = successes / total
    z2 = z * z
    denominator = 1.0 + z2 / total
    center = (proportion + z2 / (2.0 * total)) / denominator
    margin = z * sqrt(
        proportion * (1.0 - proportion) / total
        + z2 / (4.0 * total * total)
    ) / denominator
    return {
        "lower": round(max(0.0, center - margin), 6),
        "upper": round(min(1.0, center + margin), 6),
        "method": "wilson_score",
        "sample_size": total,
        "successes": successes,
    }


def _mean_confidence_interval(values, lower_bound: float = 0.0, upper_bound: float | None = None):
    """Approximate 95% normal interval for a sample mean."""
    count = len(values)
    if count < 2:
        return {
            "lower": None, "upper": None, "standard_error": None,
            "method": "normal_approximation", "sample_size": count,
        }
    mean = sum(values) / count
    sample_variance = sum((value - mean) ** 2 for value in values) / (count - 1)
    standard_error = sqrt(max(0.0, sample_variance) / count)
    lower = max(lower_bound, mean - 1.96 * standard_error)
    upper = mean + 1.96 * standard_error
    if upper_bound is not None:
        upper = min(upper_bound, upper)
    return {
        "lower": round(lower, 6),
        "upper": round(upper, 6),
        "standard_error": round(standard_error, 6),
        "method": "normal_approximation",
        "sample_size": count,
    }


def evaluate_1x2(actual_rows, probability_rows, bins=5):
    """Calculate multiclass Brier/log loss and top-class reliability diagnostics."""
    if not actual_rows or len(actual_rows) != len(probability_rows):
        raise ValueError("actual and probability rows must be non-empty and have equal length")
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("bins must be a positive integer")
    brier_total = 0.0
    log_loss_total = 0.0
    brier_losses = []
    log_losses = []
    correct = 0
    confidence_rows = []

    for actual, predicted in zip(actual_rows, probability_rows):
        try:
            home_goals = float(actual["home_goals"])
            away_goals = float(actual["away_goals"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("actual goal counts must be numeric, non-negative integers") from exc
        if (
            not isfinite(home_goals) or not isfinite(away_goals)
            or home_goals < 0 or away_goals < 0
            or not home_goals.is_integer() or not away_goals.is_integer()
        ):
            raise ValueError("actual goal counts must be finite non-negative integers")
        actual_index = 0 if home_goals > away_goals else (
            1 if home_goals == away_goals else 2
        )
        try:
            probabilities = [float(predicted[key]) for key in OUTCOME_KEYS]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("predicted probabilities must include home_win, draw and away_win") from exc
        if any(not isfinite(value) or value < 0 or value > 1 for value in probabilities):
            raise ValueError("predicted 1X2 probabilities must be finite and bounded between zero and one")
        if abs(sum(probabilities) - 1.0) > 1e-6:
            raise ValueError("predicted 1X2 probabilities must sum to one")
        one_hot = [1.0 if index == actual_index else 0.0 for index in range(3)]
        brier_loss = sum((probabilities[index] - one_hot[index]) ** 2 for index in range(3))
        log_loss = -log(max(probabilities[actual_index], 1e-15))
        brier_losses.append(brier_loss)
        log_losses.append(log_loss)
        brier_total += brier_loss
        log_loss_total += log_loss
        predicted_index = max(range(3), key=lambda index: probabilities[index])
        hit = int(predicted_index == actual_index)
        correct += hit
        confidence_rows.append((max(probabilities), hit))

    count = len(actual_rows)
    brier = brier_total / count
    baseline_brier = 2.0 / 3.0
    ece = 0.0
    calibration = []
    for bin_index in range(bins):
        lower = bin_index / bins
        upper = (bin_index + 1) / bins
        selected = [
            (confidence, hit)
            for confidence, hit in confidence_rows
            if lower <= confidence < upper or (bin_index == bins - 1 and confidence == 1.0)
        ]
        if not selected:
            continue
        mean_confidence = sum(item[0] for item in selected) / len(selected)
        accuracy = sum(item[1] for item in selected) / len(selected)
        ece += len(selected) / count * abs(mean_confidence - accuracy)
        calibration.append({
            "lower_bound": round(lower, 2),
            "upper_bound": round(upper, 2),
            "count": len(selected),
            "mean_confidence": round(mean_confidence, 4),
            "accuracy": round(accuracy, 4),
            "accuracy_ci_95": _wilson_interval(sum(item[1] for item in selected), len(selected)),
        })

    confidence_intervals = {
        "accuracy": _wilson_interval(correct, count),
        "brier_score": _mean_confidence_interval(brier_losses, lower_bound=0.0, upper_bound=2.0),
        "log_loss": _mean_confidence_interval(log_losses, lower_bound=0.0),
    }

    return {
        "matches_evaluated": count,
        "accuracy": round(correct / count, 4),
        "log_loss": round(log_loss_total / count, 6),
        "uniform_baseline_log_loss": round(log(3.0), 6),
        "brier_score": round(brier, 6),
        "uniform_baseline_brier": round(baseline_brier, 6),
        "brier_skill_vs_uniform": round(1.0 - brier / baseline_brier, 6),
        "top_class_expected_calibration_error": round(ece, 6),
        "confidence_intervals_95": confidence_intervals,
        "uncertainty_note": "Intervalli al 95%: Wilson per accuracy e approssimazione normale per Brier/log loss. Non correggono dipendenza temporale o correlazione tra squadre; con un solo caso lintervallo della media non è stimabile.",
        "calibration_bins": calibration,
    }


def _predict_partition(train, test):
    """Fit once and return the exact out-of-sample predictions used for metrics."""
    fitted = fit_dixon_coles(train)
    if not fitted.get("converged"):
        raise ValueError("Dixon-Coles optimizer did not converge on a training partition")
    actuals = []
    probabilities = []
    skipped_unseen_teams = 0
    for row in test:
        if row["home_team"] not in fitted["teams"] or row["away_team"] not in fitted["teams"]:
            skipped_unseen_teams += 1
            continue
        actuals.append(row)
        probabilities.append(
            predict_match_probabilities(fitted, row["home_team"], row["away_team"])
        )
    metrics = evaluate_1x2(actuals, probabilities)
    return fitted, metrics, skipped_unseen_teams, actuals, probabilities


def run_chronological_backtest(matches, test_fraction=0.2):
    """Fit only on the past, then evaluate once on a later chronological holdout."""
    train, test, cutoff = chronological_split(matches, test_fraction=test_fraction)
    fitted, metrics, skipped, _, _ = _predict_partition(train, test)
    return {
        "training_matches": len(train),
        "test_matches_available": len(test),
        "test_matches_evaluated": metrics["matches_evaluated"],
        "skipped_unseen_teams": skipped,
        "cutoff_date": cutoff.isoformat(),
        "training_date_range": [_as_date(train[0]["date"]).isoformat(), _as_date(train[-1]["date"]).isoformat()],
        "test_date_range": [_as_date(test[0]["date"]).isoformat(), _as_date(test[-1]["date"]).isoformat()],
        "metrics": metrics,
        "model_converged": fitted["converged"],
        "model_parameters": {
            "home_advantage": fitted["home_advantage"],
            "rho": fitted["rho"],
            "team_count": len(fitted["teams"]),
        },
        "status": "chronological_holdout_research",
        "warning": "Single chronological holdout, not proof of future profitability. No odds, closing-line comparison, or staking simulation is included.",
    }


def walk_forward_splits(matches, n_splits=4, initial_train_fraction=0.6,
                        min_train_matches=30, min_test_matches=5):
    """Create non-overlapping future test blocks with expanding past-only training windows."""
    if isinstance(n_splits, bool) or not isinstance(n_splits, int) or not 2 <= n_splits <= 8:
        raise ValueError("n_splits must be an integer between 2 and 8")
    if not 0.4 <= initial_train_fraction <= 0.8:
        raise ValueError("initial_train_fraction must be between 0.4 and 0.8")
    ordered = sorted(matches, key=lambda row: (_as_date(row["date"]), row["home_team"], row["away_team"]))
    dates = sorted({_as_date(row["date"]) for row in ordered})
    initial_count = int(len(dates) * initial_train_fraction)
    remaining_count = len(dates) - initial_count
    if initial_count < 2 or remaining_count < n_splits:
        raise ValueError("not enough distinct match dates for the requested walk-forward folds")

    folds = []
    for index in range(n_splits):
        start_index = initial_count + (index * remaining_count // n_splits)
        end_index = initial_count + ((index + 1) * remaining_count // n_splits)
        test_dates = dates[start_index:end_index]
        if not test_dates:
            continue
        cutoff = test_dates[0]
        end_date = test_dates[-1]
        train = [row for row in ordered if _as_date(row["date"]) < cutoff]
        test = [row for row in ordered if cutoff <= _as_date(row["date"]) <= end_date]
        if len(train) < min_train_matches:
            raise ValueError(f"walk-forward fold {index + 1} training set is too small: {len(train)} matches")
        if len(test) < min_test_matches:
            raise ValueError(f"walk-forward fold {index + 1} test set is too small: {len(test)} matches")
        folds.append({
            "fold": index + 1,
            "train": train,
            "test": test,
            "cutoff_date": cutoff,
            "test_end_date": end_date,
        })
    if len(folds) < 2:
        raise ValueError("at least two valid walk-forward folds are required")
    return folds


def run_walk_forward_backtest(matches, n_splits=4, initial_train_fraction=0.6):
    """Repeatedly refit on expanding past data and evaluate each unseen future block."""
    folds = walk_forward_splits(
        matches,
        n_splits=n_splits,
        initial_train_fraction=initial_train_fraction,
    )
    fold_results = []
    all_actuals = []
    all_probabilities = []
    total_skipped = 0

    for fold in folds:
        fitted, metrics, skipped, actuals, probabilities = _predict_partition(
            fold["train"], fold["test"]
        )
        # Reuse the predictions already scored for this fold. Re-predicting here
        # duplicated model work and could make aggregate metrics diverge if a
        # future prediction implementation becomes stochastic.
        all_actuals.extend(actuals)
        all_probabilities.extend(probabilities)
        total_skipped += skipped
        fold_results.append({
            "fold": fold["fold"],
            "training_matches": len(fold["train"]),
            "test_matches_available": len(fold["test"]),
            "test_matches_evaluated": metrics["matches_evaluated"],
            "skipped_unseen_teams": skipped,
            "cutoff_date": fold["cutoff_date"].isoformat(),
            "test_end_date": fold["test_end_date"].isoformat(),
            "metrics": metrics,
            "model_parameters": {
                "home_advantage": fitted["home_advantage"],
                "rho": fitted["rho"],
                "team_count": len(fitted["teams"]),
            },
        })

    aggregate = evaluate_1x2(all_actuals, all_probabilities)
    return {
        "folds_requested": n_splits,
        "folds_completed": len(fold_results),
        "initial_train_fraction": initial_train_fraction,
        "training_matches_first_fold": fold_results[0]["training_matches"],
        "test_matches_evaluated": aggregate["matches_evaluated"],
        "skipped_unseen_teams": total_skipped,
        "date_range": [
            _as_date(min(matches, key=lambda row: _as_date(row["date"]))["date"]).isoformat(),
            _as_date(max(matches, key=lambda row: _as_date(row["date"]))["date"]).isoformat(),
        ],
        "fold_results": fold_results,
        "aggregate_metrics": aggregate,
        "status": "expanding_window_walk_forward_research",
        "warning": "Repeated chronological evaluation is stronger than a single holdout, but it is not proof of future profitability. No bookmaker odds, closing-line comparison, or staking simulation is included.",
    }



def chronological_train_validation_test_split(
    matches, train_fraction=0.6, validation_fraction=0.2,
    min_train_matches=60, min_validation_matches=30, min_test_matches=30,
):
    """Split unique match dates into disjoint past-only train/validation/test blocks."""
    if not 0.5 <= train_fraction <= 0.75:
        raise ValueError("train_fraction must be between 0.5 and 0.75")
    if not 0.1 <= validation_fraction <= 0.3:
        raise ValueError("validation_fraction must be between 0.1 and 0.3")
    if train_fraction + validation_fraction >= 0.95:
        raise ValueError("a non-empty chronological test partition must remain")
    ordered = sorted(
        matches,
        key=lambda row: (_as_date(row["date"]), row["home_team"], row["away_team"]),
    )
    dates = sorted({_as_date(row["date"]) for row in ordered})
    if len(dates) < 5:
        raise ValueError("at least five distinct match dates are required")
    train_end = max(1, min(len(dates) - 2, int(len(dates) * train_fraction)))
    validation_end = max(train_end + 1, min(len(dates) - 1, int(len(dates) * (train_fraction + validation_fraction))))
    train_dates = set(dates[:train_end])
    validation_dates = set(dates[train_end:validation_end])
    test_dates = set(dates[validation_end:])
    train = [row for row in ordered if _as_date(row["date"]) in train_dates]
    validation = [row for row in ordered if _as_date(row["date"]) in validation_dates]
    test = [row for row in ordered if _as_date(row["date"]) in test_dates]
    if len(train) < min_train_matches:
        raise ValueError(f"training partition is too small: {len(train)} matches")
    if len(validation) < min_validation_matches:
        raise ValueError(f"validation partition is too small: {len(validation)} matches")
    if len(test) < min_test_matches:
        raise ValueError(f"test partition is too small: {len(test)} matches")
    if not (_as_date(train[-1]["date"]) < _as_date(validation[0]["date"]) < _as_date(test[0]["date"])):
        raise ArithmeticError("chronological partitions overlap or are out of order")
    return train, validation, test


def _ensemble_partition_predictions(fitted, rows):
    """Predict with DC and independent Poisson rates from the same training fit."""
    actuals, dc_rows, poisson_rows = [], [], []
    skipped_unseen = 0
    teams = fitted.get("teams") or {}
    for row in rows:
        home, away = row["home_team"], row["away_team"]
        if home not in teams or away not in teams:
            skipped_unseen += 1
            continue
        dc = predict_match_probabilities(fitted, home, away)
        home_rate = exp(
            float(fitted["home_advantage"])
            + float(teams[home]["attack"])
            - float(teams[away]["defence"])
        )
        away_rate = exp(float(teams[away]["attack"]) - float(teams[home]["defence"]))
        if not isfinite(home_rate) or not isfinite(away_rate) or home_rate <= 0 or away_rate <= 0:
            raise ArithmeticError("invalid expected-goal rate while creating ensemble prediction")
        ph, pd, pa = match_probabilities(home_rate, away_rate)
        actuals.append(row)
        dc_rows.append({key: dc[key] for key in OUTCOME_KEYS})
        poisson_rows.append(dict(zip(OUTCOME_KEYS, (ph, pd, pa))))
    return actuals, dc_rows, poisson_rows, skipped_unseen


def _apply_ensemble_calibration(dc_rows, poisson_rows, dc_weight, temperature):
    blended = [
        blend_1x2_probabilities(dc, poisson, dc_weight)
        for dc, poisson in zip(dc_rows, poisson_rows)
    ]
    return [temperature_scale_1x2(row, temperature) for row in blended]


def run_calibrated_ensemble_backtest(
    matches, train_fraction=0.6, validation_fraction=0.2,
    min_train_matches=60, min_validation_matches=30, min_test_matches=30,
):
    """Fit on train, tune blend/temperature on validation, score once on untouched test.

    Grid search is deliberately deterministic and modest. The returned test
    metrics are the only metrics suitable for judging the selected configuration.
    """
    train, validation, test = chronological_train_validation_test_split(
        matches,
        train_fraction=train_fraction,
        validation_fraction=validation_fraction,
        min_train_matches=min_train_matches,
        min_validation_matches=min_validation_matches,
        min_test_matches=min_test_matches,
    )
    fitted = fit_dixon_coles(train)
    if not fitted.get("converged"):
        raise ValueError(
            "Dixon-Coles optimizer did not converge on training data; "
            "no ensemble or calibrated probabilities were produced"
        )

    val_actuals, val_dc, val_poisson, val_skipped = _ensemble_partition_predictions(fitted, validation)
    test_actuals, test_dc, test_poisson, test_skipped = _ensemble_partition_predictions(fitted, test)
    if len(val_actuals) < min_validation_matches:
        raise ValueError("too few validation matches remain after excluding unseen teams")
    if len(test_actuals) < min_test_matches:
        raise ValueError("too few test matches remain after excluding unseen teams")

    best = None
    # Validation-only tuning: no test outcome is read until parameters are fixed.
    for weight_step in range(11):
        weight = weight_step / 10
        for temperature_step in range(9):
            temperature = 0.7 + temperature_step * 0.1
            probabilities = _apply_ensemble_calibration(val_dc, val_poisson, weight, temperature)
            loss = evaluate_1x2(val_actuals, probabilities)["log_loss"]
            candidate = (loss, abs(weight - 0.5), abs(temperature - 1.0), weight, temperature)
            if best is None or candidate < best:
                best = candidate

    validation_probabilities = _apply_ensemble_calibration(val_dc, val_poisson, best[3], best[4])
    test_probabilities = _apply_ensemble_calibration(test_dc, test_poisson, best[3], best[4])
    validation_metrics = evaluate_1x2(val_actuals, validation_probabilities)
    test_metrics = evaluate_1x2(test_actuals, test_probabilities)
    return {
        "status": "chronological_train_validation_test_research",
        "model": "poisson_dixon_coles_blend_temperature_scaled",
        "calibrated": True,
        "partitions": {
            "training": {
                "matches": len(train),
                "from": _as_date(train[0]["date"]).isoformat(),
                "to": _as_date(train[-1]["date"]).isoformat(),
            },
            "validation": {
                "matches_available": len(validation),
                "matches_evaluated": len(val_actuals),
                "skipped_unseen_teams": val_skipped,
                "from": _as_date(validation[0]["date"]).isoformat(),
                "to": _as_date(validation[-1]["date"]).isoformat(),
                "metrics_used_for_tuning": validation_metrics,
            },
            "test": {
                "matches_available": len(test),
                "matches_evaluated": len(test_actuals),
                "skipped_unseen_teams": test_skipped,
                "from": _as_date(test[0]["date"]).isoformat(),
                "to": _as_date(test[-1]["date"]).isoformat(),
                "metrics": test_metrics,
            },
        },
        "selected_parameters": {
            "dixon_coles_weight": round(best[3], 4),
            "poisson_weight": round(1.0 - best[3], 4),
            "temperature": round(best[4], 4),
            "validation_log_loss": round(best[0], 6),
        },
        "optimizer": {
            "converged": True,
            "message": fitted.get("optimizer_message"),
            "matches_used": fitted.get("matches_used"),
        },
        "value_scanner_enabled": False,
        "warning": (
            "The ensemble weight and temperature were selected on validation data. "
            "Only the untouched chronological test metrics estimate generalization. "
            "No historical bookmaker closing odds are joined here; CLV and profitability "
            "remain unavailable until timestamped, correctly matched opening/closing quotes exist."
        ),
    }


def calculate_clv(taken_odds, closing_odds):
    """Return relative closing-line value from two observed decimal prices.

    Positive means the taken price was better than the closing price. This
    helper does not imply a bet was placed or create missing closing prices.
    """
    try:
        taken = float(taken_odds)
        closing = float(closing_odds)
    except (TypeError, ValueError) as exc:
        raise ValueError("taken and closing odds must be numeric") from exc
    if not isfinite(taken) or not isfinite(closing) or taken <= 1 or closing <= 1:
        raise ValueError("taken and closing odds must be finite decimal odds greater than one")
    return round((taken / closing - 1.0) * 100.0, 4)
