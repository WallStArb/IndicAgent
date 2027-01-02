"""Tests for src/intelligence/bars/selection.py and services/bar_selection.py (phase 191 plan 02)."""

from __future__ import annotations

import random
from datetime import UTC, date, datetime, timedelta

import pytest

import services.bar_selection as bs
from services.bar_selection import SelectionResult, select_and_write
from src.intelligence.bars.selection import (
    Candidate,
    PolicyRow,
    partition_session,
    rank_vendors,
    rth_grid_stamps,
    select_all,
    select_slot,
    select_slots,
    session_date,
)

KIND_ORDER = {
    "named": 1,
    "venue": 2,
    "continuous": 3,
    "generic": 5,
    "smart_adjusted": 7,
    "sip_rth": 10,
    "iex_rth": 12,
}
T0 = datetime(2026, 10, 12, 14, 30, tzinfo=UTC)
DEFAULT = PolicyRow("5m", None, date(2020, 1, 1), None, "ibkr", "alpaca")


def _cand(vendor="ibkr", kind="named", i=0, symbol="SPY", close=10.0, volume=100):
    return Candidate(
        T0 + timedelta(minutes=5 * i), symbol, "5m", vendor, kind, 9.0, 11.0, 8.5, close, volume
    )


def test_rank_symbol_row_beats_default_and_lists_fallback():
    spy = PolicyRow("5m", "SPY", date(2026, 1, 1), None, "alpaca", None)
    assert rank_vendors([DEFAULT, spy], "SPY", "5m", date(2026, 10, 1)) == ["alpaca"]
    assert rank_vendors([DEFAULT, spy], "QQQ", "5m", date(2026, 10, 1)) == ["ibkr", "alpaca"]
    assert rank_vendors([DEFAULT, spy], "SPY", "5m", date(2025, 12, 31)) == ["ibkr", "alpaca"]


def test_rank_end_date_is_exclusive_and_gap_raises():
    closed = PolicyRow("5m", None, date(2026, 1, 1), date(2026, 6, 1), "ibkr", None)
    assert rank_vendors([closed], "SPY", "5m", date(2026, 5, 31)) == ["ibkr"]
    with pytest.raises(LookupError, match="no bar_source_policy"):
        rank_vendors([closed], "SPY", "5m", date(2026, 6, 1))
    with pytest.raises(LookupError):
        rank_vendors([closed], "SPY", "1m", date(2026, 5, 31))


def test_select_prefers_ranking_then_kind_order():
    held = [_cand("alpaca", "sip_rth"), _cand("ibkr", "generic"), _cand("ibkr", "venue")]
    assert select_slot(held, ["ibkr", "alpaca"], KIND_ORDER).kind == "venue"
    assert select_slot(held, ["alpaca", "ibkr"], KIND_ORDER).vendor == "alpaca"


def test_select_never_picks_unranked_derived_or_adjusted():
    assert select_slot([_cand("alpaca", "sip_rth")], ["ibkr"], KIND_ORDER) is None
    assert select_slot([_cand("derived", "named")], ["derived", "ibkr"], KIND_ORDER) is None
    assert select_slot([_cand("ibkr", "smart_adjusted")], ["ibkr"], KIND_ORDER) is None
    assert select_slot([], ["ibkr"], KIND_ORDER) is None


def test_select_falls_to_next_vendor_when_primary_has_no_row():
    assert (
        select_slot([_cand("alpaca", "sip_rth")], ["ibkr", "alpaca"], KIND_ORDER).vendor == "alpaca"
    )


def test_select_unknown_kind_raises():
    with pytest.raises(KeyError, match="mystery"):
        select_slot([_cand("ibkr", "mystery")], ["ibkr"], KIND_ORDER)


def test_selection_is_order_independent():
    rng = random.Random(7)
    cands = [
        _cand(v, k, i, close=float(10 + j))
        for i in range(20)
        for j, (v, k) in enumerate(
            [("ibkr", "named"), ("ibkr", "venue"), ("alpaca", "sip_rth"), ("ibkr", "generic")]
        )
        if rng.random() < 0.7
    ]
    expected = select_all(cands, [DEFAULT], KIND_ORDER)
    assert expected
    for seed in range(25):
        shuffled = cands[:]
        random.Random(seed).shuffle(shuffled)
        assert select_all(shuffled, [DEFAULT], KIND_ORDER) == expected


def test_lower_ranked_arrival_changes_nothing():
    primary = _cand("ibkr", "named", close=10.0)
    before = select_all([primary], [DEFAULT], KIND_ORDER)
    after = select_all([primary, _cand("alpaca", "sip_rth", close=99.0)], [DEFAULT], KIND_ORDER)
    assert before == after


# --- the writer, against a fake connection -----------------------------------------------------


class FakeCursor:
    def __init__(self, raw, canonical, splits=()):
        self.raw, self.canonical, self.splits = raw, canonical, list(splits)
        self.executed: list[tuple[str, list]] = []
        self._result: list[tuple] = []
        self.doubted = False
        self.split_held = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, list(params or ())))
        if "bar_hold_current" in sql:
            self._result = [(self.split_held if "timeframe = '5m'" in sql else self.doubted,)]
        elif "FROM ohlcv_raw" in sql:
            self._result = [
                (
                    c.timestamp,
                    c.symbol,
                    c.timeframe,
                    c.vendor,
                    c.kind,
                    c.open,
                    c.high,
                    c.low,
                    c.close,
                    c.volume,
                )
                for c in self.raw
            ]
        elif "FROM corporate_action_current" in sql:
            # (effective_date, factor, recorded_at, inferred_by, rows_file[, unadjusted_routes])
            self._result = [(*row, None) if len(row) == 5 else row for row in self.splits]
        elif "FROM market_data_ohlcv" in sql:
            self._result = self.canonical
        else:
            self._result = []

    def fetchone(self):
        return self._result[0]

    def fetchall(self):
        return self._result


class FakeConn:
    def __init__(self, raw, canonical=(), splits=()):
        self.cur = FakeCursor(raw, list(canonical), splits)

    def cursor(self):
        return self.cur


def _canon(ts, vendor="ibkr", kind="named"):
    """A stored canonical row, as _READ_CANONICAL_SQL returns it."""
    return (ts, 1.0, 1.0, 1.0, 1.0, 1.0, vendor, kind)


def _retracted(conn):
    """Every stamp the writer's retraction DELETEs name, in statement order."""
    deletes = [p for s, p in conn.cur.executed if s.startswith("DELETE FROM market_data_ohlcv")]
    return [ts for p in deletes for ts in p[2]]


def _run(conn, **kw):
    args = dict(
        symbols=["SPY"],
        timeframe="5m",
        start=T0 - timedelta(days=1),
        end=T0 + timedelta(days=1),
        policy_rows=[DEFAULT],
        kind_order=KIND_ORDER,
        batch_rows=1000,
    )
    args.update(kw)
    return select_and_write(conn, **args)


def _inserts(conn):
    return [(s, p) for s, p in conn.cur.executed if s.startswith("INSERT INTO market_data_ohlcv")]


def test_writer_inserts_new_winner_with_vendor_and_kind():
    conn = FakeConn([_cand("ibkr", "named"), _cand("alpaca", "sip_rth", close=99.0)])
    assert _run(conn) == SelectionResult(1, 0, 0, 0)
    ((sql, params),) = _inserts(conn)
    assert "DO UPDATE" in sql  # new slots carry the upsert tail too (plan 191-07 review)
    assert params[-2:] == ["ibkr", "named"] and params[6] == 10.0


def test_writer_replaces_changed_and_skips_unchanged():
    c0, c1 = _cand(i=0), _cand(i=1, close=12.0)
    canonical = [
        (c0.timestamp, 9.0, 11.0, 8.5, 10.0, 100, "ibkr", "named"),
        (c1.timestamp, 9.0, 11.0, 8.5, 10.0, 100, "ibkr", "named"),
    ]
    conn = FakeConn([c0, c1], canonical)
    assert _run(conn) == SelectionResult(0, 1, 1, 0)
    ((sql, params),) = _inserts(conn)
    assert "DO UPDATE" in sql and params[6] == 12.0
    assert not any(s.startswith("UPDATE") for s, _ in conn.cur.executed)


def test_writer_skips_null_volume_winner_without_substituting():
    conn = FakeConn([_cand("ibkr", "named", volume=None), _cand("alpaca", "sip_rth")])
    assert _run(conn) == SelectionResult(0, 0, 0, 1)
    assert _inserts(conn) == []


def test_writer_refuses_non_direct_timeframes_and_missing_policy():
    for tf in ("1d", "15m", "1h"):
        with pytest.raises(ValueError, match="direct timeframes"):
            _run(FakeConn([]), timeframe=tf)
    with pytest.raises(LookupError):
        _run(FakeConn([_cand()]), policy_rows=[])


# --- plan 191-07 review amendments: session rule, session-date spans, lock, unselected counts ----


def _at(ts, vendor="alpaca", kind="sip_rth", symbol="SPY", tf="5m", volume=100):
    return Candidate(ts, symbol, tf, vendor, kind, 9.0, 11.0, 8.5, 10.0, volume)


def test_rth_grid_is_open_inclusive_close_exclusive_with_early_closes():
    stamps = rth_grid_stamps("5m", 2025, 2026)
    day = {s for s in stamps if s.date() == date(2026, 10, 12)}
    assert len(day) == 78  # a full session: 09:30 to 15:55 EDT
    assert datetime(2026, 10, 12, 13, 30, tzinfo=UTC) in stamps  # 09:30 EDT open
    assert datetime(2026, 10, 12, 19, 55, tzinfo=UTC) in stamps  # 15:55 EDT, last bar
    assert datetime(2026, 10, 12, 20, 0, tzinfo=UTC) not in stamps  # the close itself
    assert datetime(2026, 10, 12, 13, 25, tzinfo=UTC) not in stamps  # pre-market
    # 2025-11-28 closes 13:00 EST: last bar 12:55 EST = 17:55 UTC
    assert datetime(2025, 11, 28, 17, 55, tzinfo=UTC) in stamps
    assert datetime(2025, 11, 28, 18, 0, tzinfo=UTC) not in stamps
    assert len({s for s in stamps if s.date() == date(2025, 11, 28)}) == 42  # 09:30 to 12:55 EST


def test_extended_hours_candidates_never_enter_selection():
    pre = datetime(2026, 10, 12, 8, 30, tzinfo=UTC)  # 04:30 EDT
    post = datetime(2026, 10, 12, 20, 5, tzinfo=UTC)  # 16:05 EDT
    in_session = _at(T0)
    kept, dropped = partition_session([_at(pre), in_session, _at(post)])
    assert kept == [in_session] and len(dropped) == 2
    outcome = select_slots([_at(pre), in_session, _at(post)], [DEFAULT], KIND_ORDER)
    assert [c.timestamp for c in outcome.winners] == [T0]
    assert outcome.n_off_grid == 2


def test_iex_rth_is_kept_in_raw_but_never_selected():
    """iex_rth (Alpaca feed=iex) is IEX prints only: SPY 5m volume about 4% of consolidated
    (measured 2026-10-26). Raw keeps it; selection never picks it until a basis study admits it,
    so an IEX-only session can never fill canonical as the alpaca fallback."""
    iex = _at(T0, kind="iex_rth")
    assert select_slot([iex], ["alpaca"], KIND_ORDER) is None
    assert select_slot([iex], ["ibkr", "alpaca"], KIND_ORDER) is None
    both = [_at(T0, kind="sip_rth"), _at(T0, kind="iex_rth", volume=99)]
    assert select_slot(both, ["alpaca"], KIND_ORDER).kind == "sip_rth"
    outcome = select_slots([iex], [DEFAULT], KIND_ORDER)
    assert outcome.winners == [] and (outcome.n_unselected, outcome.n_excluded) == (0, 1)


def test_ibkr_own_session_is_not_filtered_by_the_calendar():
    # IBKR serves bars to 16:00 ET on an early-close day; canonical holds them (CMCSA 2007-12-24).
    after_early_close = datetime(2007, 12, 24, 18, 5, tzinfo=UTC)
    stamp = _at(after_early_close, vendor="ibkr", kind="named")
    old = PolicyRow("5m", None, date(2000, 1, 1), None, "ibkr", "alpaca")
    assert select_all([stamp], [old], KIND_ORDER) == [stamp]
    assert select_all([_at(after_early_close)], [old], KIND_ORDER) == []  # sip_rth is bound


def test_no_session_grid_for_other_timeframes():
    one_minute = _at(
        datetime(2026, 10, 12, 8, 30, tzinfo=UTC), vendor="ibkr", kind="named", tf="1m"
    )
    policy = PolicyRow("1m", None, date(2020, 1, 1), None, "ibkr", None)
    assert select_all([one_minute], [policy], KIND_ORDER) == [one_minute]


def test_policy_span_matches_the_session_date_not_the_utc_date():
    # 19:30 EST on 2026-11-02 is 00:30 UTC on 2026-11-03: the 11-02 session.
    stamp = datetime(2026, 11, 3, 0, 30, tzinfo=UTC)
    assert session_date(stamp) == date(2026, 11, 2)
    span = PolicyRow("5m", "SPY", date(2026, 10, 1), date(2026, 11, 3), "alpaca", "ibkr")
    ranking = rank_vendors([DEFAULT, span], "SPY", "5m", session_date(stamp))
    assert ranking == ["alpaca", "ibkr"]
    # an in-session stamp keeps its UTC date as the session date (EDT, same date)
    assert session_date(T0) == date(2026, 10, 12)


def test_unselected_counts_a_slot_no_ranked_vendor_holds():
    ibkr_only = PolicyRow("5m", None, date(2020, 1, 1), None, "ibkr", None)
    outcome = select_slots(
        [_cand("alpaca", "sip_rth", i=0), _cand("ibkr", "named", i=1)], [ibkr_only], KIND_ORDER
    )
    assert (outcome.n_slots, outcome.n_unselected, len(outcome.winners)) == (2, 1, 1)


def test_unselected_slot_names_the_vendors_that_hold_a_selectable_row():
    ibkr_only = PolicyRow("5m", None, date(2020, 1, 1), None, "ibkr", None)
    outcome = select_slots(
        [
            _cand("massive", "sip_flat", i=0),
            _cand("alpaca", "sip_rth", i=1),
            _cand("massive", "sip_flat", i=1),
            _cand("alpaca", "iex_rth", i=2),
            _cand("massive", "sip_flat", i=2),
        ],
        [ibkr_only],
        {**KIND_ORDER, "sip_flat": 11},
    )
    # slot 2's iex_rth is never selected, so that slot is not alpaca's gap
    # keyed by (vendors holding a selectable row, slot on the regular-hours grid)
    assert outcome.unselected_vendors == {
        (frozenset({"massive"}), True): 2,
        (frozenset({"alpaca", "massive"}), True): 1,
    }


def test_unselected_slot_off_the_session_grid_is_marked_off_hours():
    ibkr_only = PolicyRow("5m", None, date(2020, 1, 1), None, "ibkr", None)
    post = Candidate(
        datetime(2026, 10, 12, 21, 0, tzinfo=UTC),
        "SPY",
        "5m",
        "massive",
        "sip_flat",
        9.0,
        11.0,
        8.5,
        10.0,
        100,
    )  # 17:00 ET
    kinds = {**KIND_ORDER, "sip_flat": 11}
    outcome = select_slots([post], [ibkr_only], kinds)
    assert outcome.unselected_vendors == {(frozenset({"massive"}), False): 1}


def test_writer_locks_each_symbol_series_in_sorted_order_before_reading():
    conn = FakeConn([_cand("ibkr", "named")])
    _run(conn, symbols=["SPY", "AAPL"])
    sql_seq = [s for s, _ in conn.cur.executed]
    assert sql_seq[0].startswith("SELECT pg_advisory_xact_lock")
    keys = [p[0] for s, p in conn.cur.executed if "pg_advisory_xact_lock" in s]
    assert keys == ["bar_selection|AAPL|5m", "bar_selection|SPY|5m"]
    assert all("bar_hold_current" in s for s in sql_seq[1:3]) and "FROM ohlcv_raw" in sql_seq[3]


def test_writer_counts_unselected_and_off_grid():
    ibkr_only = PolicyRow("5m", None, date(2020, 1, 1), None, "ibkr", None)
    pre = _at(datetime(2026, 10, 12, 8, 30, tzinfo=UTC))
    conn = FakeConn([_cand("alpaca", "sip_rth"), pre])
    conn.cur.rowcount = 0
    result = _run(conn, policy_rows=[ibkr_only])
    assert (result.unselected, result.off_grid, result.new, result.excluded) == (1, 1, 0, 0)
    assert result.unselected_vendors == {(frozenset({"alpaca"}), True): 1}
    # an unranked vendor's slot holds no canonical row here, so nothing is retracted (a no-op
    # per-stamp DELETE was issued before 2026-12-04; the rows removed are the same)
    assert _retracted(conn) == []


# --- held keys (second review of plan 191-07, finding 4) ---------------------------------------


# --- session-level fallback (second review of plan 191-07, finding 3) --------------------------

# 2026-10-09 09:30 to 10:00 EDT: a six-slot "session" is enough for the rule (completeness is
# relative to the slots the ranked vendors hold; the calendar count only marks a session partial).
S0 = datetime(2026, 10, 9, 13, 30, tzinfo=UTC)
ALPACA_FIRST = PolicyRow("5m", "SPY", date(2026, 10, 1), date(2026, 10, 13), "alpaca", "ibkr")


def _slot(i, vendor, volume=100, day=S0):
    kind = "sip_rth" if vendor == "alpaca" else "named"
    return Candidate(
        day + timedelta(minutes=5 * i), "SPY", "5m", vendor, kind, 9, 11, 8, 10, volume
    )


def test_an_incomplete_primary_session_is_taken_whole_from_a_complete_fallback():
    """ADM 2026-10-09: Alpaca served the morning only, IBKR the whole session. Per-slot fallback
    spliced IBKR afternoons onto Alpaca mornings; the session now comes whole from IBKR."""
    alpaca = [_slot(i, "alpaca", volume=170) for i in range(3)]
    ibkr = [_slot(i, "ibkr", volume=100) for i in range(6)]
    outcome = select_slots(alpaca + ibkr, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    assert {w.vendor for w in outcome.winners} == {"ibkr"} and len(outcome.winners) == 6
    (choice,) = outcome.choices
    assert (choice.vendor, choice.complete, choice.n_slots, choice.n_vendor_slots) == (
        "ibkr",
        True,
        6,
        6,
    )
    assert choice.ranking == ("alpaca", "ibkr") and outcome.dropped == ()


def test_a_complete_primary_keeps_its_session_and_records_only_its_calendar_shortfall():
    alpaca = [_slot(i, "alpaca") for i in range(6)]
    ibkr = [_slot(i, "ibkr") for i in range(4)]
    outcome = select_slots(alpaca + ibkr, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    assert {w.vendor for w in outcome.winners} == {"alpaca"}
    # six of the calendar's 78 slots: taken whole from the primary, recorded as partial
    (choice,) = outcome.choices
    assert not choice.fallback and choice.complete and choice.partial
    assert (choice.n_grid_slots, choice.n_vendor_grid_slots) == (78, 6)


def test_a_whole_calendar_session_from_the_primary_records_nothing():
    alpaca = [_slot(i, "alpaca") for i in range(78)]
    ibkr = [_slot(i, "ibkr") for i in range(78)]
    outcome = select_slots(alpaca + ibkr, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    assert outcome.choices == () and outcome.sessions == (S0.date(),)


def test_an_after_close_ibkr_bar_never_makes_a_regular_hours_vendor_incomplete():
    # IBKR 5m raw holds after-close bars (SPY 16:00 to 16:10 ET, 2006 to 2010); under the union
    # rule one would hand a whole Alpaca session to IBKR (third review of plan 191-07, low)
    alpaca = [_slot(i, "alpaca") for i in range(78)]
    ibkr = [_slot(i, "ibkr") for i in range(79)]  # the whole grid plus 16:00 ET
    outcome = select_slots(alpaca + ibkr, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    assert {w.vendor for w in outcome.winners} == {"alpaca"} and len(outcome.winners) == 78
    assert outcome.choices == ()
    # the after-close slot no regular-hours vendor holds is left out, never spliced in
    assert [ts for *_x, ts in outcome.dropped] == [S0 + timedelta(minutes=5 * 78)]


def test_with_no_complete_vendor_the_session_comes_from_the_one_holding_most_and_never_mixes():
    alpaca = [_slot(i, "alpaca") for i in (0, 1, 2, 3)]
    ibkr = [_slot(i, "ibkr") for i in (0, 4)]
    outcome = select_slots(alpaca + ibkr, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    assert [w.vendor for w in outcome.winners] == ["alpaca"] * 4
    assert [ts for _s, _tf, ts in outcome.dropped] == [S0 + timedelta(minutes=20)]
    (choice,) = outcome.choices
    assert (choice.vendor, choice.complete) == ("alpaca", False)


def test_ties_between_incomplete_vendors_go_to_the_ranked_first():
    alpaca = [_slot(0, "alpaca"), _slot(1, "alpaca")]
    ibkr = [_slot(2, "ibkr"), _slot(3, "ibkr")]
    outcome = select_slots(alpaca + ibkr, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    assert {w.vendor for w in outcome.winners} == {"alpaca"} and len(outcome.dropped) == 2


def test_each_session_is_judged_on_its_own():
    day2 = S0 + timedelta(days=3)  # Monday 2026-10-12
    rows = [_slot(i, "alpaca") for i in range(2)] + [_slot(i, "ibkr") for i in range(3)]
    rows += [_slot(i, "alpaca", day=day2) for i in range(3)]
    rows += [_slot(i, "ibkr", day=day2) for i in range(3)]
    outcome = select_slots(rows, [DEFAULT, ALPACA_FIRST], KIND_ORDER)
    by_day = {(w.timestamp.date(), w.vendor) for w in outcome.winners}
    assert by_day == {(S0.date(), "ibkr"), (day2.date(), "alpaca")}


def test_the_writer_widens_to_whole_sessions_and_retracts_dropped_slots():
    """A window inside one session reads and writes the whole session (America/New_York
    midnight to midnight); a slot the session rule leaves out loses its canonical row."""
    alpaca = [_slot(i, "alpaca") for i in (0, 1, 2, 3)]
    ibkr = [_slot(i, "ibkr") for i in (0, 4)]
    conn = FakeConn(alpaca + ibkr, canonical=[_canon(S0 + timedelta(minutes=20))])
    conn.cur.rowcount = 1
    result = _run(
        conn,
        start=S0 + timedelta(minutes=5),
        end=S0 + timedelta(minutes=10),
        policy_rows=[DEFAULT, ALPACA_FIRST],
    )
    (read,) = [p for s, p in conn.cur.executed if "FROM ohlcv_raw" in s and "load_id" not in s]
    assert read[2] == datetime(2026, 10, 9, 4, tzinfo=UTC)  # 00:00 EDT
    assert read[3] == datetime(2026, 10, 10, 4, tzinfo=UTC)
    assert _retracted(conn) == [S0 + timedelta(minutes=20)]
    assert (result.new, result.dropped, result.sessions_incomplete) == (4, 1, 1)


def test_the_writer_retracts_slots_whose_candidates_are_all_unselectable():
    """Canonical is a pure function of raw plus policy: a slot holding only unselectable
    candidates (iex_rth, or a vendor the policy does not rank) holds no canonical row, so a row
    written there before the rule changed is retracted (2026-10-26: SPY and AAPL iex_rth)."""
    iex = [_at(T0, kind="iex_rth"), _at(T0 + timedelta(minutes=5), kind="iex_rth")]
    stale = [
        _canon(T0, "alpaca", "iex_rth"),
        _canon(T0 + timedelta(minutes=5), "alpaca", "iex_rth"),
    ]
    conn = FakeConn(iex, canonical=stale)
    conn.cur.rowcount = 2
    result = _run(conn)
    # one statement for both stamps (the per-stamp DELETE of 2026-12-04 and before issued two)
    assert _retracted(conn) == [T0, T0 + timedelta(minutes=5)]
    assert sum(s.startswith("DELETE FROM market_data_ohlcv") for s, _ in conn.cur.executed) == 1
    # D-191-L follow-up: a never-selected kind is a deliberate exclusion, reported apart from a
    # policy gap, so it never fails a loader
    assert (result.new, result.unselected, result.excluded) == (0, 0, 2)
    assert not _inserts(conn)


def test_the_writer_keeps_excluded_unselectable_slots():
    conn = FakeConn([_at(T0, kind="iex_rth")])
    _run(conn, exclude={T0})
    assert not any(s.startswith("DELETE FROM market_data_ohlcv") for s, _ in conn.cur.executed)


def test_the_writer_leaves_excluded_stamps_untouched():
    alpaca = [_slot(i, "alpaca") for i in (0, 1, 2, 3)]
    ibkr = [_slot(i, "ibkr") for i in (0, 4)]
    conn = FakeConn(alpaca + ibkr)
    excluded = {S0, S0 + timedelta(minutes=20)}
    result = _run(conn, policy_rows=[DEFAULT, ALPACA_FIRST], exclude=excluded)
    assert not any(s.startswith("DELETE FROM market_data_ohlcv") for s, _ in conn.cur.executed)
    ((_, params),) = _inserts(conn)
    written = {params[i] for i in range(0, len(params), 10)}
    assert written == {alpaca[i].timestamp for i in (1, 2, 3)} and result.new == 3


def test_without_policy_rows_the_writer_reads_the_series_policy_under_its_lock():
    """Ingress passes no policy: a --reselect policy change commits holding the series'
    selection lock, so the policy is read after the lock, never from the chunk's cache."""

    class PolicyCursor(FakeCursor):
        def execute(self, sql, params=None):
            if "FROM bar_source_policy" in sql:
                self.executed.append((sql, list(params or ())))
                self._result = [("5m", None, date(2020, 1, 1), None, "alpaca", "ibkr")]
            else:
                super().execute(sql, params)

    conn = FakeConn([])
    conn.cur = PolicyCursor([_cand("ibkr", "named"), _cand("alpaca", "sip_rth", close=99.0)], [])
    result = _run(conn, policy_rows=None)
    sqls = [s for s, _ in conn.cur.executed]
    lock = next(i for i, s in enumerate(sqls) if "pg_advisory_xact_lock" in s)
    read = next(i for i, s in enumerate(sqls) if "FROM bar_source_policy" in s)
    assert lock < read and result.new == 1
    ((_, params),) = _inserts(conn)
    assert params[8:10] == ["alpaca", "sip_rth"]


def test_the_writer_keeps_the_session_choices_of_the_sessions_it_selects():
    """Third review of plan 191-07, finding 4: a durable record, not only a log line."""
    from services.bar_selection import _CLEAR_CHOICES_SQL, _UPSERT_CHOICE_SQL

    alpaca = [_slot(i, "alpaca") for i in (0, 1, 2, 3)]
    ibkr = [_slot(i, "ibkr") for i in (0, 4)]
    conn = FakeConn(alpaca + ibkr)
    conn.cur.rowcount = 1
    _run(conn, policy_rows=[DEFAULT, ALPACA_FIRST])
    (clear,) = [p for s, p in conn.cur.executed if s == _CLEAR_CHOICES_SQL]
    assert clear == ["SPY", "5m", [S0.date()], [S0.date()]]
    (upsert,) = [p for s, p in conn.cur.executed if s == _UPSERT_CHOICE_SQL]
    assert upsert[2:8] == [S0.date(), "alpaca", ["alpaca", "ibkr"], False, 5, 4]
    assert upsert[8:10] == [78, 4] and upsert[10] == [S0 + timedelta(minutes=20)]
    assert upsert[11] == 4  # the primary (alpaca) held four of the calendar's slots


def test_a_fallback_by_absence_records_zero_primary_slots():
    """A session the primary holds nothing of (IBKR-first names whose IBKR 5m backfill has not
    reached the date) is a fallback by absence, told apart from a shortfall by the record."""
    alpaca = [_slot(i, "alpaca") for i in range(78)]
    (choice,) = select_slots(alpaca, [DEFAULT], KIND_ORDER).choices
    assert choice.fallback and choice.n_primary_grid_slots == 0
    ibkr = [_slot(i, "ibkr") for i in range(70)]
    (choice,) = select_slots(alpaca + ibkr, [DEFAULT], KIND_ORDER).choices
    assert choice.fallback and choice.n_primary_grid_slots == 70


# --- Massive: unadjusted raw becomes the split-adjusted canonical row ---------------------------

MASSIVE_POLICY = PolicyRow("5m", None, date(2020, 1, 1), None, "massive", None)
MASSIVE_KINDS = {**KIND_ORDER, "sip_flat_agg": 20}
# 2024-06-07 15:55 ET: the last 5m bar on the old scale of an NVDA-style 10:1 split
OLD_BAR = datetime(2024, 6, 7, 19, 55, tzinfo=UTC)
# (effective_date, factor, recorded_at, inferred_by, detail ? 'rows_file'): _READ_SPLITS_SQL's row
SPLIT_ROW = (
    date(2024, 6, 7),
    10.0,
    datetime(2024, 6, 10, 12, 0, tzinfo=UTC),
    "massive_reference",
    False,
)


def _massive_conn(splits):
    bar = Candidate(
        OLD_BAR, "NVDA", "5m", "massive", "sip_flat_agg", 1200.0, 1210.0, 1190.0, 1205.0, 1000
    )
    return FakeConn([bar], splits=splits)


def _written(conn):
    inserts = [p for sql, p in conn.cur.executed if sql.startswith("INSERT INTO market_data_ohlcv")]
    return inserts[0] if inserts else None


def _massive_run(conn, horizon):
    return select_and_write(
        conn,
        symbols=["NVDA"],
        timeframe="5m",
        start=OLD_BAR - timedelta(days=1),
        end=OLD_BAR + timedelta(days=1),
        policy_rows=[MASSIVE_POLICY],
        kind_order=MASSIVE_KINDS,
        batch_rows=1000,
        horizon=horizon,
    )


def test_massive_winner_is_written_rescaled_with_the_canonical_kind():
    conn = _massive_conn([SPLIT_ROW])
    result = _massive_run(conn, datetime(2024, 7, 1, tzinfo=UTC))
    # (timestamp, symbol, tf, open, high, low, close, volume, vendor, kind)
    assert _written(conn)[3:] == [120.0, 121.0, 119.0, 120.5, 10000, "massive", "sip_flat_adj"]
    assert result.horizon == datetime(2024, 7, 1, tzinfo=UTC)


def test_horizon_selects_the_factors_and_the_same_horizon_is_bit_identical():
    before_record = datetime(2024, 6, 9, tzinfo=UTC)  # the split row is recorded 2024-06-10
    after_record = datetime(2024, 7, 1, tzinfo=UTC)
    unscaled = _massive_conn([SPLIT_ROW])
    _massive_run(unscaled, before_record)
    scaled_a, scaled_b = _massive_conn([SPLIT_ROW]), _massive_conn([SPLIT_ROW])
    _massive_run(scaled_a, after_record)
    _massive_run(scaled_b, after_record)
    assert _written(unscaled)[3:7] == [1200.0, 1210.0, 1190.0, 1205.0]
    assert _written(scaled_a)[3:7] == [120.0, 121.0, 119.0, 120.5]
    assert _written(scaled_a) == _written(scaled_b)


def test_an_unexecuted_split_does_not_rescale_history():
    future = (
        date(2027, 1, 13),
        10.0,
        datetime(2026, 11, 1, tzinfo=UTC),
        "massive_reference",
        False,
    )
    conn = _massive_conn([future])
    _massive_run(conn, datetime(2026, 11, 10, tzinfo=UTC))
    assert _written(conn)[3:7] == [1200.0, 1210.0, 1190.0, 1205.0]


def test_massive_winner_with_no_split_rows_passes_through_unscaled_but_canonical_kind():
    # Ordering dependency (design section 5): this is only correct once the split reconciliation
    # has recorded every split of the name. Step 4's gate runs before the policy switch; nothing
    # here can tell a missing split from no split, and must not pretend to.
    conn = _massive_conn([])
    _massive_run(conn, datetime(2024, 7, 1, tzinfo=UTC))
    assert _written(conn)[3:] == [1200.0, 1210.0, 1190.0, 1205.0, 1000, "massive", "sip_flat_adj"]


# The todo 592 operator rows that correct one incumbent's own mis-scaled route (a calendar_audit
# row written from an operator rows file): IBKR's PATK sits at 1/2.5 of correct before 2016, its
# IJR was adjusted twice for the 2017 2:1, its MTCH (IAC era) sits 4.4963x high. Raw Massive is
# served unadjusted and never carried those errors, so none may rescale it.
INCUMBENT_CORRECTIONS = [
    (date(2015, 12, 31), 0.4, datetime(2026, 11, 9, tzinfo=UTC), "calendar_audit", True),  # PATK
    (date(2017, 1, 17), 0.5, datetime(2026, 11, 9, tzinfo=UTC), "calendar_audit", True),  # IJR
    (date(2015, 12, 31), 4.4963, datetime(2026, 11, 9, tzinfo=UTC), "calendar_audit", True),  # MTCH
]


@pytest.mark.parametrize("correction", INCUMBENT_CORRECTIONS, ids=["PATK", "IJR", "MTCH"])
def test_an_incumbent_route_correction_never_rescales_a_massive_winner(correction):
    # Dated after the bar and recorded before the horizon, a correction would divide it; only the
    # market's split may, so the discriminator alone keeps it out.
    dated = (date(2024, 6, 10), correction[1], datetime(2024, 6, 11, tzinfo=UTC), *correction[3:])
    conn = _massive_conn([dated, SPLIT_ROW])
    _massive_run(conn, datetime(2024, 7, 1, tzinfo=UTC))
    assert _written(conn)[3:8] == [120.0, 121.0, 119.0, 120.5, 10000]


def test_a_calendar_split_confirmed_by_the_external_calendar_is_a_market_split():
    calendar = (date(2024, 6, 7), 10.0, datetime(2024, 6, 10, tzinfo=UTC), "calendar_audit", False)
    conn = _massive_conn([calendar])
    _massive_run(conn, datetime(2024, 7, 1, tzinfo=UTC))
    assert _written(conn)[3:7] == [120.0, 121.0, 119.0, 120.5]


def test_a_split_row_of_unknown_meaning_refuses_the_selection():
    unknown = (date(2024, 6, 7), 10.0, datetime(2024, 6, 10, tzinfo=UTC), "new_source", False)
    with pytest.raises(ValueError, match="no known meaning"):
        _massive_run(_massive_conn([unknown]), datetime(2024, 7, 1, tzinfo=UTC))


def test_a_selection_with_no_winner_reads_no_split_rows():
    conn = FakeConn([])
    _run(conn)
    assert not any("corporate_action_current" in sql for sql, _ in conn.cur.executed)


# A route-named row (todo 592 operator row, CLBK 2026-07-20): the named series is divided by its
# factor before the effective date; the daily rule keeps its own 1d path.
CLBK_OLD_BAR = datetime(2026, 7, 20, 19, 55, tzinfo=UTC)
CLBK_ROUTE_ROW = (
    date(2026, 7, 20),
    2.2,
    datetime(2026, 11, 17, 3, 0, tzinfo=UTC),
    "calendar_audit",
    True,
    [{"vendor": "alpaca", "kind": "sip_rth"}],
)


def _clbk_run(conn, horizon):
    return select_and_write(
        conn,
        symbols=["CLBK"],
        timeframe="5m",
        start=CLBK_OLD_BAR - timedelta(days=1),
        end=CLBK_OLD_BAR + timedelta(days=1),
        policy_rows=[PolicyRow("5m", None, date(2020, 1, 1), None, "alpaca", None)],
        kind_order=KIND_ORDER,
        batch_rows=1000,
        horizon=horizon,
    )


def _alpaca_bar():
    return Candidate(CLBK_OLD_BAR, "CLBK", "5m", "alpaca", "sip_rth", 22.0, 24.5, 22.0, 24.5, 1000)


def test_an_alpaca_winner_named_by_a_route_row_is_written_rescaled_and_stable():
    first, second = FakeConn([_alpaca_bar()], splits=[CLBK_ROUTE_ROW]), FakeConn(
        [_alpaca_bar()], splits=[CLBK_ROUTE_ROW]
    )
    _clbk_run(first, datetime(2026, 11, 17, 12, 0, tzinfo=UTC))
    _clbk_run(second, datetime(2026, 11, 17, 12, 0, tzinfo=UTC))
    row = _written(first)
    assert row[3:7] == pytest.approx([10.0, 24.5 / 2.2, 10.0, 24.5 / 2.2])
    assert row[7:] == [2200, "alpaca", "sip_rth"]
    assert row == _written(second)


def test_the_same_alpaca_winner_is_unchanged_without_the_route_row_or_before_it_is_recorded():
    none = FakeConn([_alpaca_bar()])
    _clbk_run(none, datetime(2026, 11, 17, 12, 0, tzinfo=UTC))
    early = FakeConn([_alpaca_bar()], splits=[CLBK_ROUTE_ROW])
    _clbk_run(early, datetime(2026, 11, 17, 2, 0, tzinfo=UTC))
    assert _written(none)[3:] == [22.0, 24.5, 22.0, 24.5, 1000, "alpaca", "sip_rth"]
    assert _written(early) == _written(none)


def test_selection_refuses_1d_so_the_daily_rule_keeps_its_own_route_path():
    with pytest.raises(ValueError):
        select_and_write(
            FakeConn([]),
            symbols=["CLBK"],
            timeframe="1d",
            start=CLBK_OLD_BAR,
            end=CLBK_OLD_BAR + timedelta(days=1),
            policy_rows=[],
            kind_order=KIND_ORDER,
            batch_rows=1000,
        )


def test_a_stamp_canonical_does_not_hold_issues_no_delete():
    """2026-12-04: the 5m tier load ran at about 270 bars/s on one no-op DELETE per unselected
    extended-hours stamp of names with no canonical 5m rows. The writer now retracts only stamps
    canonical holds, so a fresh name issues no DELETE at all."""
    iex = [_at(T0 + timedelta(minutes=5 * i), kind="iex_rth") for i in range(50)]
    conn = FakeConn(iex)
    result = _run(conn)
    assert _retracted(conn) == [] and result.dropped == 0


def test_retraction_keeps_the_vendor_fence():
    """A canonical row whose vendor is outside the retraction's `vendors` fence is never removed,
    as the per-stamp DELETE's `vendor = ANY(vendors)` never removed it."""
    iex = [_at(T0, kind="iex_rth")]
    conn = FakeConn(iex, canonical=[_canon(T0, "not_a_bar_vendor")])
    _run(conn)
    assert _retracted(conn) == []


def test_retraction_is_chunked_by_batch_rows():
    iex = [_at(T0 + timedelta(minutes=5 * i), kind="iex_rth") for i in range(5)]
    conn = FakeConn(iex, canonical=[_canon(c.timestamp, "alpaca", "iex_rth") for c in iex])
    conn.cur.rowcount = 2
    result = _run(conn, batch_rows=2)
    deletes = [p for s, p in conn.cur.executed if s.startswith("DELETE FROM market_data_ohlcv")]
    assert [len(p[2]) for p in deletes] == [2, 2, 1]
    assert _retracted(conn) == [c.timestamp for c in iex]
    assert all(p[3] == sorted(bs.BAR_VENDORS) for p in deletes)
    assert result.dropped == 6  # the summed rowcounts


@pytest.mark.parametrize(("ruling", "new", "held"), [(False, 0, 1), (True, 1, 0)])
def test_a_series_in_identity_doubt_is_left_alone_except_by_the_ruling(ruling, new, held):
    conn = FakeConn([_cand("alpaca", "sip_rth")])
    conn.cur.doubted = True
    result = _run(conn, ruling=ruling)
    assert (result.new, result.held) == (new, held)
    assert result.unselected == 0  # so the loader's expected count must leave it out too


@pytest.mark.parametrize("ruling", [False, True])
def test_a_series_on_a_split_hold_is_left_alone_even_by_a_ruling(ruling):
    conn = FakeConn([_cand("alpaca", "sip_rth")])
    conn.cur.split_held = True
    result = _run(conn, ruling=ruling)
    assert (result.new, result.held) == (0, 1)
    assert _written(conn) is None and not _retracted(conn)


@pytest.mark.parametrize("ruling", [False, True])
def test_an_unvouched_massive_session_is_neither_written_nor_retracted(monkeypatch, ruling):
    """From the archive end on, no recorded load vouches for the day (todo 650 F2); a ruling's
    own policy write does not lift it."""
    monkeypatch.setattr(bs, "resolve_archive_end", lambda: date(2024, 1, 1))
    conn = _massive_conn([])
    conn.cur.canonical = [_canon(OLD_BAR, "alpaca", "sip_rth")]
    result = select_and_write(
        conn,
        symbols=["NVDA"],
        timeframe="5m",
        start=OLD_BAR - timedelta(days=1),
        end=OLD_BAR + timedelta(days=1),
        policy_rows=[MASSIVE_POLICY],
        kind_order=MASSIVE_KINDS,
        batch_rows=1000,
        ruling=ruling,
    )
    assert result.held_sessions == 1 and result.new == result.changed == result.dropped == 0
    assert _written(conn) is None and not _retracted(conn)


def test_unselected_slot_with_the_loaders_never_selected_kind_counts_for_the_other_vendor():
    ibkr_only = PolicyRow("5m", None, date(2020, 1, 1), None, "ibkr", None)
    outcome = select_slots(
        [_cand("alpaca", "iex_rth"), _cand("massive", "sip_flat")],
        [ibkr_only],
        {**KIND_ORDER, "sip_flat": 11},
    )
    assert outcome.unselected_vendors == {(frozenset({"massive"}), True): 1}
