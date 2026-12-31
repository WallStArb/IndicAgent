"""Signal rows, the held book and recompute comparison (plan 188-03)."""

import math
from datetime import UTC, date, datetime, timedelta

import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.positions import (
    SignalRowRecord,
    held_weights,
    revision_problem,
    run_digest,
)

START = date(2027, 1, 19)
DAYS = list(nyse_sessions(START, date(2027, 2, 12)))
OPENS = {
    "A": {day: 100.0 * 1.01**i for i, day in enumerate(DAYS)},
    "B": {day: 50.0 * 0.99**i for i, day in enumerate(DAYS)},
}

FLAT = {name: dict.fromkeys(DAYS, 10.0) for name in "AB"}


def _entry_open(session):
    return nyse_sessions(session, session + timedelta(days=10))[DAYS[DAYS.index(session) + 1]][0]


def _row(session, weights=None, captured=None, covered=True, db_symbols=None):
    weights = {"A": 0.5, "B": -0.5} if weights is None else weights
    return SignalRowRecord(
        session=session,
        weights=weights,
        db_symbols=db_symbols or {name: name for name in weights},
        inputs_captured_at=captured or _entry_open(session) - timedelta(hours=2),
        covered=covered,
    )


def _rows(n, **by_index):
    return {day: by_index.get(f"d{i}", _row(day)) for i, day in enumerate(DAYS[:n])}


def _held(day, rows, opens=OPENS, last=DAYS[-1]):
    return held_weights(day, START, last, rows, opens)


def test_one_tranche_by_hand():
    held = _held(DAYS[1], _rows(1))  # signal d0 enters at the open of d1
    assert held == pytest.approx({"A": 0.1, "B": -0.1})


def test_the_ramp_divides_by_five_and_is_not_rescaled():
    gross = [sum(map(abs, _held(DAYS[k], _rows(k), FLAT).values())) for k in range(8)]
    assert gross == pytest.approx([0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.0, 1.0])


def test_a_tranche_drifts_with_its_prices_from_its_entry_open():
    rows = _rows(3, d1=_row(DAYS[1], weights={}), d2=_row(DAYS[2], weights={}))
    assert _held(DAYS[3], rows)["A"] == pytest.approx(0.5 / 5 * 1.01**2)


def test_each_tranche_earns_its_open_to_open_return_over_five_sessions():
    rows = {DAYS[0]: _row(DAYS[0]), **{d: _row(d, weights={}) for d in DAYS[1:8]}}
    pnl = 0.0
    for k in range(1, 8):
        held = _held(DAYS[k], rows)
        pnl += sum(w * (OPENS[s][DAYS[k + 1]] / OPENS[s][DAYS[k]] - 1) for s, w in held.items())
    whole = sum(
        w * (OPENS[s][DAYS[6]] / OPENS[s][DAYS[1]] - 1) for s, w in _row(DAYS[0]).weights.items()
    )
    assert pnl == pytest.approx(whole / 5, rel=1e-12)


def test_a_name_leaving_the_signal_stays_until_its_tranche_ends():
    rows = _rows(7, **{f"d{i}": _row(DAYS[i], weights={"A": 1.0}) for i in range(1, 7)})
    assert "B" in _held(DAYS[5], rows)
    assert "B" not in _held(DAYS[6], rows)


@pytest.mark.parametrize("dead", ["flat", "late", "not covered"])
def test_a_tranche_that_was_not_held_is_zero_and_keeps_the_divisor(dead):
    row = {
        "flat": _row(DAYS[2], weights={}),
        "late": _row(DAYS[2], captured=_entry_open(DAYS[2])),
        "not covered": _row(DAYS[2], covered=False),
    }[dead]
    assert _held(DAYS[5], _rows(5, d2=row), FLAT)["A"] == pytest.approx(0.5 * 4 / 5)


def test_late_follows_the_capture_time_alone():
    entry = _entry_open(DAYS[0])
    assert not _row(DAYS[0], captured=entry - timedelta(microseconds=1)).late
    assert _row(DAYS[0], captured=entry).late


def test_a_naive_capture_time_refuses():
    with pytest.raises(ValueError, match="time zone"):
        _row(DAYS[0], captured=datetime(2027, 1, 19, 20))


def test_a_missing_row_refuses_and_is_not_read_as_flat():
    rows = _rows(5)
    del rows[DAYS[3]]
    with pytest.raises(ValueError, match=str(DAYS[3])):
        _held(DAYS[5], rows)


def test_a_missing_or_bad_open_refuses_without_printing_a_weight():
    for bad in (None, math.nan, 0.0, -1.0):
        opens = {**OPENS, "A": {**OPENS["A"], DAYS[1]: bad}}
        with pytest.raises(ValueError, match="usable open") as error:
            _held(DAYS[2], _rows(2), opens)
        assert "0.5" not in str(error.value) and "name A" not in str(error.value)


@pytest.mark.parametrize("day", [date(2027, 1, 23), START - timedelta(days=4)])
def test_a_day_that_is_no_session_of_the_span_refuses(day):
    with pytest.raises(ValueError):
        _held(day, _rows(5))


@pytest.mark.parametrize("weights", [{"A": math.nan}, {"A": 0.0}])
def test_a_weight_that_is_zero_or_not_finite_refuses(weights):
    with pytest.raises(ValueError):
        _row(DAYS[0], weights=weights)


def test_a_row_cannot_be_changed():
    source = {"A": 0.5}
    row = _row(DAYS[0], weights=source)
    source["A"] = 0.9
    assert row.weights["A"] == 0.5
    with pytest.raises(TypeError):
        row.weights["A"] = 0.9


def test_the_book_runs_off_after_the_last_scored_signal():
    rows, last = _rows(6), DAYS[5]
    gross = [sum(abs(w) for w in _held(DAYS[k], rows, FLAT, last).values()) for k in range(6, 12)]
    assert gross == pytest.approx([1.0, 0.8, 0.6, 0.4, 0.2, 0.0])


def test_a_missing_row_inside_the_run_off_still_refuses():
    rows = _rows(6)
    del rows[DAYS[4]]
    with pytest.raises(ValueError, match=str(DAYS[4])):
        _held(DAYS[7], rows, FLAT, DAYS[5])


def test_a_segment_reads_the_prices_of_its_database_symbol():
    row = _row(DAYS[0], weights={"A~1": 0.5}, db_symbols={"A~1": "A"})
    assert _held(DAYS[1], {DAYS[0]: row}) == pytest.approx({"A": 0.1})


def test_a_weight_without_its_database_symbol_refuses():
    with pytest.raises(ValueError, match="database symbol"):
        _row(DAYS[0], weights={"A": 0.5}, db_symbols={"B": "B"})


def test_a_total_loss_is_held_at_zero_and_not_refused():
    opens = {**OPENS, "A": {**OPENS["A"], DAYS[2]: 0.0}}
    rows = _rows(2, d1=_row(DAYS[1], weights={}))
    assert _held(DAYS[2], rows, opens)["A"] == 0.0


def test_a_night_without_a_capture_is_an_uncovered_empty_row():
    row = SignalRowRecord(DAYS[0], {}, {}, None, covered=False)
    assert not row.held and not row.late
    assert _held(DAYS[1], {DAYS[0]: row}) == {}
    for weights, covered in (({}, True), ({"A": 0.5}, False)):
        with pytest.raises(ValueError, match="no capture time"):
            SignalRowRecord(DAYS[0], weights, dict.fromkeys(weights, "A"), None, covered)


def test_the_repr_shows_no_weight_and_no_name():
    assert "0.5" not in repr(_row(DAYS[0])) and "'A'" not in repr(_row(DAYS[0]))


def test_the_run_digest_reads_every_fact_and_not_the_order():
    rows = [_row(DAYS[0]), _row(DAYS[1])]
    digest = run_digest(rows)
    assert digest == run_digest(rows[::-1])
    others = [
        _row(DAYS[1], weights={"A": 0.5, "B": -0.5 + 1e-15}),
        _row(DAYS[1], covered=False),
        _row(DAYS[1], captured=_entry_open(DAYS[1]) - timedelta(hours=3)),
        _row(DAYS[1], db_symbols={"A": "A", "B": "B~2"}),
        SignalRowRecord(DAYS[1], {}, {}, None, covered=False),
        _row(DAYS[2]),
    ]
    digests = {run_digest([rows[0], other]) for other in others} | {digest}
    assert len(digests) == len(others) + 1


def test_a_run_digest_without_rows_or_with_a_session_twice_refuses():
    for rows in ([], [_row(DAYS[0]), _row(DAYS[0])]):
        with pytest.raises(ValueError):
            run_digest(rows)


def test_a_recompute_within_the_bound_is_no_revision():
    stored = _row(DAYS[0])
    again = _row(DAYS[0], weights={"A": 0.5 + 4e-7, "B": -0.5 + 4e-7})
    assert revision_problem(stored, again, max_total_difference=1e-6) is None


@pytest.mark.parametrize(
    ("changes", "word"),
    [
        ({"weights": {"A": 0.5 + 8e-7, "B": -0.5 + 8e-7}}, "weights"),
        ({"weights": {"A": 0.5, "C": -0.5}}, "names"),
        ({"weights": {}}, "names"),
        ({"db_symbols": {"A": "A", "B": "B~2"}}, "names"),
        ({"covered": False}, "covered"),
        ({"captured": datetime(2027, 1, 20, 23, tzinfo=UTC)}, "late"),
    ],
)
def test_a_real_revision_is_named_without_a_weight(changes, word):
    problem = revision_problem(_row(DAYS[0]), _row(DAYS[0], **changes), max_total_difference=1e-6)
    assert word in problem and "0.5" not in problem


def test_comparing_two_sessions_refuses():
    with pytest.raises(ValueError):
        revision_problem(_row(DAYS[0]), _row(DAYS[1]), max_total_difference=1e-6)
