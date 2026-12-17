"""The sip_raw kind gate, the sip_adj canonical kind and the ex_date rule for sip_rth winners
(todo 770). SITM and AAOX numbers are measured (3-for-1, ex 2026-12-07; 1-for-16, ex 2026-12-02)."""

from datetime import UTC, date, datetime

import pytest

from services.bar_selection import read_cutovers
from src.intelligence.bars.selection import (
    SESSION_BOUND_KINDS,
    Candidate,
    CutoverRow,
    PolicyRow,
    cutovers_known_at,
    select_slots,
)
from src.intelligence.bars.split_rescale import (
    SplitEventConflict,
    SplitRow,
    canonicalize_winners,
    ex_dated_splits_known_at,
    routed_splits_known_at,
    serve_session,
    splits_known_at,
)
from src.intelligence.bars.vendor_kind import (
    alpaca_kind_for_feed,
    canonical_kind_for_raw,
    raw_kind_for_canonical,
    volume_basis,
)

KIND_ORDER = {"sip_rth": 10, "sip_raw": 16}
POLICY = [PolicyRow("5m", None, date(2000, 1, 1), None, "alpaca", None)]
RECORDED = datetime(2026, 12, 9, tzinfo=UTC)
HORIZON = datetime(2026, 12, 16, tzinfo=UTC)
LATE_SERVE = datetime(2026, 12, 15, 5, tzinfo=UTC)


def _ts(month_day: str) -> datetime:
    return datetime.fromisoformat(f"2026-{month_day}T20:00:00+00:00")


def _bar(day, close, kind="sip_rth", served=LATE_SERVE, symbol="SITM"):
    return Candidate(
        _ts(day), symbol, "5m", "alpaca", kind, close, close, close, close, 300, served_at=served
    )


# as stored, with the measured serve times
SITM_STORED = [
    _bar("11-30", 445.04, served=datetime(2026, 12, 1, 4, 47, 5, tzinfo=UTC)),
    _bar("12-01", 467.59, served=datetime(2026, 12, 2, 4, 48, 52, tzinfo=UTC)),
    _bar("12-02", 151.72, served=datetime(2026, 12, 7, 4, 47, 13, tzinfo=UTC)),
]
SITM_MARKET = SplitRow(date(2026, 12, 4), 3.0, RECORDED, True, ex_date=date(2026, 12, 7))
SITM_ROUTE = SplitRow(date(2026, 12, 1), 3.0, RECORDED, False, frozenset({("alpaca", "sip_rth")}))


def _select(candidates, splits=(), cutover=None, horizon=HORIZON):
    symbol = candidates[0].symbol
    cutovers = {} if cutover is None else {(symbol, "5m"): cutover}
    winners = select_slots(candidates, POLICY, KIND_ORDER, cutovers).winners
    return canonicalize_winners(
        winners,
        {symbol: splits_known_at(splits, horizon)},
        {symbol: routed_splits_known_at(splits, horizon)},
        {symbol: ex_dated_splits_known_at(splits, horizon, "5m")},
    )


def test_kind_names():
    assert alpaca_kind_for_feed("sip", "none") == "sip_raw"
    with pytest.raises(ValueError):
        alpaca_kind_for_feed("iex", "none")
    with pytest.raises(ValueError):
        alpaca_kind_for_feed("sip", "all")
    assert canonical_kind_for_raw("alpaca", "sip_raw") == "sip_adj"
    assert raw_kind_for_canonical("alpaca", "sip_adj", "5m") == "sip_raw"
    assert volume_basis("alpaca", "sip_adj") == volume_basis("alpaca", "sip_rth")
    assert "sip_raw" in SESSION_BOUND_KINDS


def test_sip_raw_extended_hours_is_off_grid():
    early = Candidate(
        datetime(2026, 11, 30, 12, tzinfo=UTC), "SITM", "5m", "alpaca", "sip_raw", 1, 1, 1, 1, 1
    )
    assert select_slots([early], POLICY, KIND_ORDER, {}).n_off_grid == 1


def test_without_a_cutover_sip_raw_is_excluded_not_a_policy_gap():
    raw = _bar("11-30", 445.04, kind="sip_raw")
    outcome = select_slots([raw], POLICY, KIND_ORDER)
    assert (outcome.winners, outcome.n_excluded, outcome.n_unselected) == ([], 1, 0)


def test_kind_absent_from_cvr_is_harmless_until_a_cutover():
    rows = [_bar("11-30", 445.04), _bar("11-30", 445.04, kind="sip_raw")]
    assert select_slots(rows, POLICY, {"sip_rth": 10}).winners == rows[:1]


def test_from_session_splits_the_series_and_there_is_no_fallback():
    rows = [
        _bar("11-30", 1.0),
        _bar("11-30", 2.0, kind="sip_raw"),
        _bar("12-01", 3.0),
        _bar("12-01", 4.0, kind="sip_raw"),
        _bar("12-02", 5.0),
    ]
    outcome = select_slots(rows, POLICY, KIND_ORDER, {("SITM", "5m"): date(2026, 12, 1)})
    assert [(w.kind, w.close) for w in outcome.winners] == [("sip_rth", 1.0), ("sip_raw", 4.0)]
    assert outcome.n_excluded == 1


def test_a_cutover_of_another_timeframe_does_not_apply():
    rows = [_bar("11-30", 1.0), _bar("11-30", 2.0, kind="sip_raw")]
    outcome = select_slots(rows, POLICY, KIND_ORDER, {("SITM", "1d"): date(2026, 1, 1)})
    assert [w.kind for w in outcome.winners] == ["sip_rth"]


def test_cutovers_are_read_at_the_horizon():
    first = CutoverRow("a", "SITM", "5m", date(2026, 11, 16), RECORDED, None)
    moved = CutoverRow("b", "SITM", "5m", date(2026, 12, 1), HORIZON, "a")
    revert = CutoverRow("c", "SITM", "5m", None, LATE_SERVE.replace(day=17), "b")
    rows = [first, moved, revert]
    assert cutovers_known_at(rows, RECORDED.replace(day=8)) == {}
    assert cutovers_known_at(rows, LATE_SERVE) == {("SITM", "5m"): date(2026, 11, 16)}
    assert cutovers_known_at(rows, HORIZON) == {("SITM", "5m"): date(2026, 12, 1)}
    assert cutovers_known_at(rows, LATE_SERVE.replace(day=18)) == {}


def test_two_cutovers_in_force_raise():
    rows = [CutoverRow(i, "SITM", "5m", date(2026, 12, 1), RECORDED, None) for i in "ab"]
    with pytest.raises(ValueError, match="more than one"):
        cutovers_known_at(rows, HORIZON)


class _Cursor:
    def __init__(self, exists):
        self.exists, self.sql = exists, []

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchall(self):
        return [(self.exists,)] if "to_regclass" in self.sql[-1] else []


def test_an_unmigrated_database_is_never_asked_for_the_table():
    cur = _Cursor(exists=False)
    assert read_cutovers(cur, "SITM", "5m", HORIZON) == {}
    assert len(cur.sql) == 1


@pytest.mark.parametrize(
    ("served", "session"),
    [
        (datetime(2026, 12, 2, 4, 48, tzinfo=UTC), date(2026, 12, 2)),
        (datetime(2026, 12, 7, 4, 47, tzinfo=UTC), date(2026, 12, 7)),
        (datetime(2026, 12, 7, 14, 30, tzinfo=UTC), date(2026, 12, 7)),
        (datetime(2026, 12, 7, 15, 0, tzinfo=UTC), date(2026, 12, 8)),
    ],
)
def test_serve_session(served, session):
    assert serve_session(served) == session


@pytest.mark.parametrize("horizon", [HORIZON, datetime(2026, 12, 3, tzinfo=UTC)])
def test_no_records_and_no_ex_dates_is_the_previous_selection(horizon):
    split = SplitRow(date(2026, 12, 4), 3.0, RECORDED, True)
    with_new_rows = [*SITM_STORED, *(_bar(d, 9.0, kind="sip_raw") for d in ("11-30", "12-02"))]
    assert _select(with_new_rows, [split], horizon=horizon) == SITM_STORED
    routed = _select(SITM_STORED, [SITM_ROUTE], horizon=horizon)
    expected = [445.04 / 3, 467.59 / 3, 151.72] if horizon == HORIZON else [445.04, 467.59, 151.72]
    assert [w.close for w in routed] == expected


@pytest.mark.parametrize("splits", [(), (SITM_MARKET,)])
@pytest.mark.parametrize("horizon", [HORIZON, datetime(2026, 12, 3, tzinfo=UTC)])
def test_sip_raw_before_and_after_a_split_with_and_without_the_row(splits, horizon):
    served_raw = [
        _bar("11-30", 445.04, kind="sip_raw"),
        _bar("12-02", 455.15, kind="sip_raw"),
        _bar("12-07", 151.0, kind="sip_raw"),
    ]
    out = _select(served_raw, splits, cutover=date(2026, 11, 16), horizon=horizon)
    scale = 3.0 if splits and horizon == HORIZON else 1.0
    assert {w.kind for w in out} == {"sip_adj"}
    assert [w.close for w in out] == [445.04 / scale, 455.15 / scale, 151.0]
    assert [w.volume for w in out] == [300 * scale, 300 * scale, 300]


def test_reserving_the_same_raw_bar_later_selects_an_identical_row():
    early = _bar("11-30", 445.04, kind="sip_raw", served=datetime(2026, 12, 1, 5, tzinfo=UTC))
    late = _bar("11-30", 445.04, kind="sip_raw")
    cut = date(2026, 11, 16)
    assert _select([early], [SITM_MARKET], cut) == _select([late], [SITM_MARKET], cut)


def test_aaox_reverse_split():
    bar = _bar("11-30", 1.0997, kind="sip_raw", symbol="AAOX")
    before = _select([bar], cutover=date(2026, 11, 16))
    assert before[0].close == 1.0997
    split = SplitRow(date(2026, 12, 1), 1 / 16, RECORDED, True)
    after = _select([bar], [split], cutover=date(2026, 11, 16))
    assert after[0].close == pytest.approx(17.6, abs=0.01)


def test_sitm_after_the_ex_date_is_recorded_divides_once():
    out = _select(SITM_STORED, [SITM_MARKET])
    assert [w.kind for w in out] == ["sip_rth"] * 3
    assert [w.close for w in out] == [445.04 / 3, 467.59 / 3, 151.72]


def test_row_served_after_the_ex_date_is_not_divided():
    out = _select([_bar("11-30", 148.35)], [SITM_MARKET])
    assert out[0].close == 148.35


def test_null_ex_date_never_divides_sip_rth():
    split = SplitRow(date(2026, 12, 4), 3.0, RECORDED, True)
    assert _select(SITM_STORED, [split]) == SITM_STORED


def test_missing_served_at_raises_when_a_split_covers_the_bar():
    with pytest.raises(ValueError, match="no served_at"):
        _select([_bar("11-30", 445.04, served=None)], [SITM_MARKET])


def test_ex_date_rule_is_5m_only():
    assert ex_dated_splits_known_at([SITM_MARKET], HORIZON, "1d") == []


def test_ex_dated_row_beside_a_live_route_for_its_event_is_refused():
    with pytest.raises(SplitEventConflict):
        ex_dated_splits_known_at([SITM_MARKET, SITM_ROUTE], HORIZON, "5m")


def test_a_route_naming_sip_rth_on_the_ex_dated_row_itself_is_refused():
    row = SplitRow(
        date(2026, 12, 4),
        3.0,
        RECORDED,
        True,
        frozenset({("alpaca", "sip_rth")}),
        date(2026, 12, 7),
    )
    with pytest.raises(SplitEventConflict):
        ex_dated_splits_known_at([row], HORIZON, "5m")


def test_a_route_of_an_earlier_event_is_untouched_and_composes():
    clbk = SplitRow(date(2026, 7, 17), 2.0, RECORDED, False, frozenset({("alpaca", "sip_rth")}))
    earlier = SplitRow(date(2026, 9, 1), 5.0, RECORDED, True)
    rows = [clbk, earlier, SITM_MARKET]
    assert ex_dated_splits_known_at(rows, HORIZON, "5m") == [SITM_MARKET]
    old = Candidate(
        datetime(2026, 7, 16, 19, tzinfo=UTC), "SITM", "5m", "alpaca", "sip_rth",
        60.0, 60.0, 60.0, 60.0, 10, served_at=datetime(2026, 7, 17, 5, tzinfo=UTC),
    )  # fmt: skip
    assert _select([old], rows)[0].close == 60.0 / 6.0
