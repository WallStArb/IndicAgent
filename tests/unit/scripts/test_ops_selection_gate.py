"""ops_selection_gate.py: the pure comparison, classes, span derivation and the read contract.

Fakes only (todo 494): no database.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from scripts.ops.bars import ops_selection_gate as gate
from src.intelligence.bars.selection import Candidate, PolicyRow

KIND_ORDER = {"named": 1, "venue": 2, "sip_rth": 10, "generic": 5}
DAY1 = datetime(2026, 10, 12, 13, 30, tzinfo=UTC)  # 09:30 EDT
DAY2 = datetime(2026, 10, 13, 13, 30, tzinfo=UTC)
DAY3 = datetime(2026, 10, 14, 13, 30, tzinfo=UTC)
IBKR = ("ibkr", "named")
ALPACA = ("alpaca", "sip_rth")
DEFAULT_I = PolicyRow("5m", None, date(1990, 1, 1), None, "ibkr", None)


def _vals(close=10.0, volume=100):
    return (9.0, 11.0, 8.5, close, volume)


def _cand(ts, vk=IBKR, close=10.0, volume=100, symbol="SPY"):
    return Candidate(ts, symbol, "5m", vk[0], vk[1], 9.0, 11.0, 8.5, close, volume)


def _day(day, vk, n=3, close=10.0):
    return [(day + timedelta(minutes=5 * i), vk, close) for i in range(n)]


def _canonical(*groups):
    return {ts: (vk, _vals(close)) for group in groups for ts, vk, close in group}


def _raw(*groups):
    return [_cand(ts, vk, close) for group in groups for ts, vk, close in group]


# --- classify and compare ------------------------------------------------------------------


def test_identical_series_totals_zero_and_no_row_level_work():
    canonical = _canonical(_day(DAY1, IBKR))
    selected, counts = gate.selected_rows(_raw(_day(DAY1, IBKR)), [DEFAULT_I], KIND_ORDER)
    diff = gate.compare_series("SPY", "5m", canonical, selected, counts=counts)
    assert (diff.n_canonical, diff.n_selected) == (3, 3)
    assert diff.n_months_digest_mismatch == 0 and not diff.kinds and diff.clean()


def test_a_value_difference_without_evidence_is_real_and_localised_to_its_month():
    canonical = _canonical(_day(DAY1, IBKR))
    raw = _raw(_day(DAY1, IBKR))
    raw[1] = _cand(raw[1].timestamp, IBKR, close=10.5)
    selected, _ = gate.selected_rows(raw, [DEFAULT_I], KIND_ORDER)
    diff = gate.compare_series("SPY", "5m", canonical, selected)
    assert diff.kinds == {(gate.VALUE, gate.REAL): 1} and not diff.clean()
    assert diff.n_months == 1 and diff.n_months_digest_mismatch == 1
    assert diff.samples[0]["kind"] == "value" and diff.samples[0]["class"] == "real"


def test_row_level_diff_only_runs_for_a_differing_month():
    jan = datetime(2026, 1, 12, 14, 30, tzinfo=UTC)
    canonical = _canonical(_day(jan, IBKR), _day(DAY1, IBKR))
    raw = _raw(_day(jan, IBKR), _day(DAY1, IBKR))
    raw[4] = _cand(raw[4].timestamp, IBKR, close=11.0)  # October only
    selected, _ = gate.selected_rows(raw, [DEFAULT_I], KIND_ORDER)
    diff = gate.compare_series("SPY", "5m", canonical, selected)
    assert (diff.n_months, diff.n_months_digest_mismatch) == (2, 1)
    assert sum(diff.kinds.values()) == 1


def test_null_volume_winner_is_skipped_and_counted_like_the_writer():
    raw = [_cand(DAY1, IBKR, volume=None), _cand(DAY1 + timedelta(minutes=5))]
    rows, counts = gate.selected_rows(raw, [DEFAULT_I], KIND_ORDER)
    assert list(rows) == [DAY1 + timedelta(minutes=5)] and counts["skipped_null_volume"] == 1


def test_extended_hours_alpaca_never_reaches_the_comparison():
    pre = datetime(2026, 10, 12, 8, 30, tzinfo=UTC)
    policy = PolicyRow("5m", None, date(1990, 1, 1), None, "alpaca", None)
    rows, counts = gate.selected_rows(
        [_cand(pre, ALPACA), _cand(DAY1, ALPACA)], [policy], KIND_ORDER
    )
    assert list(rows) == [DAY1] and counts["off_grid"] == 1


# --- spans -----------------------------------------------------------------------------------


def _plan(canonical, raw, default=("ibkr",)):
    return gate.derive_spans("SPY", "5m", canonical, raw, KIND_ORDER, default)


def test_ranking_options_prefer_the_default_primary_with_a_fallback():
    options = gate.ranking_options(("ibkr",), ["ibkr", "alpaca", "derived"])
    assert options == [("ibkr", "alpaca"), ("ibkr",), ("alpaca", "ibkr"), ("alpaca",)]
    assert gate.ranking_options(("ibkr",), ["ibkr"]) == [("ibkr",)]


def test_an_ibkr_only_series_needs_no_span():
    plan = _plan(_canonical(_day(DAY1, IBKR)), _raw(_day(DAY1, IBKR)))
    assert plan.spans == [] and plan.blocker_dates == []


def test_a_series_alpaca_fills_gets_one_open_ended_ibkr_then_alpaca_span():
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA))
    raw = _raw(_day(DAY1, IBKR), _day(DAY1, ALPACA, close=10.1), _day(DAY2, ALPACA))
    (span,) = _plan(canonical, raw).spans
    assert (span.primary_source, span.fallback_source) == ("ibkr", "alpaca")
    assert span.valid_from == date(2026, 10, 12) and span.valid_to is None


def test_canonical_alpaca_over_held_ibkr_rows_needs_an_alpaca_first_span_for_those_dates():
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA), _day(DAY3, IBKR))
    raw = _raw(
        _day(DAY1, IBKR),
        _day(DAY1, ALPACA, close=10.1),
        _day(DAY2, IBKR, close=10.2),
        _day(DAY2, ALPACA),
        _day(DAY3, IBKR),
        _day(DAY3, ALPACA, close=10.1),
    )
    spans = _plan(canonical, raw).spans
    assert [(s.valid_from, s.valid_to, s.primary_source, s.fallback_source) for s in spans] == [
        (date(2026, 10, 12), date(2026, 10, 13), "ibkr", "alpaca"),
        (date(2026, 10, 13), date(2026, 10, 14), "alpaca", "ibkr"),
        (date(2026, 10, 14), None, "ibkr", "alpaca"),
    ]


def test_spans_reproduce_canonical_when_applied_as_policy():
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA), _day(DAY3, IBKR))
    raw = _raw(
        _day(DAY1, IBKR),
        _day(DAY1, ALPACA, close=10.1),
        _day(DAY2, IBKR, close=10.2),
        _day(DAY2, ALPACA),
        _day(DAY3, IBKR),
    )
    policy = [DEFAULT_I] + [
        PolicyRow("5m", "SPY", s.valid_from, s.valid_to, s.primary_source, s.fallback_source)
        for s in _plan(canonical, raw).spans
    ]
    selected, _ = gate.selected_rows(raw, policy, KIND_ORDER)
    diff = gate.compare_series("SPY", "5m", canonical, selected)
    assert diff.clean() and not diff.kinds


def test_a_day_mixing_both_vendors_while_both_hold_it_is_a_blocker():
    mixed = _day(DAY1, IBKR, n=2) + [(DAY1 + timedelta(minutes=10), ALPACA, 10.0)]
    canonical = _canonical(mixed)
    raw = _raw(_day(DAY1, IBKR, n=3), _day(DAY1, ALPACA, n=3, close=10.1))
    plan = _plan(canonical, raw)
    assert plan.blocker_dates == [date(2026, 10, 12)]


def test_span_row_json_round_trip_and_reason():
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA))
    raw = _raw(_day(DAY1, IBKR), _day(DAY2, ALPACA))
    (span,) = _plan(canonical, raw).spans
    payload = json.loads(json.dumps(span.to_json()))
    assert payload["reason"] == "reproduces canonical (selection gate, plan 191-07)"
    assert payload["evidence"]["canonical_rows"] == 6 and payload["evidence"]["first_bar"]
    assert gate.SpanRow.from_json(payload) == span


# --- report totals, merge, verdict ---------------------------------------------------------


def _report(real, shard=None, symbol="SPY", **counts):
    kinds = {}
    if real:
        kinds[(gate.VALUE, gate.REAL)] = real
    diff = gate.SeriesDiff(symbol, "5m", n_canonical=10, n_selected=10, kinds=gate.Counter(kinds))
    for name, value in counts.items():
        setattr(diff, name, value)
    meta = {"target": "market_data_ohlcv", "timeframes": ["5m"], "with_spans": []}
    if shard:
        meta["shard"] = shard
    return gate.build_report([diff], meta)


def test_verdict_is_clean_only_when_canonical_equals_the_selection_exactly():
    assert gate.verdict(_report(0)["totals"]) == gate.EXIT_CLEAN
    assert gate.verdict(_report(0, mixed_vendor_sessions=1)["totals"]) == gate.EXIT_RESIDUE == 3
    assert gate.verdict(_report(0, session_choices_unrecorded=2)["totals"]) == gate.EXIT_RESIDUE
    assert gate.verdict(_report(0, sessions_partial=5)["totals"]) == gate.EXIT_CLEAN
    assert gate.verdict(_report(2)["totals"]) == gate.EXIT_REAL
    assert gate.verdict(_report(0, unmapped_canonical=4)["totals"]) == gate.EXIT_REAL
    assert _report(0, unmapped_canonical=4)["totals"]["unmapped_canonical_rows"] == 4


def test_merge_sums_a_complete_shard_set():
    merged = gate.merge_reports(
        [
            _report(1, shard="0/3", symbol="A"),
            _report(0, shard="1/3", symbol="B", sessions_partial=2),
            _report(0, shard="2/3", symbol="C"),
        ]
    )
    assert merged["totals"]["series"] == 3 and merged["totals"]["real_differences"] == 1
    assert merged["totals"]["sessions_partial"] == 2
    assert merged["totals"]["by_timeframe"]["5m"]["n_canonical"] == 30
    assert len(merged["meta"]["merged"]) == 3


def test_merge_refuses_a_missing_repeated_or_mixed_shard():
    with pytest.raises(SystemExit, match="once each"):
        gate.merge_reports([_report(0, shard="0/3"), _report(0, shard="2/3", symbol="C")])
    with pytest.raises(SystemExit, match="once each"):
        gate.merge_reports([_report(0, shard="0/2"), _report(0, shard="0/2")])
    with pytest.raises(SystemExit, match="different N"):
        gate.merge_reports([_report(0, shard="0/2"), _report(0, shard="1/3")])
    with pytest.raises(SystemExit, match="unsharded"):
        gate.merge_reports([_report(0), _report(0, shard="0/1")])
    with pytest.raises(SystemExit, match="more than one report"):
        gate.merge_reports([_report(1, shard="0/2"), _report(1, shard="1/2")])


def test_spans_carry_their_own_evidence_not_the_whole_series():
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA), _day(DAY3, IBKR))
    raw = _raw(
        _day(DAY1, IBKR),
        _day(DAY1, ALPACA, close=10.1),
        _day(DAY2, IBKR, close=10.2),
        _day(DAY2, ALPACA),
        _day(DAY3, IBKR),
        _day(DAY3, ALPACA, close=10.1),
    )
    spans = _plan(canonical, raw).spans
    assert [s.n_canonical for s in spans] == [3, 3, 3]
    assert spans[1].first_bar.startswith("2026-10-13") and spans[1].last_bar.startswith(
        "2026-10-13"
    )


# --- the canonical read contract -----------------------------------------------------------


class _Cur:
    def __init__(self, columns, rows=()):
        self.columns, self.rows, self.sql, self.params = columns, rows, "", None

    def execute(self, sql, params=None):
        self.sql, self.params = sql, params

    def fetchall(self):
        if "information_schema" in self.sql:
            return [(c,) for c in self.columns]
        return self.rows


def test_a_target_with_vendor_and_kind_columns_is_read_directly():
    cur = _Cur(["timestamp", "symbol", "timeframe", "vendor", "kind", "volume"])
    gate.introspect_target(cur, "market_data_ohlcv")
    cur.rows = [(DAY1, "ibkr", "named", 9.0, 11.0, 8.5, 10.0, 100)]
    out = gate.read_canonical(cur, "market_data_ohlcv", "SPY", "5m")
    assert out == {DAY1: (IBKR, _vals())} and "vendor <>" in cur.sql


def test_target_name_is_validated_and_must_have_vendor_and_kind_columns():
    with pytest.raises(SystemExit, match="not a plain table name"):
        gate.introspect_target(_Cur([]), "x; drop table y")
    with pytest.raises(SystemExit, match="no \\(vendor, kind\\)"):
        gate.introspect_target(_Cur(["timestamp", "source"]), "market_data_ohlcv_x")


def test_default_ranking_needs_exactly_one_open_default_row():
    rows = [DEFAULT_I, PolicyRow("5m", "SPY", date(2026, 1, 1), None, "alpaca", None)]
    assert gate.default_ranking(rows, "5m") == ("ibkr",)
    with pytest.raises(SystemExit, match="expected 1"):
        gate.default_ranking(rows, "1m")


def test_shards_partition_the_symbols():
    symbols = [f"S{i:02d}" for i in range(10)]
    parts = [gate.shard_of(symbols, f"{k}/3") for k in range(3)]
    assert sorted(sum(parts, [])) == symbols and all(parts)
    with pytest.raises(SystemExit):
        gate.shard_of(symbols, "3/3")


def test_idempotence_names_spread_across_both_vendor_groups():
    by = {
        "alpaca": [f"A{i:02d}" for i in range(40)],
        "ibkr": [f"I{i:02d}" for i in range(40)],
    }
    names = gate.spread_names(by, 25)
    assert len(names) == len(set(names)) == 25
    assert (
        sum(n.startswith("A") for n in names) >= 10 and sum(n.startswith("I") for n in names) >= 10
    )


def test_the_gate_covers_only_the_direct_timeframes():
    with pytest.raises(SystemExit):
        gate.main(["--compare", "--timeframes", "1d"])


def test_apply_spans_is_a_dry_run_without_apply(tmp_path, capsys):
    path = tmp_path / "spans.json"
    row = {
        "timeframe": "5m",
        "symbol": "AAPL",
        "valid_from": "2016-01-01",
        "valid_to": None,
        "primary_source": "ibkr",
        "fallback_source": "alpaca",
        "reason": gate.SPAN_REASON,
        "evidence": {"plan": "191-07", "canonical_rows": 1, "first_bar": "", "last_bar": ""},
    }
    path.write_text(json.dumps({"spans": [row], "blockers": []}))
    assert gate.main(["--apply-spans", "--spans", str(path)]) == 0
    assert "dry run: nothing written" in capsys.readouterr().out
    path.write_text(json.dumps({"spans": [row], "blockers": [{"symbol": "X"}]}))
    assert gate.main(["--apply-spans", "--spans", str(path), "--apply"]) == 2


def test_candidate_policy_turns_emitted_spans_into_policy_rows(tmp_path):
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA))
    raw = _raw(_day(DAY1, IBKR), _day(DAY2, ALPACA))
    (span,) = _plan(canonical, raw).spans
    path = tmp_path / "spans.json"
    path.write_text(json.dumps({"spans": [span.to_json()], "blockers": []}))
    (row,) = gate.candidate_policy([str(path)])
    assert row == PolicyRow("5m", "SPY", date(2026, 10, 12), None, "ibkr", "alpaca")


def test_the_last_span_is_followed_by_the_preferred_ranking_going_forward():
    canonical = _canonical(_day(DAY1, IBKR), _day(DAY2, ALPACA), _day(DAY3, ALPACA))
    raw = _raw(
        _day(DAY1, IBKR), _day(DAY2, IBKR, close=10.2), _day(DAY2, ALPACA), _day(DAY3, ALPACA)
    )
    spans = _plan(canonical, raw).spans
    # one alpaca-first run reproduces all three days; the preferred ranking takes over after them
    assert [(s.valid_from, s.valid_to, s.primary_source) for s in spans] == [
        (date(2026, 10, 12), date(2026, 10, 15), "alpaca"),
        (date(2026, 10, 15), None, "ibkr"),
    ]
    assert spans[-1].fallback_source == "alpaca"


def test_derived_vendor_rows_in_a_direct_timeframe_are_counted_not_skipped():
    """(vendor, kind) are the NOT NULL key, so the old NULL/unmapped-label residue is
    structurally gone; what remains is a derived vendor row in 1m/5m/4h, where selection
    is the only writer (second review of 191-07, low item)."""

    class _CountCur(_Cur):
        def fetchone(self):
            return (2,)

    cur = _CountCur([])
    assert gate.count_unmapped(cur, "market_data_ohlcv", "SPY", "5m") == 2
    assert cur.params == ("SPY", "5m", gate.VENDOR_DERIVED, *gate.ALL_TIME)
    # a derived timeframe is the derivation's own ground: no query, zero by construction
    assert gate.count_unmapped(cur, "market_data_ohlcv", "SPY", "15m") == 0
    assert cur.params[1] == "5m"  # the second call never executed


def test_a_canonical_session_spliced_from_two_vendors_is_counted_residue():
    """Second review of 191-07, finding 3 (52 of 57 series on 2026-10-09): selection takes a
    session whole from one vendor, so a mixed canonical session is never clean."""
    canonical = _canonical(_day(DAY1, ALPACA, n=2), [(DAY1 + timedelta(minutes=10), IBKR, 10.0)])
    canonical.update(_canonical(_day(DAY2, IBKR)))
    assert gate.mixed_vendor_sessions(canonical) == 1
    report = _report(0, mixed_vendor_sessions=1)
    assert report["totals"]["mixed_vendor_sessions"] == 1
    assert gate.verdict(report["totals"]) == gate.EXIT_RESIDUE


def test_the_gate_selects_a_session_whole_from_a_complete_fallback():
    alpaca_first = PolicyRow("5m", "SPY", date(2026, 10, 1), None, "alpaca", "ibkr")
    raw = _raw(_day(DAY1, ALPACA, n=2), _day(DAY1, IBKR, n=3))
    selected, counts = gate.selected_rows(raw, [DEFAULT_I, alpaca_first], KIND_ORDER)
    assert {row[0] for row in selected.values()} == {IBKR} and len(selected) == 3
    assert (counts["sessions_fallback"], counts["sessions_incomplete"]) == (1, 0)


def test_session_choices_are_counted_partial_and_checked_against_their_record():
    # third review of plan 191-07, finding 4: a session the vendor holds only partly against the
    # calendar is counted; the persisted choice must equal the selection's
    raw = _raw(_day(DAY1, IBKR, n=48))
    expected: list = []
    _selected, counts = gate.selected_rows(raw, [DEFAULT_I], KIND_ORDER, choices_out=expected)
    assert counts["sessions_partial"] == 1 and len(expected) == 1
    assert gate.unrecorded_choices(expected, expected) == 0
    assert gate.unrecorded_choices(expected, []) == 1
    stale = [(date(2020, 1, 2), "ibkr", True, 78, 78, 78, 70)]
    assert gate.unrecorded_choices(expected, expected + stale) == 1
    diff = gate.SeriesDiff("SPY", "5m", 0, 0)
    diff.session_choices_unrecorded = 1
    assert not diff.clean()


def test_an_unreviewed_basis_change_flag_is_residue_and_shards_do_not_sum_it():
    # fourth review of 191-07, finding 2
    flagged = _report(0)
    flagged["totals"]["unreviewed_basis_flags"] = 2
    assert gate.verdict(flagged["totals"]) == gate.EXIT_RESIDUE
    reviewed = _report(0)
    reviewed["totals"]["unreviewed_basis_flags"] = 0
    assert gate.verdict(reviewed["totals"]) == gate.EXIT_CLEAN


def test_the_unreviewed_flags_are_read_over_the_whole_table():
    class Cur:
        def __init__(self):
            self.sql = []

        def execute(self, sql, params=None):
            self.sql.append((sql, params))

        def fetchall(self):
            from datetime import UTC, datetime

            return [
                (
                    "L1",
                    "GE",
                    "5m",
                    "ibkr",
                    "named",
                    1014,
                    1014,
                    1.0,
                    ["share", "price_ratio"],
                    "d",
                    datetime(2026, 10, 15, tzinfo=UTC),
                )
            ]

    cur = Cur()
    (entry,) = gate.count_unreviewed_basis(cur)
    assert entry["series"] == "GE 5m ibkr/named" and entry["signatures"][-1] == "price_ratio"
    ((sql, params),) = cur.sql
    assert "reviewed_at IS NULL" in sql and "symbol =" not in sql
    assert set(params[0]) == {"price_ratio", "volume_ratio", "time_shift"}


def test_selected_rows_rescales_an_unadjusted_massive_winner_like_the_writer():
    from src.intelligence.bars.split_rescale import SplitFactor

    stamp = datetime(2024, 6, 7, 19, 55, tzinfo=UTC)  # last old-scale 5m bar of a 10:1 split
    policy = PolicyRow("5m", None, date(2020, 1, 1), None, "massive", None)
    bar = Candidate(
        stamp, "NVDA", "5m", "massive", "sip_flat_agg", 1200.0, 1210.0, 1190.0, 1205.0, 1000
    )
    kinds = {**KIND_ORDER, "sip_flat_agg": 20}
    rows, _ = gate.selected_rows(
        [bar], [policy], kinds, splits=[SplitFactor(date(2024, 6, 7), 10.0)]
    )
    assert rows[stamp] == (("massive", "sip_flat_adj"), (120.0, 121.0, 119.0, 120.5, 10000))
    unscaled, _ = gate.selected_rows([bar], [policy], kinds)  # no split row: kind still canonical
    assert unscaled[stamp] == (("massive", "sip_flat_adj"), (1200.0, 1210.0, 1190.0, 1205.0, 1000))


# --- the --start/--end window (bulk raw load path design, section 6) --------------------------


def test_the_compare_window_is_cut_at_new_york_midnights():
    lo, hi = gate.compare_bounds(date(2024, 6, 1), date(2024, 7, 1))
    assert (lo, hi) == (datetime(2024, 6, 1, 4, tzinfo=UTC), datetime(2024, 7, 1, 4, tzinfo=UTC))
    assert gate.compare_bounds(None, None) == gate.ALL_TIME


class _WindowCur(_Cur):
    def __init__(self):
        super().__init__([])
        self.calls = []

    def execute(self, sql, params=None):
        super().execute(sql, params)
        self.calls.append((sql, params))

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return self.rows if "FROM ohlcv_raw" in self.sql else []


def test_every_read_of_a_windowed_compare_is_bounded_by_the_window():
    window = gate.compare_bounds(date(2024, 6, 1), date(2024, 7, 1))
    cur = _WindowCur()
    cur.rows = [(DAY1, "SPY", "5m", "ibkr", "named", 9.0, 11.0, 8.5, 10.0, 100)]
    gate.compare_window(
        cur,
        "market_data_ohlcv",
        "SPY",
        "5m",
        window,
        policy=[PolicyRow("5m", None, date(1990, 1, 1), None, "ibkr", None)],
        kind_order={"named": 1},
        horizon=DAY1,
    )
    assert any("bar_session_choice" in sql for sql, _ in cur.calls)
    for sql, params in cur.calls:
        if "bar_session_choice" in sql:
            assert params[-2:] == (date(2024, 6, 1), date(2024, 7, 1))
        elif "corporate_action" not in sql and "bar_kind_cutover" not in sql:
            assert '"timestamp" >= %s AND "timestamp" < %s' in sql and params[-2:] == window


@pytest.mark.parametrize(
    "argv",
    [
        ["--idempotence", "--start", "2024-06-01"],
        ["--compare", "--start", "2024-07-01", "--end", "2024-06-01"],
    ],
)
def test_start_and_end_bound_a_compare_only(argv):
    with pytest.raises(SystemExit):
        gate.main(argv)


def test_held_sessions_are_counted_so_a_frozen_name_does_not_read_as_compared(monkeypatch):
    """Todo 650 T5: a held session is left out of the comparison, so the report says how many."""
    monkeypatch.setattr(gate, "unvouched_sessions", lambda *_: {date(2024, 6, 3)})
    cur = _WindowCur()
    cur.rows = [(DAY1, "SPY", "5m", "ibkr", "named", 9.0, 11.0, 8.5, 10.0, 100)]
    diff = gate.compare_window(
        cur,
        "market_data_ohlcv",
        "SPY",
        "5m",
        gate.compare_bounds(date(2024, 6, 1), date(2024, 7, 1)),
        policy=[PolicyRow("5m", None, date(1990, 1, 1), None, "ibkr", None)],
        kind_order={"named": 1},
        horizon=DAY1,
    )
    assert diff.sessions_held == 1
    report = gate.build_report([diff], {"timeframes": ["5m"]})
    assert report["totals"]["sessions_held"] == 1
    assert gate.merge_reports([report])["totals"]["sessions_held"] == 1
