"""The nightly ask follows each name's cutover record (todo 770, ledger 2026-12-17e): the adjustment
asked and the raw kind written come from one lookup; no record means today's split / sip_rth."""

import asyncio
import sys
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from scripts.ops.bars import ops_bar_nightly as nightly
from src.intelligence.bars.vendor_kind import alpaca_kind_for_feed

WINDOW = [(datetime(2026, 11, 16, 6, tzinfo=UTC), datetime(2026, 12, 1, 6, tzinfo=UTC))]
CUT = {("AAOX", "5m"): date(2026, 11, 16)}


class _Conn:
    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Leaf:
    name, route = "alpaca", "SIP"

    def __init__(self):
        self.requests = []

    async def connect(self):
        pass

    async def close(self):
        pass

    async def fetch_ohlcv(self, request, budget):
        self.requests.append(request)
        return SimpleNamespace(next_window_start=None)


class _Store:
    def __init__(self, *args, **kwargs):
        self.kinds = []

    def __setattr__(self, name, value):
        if name == "kind_5m":
            self.__dict__.setdefault("kinds", []).append(value)
        object.__setattr__(self, name, value)


def _run(monkeypatch, universe, cutovers, *, timeframes=("5m",), as_traded=False):
    monkeypatch.setattr(nightly, "load_ticker_spans", lambda conn, symbols: {})
    monkeypatch.setattr(nightly, "_PageStore", _Store)
    monkeypatch.setattr(
        nightly,
        "read_cutovers",
        lambda cur, symbol, tf, horizon: cutovers if symbol == "AAOX" else {},
    )
    sink = SimpleNamespace(store=None, alias=None, flush=lambda write: 0)
    leaf = _Leaf()
    asyncio.run(
        nightly._run(
            leaf, _Conn(), sink, None, None, None, universe, WINDOW, False, None,
            timeframes=timeframes, data_feed="sip", as_traded=as_traded,
        )  # fmt: skip
    )
    return leaf.requests, sink.store


def test_a_series_with_a_cutover_record_is_asked_as_traded_and_stored_sip_raw():
    assert nightly.ask_basis(CUT, "AAOX", "5m", "sip") == ("none", "sip_raw")


def test_a_series_without_a_record_is_asked_split_and_stored_sip_rth():
    assert nightly.ask_basis(CUT, "SPY", "5m", "sip") == ("split", "sip_rth")
    assert nightly.ask_basis({}, "AAOX", "5m", "sip") == ("split", "sip_rth")  # after a revert


def test_the_nightly_with_no_cutover_rows_asks_and_stores_as_today(monkeypatch):
    requests, store = _run(monkeypatch, ["SPY", "QQQ"], {})
    assert {r.adjustment for r in requests} == {"split"}
    assert store.kinds == [alpaca_kind_for_feed("sip", "split")] * 2


def test_the_ask_and_the_stored_kind_read_the_same_record(monkeypatch):
    requests, store = _run(monkeypatch, ["AAOX", "SPY"], CUT)
    assert [(r.symbol, r.adjustment) for r in requests] == [("AAOX", "none"), ("SPY", "split")]
    assert store.kinds == ["sip_raw", "sip_rth"]


def test_as_traded_forces_none_and_sip_raw_without_a_record(monkeypatch):
    requests, store = _run(monkeypatch, ["AAOX"], {}, as_traded=True)
    assert [r.adjustment for r in requests] == ["none"]
    assert store.kinds == ["sip_raw"]


def test_1d_stays_split_and_sip_rth_even_with_a_5m_record(monkeypatch):
    requests, store = _run(monkeypatch, ["AAOX"], CUT, timeframes=("1d",))
    assert [(r.timeframe, r.adjustment) for r in requests] == [("1d", "split")]
    assert store.kinds == [None]  # 1d writes the policy's own kind (sip_rth), never sip_raw


@pytest.mark.parametrize(
    "argv",
    [
        ["--as-traded", "--timeframes", "5m", "--start", "2026-11-16", "--end", "2026-12-01"],
        ["--as-traded", "--timeframes", "5m", "--symbols", "AAOX"],
        ["--as-traded", "--symbols", "AAOX", "--start", "2026-11-16", "--end", "2026-12-01"],
        ["--as-traded", "--timeframes", "5m", "--symbols", "AAOX", "--start", "2026-11-16",
         "--end", "2026-12-01", "--skip-complete"],
    ],
)  # fmt: skip
def test_as_traded_is_refused_without_symbols_and_start_or_with_1d_or_skip_complete(
    monkeypatch, argv
):
    monkeypatch.setattr(sys, "argv", ["ops_bar_nightly", *argv])
    with pytest.raises(SystemExit) as exit_info:
        nightly.main()
    assert exit_info.value.code == 2


def _run_skip_complete(monkeypatch, universe, cutovers):
    monkeypatch.setattr(nightly, "load_ticker_spans", lambda conn, symbols: {})
    monkeypatch.setattr(nightly, "_PageStore", _Store)
    monkeypatch.setattr(nightly, "_complete_asks", lambda conn, leaf, symbol, tf: [])
    monkeypatch.setattr(
        nightly,
        "read_cutovers",
        lambda cur, symbol, tf, horizon: cutovers if symbol == "AAOX" else {},
    )
    sink = SimpleNamespace(store=None, alias=None, flush=lambda write: 0)
    leaf = _Leaf()
    asyncio.run(
        nightly._run(
            leaf, _Conn(), sink, None, None, None, universe, WINDOW, False, None,
            timeframes=("5m",), skip_complete=True, data_feed="sip",
        )  # fmt: skip
    )
    return leaf.requests


def test_skip_complete_over_a_name_with_a_record_is_refused_naming_the_symbol(monkeypatch):
    with pytest.raises(SystemExit) as exit_info:
        _run_skip_complete(monkeypatch, ["AAOX", "SPY"], CUT)
    assert exit_info.value.code != 0
    assert "AAOX" in str(exit_info.value.code) and "SPY" not in str(exit_info.value.code)


def test_the_refusal_comes_before_any_ask(monkeypatch):
    asked = []
    monkeypatch.setattr(_Leaf, "fetch_ohlcv", lambda self, request, budget: asked.append(request))
    with pytest.raises(SystemExit):
        _run_skip_complete(monkeypatch, ["SPY", "AAOX"], CUT)
    assert asked == []


def test_skip_complete_over_names_without_a_record_proceeds_as_today(monkeypatch):
    requests = _run_skip_complete(monkeypatch, ["SPY", "QQQ"], {})
    assert [r.symbol for r in requests] == ["SPY", "QQQ"]


def test_no_skip_complete_never_refuses_a_name_with_a_record(monkeypatch):
    requests, _ = _run(monkeypatch, ["AAOX"], CUT)
    assert [r.adjustment for r in requests] == ["none"]


def test_a_window_wholly_before_from_session_is_asked_split_and_stored_sip_rth():
    window = (datetime(2026, 11, 2, 6, tzinfo=UTC), datetime(2026, 11, 16, 6, tzinfo=UTC))
    assert nightly.ask_basis(CUT, "AAOX", "5m", "sip", window=window) == ("split", "sip_rth")


def test_a_window_from_from_session_on_is_asked_as_traded():
    window = (datetime(2026, 11, 16, 6, tzinfo=UTC), datetime(2026, 12, 1, 6, tzinfo=UTC))
    assert nightly.ask_basis(CUT, "AAOX", "5m", "sip", window=window) == ("none", "sip_raw")


def test_a_window_straddling_from_session_is_refused_naming_the_symbol():
    window = (datetime(2026, 11, 2, 6, tzinfo=UTC), datetime(2026, 12, 1, 6, tzinfo=UTC))
    with pytest.raises(SystemExit, match="AAOX 5m window .* straddles"):
        nightly.ask_basis(CUT, "AAOX", "5m", "sip", window=window)
