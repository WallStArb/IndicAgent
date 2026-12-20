"""The auction-hold step 1 scan: parsing, gaps, calendar, the venue plan, the print pick, the
tape stream's failure, the exclusion buckets and one whole run on fake tapes."""

import csv
import gzip
import hashlib
import json
from collections import Counter
from datetime import date

import pytest

from scripts.research import scan_auction_gaps as scan

NS = 10**9
TRADES_HEADER = "ticker,conditions,correction,exchange,id,participant_timestamp,price,sequence_number,sip_timestamp,size,tape,trf_id,trf_timestamp"
QUOTES_HEADER = "ticker,ask_exchange,ask_price,ask_size,bid_exchange,bid_price,bid_size,conditions,indicators,participant_timestamp,sequence_number,sip_timestamp,tape,trf_timestamp"
# the window starts 60 s before its centre, so a print 2 s before the close sits 58 s into it
CLOSE_PRINT_OFFSET = 58 * NS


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
    full_open, full_close = scan.session_bounds_ns("2026-12-03")
    early_open, early_close = scan.session_bounds_ns("2026-11-27")
    assert (full_close - full_open) == int(6.5 * 3600) * NS
    assert (early_close - early_open) == int(3.5 * 3600) * NS


def test_session_bounds_ns_rejects_a_non_trading_day():
    with pytest.raises(KeyError):
        scan.session_bounds_ns("2026-12-05")  # a Saturday


def test_the_exchange_table_is_the_written_stock_exchange_ids():
    assert scan.EXCHANGE_IDS == {"XNYS": 10, "XNAS": 12, "ARCX": 11, "BATS": 19}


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
        scan.venue_plan(["2026-12-03"], ["AAA"])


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
    out = scan.scan_trades("2026-12-03", {"AAA": 10}, opened, close)["AAA"]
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


def test_row_for_uses_the_listing_venue_print_and_keeps_the_candidates():
    trades = {
        "codes_open": {"16": 2},
        "codes_close": {"15": 1},
        "open_prints": [
            {"exchange": 11, "price": 100.06, "size": 9e5, "offset_ns": 5, "codes": "16"},
            {"exchange": 12, "price": 100.0, "size": 300.0, "offset_ns": 9, "codes": "16"},
        ],
        "close_prints": [
            {"exchange": 12, "price": 50.0, "size": 1.0, "offset_ns": 3, "codes": "15"}
        ],
    }
    quotes = {"mid_open": 100.02, "mid_close": None}
    row = scan.row_for(
        "2026-12-03", "AAA", (100.01, 50.0, "massive", "sip_flat_adj"), trades, quotes, 12
    )
    assert (row["open_print"], row["close_print"], row["venue"]) == (100.0, 50.0, 12)
    assert row["gap_open_print_bp"] == pytest.approx(1.0)
    assert row["gap_close_print_bp"] == 0
    assert row["gap_open_mid_bp"] == pytest.approx(1e4 * (100.01 - 100.02) / 100.02)
    assert row["gap_close_mid_bp"] is None
    assert (row["has_open_id16"], row["has_open_17_25"]) == (1, 0)
    assert (row["has_close_id15"], row["has_close_19_8"]) == (1, 0)
    assert (row["n_open_official"], row["n_close_official"]) == (2, 1)
    assert json.loads(row["open_candidates"]) == [[11, 100.06, 9e5, 5], [12, 100.0, 300.0, 9]]
    assert json.loads(row["codes_open"]) == {"16": 2}
    assert set(row) == set(scan.COLUMNS)


def test_row_for_leaves_the_gap_empty_when_the_listing_venue_printed_nothing():
    trades = {
        "codes_open": {"16": 1},
        "codes_close": {"15": 1},
        "open_prints": [
            {"exchange": 11, "price": 100.06, "size": 9e5, "offset_ns": 5, "codes": "16"}
        ],
        "close_prints": [
            {"exchange": 12, "price": 50.0, "size": 1.0, "offset_ns": 3, "codes": "15"}
        ],
    }
    quotes = {"mid_open": 10.0, "mid_close": 10.0}
    row = scan.row_for("2026-12-03", "AAA", (100.01, 50.0, "m", "k"), trades, quotes, 12)
    assert row["open_print"] is None and row["gap_open_print_bp"] is None
    assert json.loads(row["open_candidates"]) == [[11, 100.06, 9e5, 5]]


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
    _write_tape(tmp_path, "trades_v1", "2026-12-03", TRADES_HEADER, rows)
    out = list(scan.stream_rows("trades_v1", "2026-12-03", {"AAA", "AAB"}))
    assert [r[0] for r in out] == ["AAA", "AAB"]


def test_stream_rows_stops_after_the_last_wanted_ticker_without_failing(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade(t, "12", 10, 1.0, 1, 5) for t in ("AAA", "AAB", "ZZZ", "ZZZ")]
    _write_tape(tmp_path, "trades_v1", "2026-12-03", TRADES_HEADER, rows)
    out = list(scan.stream_rows("trades_v1", "2026-12-03", {"AAA"}))
    assert [r[0] for r in out] == ["AAA"]


def test_stream_rows_fails_a_truncated_file_with_its_path_and_byte(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    rows = [_trade(t, "12", 10, 1.0, 1, 5) for t in ("AAA", "AAB", "AAC", "AAD")]
    path = _write_tape(tmp_path, "trades_v1", "2026-12-03", TRADES_HEADER, rows, cut=20)
    with pytest.raises(scan.TapeError) as caught:
        list(scan.stream_rows("trades_v1", "2026-12-03", {"AAA"}))
    message = str(caught.value)
    assert str(path) in message and "byte" in message


def test_stream_rows_fails_on_zcat_s_exit_status_when_the_file_is_not_a_tape(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    path = scan.tape_path("trades_v1", "2026-12-03")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a gzip file" * 10)
    with pytest.raises(scan.TapeError, match="zcat exit") as caught:
        list(scan.stream_rows("trades_v1", "2026-12-03", {"AAA"}))
    assert str(path) in str(caught.value)


def test_stream_rows_fails_a_short_row_and_a_missing_file_and_reads_nothing_for_no_name(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(scan, "TAPES", tmp_path)
    _write_tape(tmp_path, "trades_v1", "2026-12-03", TRADES_HEADER, [["AAA", "12"]])
    with pytest.raises(scan.TapeError, match="fields"):
        list(scan.stream_rows("trades_v1", "2026-12-03", {"AAA"}))
    with pytest.raises(scan.TapeError, match="zcat exit"):
        list(scan.stream_rows("trades_v1", "2026-12-04", {"AAA"}))
    assert list(scan.stream_rows("trades_v1", "2026-12-03", set())) == []


# ---------------------------------------------------------------- buckets and summary


def _row(stored=1.0, codes='{"16": 1}', open_print=1.0, close_print=1.0, open_gap=0.5):
    return {
        "stored_open": stored,
        "codes_open": codes,
        "codes_close": "{}",
        "open_print": open_print,
        "close_print": close_print,
        "gap_open_print_bp": open_gap,
        "gap_close_print_bp": 0.0,
        "gap_open_mid_bp": None,
        "gap_close_mid_bp": None,
        "has_open_id16": 1,
        "has_open_17_25": 1,
        "has_close_id15": 1,
        "has_close_19_8": 0,
    }


def test_summarise_partitions_names_times_sessions_into_the_buckets():
    rows = [
        _row(),
        _row(stored=None),
        _row(codes="{}"),
        _row(open_print=None),
        _row(close_print=None),
        _row(open_gap=-2.0),
    ]
    not_read = Counter({scan.UNMAPPED_VENUE: 2, scan.VENUE_CHANGE_WINDOW: 1})
    out = scan.summarise(rows, names=9, sessions=1, not_read=not_read)
    assert out["name_sessions"] == 9
    assert {k: out[k] for k in scan.BUCKETS} == {
        "excluded_unmapped_venue": 2,
        "excluded_venue_change_window": 1,
        "excluded_no_stored_bar": 1,
        "excluded_no_tape_in_windows": 1,
        "excluded_no_open_print": 1,
        "excluded_no_close_print": 1,
        "name_sessions_used": 2,
    }
    gap = out["gap_open_print_bp"]
    assert gap["n"] == 2 and gap["share_of_used"] == pytest.approx(1.0)
    assert (gap["median_abs"], gap["p90_abs"]) == (1.25, 2.0)
    assert out["gap_open_mid_bp"] == {
        "n": 0,
        "share_of_used": 0.0,
        "median_abs": None,
        "p90_abs": None,
        "n_over_100bp": 0,
    }
    assert out["rate_has_open_id16"] == pytest.approx(1.0)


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


async def _fake_db(dsn, names_arg, days, names):
    return names, {day: {"AAA": (100.01, 50.0, "massive", "sip_flat_adj")} for day in days}


def _world(root, monkeypatch, cut=0):
    tapes, tickers = root / "tapes", root / "tickers_active"
    monkeypatch.setattr(scan, "TAPES", tapes)
    monkeypatch.setattr(scan, "TICKERS", tickers)
    monkeypatch.setattr(scan, "_db", _fake_db)
    _capture(tickers, "20261110", {"AAA": "XNAS", "BBB": "OTC", "CCC": "XNYS"})
    _capture(tickers, "20261126", {"AAA": "XNAS", "BBB": "OTC", "CCC": "XNAS"})
    _capture(tickers, "20261208", {"AAA": "XNAS", "BBB": "OTC", "CCC": "XNYS"})
    day = "2026-12-03"
    opened, closed = scan.session_bounds_ns(day)
    _write_tape(
        tapes,
        "trades_v1",
        day,
        TRADES_HEADER,
        [
            _trade("AAA", "16", 11, 100.06, 900_000, opened - 10 * NS),
            _trade("AAA", "16", 12, 100.02, 3_000, opened + 20 * NS),
            _trade("AAA", "15", 12, 50.00, 5_000, closed - 2 * NS),
            _trade("AAB", "12", 10, 1.0, 1, opened),
        ],
        cut=cut,
    )
    _write_tape(
        tapes,
        "quotes_v1",
        day,
        QUOTES_HEADER,
        [
            _quote("AAA", 99.99, 100.03, opened + 30 * NS),
            _quote("AAA", 49.99, 50.01, closed - NS),
        ],
    )
    return day


def test_main_writes_the_rows_the_prints_the_exclusions_and_a_summary_that_names_its_sources(
    tmp_path, monkeypatch
):
    root, out = tmp_path / "data", tmp_path / "out"
    root.mkdir()
    day = _world(root, monkeypatch)
    code = scan.main(["--names", "CCC,BBB,AAA", "--days", day, "--out", str(out), "--dsn", "x"])
    assert code == 0
    with open(out / scan.ROWS_FILE, newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == scan.COLUMNS
        rows = list(reader)
    assert [(r["name"], r["venue"], r["open_print"], r["close_print"]) for r in rows] == [
        ("AAA", "12", "100.02", "50.0")
    ]
    assert json.loads(rows[0]["open_candidates"]) == [
        [11, 100.06, 900_000.0, 50 * NS],
        [12, 100.02, 3000.0, 80 * NS],
    ]
    prints = [json.loads(line) for line in open(out / scan.PRINTS_FILE)]
    assert [(p["which"], p["code"], p["exchange"], p["offset_ns"]) for p in prints] == [
        ("open", "16", 11, 50 * NS),
        ("open", "16", 12, 80 * NS),
        ("close", "15", 12, CLOSE_PRINT_OFFSET),
    ]
    assert (out / scan.EXCLUDED_FILE).read_text() == (
        f"BBB\t{scan.UNMAPPED_VENUE}\t1\nCCC\t{scan.VENUE_CHANGE_WINDOW}\t1\n"
    )
    summary = json.loads((out / scan.SUMMARY_FILE).read_text())
    assert {k: summary[k] for k in scan.BUCKETS} == {
        "excluded_unmapped_venue": 1,
        "excluded_venue_change_window": 1,
        "excluded_no_stored_bar": 0,
        "excluded_no_tape_in_windows": 0,
        "excluded_no_open_print": 0,
        "excluded_no_close_print": 0,
        "name_sessions_used": 1,
    }
    assert summary["gap_open_print_bp"]["n"] == 1
    assert summary["gap_open_print_bp"]["p90_abs"] == pytest.approx(1e4 * 0.01 / 100.02)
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
    args = ["--names", "AAA", "--days", "2026-12-03", "--out", str(tmp_path), "--dsn", "x"]
    with pytest.raises(SystemExit):
        scan.main(args)
