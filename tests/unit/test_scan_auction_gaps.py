"""The auction-hold step 1 scan: parsing, gaps, calendar, the stored reads, the venue plan, the
print pick, the tape stream's failures, the exclusion buckets, the wrong-scale set-aside and one
whole run on fake tapes."""

import asyncio
import csv
import gzip
import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import date

import pytest

from scripts.research import scan_auction_gaps as scan

NS = 10**9
DAY = "2026-12-03"
TRADES_HEADER = "ticker,conditions,correction,exchange,id,participant_timestamp,price,sequence_number,sip_timestamp,size,tape,trf_id,trf_timestamp"
QUOTES_HEADER = "ticker,ask_exchange,ask_price,ask_size,bid_exchange,bid_price,bid_size,conditions,indicators,participant_timestamp,sequence_number,sip_timestamp,tape,trf_timestamp"
# the window starts 60 s before its centre, so a print 2 s before the close sits 58 s into it
CLOSE_PRINT_OFFSET = 58 * NS
OPEN_MID_GAP = 1e4 * 0.02 / 100.02  # 100.0 against a print of 100.02, in bp
STORED = (100.01, 50.0, "massive", "sip_flat_adj", 100.0, 50.0, "era5")


# ---------------------------------------------------------------- pure helpers


def test_split_codes_returns_each_code_of_a_comma_field():
    assert scan.split_codes("12,37") == ["12", "37"]


def test_split_codes_names_an_empty_field_none():
    assert scan.split_codes("") == ["none"]


def test_in_window_includes_both_edges_and_excludes_outside():
    center = 1000 * NS
    assert scan.in_window(center - 60 * NS, center)
    assert scan.in_window(center + 60 * NS, center)
    assert not scan.in_window(center + 60 * NS + 1, center)
    assert not scan.in_window(center - 60 * NS - 1, center)


def test_bp_gap_is_signed_in_basis_points_of_the_reference():
    assert scan.bp_gap(100.01, 100.0) == pytest.approx(1.0)
    assert scan.bp_gap(99.99, 100.0) == pytest.approx(-1.0)


@pytest.mark.parametrize("value,reference", [(None, 1.0), (1.0, None), (1.0, 0.0)])
def test_bp_gap_is_none_when_an_input_is_missing_or_the_reference_is_zero(value, reference):
    assert scan.bp_gap(value, reference) is None


def test_percentile_picks_the_ordered_value_and_none_for_empty():
    assert scan.percentile([5, 1, 3, 2, 4], 0.5) == 3
    assert scan.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.9) == 10
    assert scan.percentile([], 0.9) is None


def test_session_bounds_ns_follows_the_calendar_for_a_full_and_an_early_close_day():
    full_open, full_close = scan.session_bounds_ns(DAY)
    early_open, early_close = scan.session_bounds_ns("2026-11-27")
    assert (full_close - full_open) == int(6.5 * 3600) * NS
    assert (early_close - early_open) == int(3.5 * 3600) * NS


def test_session_instants_are_utc_and_anchor_the_first_and_last_15m_bars():
    day_start, day_end, first_bar, last_bar = scan.session_instants(
        DAY, *scan.session_bounds_ns(DAY)
    )
    assert day_start.isoformat() == "2026-12-03T00:00:00+00:00"
    assert day_end.isoformat() == "2026-12-04T00:00:00+00:00"
    assert first_bar.isoformat() == "2026-12-03T14:30:00+00:00"  # 09:30 in New York
    assert last_bar.isoformat() == "2026-12-03T20:45:00+00:00"  # 15:45 in New York
    early = scan.session_instants("2026-11-27", *scan.session_bounds_ns("2026-11-27"))
    assert (early[2].isoformat(), early[3].isoformat()) == (
        "2026-11-27T14:30:00+00:00",
        "2026-11-27T17:45:00+00:00",  # the 13:00 early close
    )


def test_session_bounds_ns_rejects_a_non_trading_day():
    with pytest.raises(KeyError):
        scan.session_bounds_ns("2026-12-05")  # a Saturday


def test_the_exchange_table_is_the_written_stock_exchange_ids():
    assert scan.EXCHANGE_IDS == {"XNYS": 10, "XNAS": 12, "ARCX": 11, "BATS": 19}


def test_the_stored_reads_go_through_the_tradeable_view_at_named_instants():
    assert scan._STORED_SQL == (
        "\nSELECT symbol, open, close, vendor, kind FROM market_data_ohlcv_tradeable\n"
        "WHERE timeframe = '1d' AND timestamp >= $1 AND timestamp < $2 AND symbol = ANY($3)\n"
    )
    assert scan._BARS_15M_SQL == (
        "\nSELECT symbol, timestamp, open, close FROM market_data_ohlcv_tradeable\n"
        "WHERE timeframe = '15m' AND timestamp = ANY($1) AND symbol = ANY($2)\n"
    )
    assert scan._FIRST_5M_SQL == (
        "\nSELECT DISTINCT ON (symbol) symbol, timestamp, vendor FROM market_data_ohlcv_tradeable\n"
        "WHERE timeframe = '5m' AND timestamp >= $1 AND timestamp < $2 AND symbol = ANY($3)\n"
        "ORDER BY symbol, timestamp\n"
    )


class _FakeDb:
    def __init__(self, one_d, bars, first_5m):
        self.one_d, self.bars, self.first_5m = one_d, bars, first_5m
        self.calls, self.closed = [], False

    async def fetch(self, sql, *args):
        self.calls.append((sql, args))
        if sql == scan._STORED_SQL:
            return self.one_d
        return self.bars if sql == scan._BARS_15M_SQL else self.first_5m

    async def close(self):
        self.closed = True


def test_db_reads_the_1d_bar_the_15m_bars_and_the_first_traded_5m_bar_s_vendor(monkeypatch):
    instants = {DAY: scan.session_instants(DAY, *scan.session_bounds_ns(DAY))}
    first, last = instants[DAY][2], instants[DAY][3]
    db = _FakeDb(
        [
            {"symbol": "AAA", "open": 100.0, "close": 50.0, "vendor": "massive", "kind": "k"},
            {"symbol": "DDD", "open": 10.0, "close": 9.0, "vendor": "alpaca", "kind": "k2"},
            {"symbol": "EEE", "open": 11.0, "close": 9.5, "vendor": "alpaca", "kind": "k2"},
        ],
        [
            {"symbol": "AAA", "timestamp": first, "open": 99.0, "close": 50.0},
            {"symbol": "AAA", "timestamp": last, "open": 98.0, "close": 49.5},
            {"symbol": "EEE", "timestamp": last, "open": 9.0, "close": 9.4},
            {"symbol": "ZZZ", "timestamp": first, "open": 1.0, "close": 1.0},  # no 1d bar
        ],
        [
            {"symbol": "AAA", "timestamp": first, "vendor": "era5"},
            # a name whose 09:30 5m bar did not trade: the first traded bar is 09:35
            {"symbol": "EEE", "timestamp": first + scan.BAR_15M / 3, "vendor": "era52"},
            {"symbol": "ZZZ", "timestamp": first, "vendor": "era5"},
        ],
    )

    async def connect(_dsn):
        return db

    monkeypatch.setattr(scan, "connect_with_codecs", connect)
    names, stored = asyncio.run(scan._db("dsn", "AAA,DDD", [DAY], ["AAA", "DDD"], instants))
    assert names == ["AAA", "DDD"]
    assert stored[DAY] == {
        "AAA": (100.0, 50.0, "massive", "k", 99.0, 49.5, "era5"),
        "DDD": (10.0, 9.0, "alpaca", "k2", None, None, None),
        "EEE": (11.0, 9.5, "alpaca", "k2", None, 9.4, "era52"),
    }
    assert [sql for sql, _ in db.calls] == [
        scan._STORED_SQL,
        scan._BARS_15M_SQL,
        scan._FIRST_5M_SQL,
    ]
    assert db.calls[0][1] == (instants[DAY][0], instants[DAY][1], ["AAA", "DDD"])
    assert db.calls[1][1] == ([first, last], ["AAA", "DDD"])
    assert db.calls[2][1] == (first, first + scan.BAR_15M, ["AAA", "DDD"])
    assert db.closed


# ---------------------------------------------------------------- venue plan


def _capture(root, folder, tickers, extra=()):
    path = root / folder
    path.mkdir(parents=True)
    records = [
        {"ticker": ticker, "market": "stocks", "primary_exchange": code}
        for ticker, code in tickers.items()
    ]
    blob = json.dumps({"results": [*records, *extra]}).encode()
    (path / "all__p0001.json.gz").write_bytes(gzip.compress(blob))
    return blob


def test_capture_dates_reads_both_directory_name_formats(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TICKERS", tmp_path)
    (tmp_path / "20261110").mkdir()
    (tmp_path / "2026-11-26").mkdir()
    (tmp_path / "notes.txt").write_text("not a capture")
    assert scan.capture_dates() == {
        date(2026, 11, 10): tmp_path / "20261110",
        date(2026, 11, 26): tmp_path / "2026-11-26",
    }


def test_read_capture_keeps_the_stock_tickers_and_hashes_each_file(tmp_path):
    crypto = {"ticker": "AAA", "market": "crypto", "primary_exchange": "XNAS"}
    blob = _capture(tmp_path, "20261110", {"AAA": "XNAS", "BBB": ""}, extra=[crypto])
    codes, files = scan.read_capture(tmp_path / "20261110")
    assert codes == {"AAA": "XNAS", "BBB": ""}
    assert files == [
        {
            "path": str(tmp_path / "20261110" / "all__p0001.json.gz"),
            "sha256": hashlib.sha256(blob).hexdigest(),
        }
    ]


def test_venue_plan_takes_the_latest_capture_on_or_before_each_session(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TICKERS", tmp_path)
    first = _capture(tmp_path, "20261110", {"GM": "XNYS", "AAA": "XNAS"})
    second = _capture(tmp_path, "20261126", {"GM": "XNAS", "AAA": "XNAS"})
    after = _capture(tmp_path, "2026-12-14", {"GM": "XNAS", "AAA": "XNAS"})
    sessions = ["2026-03-11", "2026-12-01", "2026-12-03", "2026-12-08"]
    plan, sources = scan.venue_plan(sessions, ["AAA", "GM"])
    assert plan["2026-03-11"] == {"AAA": (12, scan.SCANNED), "GM": (10, scan.SCANNED)}
    assert all(
        plan[s] == {"AAA": (12, scan.SCANNED), "GM": (12, scan.SCANNED)} for s in sessions[1:]
    )
    assert sources["sessions_per_capture"] == {"2026-11-10": 1, "2026-11-26": 3}
    assert sources["sessions_before_first_capture"] == 1
    assert sources["first_capture"] == "2026-11-10"
    assert sources["capture_after_last_session"] == "2026-12-14"
    assert [c["date"] for c in sources["captures"]] == [
        "2026-11-10",
        "2026-11-26",
        "2026-12-14",
    ]
    assert [c["files"][0]["sha256"] for c in sources["captures"]] == [
        hashlib.sha256(b).hexdigest() for b in (first, second, after)
    ]
    assert sources["venue_changes"] == [
        {
            "name": "GM",
            "from": "XNYS",
            "to": "XNAS",
            "between": ["2026-11-10", "2026-11-26"],
        }
    ]


def test_venue_plan_leaves_out_the_change_window_and_every_unmapped_name(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TICKERS", tmp_path)
    _capture(tmp_path, "20261110", {"GM": "XNYS", "OTC": "OTC", "AAA": "ARCX"})
    _capture(tmp_path, "20261126", {"GM": "XNAS", "OTC": "OTC", "AAA": "ARCX", "NEW": "BATS"})
    _capture(tmp_path, "20261208", {"GM": "XNAS", "OTC": "OTC", "AAA": "ARCX", "NEW": "BATS"})
    names = ["AAA", "GM", "NEW", "OTC"]
    plan, sources = scan.venue_plan(["2026-11-10", "2026-11-12", "2026-11-27"], names)
    assert plan["2026-11-10"] == {
        "AAA": (11, scan.SCANNED),
        "GM": (10, scan.SCANNED),
        "NEW": (None, scan.UNMAPPED_VENUE),
        "OTC": (None, scan.UNMAPPED_VENUE),
    }
    # strictly between the captures the code changes, so the venue is not known
    assert plan["2026-11-12"] == {
        "AAA": (11, scan.SCANNED),
        "GM": (10, scan.VENUE_CHANGE_WINDOW),
        "NEW": (None, scan.UNMAPPED_VENUE),
        "OTC": (None, scan.UNMAPPED_VENUE),
    }
    assert plan["2026-11-27"] == {
        "AAA": (11, scan.SCANNED),
        "GM": (12, scan.SCANNED),
        "NEW": (19, scan.SCANNED),
        "OTC": (None, scan.UNMAPPED_VENUE),
    }
    assert [(c["name"], c["from"], c["to"]) for c in sources["venue_changes"]] == [
        ("GM", "XNYS", "XNAS")
    ]
    assert sources["capture_after_last_session"] == "2026-12-08"


def test_venue_plan_refuses_to_run_without_a_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TICKERS", tmp_path)
    with pytest.raises(SystemExit):
        scan.venue_plan([DAY], ["AAA"])


def test_session_days_returns_an_explicit_selection_in_date_order(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    for family in ("trades_v1", "quotes_v1"):
        for day in ("2026-12-03", "2026-12-01"):
            _write_tape(tmp_path, family, day, TRADES_HEADER, [])
    selection = scan.session_days("2026-12-03,2026-12-01,2026-12-05")
    assert selection == ["2026-12-01", "2026-12-03"]


# ---------------------------------------------------------------- prints


def _trade(ticker, codes, exchange, price, size, sip):
    return [
        ticker,
        codes,
        "0",
        str(exchange),
        "1",
        "0",
        str(price),
        "1",
        str(sip),
        str(size),
        "1",
        "0",
        "0",
    ]


def test_official_print_is_the_listing_venue_s_earliest_when_another_venue_is_larger_and_earlier():
    prints = [
        {"exchange": 11, "price": 100.04, "size": 900_000, "offset_ns": 5 * NS},
        {"exchange": 10, "price": 100.02, "size": 3_000, "offset_ns": 20 * NS},
        {"exchange": 10, "price": 100.01, "size": 400_000, "offset_ns": 40 * NS},
    ]
    assert scan.official_print(prints, 10) == prints[1]
    assert scan.official_print(prints, 12) is None


def test_is_largest_flags_the_row_where_another_venue_s_print_is_larger():
    prints = [
        {"exchange": 11, "price": 100.04, "size": 900_000, "offset_ns": 5 * NS},
        {"exchange": 10, "price": 100.02, "size": 3_000, "offset_ns": 20 * NS},
    ]
    assert scan.is_largest(prints, prints[1]) == 0
    assert scan.is_largest(prints, prints[0]) == 1
    assert scan.is_largest(prints[:1], prints[0]) == 1
    assert scan.is_largest(prints, None) == 0


def test_scan_trades_keeps_every_official_print_the_codes_and_the_windows(monkeypatch):
    opened, close = 1_000 * NS, 2_000 * NS
    rows = [
        _trade(
            "AAA", "16", 11, 100.04, 900_000, opened - 10 * NS
        ),  # another venue, earlier, larger
        _trade("AAA", "16", 10, 100.01, 4_000, opened + 20 * NS),  # the listing venue's
        _trade("AAA", "16,37", 10, 100.03, 300, opened + 50 * NS),  # the listing venue, later
        _trade("AAA", "15", 10, 99.00, 50, close - 2 * NS),
        _trade("AAA", "12,37", 8, 100.40, 10, close - NS),
        _trade("AAA", "16", 10, 100.00, 5, opened + 61 * NS),  # outside the window
    ]
    monkeypatch.setattr(scan, "stream_rows", lambda family, day, names: iter(rows))
    out = scan.scan_trades(DAY, {"AAA": 10}, opened, close)["AAA"]
    assert [(p["exchange"], p["price"], p["size"], p["offset_ns"]) for p in out["open_prints"]] == [
        (11, 100.04, 900_000.0, 50 * NS),
        (10, 100.01, 4_000.0, 80 * NS),
        (10, 100.03, 300.0, 110 * NS),
    ]
    assert out["open_prints"][2]["codes"] == "16,37"
    assert [(p["exchange"], p["price"], p["offset_ns"]) for p in out["close_prints"]] == [
        (10, 99.0, CLOSE_PRINT_OFFSET)
    ]
    assert out["codes_open"] == {"16": 3, "37": 1}
    assert out["codes_close"] == {"15": 1, "12": 1, "37": 1}


def _trades():
    return {
        "codes_open": {"16": 2},
        "codes_close": {"15": 1},
        "open_prints": [
            {"exchange": 11, "price": 100.06, "size": 9e5, "offset_ns": 5, "codes": "16"},
            {"exchange": 12, "price": 100.02, "size": 300.0, "offset_ns": 9, "codes": "16"},
        ],
        "close_prints": [
            {"exchange": 12, "price": 50.0, "size": 1.0, "offset_ns": 3, "codes": "15"}
        ],
    }


def test_row_for_uses_the_listing_venue_print_and_keeps_the_candidates():
    quotes = {"mid_open": 100.0, "mid_close": None}
    row = scan.row_for(DAY, "AAA", STORED, _trades(), quotes, 12)
    assert (row["open_print"], row["close_print"], row["venue"]) == (100.02, 50.0, 12)
    assert (row["open_15m"], row["close_15m"], row["stored_vendor_5m"]) == (100.0, 50.0, "era5")
    assert row["gap_open15m_print_bp"] == pytest.approx(-OPEN_MID_GAP)
    assert row["gap_open15m_mid_bp"] == 0
    assert (row["gap_close15m_print_bp"], row["gap_close15m_mid_bp"]) == (0.0, None)
    assert row["gap_open_print_bp"] == pytest.approx(1e4 * (100.01 - 100.02) / 100.02)
    assert row["gap_open_mid_bp"] == pytest.approx(1.0)
    assert row["gap_close_print_bp"] == 0
    assert row["gap_close_mid_bp"] is None
    assert row["gap_open_print_mid_bp"] == pytest.approx(
        -OPEN_MID_GAP
    )  # the midpoint over the print
    assert row["gap_close_print_mid_bp"] is None
    assert (row["has_open_id16"], row["has_open_17_25"]) == (1, 0)
    assert (row["has_close_id15"], row["has_close_19_8"]) == (1, 0)
    assert (row["n_open_official"], row["n_close_official"]) == (2, 1)
    assert row["open_print_is_largest"] == 0
    assert row["over_100bp"] == 0
    assert json.loads(row["open_candidates"]) == [[11, 100.06, 9e5, 5], [12, 100.02, 300.0, 9]]
    assert json.loads(row["codes_open"]) == {"16": 2}
    assert set(row) == set(scan.COLUMNS)


def test_row_for_leaves_the_gap_empty_when_the_listing_venue_printed_nothing():
    quotes = {"mid_open": 10.0, "mid_close": 10.0}
    row = scan.row_for(DAY, "AAA", STORED, _trades(), quotes, 10)
    assert row["open_print"] is None and row["close_print"] is None
    assert row["gap_open15m_print_bp"] is None and row["gap_open_print_bp"] is None
    assert row["gap_close15m_print_bp"] is None and row["gap_close_print_bp"] is None
    assert row["gap_open_print_mid_bp"] is None
    assert row["open_print_is_largest"] == 0
    assert json.loads(row["open_candidates"]) == [[11, 100.06, 9e5, 5], [12, 100.02, 300.0, 9]]


def test_row_for_leaves_the_15m_gaps_empty_without_the_15m_bars():
    row = scan.row_for(
        DAY,
        "AAA",
        STORED[:4] + (None, None, None),
        _trades(),
        {"mid_open": 1.0, "mid_close": 1.0},
        12,
    )
    assert row["open_15m"] is None and row["gap_open15m_print_bp"] is None
    assert row["gap_close15m_print_bp"] is None and row["gap_open_print_bp"] is not None


def test_row_for_flags_a_wrong_scale_row_whose_stored_bar_is_adjusted_for_a_split():
    # a stored bar adjusted for a later split sits at half the print: a gap of thousands of bp
    row = scan.row_for(
        DAY,
        "AAA",
        (50.0, 25.0, "massive", "k", 50.0, 25.0, "era5"),
        _trades(),
        {"mid_open": 100.0, "mid_close": 50.0},
        12,
    )
    assert row["gap_open15m_print_bp"] == pytest.approx(1e4 * (50.0 - 100.02) / 100.02)
    assert row["over_100bp"] == 1


def test_row_for_does_not_flag_a_wild_open_whose_stored_bars_match_the_prints():
    quotes = {"mid_open": 101.53, "mid_close": None}  # 150 bp above the listing venue's print
    row = scan.row_for(DAY, "AAA", STORED, _trades(), quotes, 12)
    assert row["gap_open_print_mid_bp"] > 149
    assert row["over_100bp"] == 0
    adjusted_1d = (101.52,) + STORED[1:]  # the 1d bar adjusted for a later split
    row = scan.row_for(DAY, "AAA", adjusted_1d, _trades(), quotes, 12)
    assert row["gap_open_print_bp"] > 149
    assert row["over_100bp"] == 1


# ---------------------------------------------------------------- the tape stream


def _write_tape(root, family, day, header, rows, cut=0):
    path = scan.tape_path(family, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = header + "\n" + "".join(",".join(r) + "\n" for r in rows)
    blob = gzip.compress(text.encode())
    path.write_bytes(blob[: len(blob) - cut] if cut else blob)
    return path


def test_stream_rows_returns_the_wanted_tickers_of_a_whole_file(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade(t, "12", 10, 1.0, 1, 5) for t in ("AAA", "AAB", "AAC")]
    _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, rows)
    out = list(scan.stream_rows("trades_v1", DAY, {"AAA", "AAB"}))
    assert [r[0] for r in out] == ["AAA", "AAB"]


def test_stream_rows_stops_after_the_last_wanted_ticker_without_failing(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade(t, "12", 10, 1.0, 1, 5) for t in ("AAA", "AAB", "ZZZ", "ZZZ")]
    _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, rows)
    out = list(scan.stream_rows("trades_v1", DAY, {"AAA"}))
    assert [r[0] for r in out] == ["AAA"]


def test_stream_rows_fails_a_tape_that_is_out_of_ticker_order(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade(t, "12", 10, 1.0, 1, 5) for t in ("AAA", "AAC", "AAB", "AAD")]
    path = _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, rows)
    with pytest.raises(scan.TapeError, match="out of order") as caught:
        list(scan.stream_rows("trades_v1", DAY, {"AAA", "AAB", "AAC"}))
    assert str(path) in str(caught.value) and "AAB sorts below AAC" in str(caught.value)


def test_stream_rows_fails_a_truncated_file_with_its_path_and_byte(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade(t, "12", 10, 1.0, 1, 5) for t in ("AAA", "AAB", "AAC", "AAD")]
    path = _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, rows, cut=20)
    with pytest.raises(scan.TapeError) as caught:
        list(scan.stream_rows("trades_v1", DAY, {"AAA"}))
    message = str(caught.value)
    assert str(path) in message and "byte" in message


def test_stream_rows_fails_on_zcat_s_exit_status_when_the_file_is_not_a_tape(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    path = scan.tape_path("trades_v1", DAY)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a gzip file" * 10)
    with pytest.raises(scan.TapeError, match="zcat exit") as caught:
        list(scan.stream_rows("trades_v1", DAY, {"AAA"}))
    assert str(path) in str(caught.value)


def test_stream_rows_fails_a_short_row_and_a_missing_file_and_reads_nothing_for_no_name(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, [["AAA", "12"]])
    with pytest.raises(scan.TapeError, match="fields"):
        list(scan.stream_rows("trades_v1", DAY, {"AAA"}))
    with pytest.raises(scan.TapeError, match="zcat exit"):
        list(scan.stream_rows("trades_v1", "2026-12-04", {"AAA"}))
    assert list(scan.stream_rows("trades_v1", DAY, set())) == []


# ---------------------------------------------------------------- buckets and summary


def _row(
    stored=1.0,
    open_15m=1.0,
    codes='{"16": 1}',
    open_print=1.0,
    close_print=1.0,
    open_gap=0.5,
    vendor="massive",
    vendor_5m="era5",
    day=DAY,
    largest=1,
    flagged=None,
    tape_gap=None,
):
    gaps = dict.fromkeys(scan.ALL_GAP_KEYS)
    gaps.update({"gap_open15m_print_bp": open_gap, "gap_open_print_bp": open_gap})
    if tape_gap is not None:
        gaps["gap_open_print_mid_bp"] = tape_gap
    return {
        "day": day,
        "stored_open": stored,
        "open_15m": open_15m,
        "close_15m": 1.0,
        "codes_open": codes,
        "codes_close": "{}",
        "open_print": open_print,
        "close_print": close_print,
        **gaps,
        "has_open_id16": 1,
        "has_open_17_25": 1,
        "has_close_id15": 1,
        "has_close_19_8": 0,
        "open_print_is_largest": largest,
        "stored_vendor": vendor,
        "stored_vendor_5m": vendor_5m,
        "over_100bp": int(abs(open_gap) > scan.WRONG_SCALE_BP) if flagged is None else int(flagged),
    }


def test_summarise_partitions_names_times_sessions_into_the_buckets():
    rows = [
        _row(),
        _row(stored=None, vendor=None, vendor_5m=None),
        _row(open_15m=None, vendor="alpaca", vendor_5m=None),
        _row(codes="{}"),
        _row(open_print=None),
        _row(close_print=None),
        _row(open_gap=-2.0, largest=0),
    ]
    not_read = Counter({scan.UNMAPPED_VENUE: 2, scan.VENUE_CHANGE_WINDOW: 1})
    out = scan.summarise(rows, names=10, sessions=1, not_read=not_read)
    assert out["name_sessions"] == 10
    assert {k: out[k] for k in scan.BUCKETS} == {
        "excluded_unmapped_venue": 2,
        "excluded_venue_change_window": 1,
        "excluded_no_stored_bar": 1,
        "excluded_no_15m_bar": 1,
        "excluded_no_tape_in_windows": 1,
        "excluded_no_open_print": 1,
        "excluded_no_close_print": 1,
        "name_sessions_used": 2,
    }
    assert sum(out[k] for k in scan.BUCKETS) == out["name_sessions"]
    assert (out["headline"], out["headline_block"]) == ("gap_open15m_print_bp", "under_100bp")
    assert out["gap_open15m_print_bp"] == {
        "all_rows": {"n": 2, "share_of_used": 1.0, "median_abs": 1.25, "p90_abs": 2.0},
        "under_100bp": {
            "n": 2,
            "share_of_used": 1.0,
            "median_abs": 1.25,
            "p90_abs": 2.0,
            "set_aside_over_100bp": 0,
        },
    }
    assert out["gap_open_mid_bp"]["all_rows"] == {
        "n": 0,
        "share_of_used": 0.0,
        "median_abs": None,
        "p90_abs": None,
    }
    assert out["gap_open_mid_bp"]["under_100bp"]["set_aside_over_100bp"] == 0
    assert out["rate_has_open_id16"] == pytest.approx(1.0)
    assert out["used_open_print_not_largest"] == 1
    assert set(out["x_read"]) == {"key", "block", "void_share", "pooled", "by_vendor_5m"}
    assert out["x_read"]["pooled"] == {
        "name_sessions_used": 2,
        "n": 2,
        "share_of_used": 1.0,
        "median_abs": 1.25,
        "p90_abs": 2.0,
        "set_aside_over_100bp": 0,
        "set_aside_share": 0.0,
        "void": False,
    }
    assert out["x_read"]["by_vendor_5m"] == {"era5": out["x_read"]["pooled"]}


def test_summarise_splits_the_1d_statistics_by_the_1d_vendor_and_the_15m_ones_by_the_first_5m_bar_s_vendor():
    rows = [
        _row(day="2026-12-01"),
        _row(day=DAY, open_gap=-3.0),
        _row(day=DAY, stored=None, vendor=None, vendor_5m=None),
        _row(day="2026-12-02", vendor="alpaca", vendor_5m="alpaca", open_15m=None),
        _row(day="2026-12-02", vendor="alpaca", vendor_5m="era52", open_gap=1.0),
    ]
    out = scan.summarise(rows, names=5, sessions=1, not_read=Counter())
    assert out["rows_5m_vendor_differs_from_1d"] == 3
    assert set(out["by_vendor"]) == {"alpaca", "massive"}
    massive, alpaca = out["by_vendor"]["massive"], out["by_vendor"]["alpaca"]
    assert (massive["sessions"], massive["name_sessions"], massive["name_sessions_used"]) == (
        2,
        2,
        2,
    )
    assert massive["gap_open_print_bp"]["under_100bp"]["p90_abs"] == 3.0
    assert massive["excluded_no_15m_bar"] == 0
    assert (alpaca["sessions"], alpaca["name_sessions"], alpaca["excluded_no_15m_bar"]) == (1, 2, 1)
    assert alpaca["name_sessions_used"] == 1
    assert "gap_open15m_print_bp" not in alpaca  # the 1d block carries the 1d gaps
    assert "gap_open_print_mid_bp" in alpaca  # and the print against the midpoint
    assert set(out["by_vendor_5m"]) == {"alpaca", "era5", "era52"}
    assert out["by_vendor_5m"]["era5"]["name_sessions_used"] == 2
    assert out["by_vendor_5m"]["era5"]["gap_open15m_print_bp"]["under_100bp"]["n"] == 2
    assert out["by_vendor_5m"]["alpaca"]["name_sessions_used"] == 0
    assert out["by_vendor_5m"]["alpaca"]["gap_open15m_print_bp"]["all_rows"]["n"] == 0
    assert (
        out["by_vendor_5m"]["alpaca"]["gap_open15m_print_bp"]["all_rows"]["share_of_used"] is None
    )
    assert out["x_read"]["by_vendor_5m"]["era52"]["p90_abs"] == 1.0


def test_summarise_sets_the_wrong_scale_rows_aside_and_voids_the_read_at_a_tenth():
    normal = [_row(open_gap=0.5 + i / 32) for i in range(30)]
    # a volatile open: 150 bp between its print and its first quote, stored bars matching the prints
    wild = _row(open_gap=0.25, flagged=0, tape_gap=150.0)
    split = [_row(open_gap=5000.0 * (i + 1), flagged=1, tape_gap=1.0) for i in range(4)]

    def check(extra, all_rows_p90, void):
        rows = normal + [wild] + extra
        out = scan.summarise(rows, names=len(rows), sessions=1, not_read=Counter())
        block = out["gap_open15m_print_bp"]
        assert (block["all_rows"]["n"], block["all_rows"]["p90_abs"]) == (
            31 + len(extra),
            all_rows_p90,
        )
        under = block["under_100bp"]
        assert (under["n"], under["p90_abs"], under["set_aside_over_100bp"]) == (
            31,
            1.3125,
            len(extra),
        )
        # the same flagged rows are set aside from every key; the wild open stays in every block
        tape = out["gap_open_print_mid_bp"]
        assert (tape["all_rows"]["n"], tape["under_100bp"]["n"]) == (1 + len(extra), 1)
        assert tape["under_100bp"]["p90_abs"] == 150.0
        read = out["x_read"]["pooled"]
        assert (read["n"], read["set_aside_over_100bp"], read["p90_abs"]) == (
            31,
            len(extra),
            1.3125,
        )
        assert read["set_aside_share"] == pytest.approx(len(extra) / len(rows))
        assert read["void"] is void
        return out

    two_thirds = check(split[:2], 1.375, False)
    assert two_thirds["gap_open15m_print_bp"]["all_rows"]["median_abs"] == 0.96875
    check(split, 5000.0, True)  # four flagged rows reach a tenth: the read is void


def test_summarise_refuses_buckets_that_do_not_add_up():
    with pytest.raises(ValueError, match="names times sessions"):
        scan.summarise([_row()], names=3, sessions=2, not_read=Counter())


# ---------------------------------------------------------------- one whole run


def _quote(ticker, bid, ask, sip):
    return [
        ticker,
        "12",
        str(ask),
        "1",
        "12",
        str(bid),
        "1",
        "",
        "",
        "0",
        "1",
        str(sip),
        "1",
        "0",
    ]


_STORED = {
    "AAA": STORED,
    "DDD": (10.0, 9.0, "alpaca", "sip_rth", None, None, None),  # no 15m bar at the session's open
}


async def _fake_db(dsn, names_arg, days, names, instants):
    return names, {day: dict(_STORED) for day in days}


async def _fake_deadline(dsn):
    return 600


def _world(root, monkeypatch, cut=0, extra_day=None, extra_cut=0):
    """Fake tapes for DAY and, when `extra_day` is given, one more session whose prints sit one
    dollar higher; `cut` and `extra_cut` truncate the two trades tapes."""
    tapes, tickers = root / "tapes", root / "tickers_active"
    monkeypatch.setattr(scan, "TAPES", tapes)
    monkeypatch.setattr(scan, "TICKERS", tickers)
    monkeypatch.setattr(scan, "_db", _fake_db)
    monkeypatch.setattr(scan, "_session_deadline", _fake_deadline)
    _capture(tickers, "20261110", {"AAA": "XNAS", "BBB": "OTC", "CCC": "XNYS", "DDD": "XNAS"})
    _capture(tickers, "20261126", {"AAA": "XNAS", "BBB": "OTC", "CCC": "XNAS", "DDD": "XNAS"})
    _capture(tickers, "20261208", {"AAA": "XNAS", "BBB": "OTC", "CCC": "XNYS", "DDD": "XNAS"})
    days = [(DAY, 0.0, cut)] + ([(extra_day, 1.0, extra_cut)] if extra_day else [])
    for day, shift, day_cut in days:
        opened, closed = scan.session_bounds_ns(day)
        _write_tape(
            tapes,
            "trades_v1",
            day,
            TRADES_HEADER,
            [
                _trade("AAA", "16", 11, 100.06 + shift, 900_000, opened - 10 * NS),
                _trade("AAA", "16", 12, 100.02 + shift, 3_000, opened + 20 * NS),
                _trade("AAA", "15", 12, 50.00 + shift, 5_000, closed - 2 * NS),
                _trade("DDD", "16", 12, 10.02, 400, opened + 5 * NS),
                _trade("EEE", "12", 10, 1.0, 1, opened),
            ],
            cut=day_cut,
        )
        _write_tape(
            tapes,
            "quotes_v1",
            day,
            QUOTES_HEADER,
            [
                _quote("AAA", 99.99 + shift, 100.03 + shift, opened + 30 * NS),
                _quote("AAA", 49.99 + shift, 50.01 + shift, closed - NS),
                _quote("DDD", 9.99, 10.01, opened + 30 * NS),
            ],
        )
    return DAY


def test_main_writes_the_rows_the_prints_the_exclusions_and_a_summary_that_names_its_sources(
    tmp_path, monkeypatch
):
    root, out = tmp_path / "data", tmp_path / "out"
    root.mkdir()
    day = _world(root, monkeypatch)
    code = scan.main(["--names", "DDD,CCC,BBB,AAA", "--days", day, "--out", str(out), "--dsn", "x"])
    assert code == 0
    with open(out / scan.ROWS_FILE, newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == scan.COLUMNS
        rows = list(reader)
    assert [
        (
            r["name"],
            r["venue"],
            r["open_15m"],
            r["open_print"],
            r["stored_vendor_5m"],
            r["over_100bp"],
        )
        for r in rows
    ] == [("AAA", "12", "100.0", "100.02", "era5", "0"), ("DDD", "12", "", "10.02", "", "0")]
    assert float(rows[0]["gap_open_print_mid_bp"]) == pytest.approx(-1e4 * 0.01 / 100.02)
    assert json.loads(rows[0]["open_candidates"]) == [
        [11, 100.06, 900_000.0, 50 * NS],
        [12, 100.02, 3000.0, 80 * NS],
    ]
    prints = [json.loads(line) for line in open(out / scan.PRINTS_FILE)]
    assert [(p["name"], p["which"], p["exchange"], p["offset_ns"]) for p in prints] == [
        ("AAA", "open", 11, 50 * NS),
        ("AAA", "open", 12, 80 * NS),
        ("AAA", "close", 12, CLOSE_PRINT_OFFSET),
        ("DDD", "open", 12, 65 * NS),
    ]
    assert (out / scan.EXCLUDED_FILE).read_text() == (
        f"BBB\t{scan.UNMAPPED_VENUE}\t1\nCCC\t{scan.VENUE_CHANGE_WINDOW}\t1\n"
    )
    summary = json.loads((out / scan.SUMMARY_FILE).read_text())
    assert {k: summary[k] for k in scan.BUCKETS} == {
        "excluded_unmapped_venue": 1,
        "excluded_venue_change_window": 1,
        "excluded_no_stored_bar": 0,
        "excluded_no_15m_bar": 1,
        "excluded_no_tape_in_windows": 0,
        "excluded_no_open_print": 0,
        "excluded_no_close_print": 0,
        "name_sessions_used": 1,
    }
    assert summary["headline_block"] == "under_100bp"
    read = summary["x_read"]
    assert (read["key"], read["block"], read["void_share"]) == (
        "gap_open15m_print_bp",
        "under_100bp",
        0.1,
    )
    assert read["pooled"]["p90_abs"] == pytest.approx(OPEN_MID_GAP)
    assert read["pooled"]["void"] is False
    assert list(read["by_vendor_5m"]) == ["era5"]
    assert summary["rows_5m_vendor_differs_from_1d"] == 1
    assert summary["by_vendor"]["massive"]["name_sessions_used"] == 1
    assert summary["by_vendor_5m"]["era5"]["excluded_no_15m_bar"] == 0
    assert summary["by_vendor"]["alpaca"]["excluded_no_15m_bar"] == 1
    assert summary["used_open_print_not_largest"] == 1
    sources = summary["sources"]
    assert [c["date"] for c in sources["captures"]] == [
        "2026-11-10",
        "2026-11-26",
        "2026-12-08",
    ]
    assert all(len(c["files"][0]["sha256"]) == 64 for c in sources["captures"])
    assert sources["sessions_per_capture"] == {"2026-11-26": 1}
    assert sources["sessions_before_first_capture"] == 0
    assert sources["exchange_ids"] == scan.EXCHANGE_IDS
    assert [(c["name"], c["between"]) for c in sources["venue_changes"]] == [
        ("CCC", ["2026-11-10", "2026-11-26"]),
        ("CCC", ["2026-11-26", "2026-12-08"]),
    ]


def test_main_fails_a_truncated_tape_and_leaves_no_summary(tmp_path, monkeypatch):
    root, out = tmp_path / "data", tmp_path / "out"
    root.mkdir()
    day = _world(root, monkeypatch, cut=25)
    out.mkdir()
    (out / scan.SUMMARY_FILE).write_text('{"stale": true}')
    code = scan.main(["--names", "AAA", "--days", day, "--out", str(out), "--dsn", "x"])
    assert code == scan.EXIT_TAPE_FAILED
    assert not (out / scan.SUMMARY_FILE).exists()


def test_main_stops_loudly_when_no_session_day_is_found(monkeypatch, tmp_path):
    monkeypatch.setattr(scan, "session_days", lambda selection: [])
    args = ["--names", "AAA", "--days", DAY, "--out", str(tmp_path), "--dsn", "x"]
    with pytest.raises(SystemExit):
        scan.main(args)


def test_two_jobs_give_the_serial_rows_prints_and_summary_in_session_order(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    _world(root, monkeypatch, extra_day="2026-12-01")
    serial, parallel = tmp_path / "serial", tmp_path / "jobs"
    base = ["--names", "DDD,CCC,BBB,AAA", "--days", "all", "--dsn", "x"]
    assert scan.main([*base, "--out", str(serial)]) == 0
    assert scan.main([*base, "--out", str(parallel), "--jobs", "2"]) == 0
    for name in (scan.ROWS_FILE, scan.PRINTS_FILE, scan.SUMMARY_FILE):
        assert (parallel / name).read_bytes() == (serial / name).read_bytes(), name
    with open(serial / scan.ROWS_FILE, newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [r["day"] for r in rows] == ["2026-12-01", "2026-12-01", DAY, DAY]
    assert [r["open_print"] for r in rows] == ["101.02", "10.02", "100.02", "10.02"]
    assert len(list((parallel / scan.SESSIONS_DIR).glob("*.rows.json"))) == 2


def test_a_failing_session_under_jobs_fails_the_run_and_leaves_no_summary(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    _world(root, monkeypatch, extra_day="2026-12-01", extra_cut=25)  # a truncated trades tape
    out = tmp_path / "jobs"
    out.mkdir()
    (out / scan.SUMMARY_FILE).write_text('{"stale": true}')
    code = scan.main(
        ["--names", "AAA", "--days", "all", "--out", str(out), "--dsn", "x", "--jobs", "2"]
    )
    assert code == scan.EXIT_TAPE_FAILED
    assert not (out / scan.SUMMARY_FILE).exists()


def _lingering_reader(path):
    # a reader that finishes its output, closes it (the parent then sees the end of the tape) and
    # is reaped a moment later: on a slow host zcat's exit can trail its last byte this way
    return ["nice", "-n", "19", "bash", "-c", 'zcat "$1"; exec 1>&-; sleep 0.5', "_", str(path)]


def test_stream_rows_accepts_a_reader_whose_exit_trails_its_last_byte(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, [_trade("AAA", "12", 10, 1.0, 1, 5)])
    monkeypatch.setattr(scan, "_zcat_command", _lingering_reader)
    rows = list(scan.stream_rows("trades_v1", DAY, {"AAA"}))
    assert [r[0] for r in rows] == ["AAA"]


def test_stream_rows_kills_the_reader_when_the_consumer_stops_early(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, [_trade("AAA", "12", 10, 1.0, 1, 5)] * 3)
    monkeypatch.setattr(scan, "_zcat_command", _lingering_reader)
    stream = scan.stream_rows("trades_v1", DAY, {"AAA"})
    assert next(stream)[0] == "AAA"
    stream.close()  # the reader is killed, not waited for, so closing never hangs
    assert stream.close is not None


def test_stream_rows_returns_when_the_stop_leaves_more_tape_than_a_pipe_holds(
    tmp_path, monkeypatch
):
    # the real tapes are tens of GB: after the last wanted ticker the reader is still writing into a
    # full pipe. A stop is an early end, so the reader is killed; waiting for it deadlocks (the
    # 2026-12-21 full scan sat 3.8 h this way, four sessions at once).
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade("AAA", "12", 10, 1.0, 1, 5)] + [
        _trade("ZZZ", "12", 10, 1.0, i, 5) for i in range(150_000)
    ]
    _write_tape(tmp_path, "trades_v1", DAY, TRADES_HEADER, rows)
    out: list = []
    errors: list = []

    def read() -> None:
        try:
            out.extend(scan.stream_rows("trades_v1", DAY, {"AAA"}))
        except Exception as exc:  # pragma: no cover - reported by the assert below
            errors.append(exc)

    worker = threading.Thread(target=read, daemon=True)
    worker.start()
    worker.join(30)
    hung = worker.is_alive()
    if hung:  # free the blocked reader so the failing run does not leak it
        subprocess.run(["pkill", "-KILL", "-P", str(os.getpid()), "-f", "zcat"], check=False)
    assert not hung, "stream_rows waited for a reader that was blocked on a full pipe"
    assert not errors and [r[0] for r in out] == ["AAA"]


def _children(monkeypatch, scripts):
    """Make each session's child run the shell script given for its day."""
    monkeypatch.setattr(scan, "_child_command", lambda parts, day: ["bash", "-c", scripts[day]])
    monkeypatch.setattr(scan, "POLL_SECONDS", 0.05)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_a_child_past_the_limit_is_killed_with_its_group_and_reported_as_the_failed_session(
    tmp_path, monkeypatch
):
    pidfile = tmp_path / "grandchild.pid"
    # the child starts a grandchild (as a zcat reader would be) and then waits on it
    slow = f"sleep 300 & echo $! > {pidfile}; wait"
    _children(monkeypatch, {"2026-12-01": slow, "2026-12-02": "sleep 300"})
    started = time.monotonic()
    failed = scan._run_children(tmp_path, ["2026-12-01", "2026-12-02"], 2, 2)
    assert failed == ("2026-12-01", scan.EXIT_SESSION_TIMED_OUT)
    assert time.monotonic() - started < 10
    grandchild = int(pidfile.read_text())
    deadline = time.monotonic() + 5
    while _alive(grandchild) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(grandchild)


def test_a_fast_child_is_not_touched_by_the_limit(tmp_path, monkeypatch):
    _children(monkeypatch, {"2026-12-01": "exit 0", "2026-12-02": "sleep 0.3; exit 0"})
    assert scan._run_children(tmp_path, ["2026-12-01", "2026-12-02"], 2, 30) is None


def test_a_nonzero_exit_still_ends_the_other_children(tmp_path, monkeypatch):
    _children(monkeypatch, {"2026-12-01": "sleep 300", "2026-12-02": "exit 3"})
    assert scan._run_children(tmp_path, ["2026-12-01", "2026-12-02"], 2, 30) == ("2026-12-02", 3)


def test_a_timeout_with_days_still_queued_returns_and_starts_no_more(tmp_path, monkeypatch):
    marker = tmp_path / "third.started"
    _children(
        monkeypatch,
        {"d1": "sleep 300", "d2": "exit 0", "d3": f"touch {marker}"},
    )
    started = time.monotonic()
    assert scan._run_children(tmp_path, ["d1", "d2", "d3"], 1, 2) == (
        "d1",
        scan.EXIT_SESSION_TIMED_OUT,
    )
    assert time.monotonic() - started < 15
    assert not marker.exists()


def test_a_nonzero_exit_with_days_still_queued_returns_and_starts_no_more(tmp_path, monkeypatch):
    marker = tmp_path / "third.started"
    _children(monkeypatch, {"d1": "exit 3", "d2": "exit 0", "d3": f"touch {marker}"})
    assert scan._run_children(tmp_path, ["d1", "d2", "d3"], 1, 30) == ("d1", 3)
    assert not marker.exists()


def test_sigterm_to_the_runner_kills_its_children_and_their_readers(tmp_path):
    pids = tmp_path / "pids"
    code = (
        "import sys\nfrom pathlib import Path\nfrom scripts.research import scan_auction_gaps as s\n"
        f"s._child_command = lambda parts, day: ['bash', '-c', 'sleep 300 & echo $! >> {pids}; wait']\n"
        "s.POLL_SECONDS = 0.05\n"
        "s._run_children(Path('.'), ['a', 'b'], 2, 600)\n"
    )
    runner = subprocess.Popen([sys.executable, "-c", code], cwd=scan._ROOT, start_new_session=True)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not (
        pids.exists() and len(pids.read_text().split()) == 2
    ):
        time.sleep(0.05)
    grandchildren = [int(x) for x in pids.read_text().split()]
    assert len(grandchildren) == 2
    runner.terminate()
    assert runner.wait(timeout=15) == 128 + signal.SIGTERM
    deadline = time.monotonic() + 5
    while any(_alive(p) for p in grandchildren) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not any(_alive(p) for p in grandchildren)


def test_session_days_trades_only_needs_just_the_trades_tape(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    _write_tape(tmp_path, "trades_v1", "2026-12-01", TRADES_HEADER, [])
    _write_tape(tmp_path, "trades_v1", "2026-12-03", TRADES_HEADER, [])
    _write_tape(tmp_path, "quotes_v1", "2026-12-03", QUOTES_HEADER, [])
    assert scan.session_days("all") == ["2026-12-03"]
    assert scan.session_days("all", trades_only=True) == ["2026-12-01", "2026-12-03"]
    assert scan.session_days("2026-12-01,2026-12-03", trades_only=True) == [
        "2026-12-01",
        "2026-12-03",
    ]


@pytest.mark.parametrize("jobs", ["1", "2"])
def test_trades_only_run_skips_the_quote_tape_and_leaves_quote_fields_empty(
    tmp_path, monkeypatch, jobs
):
    root, out = tmp_path / "data", tmp_path / "out"
    root.mkdir()
    day = _world(root, monkeypatch)
    for quotes in (root / "tapes" / "quotes_v1").rglob("*.csv.gz"):
        quotes.unlink()  # a trades-only run must not need, or read, the quotes tape
    args = ["--names", "DDD,CCC,BBB,AAA", "--days", day, "--dsn", "x", "--jobs", jobs]
    assert scan.main([*args, "--trades-only", "--out", str(out)]) == 0
    with open(out / scan.ROWS_FILE, newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == scan.COLUMNS
        rows = list(reader)
    quote_fields = ["mid_open", "mid_close", *scan.GAP_KEYS[2:], *scan.TAPE_KEYS]
    quote_fields += ["gap_open15m_mid_bp", "gap_close15m_mid_bp"]
    assert [r["name"] for r in rows] == ["AAA", "DDD"]
    assert all(r[k] == "" for r in rows for k in quote_fields)
    assert [r["open_print"] for r in rows] == ["100.02", "10.02"]
    assert float(rows[0]["gap_open15m_print_bp"]) == pytest.approx(-1e4 * 0.02 / 100.02)
    summary = json.loads((out / scan.SUMMARY_FILE).read_text())
    assert summary["trades_only"] is True


def test_the_default_run_says_trades_only_false(tmp_path, monkeypatch):
    root, out = tmp_path / "data", tmp_path / "out"
    root.mkdir()
    day = _world(root, monkeypatch)
    assert scan.main(["--names", "AAA", "--days", day, "--out", str(out), "--dsn", "x"]) == 0
    assert json.loads((out / scan.SUMMARY_FILE).read_text())["trades_only"] is False
