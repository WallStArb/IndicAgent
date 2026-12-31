"""The loss-limit check of a frozen book (plan 188-06), on hand-computed cases."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.loss_limit import DelistingRecord, loss_limit_check
from src.intelligence.forward.positions import SignalRowRecord
from src.intelligence.forward.price_scale import FetchRecord, RecordedSplitRecord, scale_divisors

START = date(2027, 1, 19)
DAYS = list(nyse_sessions(START, date(2027, 2, 12)))


def _row(session, weights, late=False):
    hour = time(23) if not late else time(12)
    day = session if not late else session + timedelta(days=5)
    captured = datetime.combine(day, hour, tzinfo=ZoneInfo("America/New_York"))
    return SignalRowRecord(session, weights, {s: s for s in weights}, captured, covered=True)


def _one_signal(weights, late=False):
    """The first session signals `weights`; every other session is flat."""
    return {d: _row(d, weights if d == START else {}, late and d == START) for d in DAYS}


def _opens(**series):
    return {s: dict(zip(DAYS, values, strict=False)) for s, values in series.items()}


def _check(rows, opens, limit=0.05, through=DAYS[4], **changes):
    kwargs = {"delistings": {}, "delisting_return": -0.3, "already_breached": False, **changes}
    return loss_limit_check(START, DAYS[-7], limit, rows, opens, through, **kwargs)


def test_a_drawdown_at_the_limit_breaches_and_just_under_does_not():
    # One tranche of weight 1, a fifth of the book, bought at 100 on d1; d3 opens at 75.
    rows, opens = _one_signal({"A": 1.0}), _opens(A=[100, 100, 100, 75, 75])
    assert _check(rows, opens, limit=0.05).breached
    assert not _check(rows, opens, limit=0.0501).breached


def test_the_drawdown_is_from_the_peak():
    rows, opens = _one_signal({"A": 1.0}), _opens(A=[100, 100, 150, 100, 100])
    got = _check(rows, opens, limit=0.09)  # up 0.10, then down 0.10; the total is zero
    assert got.evaluated and got.breached


def test_a_short_loses_when_the_price_rises():
    assert _check(_one_signal({"A": -1.0}), _opens(A=[100, 100, 130, 130, 130])).breached


def test_a_breach_stays_after_a_recovery_and_from_an_earlier_run():
    rows = _one_signal({"A": 1.0})
    assert _check(rows, _opens(A=[100, 100, 60, 100, 100])).breached
    calm = _opens(A=[100] * 5)
    assert not _check(rows, calm).breached
    assert _check(rows, calm, already_breached=True).breached


def test_a_late_row_with_weights_contributes_nothing():
    got = _check(_one_signal({"A": 1.0}, late=True), _opens(A=[100, 100, 10, 10, 10]))
    assert got.evaluated and not got.breached and got.n_late == 1


def test_a_single_missing_open_carries_the_last_value_and_is_counted():
    opens = _opens(A=[100, 100, None, 98, 98], C=[100] * 5)
    got = _check(_one_signal({"A": 0.5, "C": 0.5}), opens)
    assert got.evaluated and not got.breached and got.n_carried == 1


def test_a_delisting_is_booked_at_the_frozen_return():
    rows = _one_signal({"A": 1.0})
    opens = _opens(A=[100, 100, 100], B=[10] * 5)
    gone = {"A": DelistingRecord(last_session=DAYS[2])}
    assert _check(rows, opens, limit=0.06, delistings=gone).breached  # 0.3 / 5
    assert not _check(rows, opens, limit=0.0601, delistings=gone).breached


def test_a_session_without_any_needed_price_is_not_evaluated_and_not_no_breach():
    # B has a price that day, but the book does not hold B.
    opens = _opens(A=[100, 100, None, 100, 100], B=[10] * 5)
    got = _check(_one_signal({"A": 1.0}), opens)
    assert (got.evaluated, got.breached) == (False, None)
    assert _check(_one_signal({"A": 1.0}), opens, already_breached=True).breached is True


def test_a_session_without_prices_does_not_hide_a_breach_elsewhere():
    for prices in ([100, 100, 10, 10, None], [100, 100, None, 10, 10]):
        got = _check(_one_signal({"A": 1.0}), _opens(A=prices))
        assert (got.evaluated, got.breached) == (False, True)


def test_a_flat_book_needs_no_prices():
    got = _check(_one_signal({}), {})
    assert (got.evaluated, got.breached) == (True, False)


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), 0.0, -5.0])
def test_a_bad_open_is_carried_and_neither_hides_nor_makes_a_breach(bad):
    rows = _one_signal({"A": 0.5, "C": 0.5})
    calm = _check(rows, _opens(A=[100, 100, bad, 100, 100], C=[100] * 5))
    assert (calm.evaluated, calm.breached, calm.n_carried) == (True, False, 1)
    fall = _check(rows, _opens(A=[100, 100, bad, 100, 100], C=[100, 100, 100, 10, 10]))
    assert fall.breached


def test_a_name_without_an_entry_open_is_not_bought_at_a_stale_price():
    opens = _opens(A=[100, None, 50, 50, 50], C=[100] * 5)
    got = _check(_one_signal({"A": 0.5, "C": 0.5}), opens)
    assert (got.evaluated, got.breached, got.n_not_entered) == (True, False, 1)


@pytest.mark.parametrize("delisting_return", [-1.0, -0.3])
def test_a_name_delisted_before_its_entry_is_not_bought(delisting_return):
    gone = {"A": DelistingRecord(last_session=START)}
    got = _check(
        _one_signal({"A": 0.5, "C": 0.5}),
        _opens(A=[100], C=[100] * 5),
        delistings=gone,
        delisting_return=delisting_return,
    )
    assert (got.evaluated, got.breached, got.n_not_entered) == (True, False, 1)


def test_a_delisting_held_by_two_tranches_books_both_once():
    rows = _one_signal({"A": 1.0})
    rows[DAYS[1]] = _row(DAYS[1], {"A": 1.0})
    gone = {"A": DelistingRecord(last_session=DAYS[2])}
    opens = _opens(A=[100] * 3)
    assert _check(rows, opens, limit=0.399, delistings=gone, delisting_return=-1.0).breached
    assert not _check(rows, opens, limit=0.401, delistings=gone, delisting_return=-1.0).breached


def test_the_last_tranche_is_followed_to_its_exit():
    last = DAYS[-7]
    rows = {d: _row(d, {"A": 1.0} if d == last else {}) for d in DAYS if d <= last}
    prices = [100.0] * (len(DAYS) - 1) + [50.0]  # the fall is on the last held session
    got = _check(rows, _opens(A=prices), through=DAYS[-1])
    assert got.evaluated and got.breached


def test_a_name_never_priced_is_counted_and_not_bought():
    got = _check(_one_signal({"A": 0.5, "C": 0.5}), _opens(C=[100] * 5))
    assert (got.evaluated, got.breached, got.n_not_entered) == (True, False, 1)


@pytest.mark.parametrize("limit", [0.0, -1.0, float("nan")])
def test_a_meaningless_limit_refuses(limit):
    with pytest.raises(ValueError):
        _check(_one_signal({"A": 1.0}), _opens(A=[100] * 5), limit=limit)


def test_the_result_holds_no_profit():
    got = _check(_one_signal({"A": 1.0}), _opens(A=[100, 100, 90, 90, 90]))
    assert set(got.__dataclass_fields__) == {
        "evaluated",
        "breached",
        "n_sessions",
        "n_carried",
        "n_not_entered",
        "n_unsold",
        "n_late",
    }


def test_an_exit_without_an_open_waits_for_the_next_one():
    rows = _one_signal({"A": 0.5, "C": 0.5})  # bought on d1, due out on d6
    steady = [100] * 9
    fall = _opens(A=[100] * 6 + [None, 1, 1], C=steady)
    got = _check(rows, fall, through=DAYS[8])
    assert (got.breached, got.n_carried) == (True, 1)
    sold = _opens(A=[100] * 7 + [1, 1], C=steady)  # sold on d6, so the fall is not ours
    assert not _check(rows, sold, through=DAYS[8]).breached


def test_an_exit_without_an_open_books_the_delisting():
    rows = _one_signal({"A": 0.5, "C": 0.5})
    opens = _opens(A=[100] * 6, C=[100] * 9)
    gone = {"A": DelistingRecord(last_session=DAYS[6])}
    got = _check(rows, opens, through=DAYS[8], delistings=gone, delisting_return=-1.0)
    assert got.breached


@pytest.mark.parametrize("bad", [float("nan"), 0.1, -1.5])
def test_a_meaningless_delisting_return_refuses(bad):
    with pytest.raises(ValueError):
        _check(_one_signal({"A": 1.0}), _opens(A=[100] * 5), delisting_return=bad)


def test_a_split_recorded_late_inside_a_held_tranche_gives_no_false_loss():
    sessions = nyse_sessions(DAYS[0], DAYS[-1])
    night = [sessions[day][1] + timedelta(hours=3) for day in DAYS]
    served = {k: [200.0 if i <= 3 and k <= 3 else 100.0 for i in range(k + 1)] for k in range(14)}
    fetches = [
        FetchRecord(night[k], {DAYS[i]: served[k][i] for i in range(max(0, k - first), k + 1)})
        for k in range(14)
        for first in ([0, 12] if k == 13 else [0])
    ]
    split = RecordedSplitRecord("a", DAYS[3], 2.0, night[12])  # nine sessions after it happened
    divisors = scale_divisors(fetches, [split], night[13], tolerance=0.01)
    assert None not in divisors
    opens = {}
    for fetch, own in zip(fetches, divisors, strict=True):
        opens |= {day: price / own[day] for day, price in fetch.closes.items()}
    rows = _one_signal({"A": 1.0})
    got = _check(rows, {"A": opens}, limit=0.001, through=DAYS[13])
    assert (got.evaluated, got.breached) == (True, False)
    raw = {day: fetch.closes[day] for fetch in fetches[:14] for day in fetch.closes}
    assert _check(rows, {"A": raw}, limit=0.001, through=DAYS[13]).breached


def test_one_halted_name_past_its_exit_does_not_make_the_check_not_evaluated():
    rows = _one_signal({"A": 0.5, "C": 0.5})
    halted = _opens(A=[100] * 6 + [None] * 3, C=[100] * 9)
    got = _check(rows, halted, through=DAYS[8])
    assert (got.evaluated, got.breached, got.n_unsold) == (True, False, 1)
    resumed = _opens(A=[100] * 6 + [None, None, 100], C=[100] * 9)
    assert _check(rows, resumed, through=DAYS[8]).n_unsold == 0


def test_an_outage_on_the_exit_session_is_still_not_evaluated():
    rows = _one_signal({"A": 0.5, "C": 0.5})
    got = _check(rows, _opens(A=[100] * 6, C=[100] * 6), through=DAYS[6])
    assert (got.evaluated, got.breached, got.n_unsold) == (False, None, 2)
