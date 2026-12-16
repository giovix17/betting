"""Fail-closed ticket construction primitives.

A ticket calculator must never invent a price from a probability or pretend
that selections from the same event are independent. This module is research
only: it validates observed candidates and returns priced legs, not a betting
recommendation or a fabricated joint probability.
"""
from __future__ import annotations

import math
from typing import Any


_MODE_MAX_LEGS = {"CONSERVATIVE": 2, "VALUE": 3, "AGGRESSIVE": 4}
_REQUIRED_ID_FIELDS = ("event_id", "market", "selection")


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be numeric, not boolean")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def validate_ticket_candidate(candidate: dict) -> dict:
    """Return a normalized, independently priced candidate or fail closed."""
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")

    normalized = dict(candidate)
    for field in _REQUIRED_ID_FIELDS:
        value = candidate.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} is required")
        normalized[field] = value.strip()

    event_id = normalized["event_id"]
    if len(event_id) > 160:
        raise ValueError("event_id is too long")
    if len(normalized["market"]) > 80 or len(normalized["selection"]) > 80:
        raise ValueError("market and selection must be at most 80 characters")

    probability = _finite_number(candidate.get("probability"), "probability")
    if not 0.0 < probability < 1.0:
        raise ValueError("probability must be strictly between zero and one")

    odds = _finite_number(candidate.get("odds"), "odds")
    if odds <= 1.0 or odds > 1000.0:
        raise ValueError("decimal odds must be greater than 1 and at most 1000")

    computed_ev = probability * odds - 1.0
    supplied_ev = candidate.get("ev")
    if supplied_ev is not None:
        supplied_ev = _finite_number(supplied_ev, "ev")
        if abs(supplied_ev - computed_ev) > 0.002:
            raise ValueError("supplied EV does not match probability and observed odds")

    if candidate.get("price_verified") is not True:
        raise ValueError("candidate price is not explicitly verified")
    if candidate.get("is_stale") is not False:
        raise ValueError("candidate price is stale or freshness is unknown")
    if candidate.get("playable") is not True:
        raise ValueError("candidate is not explicitly playable")
    if candidate.get("calibrated") is not True:
        raise ValueError("candidate probability is not explicitly calibrated")
    if candidate.get("source") != "sisal":
        raise ValueError("candidate must use a direct Sisal price")
    if candidate.get("derived_from") not in (None, ""):
        raise ValueError("derived bookmaker prices are not accepted")
    if candidate.get("scope", "match") != "match":
        raise ValueError("only full-match markets are supported")
    if candidate.get("period", "full_time") != "full_time":
        raise ValueError("only full-time markets are supported")
    if candidate.get("bookmaker_country", "IT") not in ("IT", "ITALY"):
        raise ValueError("price is not verified as playable in Italy")

    score = _finite_number(candidate.get("value_score", 0), "value_score")
    if not 0.0 <= score <= 100.0:
        raise ValueError("value_score must be between 0 and 100")

    normalized.update({
        "probability": probability,
        "odds": odds,
        "ev": computed_ev,
        "value_score": score,
    })
    return normalized


def build_smart_ticket(
    opportunities: list[dict],
    mode: str = "VALUE",
    *,
    allow_joint_probability_estimate: bool = False,
) -> dict:
    """Validate observed legs and construct a transparent candidate shortlist.

    No joint probability or ticket EV is produced by default: multiplication
    assumes independence and is not justified by the available input contract.
    """
    normalized_mode = str(mode or "").strip().upper()
    if normalized_mode not in _MODE_MAX_LEGS:
        raise ValueError("mode must be CONSERVATIVE, VALUE or AGGRESSIVE")
    if not isinstance(opportunities, list):
        raise ValueError("opportunities must be a list")

    valid = []
    rejected = []
    seen = set()
    for index, candidate in enumerate(opportunities):
        try:
            item = validate_ticket_candidate(candidate)
            identity = (item["event_id"], item["market"].casefold(), item["selection"].casefold())
            if identity in seen:
                raise ValueError("duplicate event/market/selection")
            seen.add(identity)
            if item["ev"] <= 0.0:
                raise ValueError("non-positive expected value at observed price")
            if item["value_score"] < 70.0:
                raise ValueError("value score below research shortlist threshold")
            valid.append(item)
        except (ValueError, TypeError) as exc:
            rejected.append({"index": index, "reason": str(exc)})

    # One leg per event: correlated outcomes from the same match are excluded.
    valid.sort(key=lambda item: (item["value_score"], item["ev"]), reverse=True)
    selected = []
    used_events = set()
    for item in valid:
        if item["event_id"] in used_events:
            rejected.append({
                "event_id": item["event_id"],
                "reason": "another selection from the same event was already retained",
            })
            continue
        selected.append(item)
        used_events.add(item["event_id"])
        if len(selected) >= _MODE_MAX_LEGS[normalized_mode]:
            break

    if allow_joint_probability_estimate:
        # Even with distinct events, independence is not established by this
        # input. Keep the explicit request visible but do not manufacture a value.
        joint_probability = None
        joint_probability_status = "unavailable_independence_not_established"
    else:
        joint_probability = None
        joint_probability_status = "not_calculated"

    total_odds = math.prod(item["odds"] for item in selected) if selected else None
    return {
        "status": "research_shortlist" if selected else "no_valid_candidates",
        "mode": normalized_mode,
        "selections": selected,
        "selection_count": len(selected),
        "rejected_count": len(rejected),
        "rejected": rejected,
        "total_odds": round(total_odds, 4) if total_odds is not None else None,
        "joint_probability": joint_probability,
        "joint_probability_status": joint_probability_status,
        "combined_ev": None,
        "ticket_created": False,
        "betting_recommendation": False,
        "message": (
            "Selezioni verificate in una shortlist di ricerca. Probabilità congiunta "
            "ed EV della multipla non sono stimati perché l'indipendenza non è dimostrata."
            if selected else "Nessuna selezione supera tutti i controlli; nessuna multipla è stata costruita."
        ),
    }
