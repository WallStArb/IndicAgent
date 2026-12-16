"""A `~` DB symbol is asked under its vendor ticker, per ticker span (todo 790): the ledger and
the page store still key on the DB symbol, and the alias is per ask."""

import asyncio
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from scripts.ops.bars import ops_bar_nightly as nightly
from scripts.ops.bars.ops_bar_nightly import NoTickerSpan, vendor_asks
from src.providers.base import RequestRecord


def _at(day: str) -> datetime:
    return datetime.fromisoformat(day).replace(tzinfo=UTC)


WINDOW = [(_at("2026-11-16"), _at("2026-12-01"))]


def test_a_plain_symbol_asks_its_windows_unchanged():
    assert vendor_asks("AAPL", None, WINDOW) == [("AAPL", *WINDOW[0])]


def test_an_open_span_asks_the_window_under_its_ticker():
    spans = [("AAAU", date(2020, 12, 31), None)]
    assert vendor_asks("AAAU~0LPXX872", spans, WINDOW) == [("AAAU", *WINDOW[0])]


def test_a_tilde_symbol_asked_over_a_closed_span_is_refused_loudly():
    """The leaf sends no as-of date: a closed span's ticker would resolve to today's holder."""
    spans = [("OLD", date(2010, 1, 4), date(2026, 11, 20))]
    with pytest.raises(NoTickerSpan, match="closed span"):
        vendor_asks("OLD~X", spans, WINDOW)


def test_a_span_that_starts_inside_the_window_clips_the_start_at_the_window_cut():
    spans = [("NEW", date(2026, 11, 20), None)]
    assert vendor_asks("NEW~X", spans, WINDOW) == [
        ("NEW", datetime(2026, 11, 20, 6, tzinfo=UTC), _at("2026-12-01"))
    ]


def test_a_renamed_symbol_asks_only_the_span_its_window_meets():
    spans = [("AAA", date(2020, 1, 2), date(2026, 11, 1)), ("BBB", date(2026, 11, 1), None)]
    assert vendor_asks("AAA~X", spans, WINDOW) == [("BBB", *WINDOW[0])]


def test_a_plain_symbol_changes_only_by_the_upper_clip_of_a_closed_last_span():
    """Plain SUPN held the ticker until 2026-10-31 (exclusive); the new entity holds it since 11-09."""
    assert vendor_asks("SUPN", [("SUPN", date(2012, 5, 31), date(2026, 10, 31))], WINDOW) == []
    inside = [("X", date(2012, 5, 31), date(2026, 11, 20))]
    assert vendor_asks("X", inside, WINDOW) == [
        ("X", _at("2026-11-16"), datetime(2026, 11, 20, 6, tzinfo=UTC))
    ]
    for spans in (None, [("SUPN", date(2012, 5, 31), None)]):
        assert vendor_asks("SUPN", spans, WINDOW) == [("SUPN", *WINDOW[0])]


def test_a_plain_symbol_is_never_lower_clipped_or_ticker_swapped():
    """Massive spans start at Massive coverage, not at the name: OKE-like spans start late, and
    META's spans carry FB; the ask stays under the symbol with the original window."""
    spans = [("FB", date(2012, 5, 18), date(2022, 6, 9)), ("META", date(2022, 6, 9), None)]
    assert vendor_asks("META", spans, WINDOW) == [("META", *WINDOW[0])]
    assert vendor_asks("OKE", [("OKE", date(2026, 11, 25), None)], WINDOW) == [("OKE", *WINDOW[0])]


def test_a_closed_span_whose_ticker_is_now_another_symbols_is_refused():
    spans = [("AAAU", date(2018, 8, 31), date(2020, 12, 1)), ("AAAU", date(2026, 11, 20), None)]
    with pytest.raises(NoTickerSpan):
        vendor_asks("AAAU~OLD", spans, [(_at("2020-11-01"), _at("2020-11-10"))])


def test_a_window_outside_every_span_asks_nothing():
    spans = [("OLD", date(2010, 1, 4), date(2020, 6, 1))]
    assert vendor_asks("OLD~X", spans, WINDOW) == []


def test_a_tilde_symbol_with_no_span_raises_and_never_falls_back_to_the_base_ticker():
    for spans in (None, []):
        with pytest.raises(NoTickerSpan, match="not asked under its base ticker"):
            vendor_asks("AAAU~0LPXX872", spans, WINDOW)


def _record(symbol: str, request_id: str) -> RequestRecord:
    now = datetime.now(UTC)
    return RequestRecord(
        request_id=request_id,
        fetch_run_id="run",
        symbol=symbol,
        timeframe="5m",
        route="alpaca",
        what_to_show="TRADES",
        primary_exchange=None,
        window_start=_at("2026-11-16"),
        window_end=_at("2026-12-01"),
        ib_req_id=None,
        outcome="bars",
        error_code=None,
        error_text=None,
        n_bars=0,
        client_id=None,
        requested_at=now,
        answered_at=now,
    )


class _Buffer:
    """RequestSink stand-in: the rows it was handed."""

    def __init__(self):
        self.rows = []

    def on_request(self, record):
        self.rows.append(record)


class _Store:
    loaded: list = []

    def __init__(self, *args, **kwargs):
        pass

    def load(self, record, bars, sink):
        type(self).loaded.append(record.symbol)
        sink.stored(record)


class _Leaf:
    name, route = "alpaca", "alpaca"

    def __init__(self):
        self.asked = []
        self.on_request = self.on_page = None

    async def connect(self):
        pass

    async def close(self):
        pass

    async def fetch_ohlcv(self, request, budget):
        self.asked.append((request.symbol, request.start, request.end))
        record = _record(request.symbol, f"r{len(self.asked)}")
        self.on_request(record)
        self.on_page(record, [])
        return SimpleNamespace(next_window_start=None)


def _run(universe, spans, monkeypatch):
    monkeypatch.setattr(nightly, "load_ticker_spans", lambda conn, symbols: spans)
    monkeypatch.setattr(nightly, "_PageStore", _Store)
    _Store.loaded = []
    buffer = _Buffer()
    sink = nightly._NightlySink(buffer, None, provider="alpaca")
    leaf = _Leaf()
    leaf.on_request, leaf.on_page = sink.on_request, sink.on_page
    sink.flush = lambda write: 0  # no database
    summary = asyncio.run(
        nightly._run(
            leaf, None, sink, None, None, None, universe, WINDOW, False, None, timeframes=("5m",)
        )
    )
    return leaf, buffer, sink, summary


def test_the_ask_goes_out_under_the_ticker_and_the_ledger_keys_on_the_db_symbol(monkeypatch):
    spans = {"AAAU~0LPXX872": [("AAAU", date(2020, 12, 31), None)]}
    leaf, buffer, sink, summary = _run(["AAAU~0LPXX872"], spans, monkeypatch)
    assert [a[0] for a in leaf.asked] == ["AAAU"]
    assert [r.symbol for r in buffer.rows] == ["AAAU~0LPXX872"]
    assert _Store.loaded == ["AAAU~0LPXX872"]
    assert list(sink._newest) == [("AAAU~0LPXX872", "5m")]
    assert summary["errors"] == 0 and sink.alias is None


def test_two_db_symbols_sharing_a_ticker_keep_their_own_rows(monkeypatch):
    """AAAU the old fund (no tilde, ended 2020) and AAAU~0LPXX872 both ask ticker AAAU; the alias
    is set per ask, so each ask's rows land under its own DB symbol."""
    spans = {"AAAU~0LPXX872": [("AAAU", date(2020, 12, 31), None)]}
    leaf, buffer, sink, _ = _run(["AAAU", "AAAU~0LPXX872"], spans, monkeypatch)
    assert [a[0] for a in leaf.asked] == ["AAAU", "AAAU"]
    assert [r.symbol for r in buffer.rows] == ["AAAU", "AAAU~0LPXX872"]
    assert _Store.loaded == ["AAAU", "AAAU~0LPXX872"]


def test_a_tilde_symbol_with_no_span_is_an_error_and_asks_nothing(monkeypatch):
    leaf, buffer, _, summary = _run(["ZZZ~X", "SPY"], {}, monkeypatch)
    assert [a[0] for a in leaf.asked] == ["SPY"]
    assert summary["errors"] == 1


def test_the_window_clip_reaches_the_leaf(monkeypatch):
    spans = {"NEW~X": [("NEW", date(2026, 11, 20), None)]}
    leaf, _, _, _ = _run(["NEW~X"], spans, monkeypatch)
    assert leaf.asked == [("NEW", datetime(2026, 11, 20, 6, tzinfo=UTC), _at("2026-12-01"))]


def test_a_raising_fetch_clears_the_alias_and_counts_the_error(monkeypatch):
    spans = {"AAAU~0LPXX872": [("AAAU", date(2020, 12, 31), None)]}

    async def boom(self, request, budget):
        raise RuntimeError("400")

    monkeypatch.setattr(_Leaf, "fetch_ohlcv", boom)
    _, _, sink, summary = _run(["AAAU~0LPXX872"], spans, monkeypatch)
    assert summary["errors"] == 1 and sink.alias is None


def test_a_page_store_failure_keeps_the_db_symbol_on_the_failed_row(monkeypatch):
    spans = {"AAAU~0LPXX872": [("AAAU", date(2020, 12, 31), None)]}

    class _Failing(_Store):
        def load(self, record, bars, sink):
            raise RuntimeError("store down")

    sink = nightly._NightlySink(_TakeBuffer(), None, provider="alpaca")
    sink.store = _Failing()
    sink.alias = ("AAAU", "AAAU~0LPXX872")
    with pytest.raises(RuntimeError, match="store down"):
        sink.on_page(_record("AAAU", "r1"), [])
    assert [r.symbol for r in sink._sink.rows] == ["AAAU~0LPXX872"]
    assert sink._sink.rows[0].outcome == "failed"


class _TakeBuffer(_Buffer):
    def take_requests(self, ids):
        return []
