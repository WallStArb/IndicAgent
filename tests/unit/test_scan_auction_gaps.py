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


def _row(open_gap, close_gap, has_open=1):
    return {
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
    assert out["gap_open_print_bp"] == {"n": 2, "median_abs": 1.5, "p90_abs": 2.0}
    assert out["gap_open_mid_bp"] == {"n": 0, "median_abs": None, "p90_abs": None}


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
    }
    quotes = {"mid_open": 100.02, "mid_close": None}
    row = scan.row_for("2026-12-03", "AAA", (100.01, 50.0), trades, quotes)
    assert (row["has_open_id16"], row["has_open_17_25"]) == (1, 1)
    assert (row["has_close_id15"], row["has_close_19_8"]) == (1, 0)
    assert row["gap_open_print_bp"] == pytest.approx(1.0)
    assert row["gap_close_print_bp"] == 0
    assert row["gap_close_mid_bp"] is None
    assert json.loads(row["codes_open"]) == {"16": 2, "17": 1}
    assert set(row) == set(scan.COLUMNS)


def test_stored_prices_missing_for_a_name_give_empty_gaps():
    trades = {"codes_open": {}, "codes_close": {}, "open_px": 10.0, "close_px": 10.0}
    row = scan.row_for(
        "2026-12-03", "AAA", (None, None), trades, {"mid_open": 10.0, "mid_close": 10.0}
    )
    assert row["gap_open_print_bp"] is None and row["gap_close_mid_bp"] is None
