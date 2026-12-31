"""The forward book's input coverage check (plan 188-07)."""

from datetime import UTC, date, datetime

import pytest

from src.intelligence.forward.input_coverage import coverage_problem, input_coverage

AS_OF = date(2026, 11, 30)
SESSION = date(2026, 12, 30)
MEMBERS = {"A", "B", "C", "D"}


def _on(session, symbols):
    return [(symbol, session) for symbol in symbols]


def _coverage(session=SESSION, as_of=AS_OF, expected=None, **rows):
    return input_coverage(
        session, as_of, MEMBERS, expected or {name: MEMBERS for name in rows}, rows
    )


def test_each_input_is_counted_against_its_own_expected_names():
    got = _coverage(
        expected={"bar": MEMBERS, "feature": {"A", "B"}},  # C and D are in warm-up
        bar=_on(SESSION, "ABC"),
        feature=_on(SESSION, "AB"),
    )
    assert got.n_members == 4
    assert got.n_expected == {"bar": 4, "feature": 2}
    assert got.n_present == {"bar": 3, "feature": 2}


def test_a_bar_loss_is_not_hidden_by_the_lower_feature_floor():
    got = _coverage(bar=_on(SESSION, "ABC"), feature=_on(SESSION, "ABC"))
    problem = coverage_problem(got, {"bar": 0.99, "feature": 0.7}, {"bar": 1.0, "feature": 0.9})
    assert "2026-12-30" in problem and "bar 3 of 4" in problem and "feature" not in problem


def test_a_stale_batch_is_not_present():
    assert _coverage(feature=_on(date(2026, 12, 29), "ABCD")).n_present == {"feature": 0}


def test_names_not_expected_and_repeated_rows_never_raise_the_count():
    assert _coverage(bar=_on(SESSION, "AAXYZ")).n_present == {"bar": 1}


@pytest.mark.parametrize("session", [date(2027, 1, 4), AS_OF])
def test_a_membership_that_does_not_cover_the_session_refuses(session):
    with pytest.raises(ValueError, match="does not cover"):
        _coverage(session=session, bar=_on(session, "ABCD"))


def test_a_datetime_row_refuses():
    with pytest.raises(ValueError, match="datetime"):
        _coverage(bar=[("A", datetime(2026, 12, 30, tzinfo=UTC))])


@pytest.mark.parametrize("expected", [{"bar": {"A", "X"}}, {"feature": MEMBERS}])
def test_an_expected_set_that_is_foreign_or_missing_refuses(expected):
    with pytest.raises(ValueError):
        _coverage(expected=expected, bar=_on(SESSION, "ABCD"))


def test_no_inputs_refuses():
    with pytest.raises(ValueError):
        input_coverage(SESSION, AS_OF, MEMBERS, {}, {})


def test_the_floor_itself_passes():
    assert coverage_problem(_coverage(bar=_on(SESSION, "ABC")), {"bar": 0.75}, {"bar": 1.0}) is None


def test_an_empty_expected_set_is_thin_and_does_not_stop_the_capture():
    got = _coverage(expected={"bar": set()}, bar=[])
    assert "expected for only 0 members" in coverage_problem(got, {"bar": 0.9}, {"bar": 0.8})


def test_a_collapsed_expected_set_refuses():
    got = _coverage(expected={"feature": {"A"}}, feature=_on(SESSION, "A"))
    problem = coverage_problem(got, {"feature": 0.99}, {"feature": 0.8})
    assert "expected for only 1 members" in problem


@pytest.mark.parametrize("floors", [{"bar": f} for f in (float("nan"), 0.0, 1.01)] + [{}])
def test_a_missing_or_meaningless_floor_refuses(floors):
    with pytest.raises(ValueError):
        coverage_problem(_coverage(bar=_on(SESSION, "ABCD")), floors, {"bar": 1.0})
    with pytest.raises(ValueError):
        coverage_problem(_coverage(bar=_on(SESSION, "ABCD")), {"bar": 1.0}, floors)
