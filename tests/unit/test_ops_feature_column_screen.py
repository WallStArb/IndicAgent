import dataclasses
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from psycopg import sql

import scripts.ops.ops_feature_column_screen as screen_module
from scripts.ops.ops_feature_column_screen import (
    ANY_NAME,
    APR_KEYS,
    CLOCK_INHERITS,
    EXPECTED_NOT_JUDGED,
    ROLE_PREFIX,
    RULED_DISCLOSED,
    Ruling,
    _bars_before,
    _clock_query,
    _daily_record_clock_query,
    _query,
    applicable_columns,
    apr_value,
    check_dividend_floor,
    classify,
    context_columns,
    daily_record_columns,
    daily_record_inherits,
    declared_memory,
    dividend_window_state,
    dividend_window_states,
    fill_audit_exempt,
    gate_failures,
    inherit_clocks,
    judge,
    judged_shortfall,
    null_share_gate,
    object_dependent,
    raise_clock,
    registry_declarations,
    resolve_roles,
    screen_rows,
    stored_first_row,
    uncovered_dividend_clock,
    zero_is_state,
)
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.features.feature_vector_persistence import feature_vectors_numeric_columns
from src.intelligence.features.kernels.macro import MacroBasket
from src.intelligence.features.kernels.regime import HmmConfig
from tests.unit.intelligence.regime_kernel_fixtures import SMALL_HMM_APR
from tests.unit.intelligence.test_swing_fib_trend_structure_primitives import _make_cfg

_LIVE_DB_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"


@pytest.mark.parametrize(
    ("non_null", "finite", "low", "high", "expected"),
    [
        (0, 0, None, None, "all_null"),
        (5, 0, None, None, "no_finite"),  # all NaN or infinite
        (5, 5, 0.0, 0.0, "constant"),
        (5, 3, 0.0, 0.0, "constant"),  # NaN warmup rows do not make a constant column live
        (5, 5, -1.0, 2.5, None),
    ],
)
def test_classify(non_null, finite, low, high, expected):
    assert classify(non_null, finite, low, high) == expected


def test_judge_canary_must_hold_its_value_on_every_row():
    assert judge("canary_constant", 5, 5, 1.0, 1.0) is None
    assert judge("canary_constant", 5, 5, 2.0, 2.0).startswith("not_declared_constant")
    assert judge("canary_constant", 5, 3, 1.0, 1.0).startswith("not_declared_constant")  # NaN rows
    assert judge("canary_constant", 0, 0, None, None) == "all_null"


def test_registry_accessors_tolerate_missing_declarations():
    columns = ("a", "b")
    # applicable_outputs is still forward-declared (item 2): a registry without it
    # falls back to all columns. zero_is_state landed with todo 584 4c as a Kernel
    # dataclass field, so every registry carries it; no missing-state to tolerate.
    bare = SimpleNamespace(kernels=(SimpleNamespace(outputs=("a",), zero_is_state=frozenset()),))
    assert applicable_columns(bare, columns, "1d") == {"a", "b"}
    assert zero_is_state(bare) == frozenset()
    declared = SimpleNamespace(
        applicable_outputs=lambda tf: {"a", "x"},
        kernels=(SimpleNamespace(zero_is_state=frozenset({"b"})),),
    )
    assert applicable_columns(declared, columns, "1d") == {"a"}
    assert zero_is_state(declared) == {"b"}


def test_declared_memory_is_the_first_storable_row_per_tf_for_every_column(monkeypatch):
    def stored(registry, column, config, tf):
        if column == "unknown":
            raise KeyError(column)  # no kernel produces it: loud, never a default
        return {"adx": 30, "hmm": {"5m": 1539, "1d": 639}[tf]}[column]

    monkeypatch.setattr("scripts.ops.ops_feature_column_screen.stored_first_row", stored)
    registry = SimpleNamespace(applicable_outputs=lambda tf: {"adx", "hmm", "unknown"})
    config = SimpleNamespace(momentum_zscore_window=252)
    # warmup is declared in bars; the rebuild stores from bar 252, so the screen's stored-row
    # warmup is the bars beyond that, floored at 0 (todo 662)
    assert declared_memory(registry, config, ("adx", "hmm"), ["5m", "1d"]) == {
        "5m": {"adx": 0, "hmm": 1287},
        "1d": {"adx": 0, "hmm": 387},
    }
    with pytest.raises(KeyError):
        declared_memory(registry, config, ("unknown",), ["5m"])
    # a column not applicable on a tf is never judged there, so it needs no warmup there
    registry.applicable_outputs = lambda tf: {"adx"}
    assert declared_memory(registry, config, ("unknown",), ["5m"]) == {"5m": {"unknown": 0}}


def test_apr_value_raises_on_a_missing_key():
    assert apr_value(SimpleNamespace(get_sync=lambda k, d: 5), "k") == 5
    with pytest.raises(KeyError):
        apr_value(SimpleNamespace(get_sync=lambda k, d: None), "k")


def test_registry_declarations_report():
    bare = SimpleNamespace(kernels=(SimpleNamespace(),))
    assert registry_declarations(bare) == {"applicable_outputs": False, "zero_is_state": False}
    full = SimpleNamespace(
        applicable_outputs=lambda tf: (),
        kernels=(SimpleNamespace(zero_is_state=frozenset()),),
    )
    assert registry_declarations(full) == {"applicable_outputs": True, "zero_is_state": True}


def _row(tf, symbol, n_rows, *columns):
    return (tf, symbol, n_rows, *(v for column in columns for v in column))


# (non_null, finite, first finite row number, finite min, max, zeros after warmup, finite after)
LIVE = (1100, 1100, 11, -1.0, 1.0, 5, 1090)
DEAD = (1100, 1100, 11, 0.0, 0.0, 1090, 1090)
LATE = (1100, 1100, 301, -1.0, 1.0, 5, 800)  # first finite at index 300, memory 10
ZEROY = (1100, 1100, 11, 0.0, 1.0, 500, 1090)  # 46% exact zeros after warmup
EMPTY = (0, 0, None, None, None, 0, 0)


def _screen(
    rows,
    columns=("live", "x"),
    memory=None,
    applicable=None,
    fill_exempt=frozenset(),
    clock=None,
    object_columns=frozenset(),
    rulings=None,
):
    memory = {"1d": memory or dict.fromkeys(columns, 10)}
    return screen_rows(
        columns,
        rows,
        memory=memory,
        applicable={"1d": frozenset(columns) if applicable is None else applicable},
        fill_exempt=fill_exempt,
        min_rows=1000,
        min_name_rows=252,
        warmup_gap_max=5,
        zero_share_max=0.25,
        clock=clock,
        object_columns=object_columns,
        rulings=rulings,
    )


def test_g1_dead_column_fails_only_where_applicable():
    rows = [_row("1d", "A", 1200, LIVE, DEAD), _row("1d", "B", 1200, LIVE, DEAD)]
    report, _ = _screen(rows)
    assert report["1d"]["dead"] == {"x": {"constant": 2}}
    assert report["1d"]["G1"]["x"]["n_names"] == 2
    report, _ = _screen(rows, applicable=frozenset({"live"}))
    assert report["1d"]["dead"] == {"x": {"constant": 2}} and report["1d"]["G1"] == {}
    assert gate_failures(report) == {"G1": 0, "G2": 0, "G3": 0}


def test_g2_flags_a_late_first_finite_row_against_the_declared_warmup():
    rows = [_row("1d", "A", 1200, LIVE, LATE)]
    report, _ = _screen(rows)
    assert report["1d"]["G2"] == {"x": {"n_names": 1, "examples": ["A"]}}
    assert gate_failures(report) == {"G1": 0, "G2": 1, "G3": 0}
    # a path-dependent column declares its anchor warmup and is judged from it like any other
    report, _ = _screen(rows, memory={"live": 10, "x": 298})
    assert report["1d"]["G2"] == {}


def test_g2_measures_a_warmup_declared_in_bars_against_stored_rows(monkeypatch):
    """Todo 662: stored row k is bar k + 252, so a column declared to start at bar 311 (a 60-bar
    beta z-scored over 252) is finite from stored row 60; one that starts 252 bars later fails."""
    monkeypatch.setattr("scripts.ops.ops_feature_column_screen.stored_first_row", lambda *args: 311)
    registry = SimpleNamespace(applicable_outputs=lambda tf: {"beta"})
    memory = declared_memory(
        registry, SimpleNamespace(momentum_zscore_window=252), ("beta",), ["1d"]
    )
    assert memory == {"1d": {"beta": 59}}
    at_warmup = (1100, 1100, 60, -1.0, 1.0, 5, 1090)  # first finite stored row 60 = bar 311
    late = (1100, 1100, 312, -1.0, 1.0, 5, 1090)  # 252 bars after the declared warmup
    for cell, failures in ((at_warmup, 0), (late, 1)):
        report, _ = screen_rows(
            ("beta",),
            [_row("1d", "A", 1200, cell)],
            memory=memory,
            applicable={"1d": frozenset({"beta"})},
            fill_exempt=frozenset(),
            min_rows=1000,
            min_name_rows=252,
            warmup_gap_max=5,
            zero_share_max=0.25,
        )
        assert gate_failures(report)["G2"] == failures


def test_g3_flags_a_zero_fill_unless_zero_is_state():
    rows = [_row("1d", "A", 1200, LIVE, ZEROY)]
    assert list(_screen(rows)[0]["1d"]["G3"]) == ["x"]
    assert _screen(rows, fill_exempt=frozenset({"x"}))[0]["1d"]["G3"] == {}


def test_dead_uses_the_names_a_column_was_judged_on_and_unjudged_names_are_listed():
    # NEW has no more rows than the memory of x (1100 > 10, but 8 rows <= 10): x is not judged on it
    rows = [
        _row("1d", "A", 1200, LIVE, DEAD),
        _row("1d", "B", 1200, LIVE, DEAD),
        _row("1d", "NEW", 300, LIVE, EMPTY),
        _row("1d", "TINY", 8, EMPTY, EMPTY),
    ]
    report, _ = _screen(rows, memory={"live": 10, "x": 400})
    assert report["1d"]["dead"] == {"x": {"constant": 2}}  # NEW (300 <= 400) is not a judge of x
    assert report["1d"]["unjudged_names"] == ["TINY"] and report["1d"]["n_names_judged"] == 3


def test_short_timeframes_are_skipped():
    assert _screen([_row("1h", "A", 500, LIVE, LIVE)])[1] == {"1h": 500}


def test_query_renders_the_window_and_post_warmup_filters():
    text = _query(("adx",), {"1d": {"adx": 40}}, sql.SQL("")).as_string(None)
    assert "row_number() OVER (PARTITION BY symbol, tf ORDER BY bar_ts)" in text
    assert 'count(*) FILTER (WHERE "adx" = 0 AND rn > 40)' in text
    # a warmup that differs by tf is a CASE over tf
    text = _query(("hmm",), {"1d": {"hmm": 639}, "5m": {"hmm": 1539}}, sql.SQL("")).as_string(None)
    assert "rn > CASE tf WHEN '1d' THEN 639 WHEN '5m' THEN 1539 ELSE 0 END" in text


# ---------------------------------------------------------------------------
# G6: the post-warmup NULL share (186-31, the deleted verifier's null-rate check restored)
# ---------------------------------------------------------------------------


def _years(n_years: int, null_years: int) -> tuple:
    """One name, 252 rows a year after a 10-bar warmup, NULL on `null_years` of the years."""
    n = 10 + 252 * n_years
    finite_post = 252 * (n_years - null_years)
    return (n, (n, n, 11, -1.0, 1.0, 0, finite_post))


def _null_gate(
    rows, columns=("x",), memory=None, applicable=None, objects=(), max_null=0.05, expected=None
):
    tfs = {r[0] for r in rows}
    per_tf = memory or dict.fromkeys(columns, 10)
    return null_share_gate(
        columns,
        rows,
        memory={tf: per_tf for tf in tfs},
        applicable={tf: frozenset(columns) if applicable is None else applicable for tf in tfs},
        object_columns=frozenset(objects),
        max_null_fraction=max_null,
        min_name_rows=252,
        **({} if expected is None else {"expected_not_judged": expected}),
    )


def test_g6_fails_a_column_null_for_4_of_10_years_on_every_name():
    n, cell = _years(10, 4)
    rows = [_row("1h", s, n, cell) for s in ("A", "B", "C")]
    gate = _null_gate(rows)["1h"]
    assert list(gate["failing"]) == ["x"] and gate["worst"] == {"x": 0.4}


def test_g6_passes_a_full_column_and_counts_only_rows_past_the_warmup():
    n, cell = _years(10, 0)
    gate = _null_gate([_row("1h", "A", n, cell)])["1h"]
    assert gate["failing"] == {} and gate["worst"] == {"x": 0.0}


def test_g6_skips_not_applicable_columns():
    n, cell = _years(10, 10)
    gate = _null_gate(
        [_row("1h", "A", n, cell, cell)], columns=("x", "y"), applicable=frozenset({"y"})
    )["1h"]
    assert list(gate["failing"]) == ["y"] and "x" not in gate["worst"]


def _post(n: int, warmup: int, finite_post: int) -> tuple:
    """A column whose rows past its declared warmup hold `finite_post` finite values."""
    return (finite_post, finite_post, warmup + 1, -1.0, 1.0, 0, finite_post)


def test_g6_fails_a_40_percent_null_hmm_column_past_its_declared_warmup():
    """An HMM column declares its first refit boundary as its warmup (registry warmup_bars);
    40% NULL past it fails."""
    n, warmup = 2539, 1539
    cell = _post(n, warmup, 600)  # 1000 rows past the warmup, 600 finite
    rows = [_row("5m", s, n, cell) for s in ("A", "B")]
    gate = _null_gate(rows, columns=("hmm_regime_prob",), memory={"hmm_regime_prob": warmup})
    assert list(gate["5m"]["failing"]) == ["hmm_regime_prob"]
    assert gate["5m"]["worst"] == {"hmm_regime_prob": 0.4}


def test_g6_fails_a_path_dependent_column_null_in_a_block_inside_its_span():
    n, warmup = 2030, 30  # adx: 2000 rows past its declared warmup, a 300-row hole among them
    gate = _null_gate(
        [_row("5m", "A", n, _post(n, warmup, 1700))], columns=("adx",), memory={"adx": warmup}
    )["5m"]
    assert "adx" in gate["failing"] and gate["worst"]["adx"] == pytest.approx(0.15)
    full = _null_gate(
        [_row("5m", "A", n, _post(n, warmup, 2000))], columns=("adx",), memory={"adx": warmup}
    )["5m"]
    assert full["failing"] == {}


def test_g6_a_column_whose_warmup_exceeds_every_history_is_listed_and_fails_unless_expected():
    n, cell = _years(1, 0)  # 262 rows, warmup 300: no name has a row past it
    rows = [_row("1h", "A", n, cell)]
    gate = _null_gate(rows, memory={"x": 300}, expected={"1h": {"x": "reason"}})["1h"]
    assert gate["failing"] == {}
    assert gate["not_judged_warmup_exceeds_history"] == {"x": 300}
    unexpected = _null_gate(rows, memory={"x": 300}, expected={"1h": {}})["1h"]
    assert unexpected["failing"]["x"].startswith("not judged")
    assert unexpected["not_judged_warmup_exceeds_history"] == {"x": 300}


def test_g6_not_judged_set_on_the_real_registry_at_1d_is_exactly_the_expected_list():
    """With the live 252-bar z-score window no applicable 1d column's warmup exceeds a 24-year daily
    history (hma_slope_z, once 7,308 rows, is a daily-record column now: 276 rows); any column
    that joins fails G6 until EXPECTED_NOT_JUDGED names it with a reason."""
    registry, columns = default_registry(), feature_vectors_numeric_columns()
    config = dataclasses.replace(
        _make_cfg(momentum_zscore_window=252), hmm=HmmConfig.from_values(SMALL_HMM_APR.get)
    )
    memory = declared_memory(registry, config, columns, ("1d",))
    assert memory["1d"]["hma_slope_z"] < 24 * 252
    n = 24 * 252
    cell = (n, n, 11, -1.0, 1.0, 0, n)  # every column finite on every row
    gate = null_share_gate(
        columns,
        [_row("1d", "A", n, *([cell] * len(columns)))],
        memory=memory,
        applicable={"1d": applicable_columns(registry, columns, "1d")},
        object_columns=frozenset(),
        max_null_fraction=0.05,
        min_name_rows=252,
    )["1d"]
    assert set(gate["not_judged_warmup_exceeds_history"]) == set()
    assert set(EXPECTED_NOT_JUDGED["1d"]) == set()
    assert gate["failing"] == {}


def test_g6_object_dependent_columns_fail_only_when_entirely_null():
    n, partial = _years(10, 6)
    _, empty = _years(10, 10)
    cols = ("sr_support_dist",)
    assert (
        _null_gate([_row("1h", "A", n, partial)], columns=cols, objects=cols)["1h"]["failing"] == {}
    )
    gate = _null_gate([_row("1h", "A", n, empty)], columns=cols, objects=cols)["1h"]
    assert gate["failing"]["sr_support_dist"].startswith("entirely NULL")
    # not declared object dependent: the same 60% hole fails the share
    assert (
        "sr_support_dist"
        in _null_gate([_row("1h", "A", n, partial)], columns=cols)["1h"]["failing"]
    )


def test_the_screen_lists_its_apr_keys():
    assert "infra.corpus_rerun.max_null_fraction" in APR_KEYS
    assert "threshold.pilot_gate.warmup_gap_bars" in APR_KEYS


# ---------------------------------------------------------------------------
# G3 skips by declared kernel property, never by column name (todo 652)
# ---------------------------------------------------------------------------


def _kernel(outputs, **flags):
    base = {"zero_is_state": frozenset(), "acausal_control": False}
    return SimpleNamespace(outputs=tuple(outputs), **{**base, **flags})


def test_fill_audit_exempt_follows_the_declared_kernel_properties():
    kernels = (
        _kernel(("a_state", "a_other"), zero_is_state=frozenset({"a_state"})),
        _kernel(("a_control",), acausal_control=True),
        _kernel(("an_object", "a_plain")),
    )
    registry = SimpleNamespace(kernels=kernels, object_dependent_outputs=lambda: ("an_object",))
    # an object-dependent column is still audited: a 0.0 can stand in for an absent object
    assert fill_audit_exempt(registry) == {"a_state", "a_control"}
    bare = SimpleNamespace(
        kernels=(_kernel(("a_state", "a_control")),), object_dependent_outputs=lambda: ()
    )
    assert fill_audit_exempt(bare) == frozenset()


def test_fill_audit_exempt_on_the_real_registry():
    from src.intelligence.features.contract.registry import default_registry

    exempt = fill_audit_exempt(default_registry())
    assert {"opex_flag", "canary_acausal_placebo", "body_ratio"} <= exempt
    assert {"swing_pattern", "bars_since_last_sweep"} <= exempt  # checked genuine states
    assert {"struct_accel_bias", "reclaim_velocity"} <= exempt  # genuine 0.0 after todos 659, 660
    # every HMM numeric column is NaN on an unwritten segment (its none mask), so a 0.0 there is
    # measured: churn 0 when no label changed, entropy 0 or a probability of 0 or 1 when the fitted
    # model separates cleanly (todo 652 R2, R6)
    assert {
        "hmm_churn",
        "hmm_vol_churn",
        "hmm_vol_entropy",
        "hmm_vol_prob_turbulent",
        "bars_since_extreme_move_fast",
        "vol_body_product",
    } <= exempt


# ---------------------------------------------------------------------------
# The context clock: an input that does not exist yet is not a warmup gap or a null (todo 652)
# ---------------------------------------------------------------------------


def test_the_context_clock_moves_a_late_first_row_inside_the_warmup():
    rows = [_row("1d", "A", 1200, LIVE, LATE)]
    assert _screen(rows)[0]["1d"]["G2"] != {}
    memory = {"1d": dict.fromkeys(("live", "x"), 10)}
    base = {
        "columns": ("live", "x"),
        "memory": memory,
        "applicable": {"1d": frozenset(("live", "x"))},
        "fill_exempt": frozenset(),
        "min_rows": 1000,
        "min_name_rows": 252,
        "warmup_gap_max": 5,
        "zero_share_max": 0.25,
    }
    # the input begins 298 rows in: LATE (first finite at index 300) is then 2 rows after it
    report, _ = screen_rows(rows=rows, clock={("1d", "A"): {"x": 298}}, **base)
    assert report["1d"]["G2"] == {}
    # another name that is NaN well after the clock still fails
    late_again = (1100, 1100, 700, -1.0, 1.0, 5, 800)
    rows = [_row("1d", "A", 1200, LIVE, LATE), _row("1d", "B", 1200, LIVE, late_again)]
    clock = {("1d", "A"): {"x": 298}, ("1d", "B"): {"x": 0}}
    report, _ = screen_rows(rows=rows, clock=clock, **base)
    assert report["1d"]["G2"]["x"]["examples"] == ["B"]


def test_the_context_clock_counts_only_rows_after_the_input_begins_in_g6():
    n = 10 + 252 * 10
    # 901 rows of a 2,530-row name are before the input; every later row is finite
    cell = (n, (n, n - 901, 902, -1.0, 1.0, 0, n - 901))
    rows = [("1d", "A", cell[0], *cell[1])]
    memory = {"1d": {"x": 10}}
    kw = {
        "memory": memory,
        "applicable": {"1d": frozenset({"x"})},
        "object_columns": frozenset(),
        "max_null_fraction": 0.05,
        "min_name_rows": 252,
    }
    assert null_share_gate(("x",), rows, **kw)["1d"]["failing"] != {}
    clocked = null_share_gate(("x",), rows, clock={("1d", "A"): {"x": 901}}, **kw)
    assert clocked["1d"]["failing"] == {}


def test_the_clock_query_reads_the_first_finite_date_from_the_screened_rows():
    text = _clock_query(("vix_z",), sql.SQL(" WHERE symbol = ANY(%s)")).as_string(None)
    assert "AS NOT MATERIALIZED" in text
    assert "min(bar_ts) FILTER (WHERE \"vix_z\" > '-Infinity' AND \"vix_z\" < 'Infinity')" in text
    assert 'count(*) FILTER (WHERE f.bar_ts < avail."first_vix_z")' in text
    assert "WHERE symbol = ANY(%s)" in text


def test_only_the_symbol_independent_record_columns_get_a_clock():
    assert context_columns(("vix_z", "equity_beta_z", "rsi", "hyg_lqd_ret_z")) == (
        "vix_z",
        "hyg_lqd_ret_z",
    )


def test_a_name_without_dividend_coverage_is_not_judged_on_the_dividend_column():
    rows = [_row("1d", "A", 1200, LIVE, DEAD), _row("1d", "B", 1200, LIVE, DEAD)]
    clock = uncovered_dividend_clock(rows, covered={"A"})
    assert clock == {("1d", "B"): {"dividend_yield": 1200}}
    base = {
        "columns": ("live", "dividend_yield"),
        "memory": {"1d": {"live": 10, "dividend_yield": 0}},
        "applicable": {"1d": frozenset(("live", "dividend_yield"))},
        "fill_exempt": frozenset(),
        "min_rows": 1000,
        "min_name_rows": 252,
        "warmup_gap_max": 5,
        "zero_share_max": 0.25,
    }
    # B is unjudged on the column; A is covered and never paid (constant 0.0): a known zero, not
    # a dead column (ledger 2026-11-25a)
    report, _ = screen_rows(rows=rows, clock=clock, **base)
    assert report["1d"]["G1"] == {} and report["1d"]["dead"] == {}
    # a covered constant that is not zero is still dead
    nonzero = (1100, 1100, 11, 2.0, 2.0, 0, 1090)
    report, _ = screen_rows(rows=[_row("1d", "A", 1200, LIVE, nonzero)], clock={}, **base)
    assert report["1d"]["G1"]["dividend_yield"]["examples"] == ["A"]


def _days(n):
    from datetime import date, timedelta

    return [date(2020, 1, 1) + timedelta(days=i) for i in range(n)]


def test_todo_692_the_dividend_clock_and_unknown_rows_come_from_the_factorys_rule():
    from src.intelligence.features.kernels.dividend import CoverageSource

    d = _days(20)
    whole = CoverageSource((d[0], d[-1]), {})
    assert dividend_window_state(d, [whole], 3) == (2, 0)  # the first full window
    # a gap inside the first window moves the clock past every window that holds it
    early = CoverageSource((d[0], d[-1]), {}, gaps=((d[1], d[1]),))
    assert dividend_window_state(d, [early], 3) == (4, 0)
    # a later gap and a late-declared event: each leaves three unknown rows past the clock
    later = CoverageSource(
        (d[0], d[-1]), {d[15]: 0.0}, gaps=((d[10], d[10]),), unknowable=frozenset({d[15]})
    )
    assert dividend_window_state(d, [later], 3) == (2, 6)
    assert dividend_window_state(d, [], 3) == (20, 0)  # no source: no known window
    # unknown rows before the declared warmup are left out by the warmup, not counted again
    assert dividend_window_state(d, [later], 3, floor=12) == (2, 4)  # rows 12 and 15 to 17


def test_todo_692_a_gap_inside_the_first_window_does_not_flag_g2():
    from src.intelligence.features.kernels.dividend import CoverageSource

    n = 1200
    d = _days(n)
    first, after = dividend_window_state(
        d, [CoverageSource((d[0], d[-1]), {}, gaps=((d[5], d[5]),))], 252
    )
    assert (first, after) == (5 + 252, 0)
    # the stored yield's first finite row is the clock's row (1-based row number first + 1)
    rows = [_row("1d", "N", n, LIVE, (n, n - first, first + 1, 0.0, 0.1, 5, n - first))]
    kw = {"columns": ("live", "dividend_yield"), "memory": {"live": 10, "dividend_yield": 251}}
    assert _screen(rows, clock={("1d", "N"): {"dividend_yield": first}}, **kw)[0]["1d"]["G2"] == {}
    assert list(_screen(rows, **kw)[0]["1d"]["G2"]) == ["dividend_yield"]  # coverage start only


def test_todo_692_g6_leaves_out_declared_unknown_rows_but_not_a_compute_nan_or_a_fill():
    n, first, unknown = 1200, 252, 300
    known = n - first - unknown

    def gate(finite_post):
        cell = (n, (n, finite_post, first + 1, 0.0, 0.1, 0, finite_post))
        return null_share_gate(
            ("dividend_yield",),
            [("1d", "A", cell[0], *cell[1])],
            memory={"1d": {"dividend_yield": 251}},
            applicable={"1d": frozenset({"dividend_yield"})},
            object_columns=frozenset(),
            max_null_fraction=0.05,
            min_name_rows=252,
            clock={("1d", "A"): {"dividend_yield": first}},
            declared_unknown={("1d", "A"): {"dividend_yield": unknown}},
        )["1d"]["failing"]

    assert gate(known) == {}  # NaN exactly where the input is declared unknown
    # a real compute NaN on 100 rows whose window is fully known still fails
    assert "null share" in gate(known - 100)["dividend_yield"]
    # a value on rows whose input is unknown is a fill
    assert "declared unknown" in gate(known + 50)["dividend_yield"]


def test_todo_692_one_names_fill_cannot_hide_another_names_nan():
    """A holds a value on 50 rows declared unknown (a fill) and B misses 50 known rows (a
    compute NaN): pooled, the counts cancel; judged per name, A fails."""
    n, first, unknown = 1200, 252, 300
    known = n - first - unknown

    def cell(symbol, finite_post):
        return ("1d", symbol, n, n, finite_post, first + 1, 0.0, 0.1, 0, finite_post)

    failing = null_share_gate(
        ("dividend_yield",),
        [cell("A", known + 50), cell("B", known - 50)],
        memory={"1d": {"dividend_yield": 251}},
        applicable={"1d": frozenset({"dividend_yield"})},
        object_columns=frozenset(),
        max_null_fraction=0.05,
        min_name_rows=252,
        clock={("1d", s): {"dividend_yield": first} for s in ("A", "B")},
        declared_unknown={("1d", s): {"dividend_yield": unknown} for s in ("A", "B")},
    )["1d"]["failing"]
    assert "on 1 names" in failing["dividend_yield"] and "'A'" in failing["dividend_yield"]


def test_a_derived_column_inherits_its_source_columns_clock():
    clock = {("1d", "A"): {"vix_z": 19}, ("1d", "B"): {"hyg_lqd_ret_z": 4}}
    inherit_clocks(clock)
    assert clock[("1d", "A")] == {"vix_z": 19, "vix_reversion_product": 19}
    assert clock[("1d", "B")] == {"hyg_lqd_ret_z": 4}
    columns = ("live", "vix_reversion_product")
    rows = [_row("1d", "A", 1200, LIVE, (1100, 1100, 20, -1.0, 1.0, 5, 1090))]
    memory = {"live": 10, "vix_reversion_product": 5}
    assert _screen(rows, columns=columns, memory=memory)[0]["1d"]["G2"] != {}
    assert _screen(rows, columns=columns, memory=memory, clock=clock)[0]["1d"]["G2"] == {}


def test_a_constant_column_fails_g1_only_when_dead_on_every_judged_name():
    """Ledger 2026-11-25a: a one-name constant is disclosed with the name, never gated."""
    rows = [_row("1d", "A", 1200, LIVE, LIVE), _row("1d", "B", 1200, LIVE, DEAD)]
    report, _ = _screen(rows)
    assert report["1d"]["G1"] == {} and report["1d"]["dead"] == {}
    assert report["1d"]["constant_disclosed"] == {"x": {"n_names": 1, "examples": ["B"]}}
    assert report["1d"]["partial"] == {"x": {"constant": 1}}
    # all-NULL on one name is still a per-name G1 failure
    rows = [_row("1d", "A", 1200, LIVE, LIVE), _row("1d", "B", 1200, LIVE, EMPTY)]
    assert _screen(rows)[0]["1d"]["G1"]["x"]["examples"] == ["B"]
    # constant on every judged name: G1 fails each, nothing is disclosed
    rows = [_row("1d", "A", 1200, LIVE, DEAD), _row("1d", "B", 1200, LIVE, DEAD)]
    report, _ = _screen(rows)
    assert report["1d"]["G1"]["x"]["n_names"] == 2 and report["1d"]["constant_disclosed"] == {}


def test_g2_does_not_judge_an_object_dependent_column_but_g1_still_does():
    rows = [_row("1d", "A", 1200, LIVE, LATE)]
    assert _screen(rows)[0]["1d"]["G2"] != {}
    report, _ = _screen(rows, object_columns=frozenset({"x"}))
    assert report["1d"]["G2"] == {}
    # NULL on a name whose object never formed: disclosed while another name holds it, failed when
    # no judged name does
    one_null = [_row("1d", "A", 1200, LIVE, LIVE), _row("1d", "B", 1200, LIVE, EMPTY)]
    report, _ = _screen(one_null, object_columns=frozenset({"x"}))
    assert report["1d"]["G1"] == {}
    assert report["1d"]["constant_disclosed"]["x"]["examples"] == ["B"]
    all_null = [_row("1d", "A", 1200, LIVE, EMPTY), _row("1d", "B", 1200, LIVE, EMPTY)]
    report, _ = _screen(all_null, object_columns=frozenset({"x"}))
    assert report["1d"]["G1"]["x"]["n_names"] == 2


def test_judged_shortfall_names_each_timeframe_below_the_minimum():
    report = {"1d": {"n_names_judged": 64}, "1h": {"n_names_judged": 65}}
    assert judged_shortfall(report, 65) == {"1d": 64}
    assert judged_shortfall(report, 0) == {}  # the default floor never refuses


def test_g6_reports_the_present_share_and_the_names_with_none_for_object_columns():
    """Ledger 2026-11-24d: informational share of rows past warmup on which an object column
    holds a finite value, with the names that hold none; never a failure by itself."""
    full = (1100, 1100, 11, -1.0, 1.0, 5, 1000)
    none = (1100, 0, None, None, None, 0, 0)
    rows = [_row("1d", "A", 1100, full), _row("1d", "B", 1100, none)]
    gate = null_share_gate(
        ("x",),
        rows,
        memory={"1d": {"x": 100}},
        applicable={"1d": frozenset({"x"})},
        object_columns=frozenset({"x"}),
        max_null_fraction=0.05,
        min_name_rows=252,
    )["1d"]
    assert gate["object_present"] == {
        "x": {"names": 2, "names_none_present": 1, "rows": 2000, "present_share": 0.5}
    }
    assert gate["failing"] == {}


def test_a_zero_is_state_column_that_is_exactly_zero_on_every_name_still_fails_g1():
    """zero_is_state skips G3 only; a broken fit that writes 0.0 on every row of every name is a
    constant column, dead on every judged name, so G1 names it (todo 652 R6 review)."""
    rows = [_row("1d", "A", 1200, LIVE, DEAD), _row("1d", "B", 1200, LIVE, DEAD)]
    report, _ = _screen(rows, fill_exempt=frozenset({"x"}), object_columns=frozenset({"x"}))
    assert report["1d"]["G3"] == {}
    assert report["1d"]["G1"]["x"]["n_names"] == 2


def test_clock_inherits_is_needed_only_while_the_derived_columns_reach_is_shorter():
    """CLOCK_INHERITS stands in for todo 674's reach. vix_reversion_product reads vix_z, whose
    first row is its realized-vol window plus its z-score window less one; once the registry
    declares the product at or past that row, this fails and the entry is deleted."""
    registry = default_registry()
    config = _make_cfg()
    source_first_row = config.cross_asset_rv_window + config.vix_zscore_window - 1
    for derived, source in CLOCK_INHERITS.items():
        assert source == "vix_z"
        assert stored_first_row(registry, derived, config, "1d") < source_first_row, (
            f"{derived} now declares its reach past {source}'s first row: delete CLOCK_INHERITS "
            "and inherit_clocks (todo 674 landed)"
        )


# ---------------------------------------------------------------------------
# Ruled cells: a ledger ruling discloses a named failing cell instead of failing it (2026-11-27c)
# ---------------------------------------------------------------------------

_RULE = Ruling("reason", "2026-11-27c")


def test_a_ruled_cell_is_reported_under_ruled_and_an_unruled_one_still_fails():
    rows = [_row("1d", "A", 1200, LIVE, ZEROY), _row("1d", "B", 1200, LIVE, ZEROY)]
    report, _ = _screen(rows, rulings={"1d": {("G3", "x", "A"): _RULE}})
    entry = report["1d"]
    assert entry["G3"] == {"x": {"n_names": 1, "examples": ["B"]}}
    assert entry["ruled"] == {
        "G3": {
            "x": {"n_names": 1, "examples": ["A"], "reasons": ["reason"], "ledger": ["2026-11-27c"]}
        }
    }
    assert gate_failures(report) == {"G1": 0, "G2": 0, "G3": 1} and entry["ruled_stale"] == []


def test_a_ruling_on_another_gate_or_tf_does_not_rule_the_cell():
    rows = [_row("1d", "A", 1200, LIVE, ZEROY)]
    for rulings in ({"1d": {("G2", "x", "A"): _RULE}}, {"1h": {("G3", "x", "A"): _RULE}}):
        report, _ = _screen(rows, rulings=rulings)
        assert gate_failures(report)["G3"] == 1 and report["1d"]["ruled"] == {}


def test_an_any_name_ruling_rules_every_name_and_a_ruling_matching_nothing_is_stale():
    rows = [_row("1d", "A", 1200, LIVE, ZEROY), _row("1d", "B", 1200, LIVE, ZEROY)]
    rulings = {
        "1d": {
            ("G3", "x", ANY_NAME): _RULE,
            ("G1", "live", "A"): _RULE,
            ("G1", "live", "NOT_SCREENED"): _RULE,  # outside this screen: not stale
        }
    }
    report, _ = _screen(rows, rulings=rulings)
    assert report["1d"]["G3"] == {} and report["1d"]["ruled"]["G3"]["x"]["n_names"] == 2
    assert report["1d"]["ruled_stale"] == ["G1/live/A"]
    assert gate_failures(report) == {"G1": 0, "G2": 0, "G3": 0}


def test_a_g1_all_null_cell_can_be_ruled():
    rows = [_row("1d", "A", 1200, LIVE, LIVE), _row("1d", "SPY", 1200, LIVE, EMPTY)]
    assert _screen(rows)[0]["1d"]["G1"]["x"]["examples"] == ["SPY"]
    report, _ = _screen(rows, rulings={"1d": {("G1", "x", "SPY"): _RULE}})
    assert report["1d"]["G1"] == {} and report["1d"]["ruled"]["G1"]["x"]["examples"] == ["SPY"]


def test_every_ruling_is_still_needed_and_names_a_recorded_ledger_entry():
    """A ruling stands in for a declaration that lands at a re-pin. Once the registry declares it
    (G3: zero_is_state or an acausal control; G1 and G2: object dependent), delete the ruling."""
    registry = default_registry()
    columns = set(feature_vectors_numeric_columns())
    objects = object_dependent(registry)
    covered = {"G1": objects, "G2": objects, "G3": fill_audit_exempt(registry)}
    ledger = Path(__file__).resolve().parents[2] / "docs/plans/methodology-change-ledger.md"
    headings = [line for line in ledger.read_text().splitlines() if line.startswith("## ")]
    for tf, by_key in RULED_DISCLOSED.items():
        for (gate, column, symbol), ruling in by_key.items():
            assert column in columns, (tf, gate, column)
            assert (
                column not in covered[gate]
            ), f"{gate}/{column} is declared now: delete its ruling"
            assert symbol != ANY_NAME or gate == "G3", (gate, column)
            assert any(h.startswith(f"## {ruling.ledger}:") for h in headings), ruling.ledger


def test_the_real_registrys_dividend_declaration_passes_the_screen_guard():
    """The pilot of run 3b16402a died here: the registry declares dividend_yield from bar
    window - 1 (251), the rebuild stores rows from bar `momentum_zscore_window` (252), so the
    declared warmup is 0 stored rows. The guard compared that 0 with the window in bars."""
    # the live APR values (feature.momentum.zscore_window and feature.dividend_yield.window)
    config = dataclasses.replace(_make_cfg(), momentum_zscore_window=252, dividend_yield_window=252)
    registry = default_registry()
    memory = declared_memory(registry, config, ("dividend_yield",), ["1d"])
    floor = memory["1d"]["dividend_yield"]
    assert floor == 0 < config.dividend_yield_window - 1  # the units the old guard confused
    check_dividend_floor(floor, config.dividend_yield_window, config)  # must not raise


def test_the_dividend_guard_still_refuses_a_first_stored_bar_short_of_the_window():
    config = SimpleNamespace(momentum_zscore_window=100)
    check_dividend_floor(151, 252, config)  # 251 bars behind the first stored row: enough
    with pytest.raises(SystemExit, match="first stored bar 150 < window - 1"):
        check_dividend_floor(50, 252, config)


def test_the_dividend_clock_sees_the_bars_before_the_first_stored_row():
    from src.intelligence.features.kernels.dividend import CoverageSource

    d = _days(300)
    pre, stored = d[:251], d[251:]  # stored row 0 is bar 251: its window of 252 is whole
    whole = CoverageSource((d[0], d[-1]), {})
    assert dividend_window_state(stored, [whole], 252) == (49, 0)  # stored rows only: no window yet
    assert dividend_window_state(stored, [whole], 252, pre_dates=pre) == (0, 0)
    # a gap in the pre-stored bars delays the clock exactly as it does in the factory
    gap = CoverageSource((d[0], d[-1]), {}, gaps=((d[10], d[10]),))
    assert dividend_window_state(stored, [gap], 252, pre_dates=pre) == (10 + 1, 0)
    # an unknown date past the clock is declared unknown for the 252 rows whose window holds it
    late = CoverageSource((d[0], d[-1]), {}, gaps=((d[270], d[270]),))
    assert dividend_window_state(stored, [late], 252, pre_dates=pre) == (0, 30)
    # without pre_dates the old behavior holds (the existing 692 cases)
    assert dividend_window_state(d, [whole], 3) == (2, 0)


def _business_days(n, start=None):
    from datetime import date, timedelta

    out, d = [], start or date(2020, 1, 3)  # a Friday
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_a_late_event_between_bar_0_and_bar_1_is_seen_when_the_pre_bars_include_bar_0():
    """reconciled_amounts moves an ex-date without a bar to the next bar and ignores one before
    its first date. The factory's series starts at bar 0, so a late event dated between bar 0 (a
    Friday) and bar 1 (the Monday) makes bar 1 unknown there; the screen must read bar 0 too."""
    from datetime import timedelta

    from src.intelligence.features.kernels.dividend import CoverageSource

    d = _business_days(320)
    saturday = d[0] + timedelta(days=1)
    source = CoverageSource((d[0], d[-1]), {saturday: 0.1}, unknowable=frozenset({saturday}))
    stored = d[252:]  # stored row 0 is bar 252 (momentum_zscore_window)
    # the factory's view: bar 1 unknown, so the first whole window ends at bar 253 = stored row 1
    assert dividend_window_state(stored, [source], 252, pre_dates=d[:252]) == (1, 0)
    # one bar short of the window (bar 0 dropped): the event is before the first date, ignored
    assert dividend_window_state(stored, [source], 252, pre_dates=d[1:252]) == (0, 0)


class _Cursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class _StreamCursor:
    def __init__(self, rows):
        self.rows, self.itersize = rows, 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, query, params=()):
        self.query = query

    def __iter__(self):
        return iter(self.rows)


class _FakeConn:
    """Answers the reads of dividend_window_states by their SQL, recording each."""

    def __init__(self, bars, stored, spans):
        self.bars, self.stored, self.spans, self.calls = bars, stored, spans, []

    def execute(self, query, params=(), prepare=False):
        self.calls.append((str(query), params))
        if "dividend_event_coverage_gap" in query:
            return _Cursor([])
        if "dividend_event_coverage" in query:
            return _Cursor(self.spans)
        if "dividend_events" in query:
            return _Cursor([])
        if "market_data_ohlcv_tradeable" in query:
            symbol, before, limit = params
            rows = [(b,) for b in self.bars if b < before]
            return _Cursor(rows[::-1][:limit])  # newest first, as the SQL orders
        raise AssertionError(query)

    def cursor(self, name=None):
        return _StreamCursor(self.stored)


def test_bars_before_reads_n_bars_before_the_timestamp_oldest_first():
    bars = _days(10)
    conn = _FakeConn(bars, [], [])
    assert _bars_before(conn, "N", bars[6], 3) == bars[3:6]
    query, params = conn.calls[0]
    assert "market_data_ohlcv_tradeable" in query and "timeframe = '1d'" in query
    assert params == ("N", bars[6], 3)


def test_dividend_window_states_reads_window_bars_before_the_first_stored_row():
    window = 5
    bars = _days(40)
    stored_bars = bars[10:]  # the table holds bar 10 on
    stored = [("N", b, b) for b in stored_bars]
    conn = _FakeConn(bars, stored, [("N", "yahoo", bars[0], bars[-1])])
    states = dividend_window_states(conn, ["N"], window, 0)
    pre = [c for c in conn.calls if "market_data_ohlcv_tradeable" in c[0]]
    assert len(pre) == 1 and pre[0][1] == ("N", stored_bars[0], window)  # the first stored bar
    assert states == {("1d", "N"): (0, 0)}  # the window is whole at stored row 0


def test_a_ruling_names_a_basket_role_not_a_ticker_and_resolves_to_its_member():
    """Todo 475: the self-regression rulings follow the ITR basket, not a hardcoded SPY and TLT."""
    basket = MacroBasket("AAA", "BBB", "C", "D", "E", "F")
    resolved = resolve_roles(RULED_DISCLOSED, basket)
    assert {s for by_key in resolved.values() for _, _, s in by_key} >= {"AAA", "BBB"}
    for by_key in resolved.values():
        assert not any(s.startswith(ROLE_PREFIX) for _, _, s in by_key)
    assert {s for _, _, s in resolved["1d"] if s in ("SPY", "TLT")} == set()
    assert any(s.startswith(ROLE_PREFIX) for _, _, s in RULED_DISCLOSED["1d"])


def test_the_seeded_basket_resolves_the_rulings_to_the_pre_475_symbols():
    """The equivalence that protects the gate: SPY and TLT as equity and long_rate give the keys
    the hardcoded rulings had (a role typo on a column would move one of these)."""
    basket = MacroBasket("SPY", "TLT", "SHY", "TIP", "HYG", "LQD")
    keys = set(resolve_roles(RULED_DISCLOSED, basket)["1d"])
    assert ("G1", "rate_beta_z", "TLT") in keys
    assert ("G1", "equity_beta_z", "SPY") in keys
    assert ("G1", "rate_beta_z", "SPY") not in keys
    assert ("G1", "equity_beta_z", "TLT") not in keys


# The daily record clock: intraday rows repeat a daily record whose warmup is in daily rows (todo 652)
def test_daily_record_columns_are_the_daily_aligned_reads_without_the_context_columns():
    daily = daily_record_columns(default_registry(), feature_vectors_numeric_columns())
    assert {"equity_beta_z", "market_residual_z", "hurst", "max_drawdown", "dividend_yield"} <= set(
        daily
    )
    assert not {"vix_z", "hyg_lqd_ret_z", "momentum_z_fast"} & set(daily)


def test_daily_record_inherits_reads_the_products_from_the_registry():
    inherits = daily_record_inherits(default_registry(), feature_vectors_numeric_columns())
    # pinned: a new column computed from a daily record column is looked at before it inherits
    assert inherits == {
        "momentum_trend_product": ("adx", "hurst"),
        "reversion_hurst_product": ("adx", "hurst"),
    }


def test_derived_columns_take_the_latest_source_clock_on_intraday_only():
    inherits = daily_record_inherits(default_registry(), feature_vectors_numeric_columns())
    clock = {
        ("5m", "A"): {"adx": 400, "hurst": 500, "momentum_trend_product": 30},
        ("1d", "A"): {"adx": 400, "hurst": 500},
    }
    inherit_clocks(clock, inherits)
    assert clock[("5m", "A")]["momentum_trend_product"] == 500
    assert clock[("5m", "A")]["reversion_hurst_product"] == 500
    assert clock[("1d", "A")] == {"adx": 400, "hurst": 500}


# The counting SQL itself, on constant rows: a CTE named feature_vectors shadows the table, so
# nothing is read from or written to it.
@pytest.mark.requires_db
def test_the_daily_record_clock_counts_through_the_declared_1d_position():
    day = datetime(2024, 1, 1, tzinfo=UTC)
    rows = [("1d", s, day + timedelta(days=i)) for s, n in (("A", 20), ("B", 5)) for i in range(n)]
    # two 5m rows per 1d date
    rows += [
        ("5m", s, day + timedelta(days=i, hours=h))
        for s in ("A", "B")
        for i in range(20)
        for h in (15, 16)
    ]
    # hurst: warmup 3 + gap 2, row 6, 12 intraday rows through it. dividend_yield: coverage clock
    # 10 is later than warmup 3, row 13. B has 5 1d rows, fewer than either position.
    query = _daily_record_clock_query(
        {"hurst": 3, "dividend_yield": 3}, 2, sql.SQL(""), by_symbol=False
    )

    def value(tf, ts):  # a late 1d fill: the stored values start at 1d row 19, past both positions
        return 1.0 if tf == "1d" and ts >= day + timedelta(days=18) else None

    wrapped = sql.SQL(
        "WITH feature_vectors(tf, symbol, bar_ts, hurst, dividend_yield) AS (VALUES {}) "
        "SELECT * FROM ({}) q ORDER BY 2"
    ).format(
        sql.SQL(", ").join(
            sql.SQL("({}, {}, {}::timestamptz, {}::real, {}::real)").format(
                *map(sql.Literal, (tf, s, ts.isoformat(), value(tf, ts), value(tf, ts)))
            )
            for tf, s, ts in rows
        ),
        query,
    )
    try:
        conn = psycopg.connect(_LIVE_DB_DSN, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("no live database")
    with conn:
        got = conn.execute(wrapped, [["A"], [10]]).fetchall()
    assert got == [("5m", "A", 12, 26), ("5m", "B", 0, 0)]


class _ScreenConn:
    """The statements `main` sends, answered for one covered name "A" with 2,000 5m rows."""

    THROUGH = {"adx": 400, "hurst": 500}

    def __init__(self):
        self.position_params = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def commit(self):
        pass

    def execute(self, query, params=None):
        text = query if isinstance(query, str) else query.as_string(None)
        if "row_number() OVER (PARTITION BY symbol ORDER BY bar_ts)" in text and "avail" in text:
            self.position_params = params
            daily = daily_record_columns(default_registry(), feature_vectors_numeric_columns())
            return [("5m", "A", *(self.THROUGH.get(c, 0) for c in daily))]
        if "PARTITION BY symbol, tf" in text:
            n_columns = text.count('count(*) FILTER (WHERE "') // 3
            return [("5m", "A", 2000, *([0] * 7 * n_columns))]
        if "dividend_event_coverage" in text:
            return [("A",)]
        if "avail" in text:  # the context clock
            columns = context_columns(feature_vectors_numeric_columns())
            return [("5m", "A", *([0] * len(columns)))]
        return []


def test_a_5m_only_screen_takes_the_daily_record_clock_from_the_1d_declarations(
    monkeypatch, tmp_path
):
    conn = _ScreenConn()
    config = dataclasses.replace(_make_cfg(), hmm=HmmConfig.from_values(SMALL_HMM_APR.get))
    apr = {
        "threshold.pilot_gate.warmup_gap_bars": 5,
        "threshold.pilot_gate.zero_share_max": 0.25,
    }
    for name, value in {
        "psycopg": SimpleNamespace(connect=lambda *a, **k: conn),
        "get_settings": lambda: SimpleNamespace(database_url=""),
        "load_config_service_sync": lambda c: SimpleNamespace(get_sync=apr.get),
        "read_macro_basket": lambda *a: MacroBasket(**{r: r for r in MacroBasket._fields}),
        "build_feature_factory_config": lambda cfg: config,
        "dividend_window_states": lambda *a: {("1d", "A"): (40, 7)},
        "REPORT_DIR": tmp_path,
    }.items():
        monkeypatch.setattr(screen_module, name, value)

    screen_module.main(["--tf", "5m", "--min-rows", "1"])

    assert conn.position_params[:2] == [["A"], [40]]
    report = json.loads(next(tmp_path.glob("*.json")).read_text())
    clock = report["context_clock"]["5m/A"]
    assert (clock["adx"], clock["hurst"]) == (400, 500)
    assert clock["momentum_trend_product"] == clock["reversion_hurst_product"] == 500
    assert clock.get("dividend_yield", 0) == 0  # the 1d coverage clock is not a 5m row count


def test_raise_clock_keeps_the_later_clock():
    clock = {("5m", "A"): {"dividend_yield": 900}}
    raise_clock(clock, ("5m", "A"), {"dividend_yield": 500, "hurst": 300})
    raise_clock(clock, ("5m", "B"), {"hurst": 0})
    assert clock == {("5m", "A"): {"dividend_yield": 900, "hurst": 300}, ("5m", "B"): {"hurst": 0}}


def test_the_volume_floor_rulings_cover_each_name_and_column_the_1215_screen_failed():
    """Run 9e302e3b's 2026-12-15 screen: 124 G2 pairs, 21 names, 13 volume columns."""
    pairs = {
        (c, s)
        for (g, c, s), r in RULED_DISCLOSED["1d"].items()
        if g == "G2" and r.reason.startswith("back-adjusted volume is 1")
    }
    assert len(pairs) == 124 + 3  # the 124 failing pairs plus GNLN's three already ruled
    assert len({s for _, s in pairs}) == 21
    assert ("volume_z", "WHLR") in pairs and ("vol_std_z", "GNLN") in pairs
