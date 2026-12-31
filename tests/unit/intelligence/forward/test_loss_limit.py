"""The loss-limit check of a frozen book (plan 188-06), on hand-computed cases."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.loss_limit import DelistingRecord, loss_limit_check
from src.intelligence.forward.positions import SignalRowRecord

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
    opens = _opens(A=[100, 100, None, 98, 98], B=[10] * 5)
    got = _check(_one_signal({"A": 1.0}), opens)
    assert got.evaluated and not got.breached and got.n_carried == 1


def test_a_delisting_is_booked_at_the_frozen_return():
    rows = _one_signal({"A": 1.0})
    opens = _opens(A=[100, 100, 100], B=[10] * 5)
    gone = {"A": DelistingRecord(last_session=DAYS[2])}
    assert _check(rows, opens, limit=0.06, delistings=gone).breached  # 0.3 / 5
    assert not _check(rows, opens, limit=0.0601, delistings=gone).breached


def test_a_session_without_any_price_is_not_evaluated_and_not_no_breach():
    opens = _opens(A=[100, 100, None, 100, 100])
    got = _check(_one_signal({"A": 1.0}), opens)
    assert (got.evaluated, got.breached) == (False, None)
    assert _check(_one_signal({"A": 1.0}), opens, already_breached=True).breached is True


def test_the_last_tranche_is_followed_to_its_exit():
    last = DAYS[-7]
    rows = {d: _row(d, {"A": 1.0} if d == last else {}) for d in DAYS if d <= last}
    prices = [100.0] * (len(DAYS) - 1) + [50.0]  # the fall is on the last held session
    got = _check(rows, _opens(A=prices), through=DAYS[-1])
    assert got.evaluated and got.breached


def test_a_name_never_priced_refuses_without_its_name():
    with pytest.raises(ValueError) as error:
        _check(_one_signal({"QQXX": 1.0}), _opens(B=[10] * 5))
    assert "QQXX" not in str(error.value)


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
        "n_late",
    }
