"""Yahoo dividend derivation and the nightly writer's per-name failure policy (todo 428).

The IBKR source and its two-source reconciliation are retired (2026-12-05, todo 504); the
massive source's pure rule is tested in test_dividend_event_writer_massive.py.
"""

import asyncio
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import services.dividend_event_writer as dividend_event_writer
from services.dividend_event_writer import (
    SOURCE_YAHOO,
    Derivation,
    DividendEvent,
    derive_yahoo_events,
    disagreeing_yields,
    vanished_ex_dates,
)
from src.core.models import AssetClass
from tests.unit._apr_rows import apr_records

D = date(2012, 10, 1)


def test_short_and_invalid_input():
    with pytest.raises(ValueError, match="too few"):
        derive_yahoo_events([(date(2020, 1, 1), 10.0, 0.0)])
    nan = float("nan")
    with pytest.raises(ValueError, match="unusable close"):
        derive_yahoo_events([(date(2020, 1, 1), 10.0, 0.0), (date(2020, 1, 2), nan, 0.2)])
    with pytest.raises(ValueError, match="unusable close"):  # the close a yield is taken from
        derive_yahoo_events(
            [(D, 10.0, 0), (D + timedelta(1), nan, 0), (D + timedelta(2), 9.0, 0.2)]
        )
    with pytest.raises(ValueError, match="unusable close"):
        derive_yahoo_events([(D, 10.0, 0.0), (D + timedelta(1), -1.0, 0.0)])
    # An untraded day away from any dividend is dropped, not fatal.
    d = derive_yahoo_events(
        [
            (D, 10.0, 0),
            (D + timedelta(1), nan, 0),
            (D + timedelta(2), 9.0, 0),
            (D + timedelta(3), 9.5, 0.2),
        ]
    )
    assert [(e.ex_date, e.prev_close) for e in d.events] == [(D + timedelta(3), 9.0)]
    with pytest.raises(ValueError, match="negative dividend"):
        derive_yahoo_events([(date(2020, 1, 1), 10.0, 0.0), (date(2020, 1, 2), 10.0, -0.1)])


def test_yahoo_events_use_the_prior_close_and_skip_row_zero():
    d0 = date(2020, 1, 2)
    rows = [(d0, 100.0, 0.5), (d0 + timedelta(1), 101.0, 0.0), (d0 + timedelta(2), 99.0, 0.8)]
    d = derive_yahoo_events(rows)
    assert [(e.ex_date, e.amount, e.prev_close) for e in d.events] == [(rows[2][0], 0.8, 101.0)]
    assert (d.covered_from, d.covered_to) == (rows[1][0], rows[2][0])


def test_rederived_yield_is_split_invariant():
    event = DividendEvent(date(2020, 3, 20), amount=1.80, prev_close=600.0, yield_tolerance=1e-5)
    derivation = Derivation([event], event.ex_date, event.ex_date)
    # Stored before a 2:1 split: amount 3.60 on a 1200 close, same yield.
    assert disagreeing_yields({event.ex_date: 3.60 / 1200.0}, derivation) == []
    assert disagreeing_yields({event.ex_date: 2.00 / 600.0}, derivation) == [event.ex_date]


def test_vanished_ex_dates_only_inside_the_examined_span():
    event = DividendEvent(D + timedelta(1), 0.5, 100.0, 1e-6)
    derivation = Derivation([event], D, D + timedelta(20))
    stored = {D, D + timedelta(1), D + timedelta(40)}
    assert vanished_ex_dates(stored, derivation) == [D]


def test_yahoo_tolerance_absorbs_split_rerounding():
    # A 10:1 split re-scales and re-rounds: 0.52 on 41.37 becomes 0.052 on 4.14 (cents).
    event = derive_yahoo_events([(D, 41.40, 0.0), (D + timedelta(1), 41.37, 0.52)]).events[0]
    assert abs(0.052 / 4.14 - event.dividend_yield) <= event.yield_tolerance


# ---------------------------------------------------------------------------
# The nightly writer over a fake connection: first derivation wins, the
# coverage window refuses gaps, and per-name isolation
# (threshold.dividend.max_failure_fraction) gates the run's end state.
# ---------------------------------------------------------------------------


class FakeDividendConn:
    """asyncpg.Connection-shaped fake over in-memory dividend stores.

    Applies the same first-derivation-wins and ON CONFLICT semantics the live tables carry, so
    a test can assert what a run leaves behind."""

    def __init__(self, apr_extra=None):
        self.apr_extra = apr_extra or {}  # extra config_state rows the test needs read
        self.events = {}  # (symbol, source) -> {ex_date: (amount, prev_close)}
        self.coverage = {}  # (symbol, source) -> (covered_from, covered_to)

    class _Txn:
        def __init__(self, outer):
            self.outer = outer

        async def __aenter__(self):
            return None

        async def __aexit__(self, *exc):
            return False

    def transaction(self):
        return FakeDividendConn._Txn(self)

    async def fetch(self, sql, *args):
        if "config_state" in sql:  # load_apr_dict_async: the writer's APR keys
            return apr_records(
                {
                    "threshold.dividend.max_failure_fraction": "0.05",
                    **self.apr_extra,
                }
            )
        if "AS dividend_yield" in sql:  # _write: this source's stored events
            symbol, source = args
            return [
                {"ex_date": ex, "dividend_yield": amount / prev_close}
                for ex, (amount, prev_close) in sorted(
                    self.events.get((symbol, source), {}).items()
                )
            ]
        raise AssertionError(f"unexpected fetch: {sql}")

    async def fetchrow(self, sql, *args):
        if "dividend_event_coverage" in sql:  # _write: this source's stored span
            span = self.coverage.get((args[0], args[1]))
            return {"covered_from": span[0], "covered_to": span[1]} if span is not None else None
        raise AssertionError(f"unexpected fetchrow: {sql}")

    async def execute(self, sql, *args):
        if "dividend_event_coverage" in sql:
            symbol, source, lo, hi, _checked = args
            old = self.coverage.get((symbol, source), (lo, hi))
            self.coverage[(symbol, source)] = (min(old[0], lo), max(old[1], hi))
            return "INSERT 0 1"
        raise AssertionError(f"unexpected execute: {sql}")

    async def executemany(self, sql, args_seq):
        if "INSERT INTO dividend_events" in sql:
            for symbol, ex_date, source, amount, prev_close, _version in args_seq:
                self.events.setdefault((symbol, source), {}).setdefault(
                    ex_date, (amount, prev_close)
                )
            return "INSERT 0 0"
        raise AssertionError(f"unexpected executemany: {sql}")


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    class _Acquire:
        def __init__(self, conn):
            self.conn = conn

        async def __aenter__(self):
            return self.conn

        async def __aexit__(self, *exc):
            return False

    def acquire(self):
        return FakePool._Acquire(self.conn)


def _equity(symbol):
    return SimpleNamespace(symbol=symbol, asset_class=AssetClass.EQUITY)


def _patch_yahoo(monkeypatch, rows_by_symbol):
    async def fetch(symbol):
        if symbol in rows_by_symbol:
            rows, error = rows_by_symbol[symbol]
            return list(rows), error
        return [], "too few daily rows"

    monkeypatch.setattr(
        dividend_event_writer, "yahoo", SimpleNamespace(fetch_daily_close_and_dividends=fetch)
    )


def _run_writer(monkeypatch, conn, instruments, rows_by_symbol):
    _patch_yahoo(monkeypatch, rows_by_symbol)
    writer = dividend_event_writer.DividendEventWriter(
        "postgresql://unused",
        None,
        [SOURCE_YAHOO],
        [i.symbol for i in instruments],
    )
    monkeypatch.setattr(
        dividend_event_writer,
        "get_active_contracts",
        lambda settings, dimension: list(instruments),
    )
    asyncio.run(writer.execute(FakePool(conn)))
    return writer


_YAHOO_ROWS = [(date(2026, 1, 2), 10.0, 0.0), (date(2026, 1, 3), 10.0, 0.50)]
_FAILING = ("PSKY", "WBD", "QRVO", "CCO")


def test_yahoo_run_writes_events_and_coverage_first_derivation_wins(monkeypatch):
    conn = FakeDividendConn()
    _run_writer(monkeypatch, conn, [_equity("JPM")], {"JPM": (_YAHOO_ROWS, None)})
    assert conn.events[("JPM", "yahoo")] == {_YAHOO_ROWS[1][0]: (0.50, 10.0)}
    assert conn.coverage[("JPM", "yahoo")] == (_YAHOO_ROWS[1][0], _YAHOO_ROWS[1][0])
    _run_writer(monkeypatch, conn, [_equity("JPM")], {"JPM": (_YAHOO_ROWS, None)})
    # A rerun is first-derivation-wins: no duplicate row, the stored amount stands.
    assert conn.events[("JPM", "yahoo")] == {_YAHOO_ROWS[1][0]: (0.50, 10.0)}


def test_a_window_starting_after_stored_coverage_refuses(monkeypatch):
    later = [(date(2026, 3, 2), 10.0, 0.0), (date(2026, 3, 3), 10.0, 0.40)]
    conn = FakeDividendConn()
    conn.coverage[("JPM", "yahoo")] = (date(2025, 1, 1), date(2025, 12, 31))
    # One symbol, wholly failed: the fraction is 1.0, above the threshold, so the run is loud.
    with pytest.raises(RuntimeError, match="exceeds"):
        _run_writer(monkeypatch, conn, [_equity("JPM")], {"JPM": (later, None)})
    assert conn.events.get(("JPM", "yahoo"), {}) == {}


def test_a_vanished_stored_ex_date_fails_the_symbol(monkeypatch):
    no_dividend = [(date(2026, 1, 2), 10.0, 0.0), (date(2026, 1, 3), 10.0, 0.0)]
    conn = FakeDividendConn()
    conn.events[("JPM", "yahoo")] = {date(2026, 1, 3): (0.60, 10.0)}
    conn.coverage[("JPM", "yahoo")] = (date(2026, 1, 1), date(2026, 3, 1))
    with pytest.raises(RuntimeError, match="exceeds"):
        _run_writer(monkeypatch, conn, [_equity("JPM")], {"JPM": (no_dividend, None)})
    # The stored event stands untouched.
    assert conn.events[("JPM", "yahoo")] == {date(2026, 1, 3): (0.60, 10.0)}


class _CaptureLogger:
    def __init__(self):
        self.events = []

    def info(self, event, **kw):
        self.events.append((event, kw))

    def warning(self, event, **kw):
        self.events.append((event, kw))


def _run_yahoo_writer(instruments, failing, threshold, monkeypatch):
    """Run the writer over `instruments` with Yahoo failing for `failing` symbols and
    threshold.dividend.max_failure_fraction read as `threshold`. Returns (writer, conn, logs)."""

    async def fetch(symbol):
        if symbol in failing:
            return [], "too few daily rows"
        return list(_YAHOO_ROWS), None

    monkeypatch.setattr(
        dividend_event_writer, "yahoo", SimpleNamespace(fetch_daily_close_and_dividends=fetch)
    )
    writer = dividend_event_writer.DividendEventWriter(
        "postgresql://unused",
        None,
        [SOURCE_YAHOO],
        [i.symbol for i in instruments],
    )
    logs = _CaptureLogger()
    writer.logger = logs
    conn = FakeDividendConn(apr_extra={"threshold.dividend.max_failure_fraction": str(threshold)})
    monkeypatch.setattr(
        dividend_event_writer,
        "get_active_contracts",
        lambda settings, dimension: list(instruments),
    )
    asyncio.run(writer.execute(FakePool(conn)))
    return writer, conn, logs


def test_minority_symbol_failures_complete_partial(monkeypatch):
    """4 dead/thin names of 1,529 (the 2026-10-16 nightly condition): the pass is kept, the
    run completes with a partial status, and each failed name is logged with its reason."""
    names = [f"N{i:04d}" for i in range(1525)] + list(_FAILING)
    instruments = [_equity(symbol) for symbol in names]
    writer, conn, logs = _run_yahoo_writer(instruments, set(_FAILING), 0.05, monkeypatch)
    assert writer.completion_status == "partial"
    failed_lines = [
        kw for event, kw in logs.events if event == "dividend_event_writer.symbol_failed"
    ]
    assert {kw["symbol"] for kw in failed_lines} == set(_FAILING)
    assert all(kw["reason"] == "too few daily rows" for kw in failed_lines)
    summary = [kw for event, kw in logs.events if event == "dividend_event_writer.partial_run"]
    assert summary == [
        {
            "failed_symbols": 4,
            "symbols": 1529,
            "failure_fraction": round(4 / 1529, 6),
            "max_failure_fraction": 0.05,
        }
    ]
    # The healthy names' events were written, not discarded with the failed pass.
    assert conn.events[("N0000", "yahoo")] == {
        _YAHOO_ROWS[1][0]: (_YAHOO_ROWS[1][2], _YAHOO_ROWS[0][1])
    }


def test_failures_above_the_threshold_exit_nonzero(monkeypatch):
    instruments = [_equity(f"N{i:03d}") for i in range(60)] + [_equity(s) for s in _FAILING]
    with pytest.raises(RuntimeError, match="exceeds"):
        _run_yahoo_writer(instruments, set(_FAILING), 0.05, monkeypatch)


def test_failure_fraction_at_the_threshold_is_partial_not_failure(monkeypatch):
    """4 of 80 is exactly 0.05: the run exits nonzero only when the fraction exceeds it."""
    instruments = [_equity(f"N{i:03d}") for i in range(76)] + [_equity(s) for s in _FAILING]
    writer, _conn, _logs = _run_yahoo_writer(instruments, set(_FAILING), 0.05, monkeypatch)
    assert writer.completion_status == "partial"


def test_threshold_is_read_from_the_apr(monkeypatch):
    """A zero tolerance read from the APR turns a single failed name into a nonzero exit."""
    with pytest.raises(RuntimeError, match="exceeds"):
        _run_yahoo_writer([_equity("JPM"), _equity("PSKY")], {"PSKY"}, 0.0, monkeypatch)
