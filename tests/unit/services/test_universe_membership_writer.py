"""UniverseMembershipWriter and corpus_universe on synthetic inputs (no database)."""

from __future__ import annotations

import csv
import itertools
import math
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from services import corpus_universe as cu
from services import universe_membership_writer as w
from src.intelligence import universe_membership as um
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.security_type import TYPE_RULE_ID


def _weekdays(start: date, n: int) -> list[date]:
    out, day = [], start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


def _pages(as_of: date, **overrides) -> list[dict]:
    """A complete capture: one OK page per list, no next_url."""
    base = {"page": 1, "http_status": 200, "status": "OK", "next_url": None}
    return [
        {**base, "request_key": f"{as_of.isoformat()}@{kind}", **overrides.get(kind, {})}
        for kind in ("active", "inactive")
    ]


def test_month_ends_through_are_complete_nyse_month_ends():
    ends = w.month_ends_through(date(2020, 3, 15))
    assert ends[-1] == date(2020, 2, 28)  # March is partial: no March month-end yet
    assert date(2020, 1, 31) in ends and date(2019, 12, 31) in ends
    assert w.month_ends_through(date(2020, 3, 31))[-1] == date(2020, 3, 31)
    assert w.month_ends_through(date(2003, 9, 30)) == [date(2003, 9, 30)]


def test_histories_group_by_symbol_in_order_and_carry_splits():
    rec = [
        ("A", date(2020, 1, 2), 10.0, 100.0),
        ("A", date(2020, 1, 3), 11.0, 200.0),
        ("B", date(2020, 1, 2), 5.0, 50.0),
    ]
    split = w.SplitFactor(date(2020, 6, 1), 0.05)
    hist = w.histories_from_records(rec, {"A": [split]})
    assert sorted(hist) == ["A", "B"] and len(hist["A"].days) == 2
    assert hist["A"].close.tolist() == [10.0, 11.0]
    assert hist["A"].splits == (split,) and hist["B"].splits == ()


def test_null_volume_or_close_becomes_nan_not_a_member():
    from src.intelligence.universe_membership import decide

    days = _weekdays(date(2020, 1, 6), 60)
    rec = [("A", d, 10.0, None if i == 5 else 2e5) for i, d in enumerate(days)]
    hist = w.histories_from_records(rec)["A"]
    assert math.isnan(hist.volume[5])
    assert decide(hist, days[-1], "CS", False) is None
    nan_close = w.histories_from_records([("A", days[0], None, 1.0)])["A"]
    assert math.isnan(nan_close.close[0])


# --- I3: snapshot completeness -------------------------------------------------------------


def test_complete_snapshot_has_no_problem():
    assert w.snapshot_problem(date(2020, 1, 31), _pages(date(2020, 1, 31))) is None


@pytest.mark.parametrize("missing", ["active", "inactive"])
def test_snapshot_needs_both_lists(missing):
    as_of = date(2020, 1, 31)
    pages = [p for p in _pages(as_of) if not p["request_key"].endswith(missing)]
    assert f"@{missing} is not captured" in w.snapshot_problem(as_of, pages)


def test_snapshot_pages_must_be_contiguous_from_one():
    as_of = date(2020, 1, 31)
    pages = _pages(as_of, active={"page": 2})
    assert "are not 1..1" in w.snapshot_problem(as_of, pages)
    two = [
        {
            "request_key": f"{as_of}@active",
            "page": n,
            "http_status": 200,
            "status": "OK",
            "next_url": "u" if n == 1 else None,
        }
        for n in (1, 3)
    ] + _pages(as_of)[1:]
    assert "are not 1..2" in w.snapshot_problem(as_of, two)


def test_snapshot_last_page_must_have_no_next_url():
    as_of = date(2020, 1, 31)
    msg = w.snapshot_problem(as_of, _pages(as_of, inactive={"next_url": "https://x?cursor=1"}))
    assert "truncated capture" in msg


def test_snapshot_non_last_page_needs_next_url():
    as_of = date(2020, 1, 31)
    pages = [
        {
            "request_key": f"{as_of}@active",
            "page": n,
            "http_status": 200,
            "status": "OK",
            "next_url": None,
        }
        for n in (1, 2)
    ] + _pages(as_of)[1:]
    assert "no next_url" in w.snapshot_problem(as_of, pages)


@pytest.mark.parametrize("bad", [{"status": "ERROR"}, {"http_status": 500}, {"status": None}])
def test_snapshot_pages_must_be_ok(bad):
    as_of = date(2020, 1, 31)
    assert "status" in w.snapshot_problem(as_of, _pages(as_of, active=bad))


# --- build with a connection double --------------------------------------------------------


class _Conn:
    """asyncpg connection double answering the writer's queries from plain data."""

    def __init__(
        self,
        *,
        ledger=(),
        month_ends=(),
        pages=None,
        symbols=("AAA", "PPP", "THIN", "DEAD"),
        inactive=1,
        types=None,
        bars=None,
        splits=(),
        spans=(),
        seed=(),
        seed_tier=(),
        stale=(),
        placed_at_l=None,
        gaps=None,
        doubted=(),
    ):
        self.ledger = list(ledger)
        self.pages = pages if pages is not None else {m: _pages(m) for m in month_ends}
        self.symbols, self.inactive = list(symbols), inactive
        self.types = types or {"AAA": "CS", "PPP": "PFD", "THIN": "CS", "DEAD": "CS"}
        self.bars, self.splits, self.spans = bars or {}, list(splits), list(spans)
        self.seed, self.seed_tier = list(seed), set(seed_tier)
        self.stale = list(stale)
        # symbols the list at L places; by default every typed one
        self.placed_at_l = list(self.types if placed_at_l is None else placed_at_l)
        self.type_reads: list[str] = []
        self.snapshot_reads: list[date] = []
        # (symbol, unasked_days, underived_days, held) per month-end after L; none by default
        self.gaps, self.gap_asks = gaps or {}, []
        self.doubted = set(doubted)  # names under an open identity_doubt hold
        self.executemany = AsyncMock()
        self.copy_records_to_table = AsyncMock()

    async def fetch(self, sql, *args):
        if sql == w._LEDGER_SQL:
            return self.ledger
        if sql == w._SNAPSHOT_PAGES_SQL:
            self.snapshot_reads.append(args[0])
            return self.pages.get(args[0], [])
        if sql == w._PLACED_SYMBOLS_SQL:
            return [{"symbol": s} for s in self.symbols]
        if sql == w._MEMBERS_AT_SQL:
            return [{"symbol": s, "tier_5m": s in self.seed_tier} for s in self.seed]
        if sql == w.PLACED_AT_L_SQL:
            return [{"symbol": s} for s in self.placed_at_l]
        if sql == w._SECURITY_TYPES_SQL:
            self.type_reads.append(args[0])
            return [{"symbol": s, "security_type": t} for s, t in self.types.items()]
        if sql == w._BARS_SQL:
            return [(s, d, c, v) for s, rows in self.bars.items() for d, c, v in rows]
        if sql == w._SPLITS_SQL:
            return self.splits
        if sql == w._STALE_SPLITS_SQL:
            return self.stale
        if sql == w._SPAN_END_SQL:
            return self.spans
        if sql == w._CAPTURE_GAP_SQL:
            self.gap_asks.append(args)
            return self.gaps.get(args[1][-1], [])  # keyed by the month-end, the last session
        if sql == w._DOUBTED_SQL:
            assert args[1] == "identity_doubt"
            return [{"symbol": s} for s in args[0] if s in self.doubted]
        raise AssertionError(sql)

    async def fetchval(self, sql, *args):
        if sql == w._INACTIVE_PLACED_SQL:
            return self.inactive
        raise AssertionError(sql)


def _writer(through: date, tmp_path, apply=False):
    return w.UniverseMembershipWriter("dsn", through, apply, tmp_path)


def _bars(days, close=10.0, dollars=2e6):
    return [(d, close, dollars / close) for d in days]


DAYS = _weekdays(date(2003, 9, 10), 90)  # through 2003-12-30; 2003-12-31 is day 91
DEC31 = date(2003, 12, 31)
DAYS_TO_DEC31 = _weekdays(date(2003, 9, 10), 91)
SEP_DEC = w.month_ends_through(DEC31)


async def test_missing_or_truncated_snapshot_fails_loudly_and_writes_nothing(tmp_path):
    conn = _Conn(pages={})
    with pytest.raises(RuntimeError, match="is not captured"):
        await _writer(date(2003, 9, 30), tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()
    bad = {m: _pages(m, active={"next_url": "more"}) for m in SEP_DEC}
    with pytest.raises(RuntimeError, match="truncated"):
        await _writer(DEC31, tmp_path)._build_and_write(_Conn(pages=bad))


async def test_foreign_rule_id_refuses_extension(tmp_path):
    conn = _Conn(ledger=[{"as_of": date(2020, 1, 31), "rule_id": "other", "n_members": 5}])
    with pytest.raises(RuntimeError, match="built under rule"):
        await _writer(date(2020, 3, 31), tmp_path)._build_and_write(conn)


async def test_up_to_date_ledger_writes_nothing(tmp_path):
    ledger = [{"as_of": date(2003, 9, 30), "rule_id": w.RULE_ID, "n_members": 0}]
    assert (
        await _writer(date(2003, 9, 30), tmp_path)._build_and_write(_Conn(ledger=ledger)) is False
    )


async def test_build_writes_ledger_for_empty_early_months_and_members_after(tmp_path):
    conn = _Conn(
        month_ends=SEP_DEC,
        bars={s: _bars(DAYS_TO_DEC31) for s in ("AAA", "PPP")}
        | {"THIN": _bars(DAYS_TO_DEC31, dollars=1e5)},
    )
    assert await _writer(DEC31, tmp_path)._build_and_write(conn) is True
    ledger = conn.executemany.call_args.args[1]
    assert [(m, n) for m, _, n in ledger] == [
        (date(2003, 9, 30), 0),
        (date(2003, 10, 31), 0),
        (date(2003, 11, 28), 0),
        (DEC31, 1),
    ]
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    assert [(r[0], r[1], r[2], r[6]) for r in records] == [(DEC31, "AAA", "CS", True)]


async def test_run_with_no_member_and_no_prior_members_fails_loudly(tmp_path):
    conn = _Conn(month_ends=[date(2003, 9, 30)], bars={"AAA": _bars(DAYS)})
    with pytest.raises(RuntimeError, match="no member"):
        await _writer(date(2003, 9, 30), tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()
    conn.executemany.assert_not_called()


async def test_resume_after_a_month_with_members_requires_members_every_month(tmp_path):
    # I2: the ledger already holds a month with members, so an empty new month is a failed build
    # even though no new month has members ("first" over the new months alone would miss it).
    ledger = [{"as_of": date(2003, 12, 31), "rule_id": w.RULE_ID, "n_members": 1}]
    conn = _Conn(ledger=ledger, month_ends=[date(2004, 1, 30)], seed=["AAA"], bars={"AAA": []})
    with pytest.raises(RuntimeError, match="2004-01-30"):
        await _writer(date(2004, 1, 30), tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()


async def test_resume_seeds_hysteresis_from_the_last_built_month(tmp_path):
    days = _weekdays(date(2003, 9, 10), 135)
    jan30 = [d for d in days if d <= date(2004, 1, 30)][-1]
    assert jan30 == date(2004, 1, 30)
    # 700k a day: below the entry floor, above the exit floor
    ledger = [{"as_of": DEC31, "rule_id": w.RULE_ID, "n_members": 1}]
    bars = {"AAA": _bars(days, dollars=7e5)}
    kept = _Conn(ledger=ledger, month_ends=[jan30], seed=["AAA"], bars=bars)
    assert await _writer(jan30, tmp_path)._build_and_write(kept) is True
    records = kept.copy_records_to_table.call_args.kwargs["records"]
    assert [(r[1], r[6]) for r in records] == [("AAA", False)]
    fresh = _Conn(ledger=ledger, month_ends=[jan30], seed=[], bars=bars)
    with pytest.raises(RuntimeError, match="no member"):
        await _writer(jan30, tmp_path)._build_and_write(fresh)


# --- C1: as-traded price test --------------------------------------------------------------


def _split_row(symbol, effective, factor):
    return {
        "symbol": symbol,
        "effective_date": effective,
        "factor": factor,
        "recorded_at": datetime(2025, 1, 1, tzinfo=UTC),
        "inferred_by": "calendar_audit",
        "rows_file": False,
    }


async def test_future_reverse_split_does_not_admit_a_sub_dollar_name(tmp_path):
    # canonical stores 0.40 / 0.05 = 8.0 (a 1:20 reverse split after t divides old prices by 0.05)
    conn = _Conn(
        month_ends=SEP_DEC,
        symbols=("PENNY", "RICH", "DEAD"),
        types={"PENNY": "CS", "RICH": "CS", "DEAD": "CS"},
        bars={
            "PENNY": _bars(DAYS_TO_DEC31, close=8.0, dollars=2e6),
            "RICH": _bars(DAYS_TO_DEC31, close=0.5, dollars=2e6),  # as traded: 5.0
            "DEAD": _bars(DAYS_TO_DEC31, close=10.0, dollars=2e6),
        },
        splits=[
            _split_row("PENNY", date(2004, 6, 1), 0.05),
            _split_row("RICH", date(2004, 6, 1), 10.0),
        ],
    )
    await _writer(DEC31, tmp_path)._build_and_write(conn)
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    by_symbol = {r[1]: r for r in records}
    assert set(by_symbol) == {"RICH", "DEAD"}
    assert by_symbol["RICH"][4] == pytest.approx(5.0)  # the stored close is as traded


async def test_split_before_t_is_not_undone(tmp_path):
    conn = _Conn(
        month_ends=SEP_DEC,
        symbols=("OLD", "DEAD"),
        types={"OLD": "CS", "DEAD": "CS"},
        bars={"OLD": _bars(DAYS_TO_DEC31, close=0.5), "DEAD": _bars(DAYS_TO_DEC31)},
        splits=[_split_row("OLD", date(2003, 10, 1), 10.0)],  # effective before DEC31
    )
    await _writer(DEC31, tmp_path)._build_and_write(conn)
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    assert {r[1] for r in records} == {"DEAD"}  # 0.5 at t is as traded: below the $1 floor


# --- L1, L3 --------------------------------------------------------------------------------


async def test_survivor_only_placement_is_refused(tmp_path):
    conn = _Conn(month_ends=SEP_DEC, inactive=0, bars={"AAA": _bars(DAYS_TO_DEC31)})
    with pytest.raises(RuntimeError, match="survivor-only"):
        await _writer(DEC31, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()


async def test_member_whose_bars_stop_before_its_span_is_reported(tmp_path):
    # AAA is a member at 2003-12-31 only if it has a bar that day, so make it a member in
    # December and then run the build to 2004-02-27 with its bars stopping at 2003-12-31
    days = _weekdays(date(2003, 9, 10), 91)
    ends = w.month_ends_through(date(2004, 2, 27))
    ledger_through = date(2004, 2, 27)
    conn = _Conn(
        month_ends=ends,
        symbols=("AAA", "DEAD"),
        types={"AAA": "CS", "DEAD": "CS"},
        bars={"AAA": _bars(days), "DEAD": _bars(days, dollars=1e5)},
        spans=[{"symbol": "AAA", "open_span": True, "span_end": None}],
    )
    # AAA stops after December: January and February have no member, a failed build, but the
    # report is written first so the vanished name is on record
    with pytest.raises(RuntimeError, match="no member"):
        await _writer(ledger_through, tmp_path)._build_and_write(conn)
    with (tmp_path / "vanished_without_final_bar.csv").open() as handle:
        rows = list(csv.reader(handle))
    assert rows[1][0] == "AAA" and rows[1][1] == "2003-12-31"


async def test_split_recorded_after_the_last_derivation_refuses_the_build(tmp_path):
    stale = [
        {
            "symbol": "RICH",
            "latest_action": datetime(2025, 3, 1, tzinfo=UTC),
            "latest_digest": datetime(2025, 1, 1, tzinfo=UTC),
        }
    ]
    conn = _Conn(
        month_ends=SEP_DEC,
        symbols=("RICH", "DEAD"),
        types={"RICH": "CS", "DEAD": "CS"},
        bars={"RICH": _bars(DAYS_TO_DEC31, close=0.5), "DEAD": _bars(DAYS_TO_DEC31)},
        splits=[_split_row("RICH", date(2004, 6, 1), 10.0)],
        stale=stale,
    )
    with pytest.raises(RuntimeError, match=r"not current with the splits.*RICH"):
        await _writer(DEC31, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()
    conn.executemany.assert_not_called()


def test_stale_guard_reads_every_corporate_action_row_not_only_current_ones():
    # a superseding or void row is a change canonical has not seen either: the guard reads the
    # base table, and a symbol with actions but no 1d digest is stale too
    assert "FROM corporate_action ca" in w._STALE_SPLITS_SQL
    assert "corporate_action_current" not in w._STALE_SPLITS_SQL
    assert "d.computed_at IS NULL OR max(ca.recorded_at) > d.computed_at" in w._STALE_SPLITS_SQL
    assert "timeframe = '1d'" in w._STALE_SPLITS_SQL


def test_split_set_is_the_daily_rules_with_no_time_filter():
    assert "corporate_action_current" in w._SPLITS_SQL and "recorded_at" not in w._SPLITS_SQL


async def test_operator_correction_rows_are_not_undone(tmp_path):
    # an incumbent route correction (calendar_audit from an operator rows file) is not a market
    # split: is_market_split rejects it, as the daily rule does
    conn = _Conn(
        symbols=("X",),
        splits=[{**_split_row("X", date(2004, 6, 1), 10.0), "rows_file": True}],
    )
    assert await w.UniverseMembershipWriter._splits(conn, ["X"]) == {}


def _cursor_conn(ledger, instruments=()):
    cur = MagicMock()
    cur.fetchall.side_effect = itertools.cycle([list(ledger), list(instruments)])
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    return conn


# --- closed list (amendment 2026-11-18): months after L=2026-11-09 admit no entrant -----------

OCT30, NOV30, DEC30 = date(2026, 10, 30), date(2026, 11, 30), date(2026, 12, 31)
L = date(2026, 11, 9)  # the amendment's L, spelled out so a moved constant fails here
DAYS_2026 = _weekdays(date(2026, 7, 1), 135)  # 60+ own sessions before every month-end below
CLOSED = "stage2-closed-list"


def _closed_conn(**kw):
    ledger = [{"as_of": OCT30, "rule_id": w.RULE_ID, "n_members": 1}]
    bars = {s: _bars([d for d in DAYS_2026 if d <= DEC30]) for s in ("AAA", "NEW", "PFDLATER")}
    return _Conn(
        ledger=ledger,
        month_ends=[L],
        pages={L: _pages(L)},
        symbols=("AAA", "NEW", "PFDLATER", "DEAD"),
        seed=["AAA", "PFDLATER"],
        bars=bars,
        types={"AAA": "CS", "PFDLATER": "PFD"},
        **kw,
    )


def _pin_candidates(monkeypatch, types):
    """Pin the typed candidate set to `types` (the real pin is the live security_type set)."""
    monkeypatch.setattr(um, "CLOSED_LIST_CANDIDATES_SHA256", um.candidates_digest(types))


async def test_a_month_after_L_admits_no_untyped_entrant_and_no_ineligible_type(
    tmp_path, monkeypatch
):
    _pin_candidates(monkeypatch, {"AAA": "CS", "PFDLATER": "PFD"})
    conn = _closed_conn()
    assert await _writer(DEC30, tmp_path)._build_and_write(conn) is True
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    # NEW is liquid with 60+ sessions but the list at L did not place it: never a member.
    # PFDLATER was a member at the last Massive-listed month but L types it ineligible: it leaves.
    assert [(r[0], r[1], r[6]) for r in records] == [(NOV30, "AAA", False), (DEC30, "AAA", False)]
    ledger = conn.executemany.call_args.args[1]
    assert [(m, rule) for m, rule, _ in ledger] == [(NOV30, CLOSED), (DEC30, CLOSED)]
    assert conn.snapshot_reads == [L]  # only the list at L was checked, once
    assert conn.type_reads == [TYPE_RULE_ID]  # the one resolved type per security, read once


async def test_a_typed_security_the_list_at_L_does_not_place_is_no_candidate_after_L(
    tmp_path, monkeypatch
):
    # GONE is typed CS in security_type (an old list) but the list at L does not place it
    # (amendment 2026-11-18, item 1): a member before L, never a candidate after it.
    _pin_candidates(monkeypatch, {"AAA": "CS"})
    ledger = [{"as_of": OCT30, "rule_id": w.RULE_ID, "n_members": 2}]
    bars = {s: _bars([d for d in DAYS_2026 if d <= DEC30]) for s in ("AAA", "GONE")}
    conn = _Conn(
        ledger=ledger,
        month_ends=[L],
        pages={L: _pages(L)},
        symbols=("AAA", "GONE", "DEAD"),
        seed=["AAA", "GONE"],
        bars=bars,
        types={"AAA": "CS", "GONE": "CS"},
        placed_at_l=["AAA"],
    )
    assert await _writer(DEC30, tmp_path)._build_and_write(conn) is True
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    assert {r[1] for r in records} == {"AAA"}


async def test_a_closed_list_month_is_refused_when_the_candidate_set_at_L_moved(
    tmp_path, monkeypatch
):
    # pinned with only AAA; security_type now also holds PFDLATER (a later build added a row)
    _pin_candidates(monkeypatch, {"AAA": "CS"})
    conn = _closed_conn()
    with pytest.raises(RuntimeError, match="moved since it was pinned"):
        await _writer(DEC30, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()  # nothing written
    conn.executemany.assert_not_called()


async def test_a_month_at_or_before_L_checks_its_own_list_and_keeps_the_rule(tmp_path):
    ledger = [{"as_of": date(2026, 9, 30), "rule_id": w.RULE_ID, "n_members": 1}]
    bars = {s: _bars([d for d in DAYS_2026 if d <= OCT30]) for s in ("AAA", "NEW")}
    conn = _Conn(
        ledger=ledger,
        month_ends=[OCT30],
        symbols=("AAA", "NEW", "DEAD"),
        seed=["AAA"],
        bars=bars,
        types={"AAA": "CS", "NEW": "CS"},
    )
    assert await _writer(OCT30, tmp_path)._build_and_write(conn) is True
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    assert [(r[1], r[6]) for r in records] == [("AAA", False), ("NEW", True)]  # NEW enters
    assert [rule for _, rule, _ in conn.executemany.call_args.args[1]] == [w.RULE_ID]
    assert conn.snapshot_reads == [OCT30]


@pytest.mark.parametrize(
    ("gap", "message"),
    [
        (("NEW", 1, 0, False), "1 candidate\\(s\\) have a session with no answer"),
        (
            ("NEW", 0, 2, False),
            "1 candidate\\(s\\) have a session with a raw 1d bar and no canonical",
        ),
        (
            ("NEW", 1, 1, True),
            "1 candidate\\(s\\) have a session with no answer",
        ),  # a hold excuses raw only
    ],
)
async def test_a_month_after_L_refuses_an_unasked_or_underived_candidate(
    tmp_path, monkeypatch, gap, message
):
    _pin_candidates(monkeypatch, {"AAA": "CS", "PFDLATER": "PFD"})
    conn = _closed_conn(gaps={DEC30: [gap]})
    with pytest.raises(RuntimeError, match=f"month-end 2026-12-31 .*{message}"):
        await _writer(DEC30, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()
    conn.executemany.assert_not_called()


async def test_a_held_name_with_raw_bars_is_judged_by_the_rule(tmp_path, monkeypatch):
    _pin_candidates(monkeypatch, {"AAA": "CS", "PFDLATER": "PFD"})
    conn = _closed_conn(gaps={DEC30: [("NEW", 0, 3, True)]})
    assert await _writer(DEC30, tmp_path)._build_and_write(conn) is True


async def test_a_name_held_for_identity_doubt_refuses_the_month_even_with_every_bar(
    tmp_path, monkeypatch
):
    _pin_candidates(monkeypatch, {"AAA": "CS", "PFDLATER": "PFD"})
    conn = _closed_conn(doubted=["AAA"])  # no gap: its bars were derived before the doubt
    with pytest.raises(RuntimeError, match="1 candidate\\(s\\) are held for identity doubt.*AAA"):
        await _writer(DEC30, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()


async def test_the_guard_reads_every_session_of_each_month_after_L(tmp_path, monkeypatch):
    _pin_candidates(monkeypatch, {"AAA": "CS", "PFDLATER": "PFD"})
    conn = _closed_conn()
    assert await _writer(DEC30, tmp_path)._build_and_write(conn) is True
    nov, dec = conn.gap_asks  # one ask per month after L, in order
    # November starts after the previous built month-end (Oct 30), so (Oct 30, L] is guarded too
    assert nov[1] == list(nyse_sessions(date(2026, 10, 31), NOV30))
    # December starts the session after the November month-end it follows
    assert dec[1] == list(nyse_sessions(date(2026, 12, 1), DEC30))
    symbols, days, start, stop, series_vendors, series_kinds, ask_vendors, ask_routes, files = dec[
        :9
    ]
    assert symbols == ["AAA"]  # eligible types only: PFDLATER is a PFD
    assert (start, stop) == (datetime(2026, 12, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC))
    assert list(zip(series_vendors, series_kinds, strict=True)) == list(w.RAW_DAILY_SERIES)
    assert list(zip(ask_vendors, ask_routes, strict=True)) == [("alpaca", "SIP")]
    assert files == ["massive"]


async def test_split_doubt_excusals_past_their_limit_refuse_the_month(tmp_path, monkeypatch):
    _pin_candidates(monkeypatch, {"AAA": "CS", "PFDLATER": "PFD"})
    monkeypatch.setattr(
        w, "load_apr_dict_async", AsyncMock(return_value={w.MAX_SPLIT_EXCUSED_KEY: "1"})
    )
    gaps = [(name, 0, 1, True, 0, False, True) for name in ("S1", "S2")]
    conn = _closed_conn(gaps={DEC30: gaps})
    with pytest.raises(RuntimeError, match="2 candidate\\(s\\) excused for a split doubt"):
        await _writer(DEC30, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()


def test_capture_gap_problem_counts_each_class_and_samples_names():
    gaps = [(f"U{i:02d}", 2, 0, False) for i in range(12)]
    gaps += [("RAW1", 0, 1, False), ("HELD1", 0, 4, True)]
    problem = w.capture_gap_problem(DEC30, gaps)
    assert "12 candidate(s) have a session with no answer" in problem and "U09" in problem
    assert "U10" not in problem  # the sample is bounded; the count carries the rest
    assert "1 candidate(s) have a session with a raw 1d bar" in problem and "RAW1" in problem
    assert "HELD1" not in problem  # a held name's raw bars are a recorded decision, not a gap
    assert w.capture_gap_problem(DEC30, [("HELD1", 0, 4, True)]) is None


def test_an_unresolved_name_is_its_own_class_and_a_hold_never_excuses_it():
    problem = w.capture_gap_problem(DEC30, [("GONE", 0, 0, True, 3)])
    assert "1 candidate(s) had no resolved identity when their month was loaded" in problem
    assert "GONE" in problem and "no answer" not in problem


async def test_a_build_that_straddles_L_uses_each_months_own_rule_and_list(tmp_path, monkeypatch):
    _pin_candidates(monkeypatch, {"AAA": "CS"})
    ledger = [{"as_of": date(2026, 9, 30), "rule_id": w.RULE_ID, "n_members": 1}]
    bars = {"AAA": _bars([d for d in DAYS_2026 if d <= NOV30])}
    conn = _Conn(
        ledger=ledger,
        pages={OCT30: _pages(OCT30), L: _pages(L)},
        symbols=("AAA", "DEAD"),
        seed=["AAA"],
        bars=bars,
        types={"AAA": "CS"},
    )
    assert await _writer(NOV30, tmp_path)._build_and_write(conn) is True
    ledger_rows = conn.executemany.call_args.args[1]
    assert [(m, rule) for m, rule, _ in ledger_rows] == [(OCT30, w.RULE_ID), (NOV30, CLOSED)]
    assert conn.snapshot_reads == [OCT30, L]  # each list checked once, Nov 30 against the list at L
    assert conn.type_reads == [TYPE_RULE_ID]
    assert [a[1][-1] for a in conn.gap_asks] == [NOV30]  # only the month after L is checked


async def test_a_build_at_or_before_L_never_checks_for_capture_gaps(tmp_path):
    conn = _Conn(
        ledger=[{"as_of": date(2026, 9, 30), "rule_id": w.RULE_ID, "n_members": 1}],
        month_ends=[OCT30],
        symbols=("AAA", "DEAD"),
        seed=["AAA"],
        bars={"AAA": _bars([d for d in DAYS_2026 if d <= OCT30])},
        types={"AAA": "CS"},
        gaps={OCT30: [("AAA", 1, 0, False)]},  # would refuse if it were checked
    )
    assert await _writer(OCT30, tmp_path)._build_and_write(conn) is True
    assert conn.gap_asks == []


async def test_a_month_after_L_needs_a_complete_list_at_L(tmp_path):
    conn = _closed_conn()
    conn.pages = {L: _pages(L, inactive={"next_url": "more"})}
    with pytest.raises(RuntimeError, match="truncated"):
        await _writer(DEC30, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()


@pytest.mark.parametrize(
    "as_of, rule_id",
    [(OCT30, CLOSED), (L, CLOSED), (NOV30, w.RULE_ID), (DEC30, "other")],
)
async def test_a_ledger_off_the_rule_schedule_refuses_extension(tmp_path, as_of, rule_id):
    conn = _Conn(ledger=[{"as_of": as_of, "rule_id": rule_id, "n_members": 5}])
    with pytest.raises(RuntimeError, match="was built under rule"):
        await _writer(DEC30, tmp_path)._build_and_write(conn)


def test_corpus_universe_empty_ledger_fails_loudly():
    with pytest.raises(cu.UniverseMembershipEmptyError):
        cu.corpus_universe(_cursor_conn([]))


def test_corpus_universe_ledger_without_rows_fails_loudly():
    with pytest.raises(cu.UniverseMembershipEmptyError):
        cu.corpus_universe(_cursor_conn(_RULED, []))


_RULED = [(date(2020, m, 28), w.RULE_ID) for m in (1, 2, 3)]


def test_corpus_universe_ledger_off_the_rule_schedule_fails():
    off = [*_RULED, (date(2020, 4, 30), CLOSED)]  # the closed-list id at or before L
    with pytest.raises(RuntimeError, match="off its rule schedule"):
        cu.corpus_universe(_cursor_conn(off))


def test_corpus_universe_accepts_a_ledger_that_crosses_L(monkeypatch):
    crossing = [(OCT30, w.RULE_ID), (NOV30, CLOSED)]
    monkeypatch.setattr(cu, "instrument_from_instruments_row", lambda *row: row[0])
    assert cu.corpus_universe(_cursor_conn(crossing, [("AAA", "AAA", {}, None)])) == ["AAA"]


def test_corpus_universe_builds_instruments(monkeypatch):
    seen = []
    monkeypatch.setattr(
        cu, "instrument_from_instruments_row", lambda *row: seen.append(row) or row[0]
    )
    rows = [("AAA", "AAA", {"session_id": "nyse"}, None), ("ZZZ", "ZZZ", {}, None)]
    out = cu.corpus_universe(_cursor_conn(_RULED, rows))
    assert out == ["AAA", "ZZZ"] and len(seen) == 2


async def test_resume_seeds_the_tier_state_and_the_record_carries_it(tmp_path):
    days = _weekdays(date(2003, 9, 10), 135)
    jan30 = date(2004, 1, 30)
    ledger = [{"as_of": DEC31, "rule_id": w.RULE_ID, "n_members": 1}]
    bars = {"AAA": _bars(days, dollars=15e6)}  # between the tier floors
    kept = _Conn(ledger=ledger, month_ends=[jan30], seed=["AAA"], seed_tier=["AAA"], bars=bars)
    assert await _writer(jan30, tmp_path)._build_and_write(kept) is True
    records = kept.copy_records_to_table.call_args.kwargs["records"]
    assert [(r[1], r[7]) for r in records] == [("AAA", True)]
    fresh = _Conn(ledger=ledger, month_ends=[jan30], seed=["AAA"], bars=bars)
    assert await _writer(jan30, tmp_path)._build_and_write(fresh) is True
    records = fresh.copy_records_to_table.call_args.kwargs["records"]
    assert [(r[1], r[7]) for r in records] == [("AAA", False)]
    assert "tier_5m" in kept.copy_records_to_table.call_args.kwargs["columns"]


def test_corpus_universe_intraday_reads_only_the_tier(monkeypatch):
    monkeypatch.setattr(cu, "instrument_from_instruments_row", lambda *row: row[0])
    conn = _cursor_conn(_RULED, [("AAA", "AAA", {}, None)])
    assert cu.corpus_universe(conn, intraday=True) == ["AAA"]
    executed = [
        c.args[0] for c in conn.cursor.return_value.__enter__.return_value.execute.call_args_list
    ]
    assert "WHERE tier_5m" in executed[-1]
    cu.corpus_universe(conn)
    assert (
        "tier_5m" not in conn.cursor.return_value.__enter__.return_value.execute.call_args.args[0]
    )


def test_corpus_universe_intraday_with_no_tier_member_fails_loudly():
    with pytest.raises(cu.UniverseMembershipEmptyError, match="5m tier"):
        cu.corpus_universe(_cursor_conn(_RULED, []), intraday=True)


# --- one resolved type per security (amendment 2026-11-21, todo 648) --------------------------


async def test_a_type_does_not_depend_on_the_name_being_on_a_list_at_the_month_end(tmp_path):
    # The snapshot pages carry no rows; AAA is still typed CS by the table and is a member.
    conn = _Conn(month_ends=SEP_DEC, types={"AAA": "CS"}, bars={"AAA": _bars(DAYS_TO_DEC31)})
    assert await _writer(DEC31, tmp_path)._build_and_write(conn) is True
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    assert [(r[0], r[1], r[2]) for r in records] == [(DEC31, "AAA", "CS")]
    assert conn.type_reads == [TYPE_RULE_ID]  # one read for every month-end


async def test_an_untyped_security_is_never_a_member(tmp_path):
    bars = {"AAA": _bars(DAYS_TO_DEC31), "UNTYPED": _bars(DAYS_TO_DEC31)}
    conn = _Conn(month_ends=SEP_DEC, types={"AAA": "CS"}, bars=bars)
    await _writer(DEC31, tmp_path)._build_and_write(conn)
    records = conn.copy_records_to_table.call_args.kwargs["records"]
    assert [r[1] for r in records] == ["AAA"]


async def test_an_empty_security_type_table_refuses_the_build(tmp_path):
    conn = _Conn(month_ends=SEP_DEC)
    conn.types = {}
    with pytest.raises(RuntimeError, match="security_type holds no row"):
        await _writer(DEC31, tmp_path)._build_and_write(conn)
    conn.copy_records_to_table.assert_not_called()


def test_excused_names_past_the_limit_refuse_the_month():
    args = (w.MAX_EXCUSED_KEY, "an unresolved load", "load again")
    assert w.excused_problem(DEC30, ["A", "B"], 2, *args) is None
    problem = w.excused_problem(DEC30, ["A", "B", "C"], 2, *args)
    assert "3 candidate(s) excused" in problem and w.MAX_EXCUSED_KEY in problem


def test_each_excusal_has_its_own_limit_and_gap_field():
    assert {key for key, *_ in w._EXCUSALS} == {w.MAX_EXCUSED_KEY, w.MAX_SPLIT_EXCUSED_KEY}
    gap = w.CaptureGap("A", "no_load", None)._replace(excused_split=True)
    picked = {key: is_excused(gap) for key, is_excused, *_ in w._EXCUSALS}
    assert picked == {w.MAX_EXCUSED_KEY: False, w.MAX_SPLIT_EXCUSED_KEY: True}
