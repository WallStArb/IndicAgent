"""Massive per-year loader: the day accounting and the guards that need no database."""

from __future__ import annotations

import argparse
import contextlib
import gzip
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest

from scripts.ops.bars import ops_massive_identity_check as identity
from scripts.ops.bars import ops_massive_load as loader
from src.intelligence.bars.massive_flat import FlatBars
from src.intelligence.bars.massive_symbol_map import TickerSpan, unaccounted_instruments

DAY = date(2024, 6, 11)
T0 = int(datetime(2024, 6, 11, 13, 30, tzinfo=UTC).timestamp()) * 1_000_000_000
STEP = 300 * 1_000_000_000


def _bars():
    # AAA two bars, BBB one bar, CCC one bar (CCC has no span that day)
    tickers = np.array(["AAA", "BBB", "CCC"])
    z = np.zeros(4)
    return FlatBars(
        tickers=tickers,
        ticker_index=np.array([0, 0, 1, 2], dtype=np.int32),
        t_ns=np.array([T0, T0 + STEP, T0, T0], dtype=np.int64),
        open=z,
        high=z,
        low=z,
        close=z,
        volume=np.zeros(4, dtype=np.int64),
        n_untraded_rows=3,
        traded_minutes=np.array([9, 4, 2]),
    )


def _mapping():
    return {
        "AAA": TickerSpan("e1", "AAA", "AAA", date(2003, 9, 10), None),
        "BBB": TickerSpan("e2", "BBX", "BBB", date(2003, 9, 10), None),
    }


def _held(*pairs: tuple[str, int]) -> loader.DaySlots:
    return loader.DaySlots(
        np.array([p[0] for p in pairs], dtype=object),
        np.array([p[1] // 1000 for p in pairs], dtype=np.int64),
    )


def test_day_balance_counts_mapped_unmapped_and_massive_only_slots():
    report = loader.account_day(DAY, _bars(), _mapping(), _held(("AAA", T0)), "5m")
    assert (report.bars_out, report.bars_unmapped) == (3, 1)
    assert (report.mapped_tickers, report.unmapped_tickers) == (2, 1)
    assert (report.traded_minutes_in, report.traded_minutes_mapped) == (15, 13)
    assert report.untraded_rows == 3
    # AAA's second bar and BBX's bar have no incumbent row: the expected unselected slots
    assert report.massive_only == 2
    assert report.unmapped_sample == ["CCC"]


def test_instrument_symbol_not_the_file_ticker_keys_the_incumbent_slot():
    report = loader.account_day(DAY, _bars(), _mapping(), _held(("BBX", T0)), "5m")
    assert report.massive_only == 2  # AAA x2 unheld; BBX held


def test_an_empty_mapping_excludes_every_bar():
    report = loader.account_day(DAY, _bars(), {}, loader.DaySlots.empty(), "5m")
    assert (report.bars_out, report.bars_unmapped, report.massive_only) == (0, 4, 0)


def test_a_1d_session_is_held_by_any_incumbent_row_of_the_symbol():
    held = loader.DaySlots(np.array(["AAA"], dtype=object), np.zeros(1, dtype=np.int64))
    report = loader.account_day(DAY, _bars(), _mapping(), held, "1d")
    assert report.massive_only == 1  # BBX unheld; both AAA bars share the one session slot


def test_a_held_names_bars_are_not_expected_unselected_slots():
    # selection skips a held series, so its slots are never counted unselected (todo 857)
    report = loader.account_day(
        DAY, _bars(), _mapping(), loader.DaySlots.empty(), "5m", doubted={"AAA"}
    )
    assert (report.bars_out, report.massive_only) == (3, 1)


def _reference_account(bars, mapping, incumbent: set, slot_of) -> tuple:
    """The per-row loop account_day replaced (commit 93fdde51c), kept as the parity oracle."""
    names = bars.tickers[bars.ticker_index]
    in_map = np.array([str(t) in mapping for t in bars.tickers], dtype=bool)
    mapped = in_map[bars.ticker_index]
    massive_only = sum(
        (mapping[str(n)].symbol, slot_of(int(t))) not in incumbent
        for n, t in zip(names[mapped], bars.t_ns[mapped], strict=True)
    )
    return (
        len({str(n) for n in names[mapped]}),
        int(mapped.sum()),
        massive_only,
        sorted({str(n) for n in names[~mapped]})[:5],
    )


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("timeframe", ["5m", "1d"])
def test_vectorized_accounting_matches_the_per_row_loop(seed, timeframe):
    rng = np.random.default_rng(seed)
    tickers = np.array([f"T{i:02d}" for i in range(12)])
    n = int(rng.integers(0, 60))
    index = np.sort(rng.integers(0, len(tickers), n)).astype(np.int32)
    t_ns = T0 + rng.integers(0, 78, n).astype(np.int64) * STEP
    bars = FlatBars(tickers, index, t_ns, *(np.zeros(n),) * 4, np.zeros(n, dtype=np.int64))
    symbols = [f"S{i % 5}" for i in range(len(tickers))]  # several tickers share a symbol
    mapping = {
        str(t): TickerSpan(f"e{i}", symbols[i], str(t), date(2003, 1, 1), None)
        for i, t in enumerate(tickers)
        if rng.random() < 0.7
    }
    held_pairs = {
        (f"S{rng.integers(0, 7)}", int(T0 + rng.integers(0, 78) * STEP))
        for _ in range(int(rng.integers(0, 40)))
    }
    if timeframe == "5m":
        incumbent = {(s, datetime.fromtimestamp(t / 1e9, UTC)) for s, t in held_pairs}
        slot_of = lambda t: datetime.fromtimestamp(t / 1e9, UTC)  # noqa: E731
        held = _held(*held_pairs)
    else:
        incumbent = {(s, DAY) for s, _ in held_pairs}
        slot_of = lambda _t: DAY  # noqa: E731
        held = loader.DaySlots(
            np.array([s for s, _ in held_pairs], dtype=object), np.zeros(len(held_pairs), np.int64)
        )
    report = loader.account_day(DAY, bars, mapping, held, timeframe)
    assert (
        report.mapped_tickers,
        report.bars_out,
        report.massive_only,
        report.unmapped_sample,
    ) == _reference_account(bars, mapping, incumbent, slot_of)


def test_years_must_be_newest_first(capsys):
    with pytest.raises(SystemExit):
        loader.main(["--timeframe", "5m", "--years", "2023", "2024"])


class _Cur:
    def __init__(self, rows):
        self.rows, self.params = rows, None

    def execute(self, _sql, params=None):
        self.params = params

    def fetchall(self):
        return self.rows


def _us(ts: datetime) -> int:
    return int(ts.timestamp()) * 1_000_000


def test_incumbent_slots_group_a_month_query_by_session_date():
    a = datetime(2024, 6, 3, 13, 30, tzinfo=UTC)
    b = datetime(2024, 6, 4, 13, 30, tzinfo=UTC)
    got = loader.incumbent_slots(
        _Cur([("X", _us(a)), ("Y", _us(a)), ("X", _us(b))]), "5m", DAY, DAY
    )
    assert sorted(got) == [a.date(), b.date()]
    assert list(got[a.date()].symbols) == ["X", "Y"]
    assert list(got[a.date()].keys) == [_us(a), _us(a)]
    assert list(got[b.date()].symbols) == ["X"]
    one_day = loader.incumbent_slots(
        _Cur([("X", date(2024, 6, 2)), ("X", date(2024, 6, 3))]),
        "1d",
        date(2024, 6, 3),
        date(2024, 6, 3),
    )
    assert list(one_day) == [date(2024, 6, 3)]
    assert list(one_day[date(2024, 6, 3)].symbols) == ["X"]
    assert list(one_day[date(2024, 6, 3)].keys) == [0]


def test_never_selected_kinds_hold_no_incumbent_slot():
    """A slot only iex_rth holds is excluded before a Massive load and unselected after it, so it
    counts as Massive-only, as the gate's windowed --compare counts it."""
    for timeframe in ("5m", "1d"):
        cur = _Cur([])
        loader.incumbent_slots(cur, timeframe, DAY, DAY)
        assert sorted(loader.NEVER_SELECTED_KINDS) in cur.params


def test_a_month_without_a_mapped_bar_writes_nothing():
    batch = loader.MonthBatch()
    batch.parts.append(tuple(np.empty(0) for _ in range(8)))
    fresh, total = loader._flush(None, None, batch, loader.LoadResult(n_offered=3))
    assert total == loader.LoadResult(n_offered=3) and fresh.parts == []


def test_pairs_in_never_matches_an_unknown_code_and_packs_exactly():
    codes = np.array([0, 1, -1, 1], dtype=np.int64)
    keys = np.array([5, 5, 5, 6], dtype=np.int64)
    held = loader.pairs_in(codes, keys, np.array([1, 0]), np.array([6, 5]))
    assert held.tolist() == [True, False, False, True]


def _day_file(root, day: date, tickers: list[str]) -> None:
    folder = root / "day_aggs_v1" / f"{day.year}" / f"{day.month:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    body = "ticker,volume,open,close,high,low,window_start,transactions\n" + "".join(
        f"{t},1,1,1,1,1,0,1\n" for t in tickers
    )
    with gzip.open(folder / f"{day.isoformat()}.csv.gz", "wt") as handle:
        handle.write(body)


def test_archive_index_bitsets_answer_like_the_ticker_sets(tmp_path):
    served = {
        date(2024, 6, 3): ["AAA", "BBB"],
        date(2024, 6, 4): ["BBB", "CCC", "DDD"],
        date(2024, 6, 5): [],
    }
    for day, tickers in served.items():
        _day_file(tmp_path, day, tickers)
    index = loader.ArchiveIndex(tmp_path)
    assert index.sessions == sorted(served)
    assert index.present_on(date(2024, 6, 3)) is index.present_on(date(2024, 6, 3))
    for day, tickers in served.items():
        present = index.present_on(day)
        assert set(present) == set(tickers) and len(present) == len(tickers)
        for ticker in ("AAA", "BBB", "CCC", "DDD", "EEE", 7):
            assert (ticker in present) == (ticker in tickers)
    # a session read before later tickers got ids still answers for them
    assert "DDD" not in index.present_on(date(2024, 6, 3))


def test_disk_refusal_names_the_floor():
    assert loader.disk_refusal(20, 100, 0.10) is None
    assert "under the 10%" in loader.disk_refusal(9, 100, 0.10)


def _batch_inputs(rows_per_symbol: dict[str, int], day: int = 0) -> FlatBars:
    tickers = np.array(sorted(rows_per_symbol))
    index = np.repeat(np.arange(len(tickers)), [rows_per_symbol[t] for t in tickers]).astype(
        np.int32
    )
    start = T0 + day * 86_400 * 10**9
    t_ns = np.concatenate([start + np.arange(rows_per_symbol[t]) * STEP for t in tickers])
    n = len(index)
    prices = np.full(n, 10.0)
    return FlatBars(tickers, index, t_ns, prices, prices, prices, prices, np.ones(n, np.int64))


def test_month_batch_builds_one_raw_batch_with_per_file_serve_time(monkeypatch):
    first, second = (datetime(2024, 6, d, 22, tzinfo=UTC) for d in (3, 4))
    served = {"f3": first, "f4": second}
    monkeypatch.setattr(
        loader,
        "manifest_record",
        lambda path: {"etag": "e", "sha256": "s", "last_modified": str(path)},
    )
    monkeypatch.setattr(loader, "massive_answered_at", lambda path, _symbol: served[str(path)])
    mapping = _mapping()
    batch = loader.MonthBatch()
    batch.add(date(2024, 6, 3), "f3", _batch_inputs({"AAA": 3, "BBB": 2, "CCC": 1}), mapping, None)
    batch.add(date(2024, 6, 4), "f4", _batch_inputs({"AAA": 1}, day=1), mapping, "epoch1")

    class _Ingress:
        source, timeframe, kind = "massive", "5m", "sip_flat_agg"

    class _Write:
        future_tolerance_s = 3600
        batch_rows = 50_000

    class _Params:
        vendor_codes, kind_codes, write = {"massive"}, {"sip_flat_agg"}, _Write()

    raw = batch.raw_batch(_Ingress(), _Params())
    assert raw.symbols.tolist() == ["AAA"] * 4 + ["BBX"] * 2  # CCC unmapped, BBB as BBX
    expected_served = [first, first, first, second, first, first]
    assert raw.served_us.tolist() == [loader.datetime_to_us(t) for t in expected_served]
    lineage = batch.lineage()
    assert sorted(lineage) == ["AAA", "BBX"]
    assert [f[0] for f in lineage["AAA"]["files"]] == ["2024-06-03", "2024-06-04"]
    assert lineage["AAA"]["definition_epoch_ids"] == ["None", "epoch1"]
    assert lineage["BBX"]["ticker_events"] == {"e2": "BBB"}


def test_all_tickers_checks_every_instrument_and_loads_1d_only():
    active, every = ["AAPL", "MSFT"], ["AAPL", "MSFT", "DEAD"]
    assert loader.checked_symbols(False, active, every) == ["AAPL", "MSFT"]
    assert loader.checked_symbols(True, active, every) == ["AAPL", "DEAD", "MSFT"]
    with pytest.raises(SystemExit):
        loader.main(["--timeframe", "5m", "--years", "2010", "--all-tickers"])


def test_a_dead_name_without_a_span_or_gap_row_refuses_an_all_tickers_run():
    spans = [TickerSpan("e1", "AAPL", "AAPL", date(2003, 9, 10), None)]
    checked = loader.checked_symbols(True, ["AAPL"], ["AAPL", "DEAD"])
    assert unaccounted_instruments(checked, spans, set()) == ["DEAD"]
    assert unaccounted_instruments(checked, spans, {"DEAD"}) == []


class _FakeCursor:
    """symbol, ticker_event and instruments answers for run(): one active name with a span, one
    inactive name with neither a span nor a gap row (or, when `span_for_dead`, with a span)."""

    def __init__(self, span_for_dead: bool = False, doubted: tuple = (), members=("AAPL",)):
        self.span_for_dead = span_for_dead
        self.members = members
        self.doubted = doubted
        self.sql = ""

    def execute(self, sql, *args):
        self.sql = sql

    def fetchall(self):
        if "bar_hold_current" in self.sql:
            return [(symbol,) for symbol in self.doubted]
        if "stage2_pit" in self.sql:  # read_all_symbols
            return [("AAPL",), ("DEAD",)]
        if "universe_membership WHERE tier_5m" in self.sql:
            return [("AAPL",)]  # the 5m tier: AAPL only
        if "universe_membership WHERE symbol" in self.sql:
            return [(symbol,) for symbol in self.members]
        if "ticker_event" in self.sql:
            rows = [("e1", "AAPL", "AAPL", date(2003, 9, 10), None)]
            if self.span_for_dead:
                rows.append(("e2", "DEAD", "DEAD", date(2003, 9, 10), date(2008, 1, 1)))
            return rows
        if "is_active" in self.sql:
            return [("AAPL",)]
        return [("AAPL",), ("DEAD",)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Reached(Exception):
    """Raised by the stub archive index: the completeness check was passed."""


def _run_loader(monkeypatch, tmp_path, argv, cursor):
    gap = tmp_path / "gap_list.csv"
    gap.write_text("symbol\n")
    conn = type("Conn", (), {"cursor": lambda self: cursor, "close": lambda self: None})()
    monkeypatch.setattr(loader.psycopg, "connect", lambda *a, **k: conn)
    monkeypatch.setattr(loader, "ArchiveIndex", lambda: (_ for _ in ()).throw(_Reached()))
    monkeypatch.setattr(loader, "setup_service_logging", lambda *a, **k: None)

    async def _no_apr():
        return loader._FLOOR_DEFAULT, loader._GRACE_DEFAULT

    monkeypatch.setattr(loader, "_read_floor_apr", _no_apr)
    return loader.main([*argv, "--gap-list", str(gap)])


def test_run_refuses_a_dead_name_with_no_span_or_gap_row_only_under_all_tickers(
    monkeypatch, tmp_path, capsys
):
    base = ["--timeframe", "1d", "--years", "2010"]
    assert _run_loader(monkeypatch, tmp_path, [*base, "--all-tickers"], _FakeCursor()) == 2
    assert "DEAD" in capsys.readouterr().out
    with pytest.raises(_Reached):  # without the flag the check passes and the run goes on
        _run_loader(monkeypatch, tmp_path, base, _FakeCursor())


def test_the_load_leaves_held_names_out_of_its_expected_unselected_slots(monkeypatch, tmp_path):
    seen = []

    def spy(*args, **kwargs):
        seen.append(kwargs["doubted"])
        raise _Reached()

    index = type("Index", (), {"sessions": [], "present_on": None})
    monkeypatch.setattr(loader, "judge_span", lambda *a: type("V", (), {"trimmed": None})())
    monkeypatch.setattr(loader, "verdict_table", lambda v: "")
    monkeypatch.setattr(
        loader, "IncumbentSlots", lambda *a: type("S", (), {"of": lambda s, d: 0})()
    )
    monkeypatch.setattr(loader, "year_files", lambda *a, **k: [Path("2010-01-04.csv.gz")])
    monkeypatch.setattr(loader, "_read_session", lambda *a: (None, []))
    monkeypatch.setattr(loader, "account_day", spy)
    gap = tmp_path / "gap_list.csv"
    gap.write_text("symbol\nDEAD\n")
    cursor = _FakeCursor(doubted=("AAPL",))
    conn = type("Conn", (), {"cursor": lambda self: cursor, "close": lambda self: None})()
    monkeypatch.setattr(loader.psycopg, "connect", lambda *a, **k: conn)
    monkeypatch.setattr(loader, "ArchiveIndex", index)
    monkeypatch.setattr(loader, "setup_service_logging", lambda *a, **k: None)
    with pytest.raises(_Reached):
        loader.main(["--timeframe", "1d", "--years", "2010", "--gap-list", str(gap)])
    assert seen == [{"AAPL"}]


def test_all_tickers_refuses_when_no_name_outside_the_active_set_has_a_span(
    monkeypatch, tmp_path, capsys
):
    argv = ["--timeframe", "1d", "--years", "2010", "--all-tickers"]
    gap = tmp_path / "gap_list.csv"
    gap.write_text("symbol\nDEAD\n")  # accounted for by a gap row, still no span outside active
    conn = type("Conn", (), {"cursor": lambda self: _FakeCursor(), "close": lambda self: None})()
    monkeypatch.setattr(loader.psycopg, "connect", lambda *a, **k: conn)
    monkeypatch.setattr(loader, "setup_service_logging", lambda *a, **k: None)
    assert loader.main([*argv, "--gap-list", str(gap)]) == 2
    assert "adds nothing" in capsys.readouterr().out
    with pytest.raises(_Reached):  # a span for the dead name lets the run past both checks
        _run_loader(monkeypatch, tmp_path, argv, _FakeCursor(span_for_dead=True))


def test_all_tickers_parses_with_1d(monkeypatch):
    seen = []
    monkeypatch.setattr(loader, "run", lambda args: seen.append(args) or 0)
    assert loader.main(["--timeframe", "1d", "--years", "2010", "--all-tickers"]) == 0
    assert seen[0].all_tickers and seen[0].timeframe == "1d"


def test_a_year_with_unselected_slots_or_basis_flags_fails_its_gate():
    # the status word is not an exit code (todo 609 G5): the run refuses loudly and stops
    from scripts.ops.bars.ops_massive_load import year_gate_failure
    from services.bar_load import LoadResult

    assert year_gate_failure(LoadResult()) is None
    assert year_gate_failure(LoadResult(n_selection_deferred=3)) is None  # RAW-ONLY, not a failure
    unselected = year_gate_failure(LoadResult(n_unselected=2))
    assert unselected is not None and "2 landed slots" in unselected
    flagged = year_gate_failure(LoadResult(n_unselected=1, n_basis_flagged=4))
    assert flagged is not None and "1 landed slots" in flagged and "4 series" in flagged


def test_post_seam_unselected_slots_pass_only_when_they_equal_the_expected_massive_only():
    # 2026-12-04: after the 2026-11-16 seam the policy ranks Alpaca, so a Massive bar there lands
    # in raw and is never a canonical winner; the year gate accepts exactly that count
    from scripts.ops.bars.ops_massive_load import year_gate_failure
    from services.bar_load import LoadResult

    assert year_gate_failure(LoadResult(n_unselected=7), post_seam_expected=7) is None
    short = year_gate_failure(LoadResult(n_unselected=6), post_seam_expected=7)
    assert short is not None and "6 landed slots" in short and "7 expected" in short
    extra = year_gate_failure(LoadResult(n_unselected=8), post_seam_expected=7)
    assert extra is not None and "8 landed slots" in extra
    # a pre-seam unselected slot (no post-seam expectation) still fails, as before
    pre = year_gate_failure(LoadResult(n_unselected=1))
    assert pre is not None and "1 landed slots" in pre
    # a basis flag still fails whatever the unselected count
    flagged = year_gate_failure(LoadResult(n_unselected=7, n_basis_flagged=2), post_seam_expected=7)
    assert flagged is not None and "2 series" in flagged


def test_post_seam_massive_only_counts_only_the_days_on_or_after_the_seam():
    from datetime import date

    from scripts.ops.bars.ops_massive_load import DayReport, post_seam_massive_only

    reports = [
        DayReport(date(2026, 11, 13), massive_only=5),
        DayReport(date(2026, 11, 16), massive_only=3),
        DayReport(date(2026, 11, 17), massive_only=4),
    ]
    assert post_seam_massive_only(reports, date(2026, 11, 16)) == 7
    assert post_seam_massive_only(reports, date(2027, 1, 1)) == 0


class _PolicyCursor:
    def __init__(self, rows):
        self.rows, self.sql = rows, None

    def execute(self, sql, params=None):
        self.sql, self.params = sql, params

    def fetchall(self):
        return self.rows


def test_the_seam_is_read_from_the_policy_and_a_missing_row_refuses():
    from datetime import UTC, date, datetime

    import pytest

    from scripts.ops.bars.ops_massive_load import read_seam

    cur = _PolicyCursor([(datetime(2026, 11, 16, tzinfo=UTC),)])
    assert read_seam(cur, "5m") == date(2026, 11, 16)
    assert "bar_source_policy_current" in cur.sql and cur.params == ("5m",)
    assert read_seam(_PolicyCursor([(date(2026, 11, 16),)]), "1d") == date(2026, 11, 16)
    with pytest.raises(RuntimeError, match="0 open default 5m rows"):
        read_seam(_PolicyCursor([]), "5m")
    with pytest.raises(RuntimeError, match="2 open default 5m rows"):
        read_seam(_PolicyCursor([(date(2026, 11, 16),), (date(2026, 12, 1),)]), "5m")


def _write_day_file(path, rows):
    import csv

    with gzip.open(path, "wt", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["ticker", "volume", "open", "close", "high", "low", "window_start", "transactions"]
        )
        writer.writerows(rows)


def test_the_loader_excludes_a_row_its_file_stamps_at_another_session_and_counts_it(tmp_path):
    from src.intelligence.bars.massive_flat import extended_bounds_ns

    own = extended_bounds_ns(date(2019, 8, 12))[0]
    other = extended_bounds_ns(date(2019, 8, 13))[0]
    path = tmp_path / "2019-08-12.csv.gz"
    _write_day_file(
        path, [["AAA", 5, 1.0, 1.1, 1.2, 0.9, own, 1], ["BBB", 0, 2.0, 2.0, 2.0, 2.0, other, 0]]
    )
    bars, excluded = loader._read_session("1d", path, date(2019, 8, 12))
    assert list(bars.tickers) == ["AAA"] and len(bars) == 1
    assert excluded == [  # exactly as served: every column, nothing rounded or dropped
        {
            "ticker": "BBB",
            "volume": 0,
            "open": 2.0,
            "close": 2.0,
            "high": 2.0,
            "low": 2.0,
            "window_start": other,
            "transactions": 0,
        }
    ]
    clean = tmp_path / "2019-08-13.csv.gz"
    _write_day_file(clean, [["AAA", 6, 1.0, 1.1, 1.2, 0.9, other, 1]])
    again, none = loader._read_session("1d", clean, date(2019, 8, 13))
    assert len(again) == 1 and none == []


def test_the_year_line_and_the_evidence_csv_report_the_excluded_rows(tmp_path, capsys):
    day = loader.DayReport(date(2019, 8, 12), misstamped_rows=2)
    loader._print_year("1d", 2019, [day, loader.DayReport(date(2019, 8, 13))], 1.0)
    assert "mis-stamped rows excluded 2" in capsys.readouterr().out
    out = tmp_path / "report.json"
    args = type("A", (), {"out": out, "timeframe": "1d", "years": [2019], "apply": False})()
    rows = [{"file": "2019-08-12.csv.gz", "ticker": "BBB", "window_start": 5, "volume": 0}]
    loader._write_report(args, {2019: [day]}, {}, rows)
    evidence = tmp_path / "report_misstamped_rows.csv"
    assert evidence.read_text().splitlines() == [
        "file,ticker,window_start,volume",
        "2019-08-12.csv.gz,BBB,5,0",
    ]
    assert "mis-stamped rows excluded: 1" in capsys.readouterr().out
    loader._write_report(args, {2019: []}, {}, [])  # a clean run leaves the old evidence alone
    assert evidence.exists() and "BBB" in evidence.read_text()


def test_a_bare_5m_apply_is_refused_in_run_before_any_read(monkeypatch, capsys):
    # a bare 5m write would map every instrument with a span; the nightly leaf calls run() with a
    # Namespace that has no symbols_file, so the refusal is in run()
    monkeypatch.setattr(loader, "setup_service_logging", lambda *a, **k: None)
    monkeypatch.setattr(loader.psycopg, "connect", lambda *a, **k: pytest.fail("connected"))
    args = argparse.Namespace(
        timeframe="5m",
        years=[2010],
        month=None,
        gap_list=None,
        out=None,
        apply=True,
        all_tickers=False,
    )
    assert loader.run(args) == 2
    assert "needs --symbols-file" in capsys.readouterr().out
    assert loader.main(["--timeframe", "5m", "--years", "2010", "--apply"]) == 2


def test_symbols_file_excludes_all_tickers(tmp_path):
    names = tmp_path / "names.txt"
    names.write_text("AAPL\n")
    with pytest.raises(SystemExit):
        loader.main(
            ["--timeframe", "1d", "--years", "2010", "--all-tickers", "--symbols-file", str(names)]
        )


def test_read_symbols_file_skips_blanks_and_comments_and_refuses_an_empty_file(tmp_path):
    names = tmp_path / "names.txt"
    names.write_text("# tier names\nMSFT\n\nAAPL  # kept\nMSFT\n")
    assert loader.read_symbols_file(names) == ["AAPL", "MSFT"]
    names.write_text("# nothing\n\n")
    with pytest.raises(ValueError):
        loader.read_symbols_file(names)


def test_a_5m_symbols_file_refuses_a_name_outside_the_tier(monkeypatch, tmp_path, capsys):
    names = tmp_path / "names.txt"
    names.write_text("AAPL\nDEAD\n")
    argv = ["--timeframe", "5m", "--years", "2010", "--apply", "--symbols-file", str(names)]
    assert _run_loader(monkeypatch, tmp_path, argv, _FakeCursor(span_for_dead=True)) == 2
    assert "1 listed symbols have no tier_5m row: ['DEAD']" in capsys.readouterr().out


def test_a_raw_only_load_takes_any_placed_name(monkeypatch, tmp_path, capsys):
    names = tmp_path / "names.txt"
    names.write_text("DEAD\n")
    argv = ["--timeframe", "5m", "--years", "2010", "--apply", "--raw-only"]
    argv += ["--symbols-file", str(names)]
    cursor = _FakeCursor(span_for_dead=True, members=())  # in no universe month
    with pytest.raises(_Reached):  # past the gate, to the first file
        _run_loader(monkeypatch, tmp_path, argv, cursor)


def test_a_raw_only_load_refuses_a_name_the_map_does_not_place(monkeypatch, tmp_path, capsys):
    names = tmp_path / "names.txt"
    names.write_text("DEAD\n")
    argv = ["--timeframe", "5m", "--years", "2010", "--apply", "--raw-only"]
    argv += ["--symbols-file", str(names)]
    assert _run_loader(monkeypatch, tmp_path, argv, _FakeCursor()) == 2
    assert "1 listed symbols have no Massive span: ['DEAD']" in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra",
    [
        ["--timeframe", "1d"],
        ["--timeframe", "1d", "--all-tickers"],
        ["--timeframe", "5m"],
        ["--timeframe", "5m", "--symbols-file", "names.txt", "--identity-file", "check.json"],
    ],
)
def test_raw_only_takes_a_symbols_file_and_records_no_month(extra):
    with pytest.raises(SystemExit):
        loader.main(["--years", "2010", "--raw-only", *extra])


@pytest.mark.parametrize("timeframe", ["1d", "5m"])
def test_a_raw_only_load_of_either_timeframe_refuses_an_unplaced_name(
    monkeypatch, tmp_path, capsys, timeframe
):
    names = tmp_path / "names.txt"
    names.write_text("DEAD\n")
    argv = ["--timeframe", timeframe, "--years", "2010", "--apply", "--raw-only"]
    argv += ["--symbols-file", str(names)]
    assert _run_loader(monkeypatch, tmp_path, argv, _FakeCursor()) == 2
    assert "1 listed symbols have no Massive span: ['DEAD']" in capsys.readouterr().out


def test_a_symbols_file_restricts_the_spans(monkeypatch, tmp_path, capsys):
    names = tmp_path / "names.txt"
    names.write_text("AAPL\n")
    argv = ["--timeframe", "5m", "--years", "2010", "--apply", "--symbols-file", str(names)]
    with pytest.raises(_Reached):  # DEAD's span is dropped before any file is read
        _run_loader(monkeypatch, tmp_path, argv, _FakeCursor(span_for_dead=True))
    assert "symbols file: 1 symbols, 1 spans" in capsys.readouterr().out


def test_a_symbols_file_drives_the_completeness_check(monkeypatch, tmp_path, capsys):
    names = tmp_path / "names.txt"
    names.write_text("AAPL\nDEAD\n")
    base = ["--timeframe", "1d", "--years", "2010"]
    with pytest.raises(_Reached):  # without the file DEAD (inactive) is not checked
        _run_loader(monkeypatch, tmp_path, base, _FakeCursor())
    # listed, DEAD has neither a span nor a gap row: refused before a file is read
    assert (
        _run_loader(monkeypatch, tmp_path, [*base, "--symbols-file", str(names)], _FakeCursor())
        == 2
    )
    assert "DEAD" in capsys.readouterr().out


# Throughput floor (retro 2026-12-05): a rate and projected finish every few files, and a stop under the floor.
def test_throughput_is_bars_per_second_and_a_projection_by_file_count():
    days = [loader.DayReport(day=date(2025, 1, 2 + i), bars_out=1000) for i in range(25)]
    rate, projected = loader.throughput(days, 250.0, 250)
    assert rate == 100.0 and projected == 2500.0
    assert loader.throughput([], 10.0, 250) == (0.0, None)
    one_empty = [loader.DayReport(day=date(2025, 1, 2))]
    assert loader.throughput(one_empty, 10.0, 250) == (0.0, None)  # nothing out yet: no projection


def test_floor_breach_needs_the_grace_period_and_a_rate_under_the_floor():
    assert loader.floor_breach(270.0, 120.0, 1000.0, 900.0) is None  # inside the grace period
    assert loader.floor_breach(6541.0, 5000.0, 1000.0, 900.0) is None  # the measured 2025 rate
    assert (
        loader.floor_breach(270.0, 1200.0, 1000.0, 900.0)
        == "270 bars/s after 1200s is under the floor 1000 bars/s"
    )


# --- the record of a whole load (todo 650) -------------------------------------------------


def _recorded_run(
    monkeypatch,
    tmp_path,
    *,
    code=0,
    table=True,
    flagged=None,
    days=None,
    splits=None,
    newest=None,
    **changes,
):
    """run() with the load itself stubbed to `code`: (exit code, the records written)."""
    written = []
    now = datetime.now(UTC)
    check = identity.IdentityCheck(
        now, flagged or {}, {"GONE": "not listed"}, newest or date(2100, 1, 1)
    )
    check_file = tmp_path / "check.json"
    identity.write_check(check_file, check)
    exclude = tmp_path / "exclude.txt"
    exclude.write_text("BAD  # doubt\n")
    monkeypatch.setattr(loader, "_load_years", lambda args: written.append("load") or code)
    monkeypatch.setattr(
        loader, "year_files", lambda *a, **k: [Path(f"{d}.csv.gz") for d in days or ()]
    )
    monkeypatch.setattr(loader, "read_tier", lambda: {"AAPL", "BAD"})
    monkeypatch.setattr(loader, "_split_doubts", lambda: splits or {})
    monkeypatch.setattr(loader.feed_load, "table_exists", lambda conn: table)
    monkeypatch.setattr(loader.feed_load, "record_feed_load", lambda conn, **kw: written.append(kw))
    monkeypatch.setattr(loader, "_connect", contextlib.nullcontext)
    monkeypatch.setattr(loader, "_hold_doubted", lambda f: written.append(f) if f else None)
    monkeypatch.setattr(loader, "_select_loaded_month", lambda plan, path: written.append("select"))
    args = dict(
        timeframe="1d",
        years=[2026],
        month=12,
        gap_list=None,
        out=None,
        apply=True,
        all_tickers=True,
        symbols_file=None,
        exclude_file=exclude,
        identity_file=check_file,
    )
    return loader.run(argparse.Namespace(**args | changes)), written


DEC = ("2026-12-02", "2026-12-01")


def test_a_whole_load_that_exits_0_is_recorded_with_its_days_and_unresolved_names(
    monkeypatch, tmp_path
):
    code, written = _recorded_run(monkeypatch, tmp_path, days=DEC, flagged={"BAD": "doubt"})
    assert code == 0
    assert written == [
        {"BAD": "doubt"},  # held before a bar is loaded, so a failed hold loads nothing
        "load",
        {
            "timeframe": "1d",
            "month": date(2026, 12, 1),
            "file_days": [date(2026, 12, 1), date(2026, 12, 2)],
            "unresolved": {"BAD": "identity: doubt", "GONE": "identity: not listed"},
        },
    ]


def test_a_day_file_newer_than_the_identity_check_is_not_loaded(monkeypatch, tmp_path, capsys):
    code, written = _recorded_run(monkeypatch, tmp_path, days=DEC, newest=date(2026, 12, 1))
    assert (code, written) == (2, [])
    assert "newer than the identity check" in capsys.readouterr().out


def test_a_name_excluded_by_hand_is_unresolved_too(monkeypatch, tmp_path):
    _, written = _recorded_run(monkeypatch, tmp_path, days=DEC)
    assert set(written[1]["unresolved"]) == {"BAD", "GONE"}  # BAD: excluded, never flagged


def test_an_unrecorded_split_outranks_the_identity_reason(monkeypatch, tmp_path):
    splits = {"GONE": "unrecorded_split 2026-12-07"}
    _, written = _recorded_run(monkeypatch, tmp_path, days=DEC, splits=splits)
    assert written[1]["unresolved"]["GONE"] == "unrecorded_split 2026-12-07"
    assert written[1]["unresolved"]["BAD"] == "excluded from the load"


def test_a_flagged_name_loads_raw_held_first_and_recorded_unresolved(monkeypatch, tmp_path):
    # owner 2026-12-26: load all names, flags gate compute only (todo 857)
    code, written = _recorded_run(
        monkeypatch, tmp_path, days=DEC, flagged={"NEW": "doubt"}, exclude_file=None
    )
    assert code == 0
    assert written[:2] == [{"NEW": "doubt"}, "load"]
    assert written[2]["unresolved"]["NEW"] == "identity: doubt"


def test_a_5m_record_needs_every_tier_name_listed_flagged_ones_too(monkeypatch, tmp_path, capsys):
    listed = tmp_path / "tier.txt"
    listed.write_text("AAPL\n")
    code, written = _recorded_run(
        monkeypatch,
        tmp_path,
        days=DEC,
        flagged={"BAD": "doubt"},
        exclude_file=None,
        timeframe="5m",
        all_tickers=False,
        symbols_file=listed,
    )
    assert (code, written) == (2, [])
    assert "tier names not listed" in capsys.readouterr().out


@pytest.mark.parametrize("code", [2, 3, 4])
def test_a_load_that_failed_or_stopped_part_way_is_never_recorded(monkeypatch, tmp_path, code):
    assert _recorded_run(monkeypatch, tmp_path, days=DEC, code=code) == (code, ["load"])


def test_a_load_without_an_identity_result_or_a_dry_run_records_nothing(monkeypatch, tmp_path):
    assert _recorded_run(monkeypatch, tmp_path, days=DEC, identity_file=None) == (0, ["load"])
    assert _recorded_run(monkeypatch, tmp_path, days=DEC, apply=False) == (0, ["load"])


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"all_tickers": False}, "--all-tickers"),
        ({"month": None}, "one month"),
        ({"days": ()}, "no day file"),
        ({"table": False}, "migration 702"),
    ],
)
def test_a_load_that_could_not_be_recorded_is_refused_before_it_starts(
    monkeypatch, tmp_path, capsys, changes, why
):
    code, written = _recorded_run(monkeypatch, tmp_path, **{"days": DEC} | changes)
    assert (code, written) == (2, [])
    assert why in capsys.readouterr().out


def test_a_5m_load_is_whole_only_when_it_lists_every_tier_name_not_excluded(
    monkeypatch, tmp_path, capsys
):
    names = tmp_path / "names.txt"
    names.write_text("AAPL\n")
    five = {"timeframe": "5m", "all_tickers": False, "symbols_file": names, "days": DEC}
    code, written = _recorded_run(monkeypatch, tmp_path, flagged={"BAD": "doubt"}, **five)
    assert code == 0 and written[-1]["timeframe"] == "5m"
    names.write_text("MSFT\n")
    code, written = _recorded_run(monkeypatch, tmp_path, flagged={"BAD": "doubt"}, **five)
    assert (code, written) == (2, []) and "AAPL" in capsys.readouterr().out


def test_a_day_file_that_drops_many_mis_stamped_rows_is_not_counted_as_loaded():
    rows = [{"file": "2026-12-01.csv.gz"}] * (loader.MAX_MISSTAMPED_ROWS_PER_FILE + 1)
    assert "2026-12-01.csv.gz" in loader.misstamp_refusal(rows)
    # the archive's one known bad file, 29 rows, still loads
    assert loader.misstamp_refusal([{"file": "2019-08-12.csv.gz"}] * 29) is None


def test_a_5m_month_is_selected_before_it_is_recorded(monkeypatch, tmp_path):
    symbols = tmp_path / "symbols.txt"
    symbols.write_text("AAPL\nBAD\n")
    code, written = _recorded_run(
        monkeypatch, tmp_path, days=DEC, timeframe="5m", symbols_file=symbols
    )
    assert code == 0
    assert written[:2] == ["load", "select"] and written[2]["timeframe"] == "5m"


def test_all_tickers_does_not_check_a_rolled_back_installs_spanless_instruments():
    # an applied pit rollback leaves stage2 rows with no span and no gap row; the 1d load must run
    cursor = _PolicyCursor([("AAPL",)])
    assert loader.read_all_symbols(cursor) == ["AAPL"]
    assert "stage2_pit" in cursor.sql and "retired_at IS NULL" in cursor.sql
