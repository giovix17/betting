import pytest

from app.betting.ticket_builder import build_smart_ticket, validate_ticket_candidate


def candidate(**overrides):
    value = {
        "event_id": "fixture-001",
        "market": "1x2",
        "selection": "HOME",
        "probability": 0.60,
        "odds": 2.0,
        "ev": 0.20,
        "value_score": 82,
        "price_verified": True,
        "is_stale": False,
        "playable": True,
        "calibrated": True,
        "source": "sisal",
        "derived_from": None,
        "scope": "match",
        "period": "full_time",
        "bookmaker_country": "IT",
    }
    value.update(overrides)
    return value


@pytest.mark.parametrize("overrides", [
    {"event_id": None}, {"event_id": ""}, {"event_id": " "},
    {"market": None}, {"market": ""}, {"selection": None}, {"selection": ""},
    {"event_id": "x" * 161}, {"market": "m" * 81}, {"selection": "s" * 81},
    {"probability": None}, {"probability": True}, {"probability": "bad"},
    {"probability": float("nan")}, {"probability": float("inf")},
    {"probability": -0.01}, {"probability": 0.0}, {"probability": 1.0},
    {"probability": 1.01}, {"odds": None}, {"odds": True}, {"odds": "bad"},
    {"odds": float("nan")}, {"odds": float("inf")}, {"odds": 1.0},
    {"odds": 0.9}, {"odds": 1000.01}, {"ev": float("nan")},
    {"ev": 9.0}, {"price_verified": False}, {"price_verified": None},
    {"is_stale": True}, {"is_stale": None}, {"playable": False},
    {"playable": None}, {"calibrated": False}, {"calibrated": None},
    {"source": "other"}, {"derived_from": "another-book"},
    {"scope": "half"}, {"period": "first_half"},
    {"bookmaker_country": "GB"}, {"value_score": -1},
    {"value_score": 101}, {"value_score": float("nan")},
])
def test_candidate_rejects_untrusted_or_malformed_inputs(overrides):
    with pytest.raises(ValueError):
        validate_ticket_candidate(candidate(**overrides))


def test_candidate_recomputes_ev_from_probability_and_observed_price():
    result = validate_ticket_candidate(candidate(ev=None))
    assert result["ev"] == pytest.approx(0.20)


def test_candidate_does_not_accept_boolean_numeric_values():
    with pytest.raises(ValueError):
        validate_ticket_candidate(candidate(odds=True))


def test_builder_rejects_unknown_mode_and_non_list_payload():
    with pytest.raises(ValueError):
        build_smart_ticket([], mode="MAGIC")
    with pytest.raises(ValueError):
        build_smart_ticket({}, mode="VALUE")


def test_builder_does_not_create_ticket_or_invent_joint_probability():
    result = build_smart_ticket([candidate()])
    assert result["ticket_created"] is False
    assert result["betting_recommendation"] is False
    assert result["joint_probability"] is None
    assert result["combined_ev"] is None
    assert result["total_odds"] == pytest.approx(2.0)


def test_builder_rejects_duplicate_same_market_selection():
    result = build_smart_ticket([candidate(), candidate()])
    assert result["selection_count"] == 1
    assert result["rejected_count"] == 1


def test_builder_keeps_at_most_one_leg_per_event_to_avoid_obvious_correlation():
    second = candidate(selection="DRAW", odds=3.0, ev=0.8, value_score=90)
    result = build_smart_ticket([candidate(), second])
    assert result["selection_count"] == 1
    assert result["selections"][0]["selection"] == "DRAW"
    assert result["rejected"][0]["reason"].startswith("another selection")


def test_builder_never_calculates_independence_even_when_explicitly_requested():
    result = build_smart_ticket(
        [candidate()], allow_joint_probability_estimate=True
    )
    assert result["joint_probability"] is None
    assert result["joint_probability_status"] == "unavailable_independence_not_established"


def test_builder_enforces_mode_leg_limits():
    rows = [
        candidate(event_id=f"fixture-{index}", value_score=90-index)
        for index in range(6)
    ]
    assert build_smart_ticket(rows, "CONSERVATIVE")["selection_count"] == 2
    assert build_smart_ticket(rows, "VALUE")["selection_count"] == 3
    assert build_smart_ticket(rows, "AGGRESSIVE")["selection_count"] == 4


def test_builder_rejects_negative_ev_and_low_score_candidates():
    result = build_smart_ticket([
        candidate(ev=-0.1),
        candidate(event_id="fixture-002", value_score=69),
    ])
    assert result["selection_count"] == 0
    assert result["rejected_count"] == 2


def test_builder_sorts_by_score_then_ev_and_returns_audit_reasons():
    rows = [
        candidate(event_id="a", value_score=80, odds=1.9, ev=0.14),
        candidate(event_id="b", value_score=90, odds=2.1, ev=0.26),
        candidate(event_id="c", value_score=90, odds=2.25, ev=0.35),
        candidate(event_id="d", price_verified=False),
    ]
    result = build_smart_ticket(rows, "VALUE")
    assert [row["event_id"] for row in result["selections"]] == ["c", "b", "a"]
    assert result["rejected"][0]["reason"] == "candidate price is not explicitly verified"
