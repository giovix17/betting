import pytest

from app.betting.value_score import value_score


@pytest.mark.parametrize("args", [
    (float("nan"), 50, 5, 1.0), (float("inf"), 50, 5, 1.0),
    (0.1, True, 5, 1.0), (0.1, 101, 5, 1.0), (0.1, -1, 5, 1.0),
    (0.1, 50, True, 1.0), (0.1, 50, 0, 1.0), (0.1, 50, 11, 1.0),
    (0.1, 50, 5, float("nan")), (0.1, 50, 5, 1.1), (0.1, 50, 5, -0.1),
])
def test_legacy_value_score_rejects_invalid_inputs(args):
    with pytest.raises(ValueError):
        value_score(*args)


def test_legacy_value_score_is_bounded_and_deterministic():
    score = value_score(0.12, 80, 3, 0.75)
    assert isinstance(score, int)
    assert 0 <= score <= 100
    assert value_score(0.12, 80, 3, 0.75) == score
