"""Pure parsing, gap and calendar functions of the auction-hold step 1 scan."""

import json

import pytest

from scripts.research import scan_auction_gaps as scan

NS = 10**9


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


def _row(open_gap, close_gap, has_open=1, stored=1.0, codes='{"16": 1}'):
    return {
        "stored_open": stored,
        "codes_open": codes,
        "codes_close": "{}",
        "gap_open_print_bp": open_gap,
        "gap_close_print_bp": close_gap,
        "gap_open_mid_bp": None,
        "gap_close_mid_bp": None,
        "has_open_id16": has_open,
        "has_open_17_25": 1,
        "has_close_id15": 1,
        "has_close_19_8": 0,
    }


def test_summarise_reports_presence_rates_and_absolute_gap_quantiles():
    rows = [_row(-2.0, 0.0), _row(1.0, 0.0, has_open=0), _row(None, 0.0)]
    out = scan.summarise(rows, names=3, sessions=1)
    assert out["name_sessions"] == 3
    assert out["rate_has_open_id16"] == pytest.approx(2 / 3)
    assert out["rate_has_close_19_8"] == 0
    assert out["gap_open_print_bp"] == {
        "n": 2,
        "median_abs": 1.5,
        "p90_abs": 2.0,
        "n_over_100bp": 0,
    }
    assert out["gap_open_mid_bp"]["n"] == 0


def test_summarise_excludes_names_without_a_stored_bar_or_tape_and_counts_them():
    rows = [
        _row(1.0, 1.0),
        _row(None, None, stored=None),
        _row(None, None, codes="{}"),
        _row(250.0, 0.0),
    ]
    out = scan.summarise(rows, names=4, sessions=1)
    assert (out["excluded_no_stored_bar"], out["excluded_no_tape_in_windows"]) == (1, 1)
    assert out["name_sessions_used"] == 2
    assert out["gap_open_print_bp"]["n_over_100bp"] == 1


def test_session_bounds_ns_follows_the_calendar_for_a_full_and_an_early_close_day():
    full_open, full_close = scan.session_bounds_ns("2026-12-03")
    early_open, early_close = scan.session_bounds_ns("2026-11-27")
    assert (full_close - full_open) == int(6.5 * 3600) * NS
    assert (early_close - early_open) == int(3.5 * 3600) * NS


def test_session_bounds_ns_rejects_a_non_trading_day():
    with pytest.raises(KeyError):
        scan.session_bounds_ns("2026-12-05")  # a Saturday


def test_row_for_flags_code_groups_and_computes_gaps():
    trades = {
        "codes_open": {"16": 2, "17": 1},
        "codes_close": {"15": 1},
        "open_px": 100.0,
        "close_px": 50.0,
        "n_open_official": 2,
        "n_close_official": 1,
    }
    quotes = {"mid_open": 100.02, "mid_close": None}
    row = scan.row_for(
        "2026-12-03", "AAA", (100.01, 50.0, "massive", "sip_flat_adj"), trades, quotes
    )
    assert (row["has_open_id16"], row["has_open_17_25"]) == (1, 1)
    assert (row["has_close_id15"], row["has_close_19_8"]) == (1, 0)
    assert row["gap_open_print_bp"] == pytest.approx(1.0)
    assert row["gap_close_print_bp"] == 0
    assert row["gap_close_mid_bp"] is None
    assert json.loads(row["codes_open"]) == {"16": 2, "17": 1}
    assert set(row) == set(scan.COLUMNS)


def test_stored_prices_missing_for_a_name_give_empty_gaps():
    trades = {
        "codes_open": {},
        "codes_close": {},
        "open_px": 10.0,
        "close_px": 10.0,
        "n_open_official": 0,
        "n_close_official": 0,
    }
    quotes = {"mid_open": 10.0, "mid_close": 10.0}
    row = scan.row_for("2026-12-03", "AAA", (None, None, None, None), trades, quotes)
    assert row["gap_open_print_bp"] is None and row["gap_close_mid_bp"] is None


def _trade(codes, price, size, sip):
    return ["AAA", codes, "0", "10", "1", "0", str(price), "1", str(sip), str(size), "1", "0", "0"]


def test_scan_trades_takes_the_largest_official_print_in_the_window(monkeypatch):
    close = 1_000 * NS
    rows = [
        _trade("15", 115.39, 100, close - 5 * NS),  # a small venue print, earlier
        _trade("15", 115.42, 327_000, close - 2 * NS),  # the primary listing print
        _trade("12,37", 115.40, 10, close - NS),
        _trade("15", 115.00, 5, close + 600 * NS),  # outside the window
    ]
    monkeypatch.setattr(scan, "stream_rows", lambda family, day, names: iter(rows))
    out = scan.scan_trades("2026-12-03", {"AAA"}, 0, close)["AAA"]
    assert out["close_px"] == 115.42
    assert out["n_close_official"] == 2
    assert out["codes_close"] == {"15": 2, "12": 1, "37": 1}
    assert out["open_px"] is None


def test_main_stops_loudly_when_no_session_day_is_found(monkeypatch, tmp_path):
    monkeypatch.setattr(scan, "session_days", lambda selection: [])
    args = ["--names", "AAA", "--days", "2026-12-03", "--out", str(tmp_path), "--dsn", "x"]
    with pytest.raises(SystemExit):
        scan.main(args)
