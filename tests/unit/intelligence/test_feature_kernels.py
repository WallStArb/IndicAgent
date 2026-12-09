"""Registered feature kernels: column ownership, the NaN contract of the series helpers and the
causality probe (186-12, D-25, D-26).

(a) every registered feature column is owned by a kernel or listed as unowned;
(b) the regime kernels are probed on their own short series and covered by test_regime_kernel.py;
(c) the causality probe and memory check pass every kernel under two configs.
"""

from __future__ import annotations

import inspect
import math
from bisect import bisect_right
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from src.intelligence.features.contract.causality_probe import (
    causality_probe,
    memory_check,
    probe_registry,
)
from src.intelligence.features.contract.derived_inputs import with_derived_inputs
from src.intelligence.features.contract.registry import (
    KERNEL_ONLY_COLUMNS,
    KernelRegistry,
    compute_kernels,
    default_registry,
)
from src.intelligence.features.feature_vector_persistence import (
    REGIME_VOLATILITY_WRITER_OWNED_COLUMN_NAMES,
    REGIME_WRITER_OWNED_COLUMN_NAMES,
)
from src.intelligence.features.kernels.macro import MACRO_ROLES, close_external
from tests.unit.intelligence import kernel_parity_reference as ref
from tests.unit.intelligence.daily_grid_fixtures import (
    daily_grid_inputs,
    daily_grid_kernels,
    intraday_kernels,
)
from tests.unit.intelligence.macro_basket_fixture import (
    BETA_SYMBOLS,
    CROSS_ASSET_SYMBOLS,
    basket_constants,
)
from tests.unit.intelligence.regime_kernel_fixtures import (
    REGIME_PROBE_ROWS,
    regime_kernels,
    regime_probe_case,
)
from tests.unit.intelligence.scalar_oracles import aroon_osc, cci

MANIFEST = ref.load_manifest()
PROBE_ROWS = np.array([700, 1200, 1800, 2400, 2999])
PROBE_BARS = 3000
PROBE_DAILY_ROWS = 3000

# Kernels whose output depends on where the series starts (registry path_dependent).
PATH_DEPENDENT = {
    "cross_asset_daily",
    "calendar_above_wk_vwap",
    "session_vp",
    "session_levels",
    # the regime kernels: the walk-forward fits run from the series start (kernels/regime.py)
    "hmm_trend_walk_forward",
    "hmm_trend_label",
    "hmm_volatility_walk_forward",
    "hmm_volatility_label",
}
ACAUSAL_CONTROLS = {"canary_acausal_placebo"}

REGIME_COLUMNS = frozenset(
    (*REGIME_WRITER_OWNED_COLUMN_NAMES, *REGIME_VOLATILITY_WRITER_OWNED_COLUMN_NAMES)
)


def test_every_numeric_column_is_owned_by_a_kernel():
    numeric = set(MANIFEST["numeric_columns"])
    owned = set(default_registry().feature_columns())
    # The regime kernels own 16 persisted columns; the parity manifest's numeric set holds the
    # three that FeatureVector carries (the labels and the other numeric ones are not in it).
    assert REGIME_COLUMNS <= owned
    assert REGIME_COLUMNS & numeric == {"hmm_regime_prob", "hmm_entropy", "hmm_duration"}
    # KERNEL_ONLY_COLUMNS are stored in feature_vectors only; FeatureVector does not carry them.
    assert set(KERNEL_ONLY_COLUMNS) <= owned
    assert not set(KERNEL_ONLY_COLUMNS) & numeric
    legacy = owned - set(KERNEL_ONLY_COLUMNS)
    assert legacy - (REGIME_COLUMNS - numeric) == numeric


def synthetic_bars(n: int, seed: int = 42) -> dict[str, np.ndarray]:
    """Same generator order as the parity fixture's synthetic case, for any length."""
    rng = np.random.default_rng(seed)
    closes = np.cumprod(1.0 + rng.normal(0, 0.005, n)) * 100.0
    spread = closes * rng.uniform(0.001, 0.008, n)
    highs = closes + spread
    lows = closes - spread
    opens = closes + rng.normal(0, 0.003, n) * closes
    highs = np.maximum(highs, np.maximum(opens, closes))
    lows = np.minimum(lows, np.minimum(opens, closes))
    volumes = rng.uniform(1e5, 1e7, n)
    base = ref.dt_to_ns(datetime(2023, 1, 3, 14, 30, tzinfo=UTC))
    ts = base + np.arange(n, dtype=np.int64) * 5 * 60 * 1_000_000_000
    return {
        "ts": ts,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": volumes,
        # IBKR SMART volume for the first third, consolidated after, a NULL-volume (code 0) bar
        # inside the second segment: the probe and memory checks run through a basis reset.
        "volume_basis": np.where(np.arange(n) < n // 3, 2, 1).astype(np.int64),
        "symbol": np.array(["SPY"] * n, dtype=object),
        "tf": np.array(["5m"] * n, dtype=object),
        **{
            external.name: rng.normal(0.0, 1.0, n)
            for external in default_registry().external_inputs
            if external.name.startswith("ext_")
        },
    }


def _intraday_outputs() -> list[str]:
    """Outputs of the kernels that run on the intraday row grid (not regime, not daily-grid)."""
    return [o for k in intraday_kernels(default_registry().kernels) for o in k.outputs]


# The legacy FeatureVector fields are non-nullable floats, so the retired compute_batch wrote 0.0 where the
# kernel is NaN (todo 555: amihud_illiq_z is NaN until its window is warm and after a basis
# change). The rebuild reads the kernel arrays directly and keeps the NaN (no_fill).
_LEGACY_NAN_TO_ZERO = frozenset({"amihud_illiq_z", "illiquidity_momentum_product"})
# The cache z-scores are NaN until their history holds a full window (todo 564), and so are the
# products that read them; the retired compute_batch guarded that warmup to 0.0. Exempt only the leading NaN
# run: a NaN after the first finite value is a regression the legacy guard would hide.
_LEGACY_WARMUP_NAN_TO_ZERO = frozenset(
    {
        "hma_slope_z",
        "vix_z",
        "yield_slope_z",
        "tip_tlt_ret_z",
        "hyg_lqd_ret_z",
        "sb_corr_z",
        "vix_reversion_product",
        "yield_slope_momentum_product",
        # todo 584 4c: the kernel layer NaNs cold/degenerate correlation and
        # persistence windows (D1 rule 5); the retired compute_batch guarded them to 0.0
        "abs_ret_autocorr_1",
        "ret_autocorr_1",
        "ret_autocorr_5",
        "price_vol_corr_fast",
        "price_vol_corr_slow",
        "vol_persistence",
    }
)


def test_hma_slope_z_is_nan_until_the_slope_history_fills():
    """Todo 564: the z-score needs momentum_zscore_window slopes. Before that the column is
    undefined (NaN), never a 0.0 fill. The daily-source builder (todo 44 group 3) reads the daily
    bars: one slope per date, the z-score once `momentum_zscore_window` consecutive slopes exist."""
    import dataclasses

    from src.intelligence.features.kernels.bar_statistics import (
        build_bar_statistics_series,
        hma_slope_closes,
    )

    config = dataclasses.replace(
        ref.build_config(MANIFEST["synthetic_config"]), momentum_zscore_window=5
    )
    bars = synthetic_bars(500)
    daily = [
        {
            "ts": datetime(2020, 1, 1, tzinfo=UTC) + timedelta(days=i),
            "high": float(bars["high"][i]),
            "low": float(bars["low"][i]),
            "close": float(bars["close"][i]),
        }
        for i in range(500)
    ]
    column = np.array([r.hma_slope_z for r in build_bar_statistics_series(daily, config).values()])
    first = hma_slope_closes(config) - 1
    assert np.isnan(column[:first]).all()
    assert np.isfinite(column[first:]).all()
    assert not (column == 0.0).any()


def _code_lines(func) -> str:
    return "\n".join(
        line for line in inspect.getsource(func).splitlines() if not line.lstrip().startswith("#")
    )


def test_the_path_dependent_allow_list_is_the_reviewed_eight():
    """A new kernel that declares path_dependent skips the memory check; that needs a review,
    so it has to be added to PATH_DEPENDENT here (and this count changed) by a person. Four
    feature kernels (three anchored, the macro builder) plus the
    four regime kernels (two walk-forward fits and their labels)."""
    declared = {k.name for k in default_registry().kernels if k.path_dependent}
    assert declared == PATH_DEPENDENT
    assert len(PATH_DEPENDENT) == 8


@pytest.mark.parametrize("config_key", ["synthetic_config", "real_config"])
def test_probe_registry_statuses(config_key):
    config = ref.build_config(MANIFEST[config_key])
    registry = KernelRegistry.from_kernels(
        intraday_kernels(default_registry().kernels), default_registry().external_inputs
    )
    statuses = probe_registry(registry, synthetic_bars(PROBE_BARS), config, PROBE_ROWS)
    expected = {
        kernel.name: (
            "acausal_control_detected"
            if kernel.name in ACAUSAL_CONTROLS
            else "path_dependent_skipped_memory" if kernel.name in PATH_DEPENDENT else "ok"
        )
        for kernel in registry.kernels
    }
    assert statuses == expected
    assert set(statuses) == {k.name for k in registry.kernels}  # no kernel opts out


def test_probe_registry_statuses_on_the_regime_series():
    """The regime kernels go through probe_registry on their own short series under the small HMM
    configuration, like every other kernel; none is exempt."""
    available, config = regime_probe_case()
    registry = KernelRegistry.from_kernels(
        regime_kernels(default_registry().kernels), default_registry().external_inputs
    )
    inputs = {name: available[name] for name in ("ts", "close", "volume", "tf")}
    statuses = probe_registry(registry, inputs, config, REGIME_PROBE_ROWS)
    assert statuses == dict.fromkeys(
        (k.name for k in registry.kernels), "path_dependent_skipped_memory"
    )
    assert set(statuses) == {k.name for k in default_registry().kernels if k.origin == "regime"}


def test_every_registered_kernel_is_probed_by_exactly_one_registry_probe():
    """The intraday, daily-grid and regime probes partition the registry: a kernel added to a new
    origin that none of them runs fails here rather than going unprobed."""
    kernels = default_registry().kernels
    intraday = {k.name for k in intraday_kernels(kernels)}
    daily = {k.name for k in daily_grid_kernels(kernels)}
    regime = {k.name for k in regime_kernels(kernels)}
    assert not (intraday & daily or intraday & regime or daily & regime)
    assert intraday | daily | regime == {k.name for k in kernels}


@pytest.mark.parametrize("config_key", ["synthetic_config", "real_config"])
def test_probe_registry_statuses_on_the_daily_grid(config_key):
    """The daily-grid kernels are probed on one row per date (see daily_grid_fixtures)."""
    config = ref.build_config(MANIFEST[config_key])
    registry = KernelRegistry.from_kernels(
        daily_grid_kernels(default_registry().kernels), default_registry().external_inputs
    )
    statuses = probe_registry(registry, daily_grid_inputs(PROBE_DAILY_ROWS), config, PROBE_ROWS)
    assert statuses == {
        "cross_asset_daily": "path_dependent_skipped_memory",
        "factor_beta_daily": "ok",
        "market_residual_daily": "ok",
        "distribution_daily": "ok",
        "dividend_yield_daily": "ok",
    }


@pytest.mark.parametrize("symbol", ["SPY", "TLT", "QQQ"])
def test_daily_grid_kernels_reproduce_the_builders_on_real_daily_bars(symbol):
    """Each registered daily kernel, run on the grid built from the stored real 1d bars, gives
    back exactly the dict the builder returns (SPY has no equity beta, TLT no rate beta)."""
    from src.intelligence.features.kernels.macro import (
        _BETA_OUTPUTS,
        _XA_OUTPUTS,
        beta_records,
        build_cross_asset_series,
        build_symbol_beta_series,
        cross_asset_records,
        daily_reference_grid,
    )

    npz = np.load(ref.FIXTURE_DIR / "real_inputs.npz")
    config = ref.build_config(MANIFEST["real_config"])
    names = {symbol, *CROSS_ASSET_SYMBOLS}
    if any(f"d1/{s}/ts" not in npz.files for s in names):
        pytest.skip(f"real_inputs.npz has no 1d bars for {sorted(names)}")
    d1 = {s: ref._series_bars(npz, f"d1/{s}") for s in names}
    grid = daily_reference_grid(
        {
            **{
                close_external(role): d1[sym]
                for role, sym in zip(MACRO_ROLES, CROSS_ASSET_SYMBOLS, strict=True)
            },
            "ref_sym_close": d1[symbol],
        }
    )
    n = len(grid["ts"])
    out = compute_kernels(
        default_registry(),
        {**grid, "symbol": np.array([symbol] * n, dtype=object), **basket_constants(n)},
        config,
        outputs=[*_XA_OUTPUTS, *_BETA_OUTPUTS],
    )
    dates = [ref.ns_to_dt(ns).date() for ns in grid["ts"]]
    want_cross = build_cross_asset_series(*(d1[s] for s in CROSS_ASSET_SYMBOLS), config)
    want_beta = build_symbol_beta_series(
        d1[symbol], d1["SPY"], d1["TLT"], symbol, config, *BETA_SYMBOLS
    )
    got_cross = cross_asset_records(dates, out)
    got_beta = beta_records(dates, out)
    assert want_cross and want_beta
    assert got_cross.keys() == want_cross.keys()
    for d, record in want_cross.items():
        np.testing.assert_array_equal(np.array(got_cross[d]), np.array(record), err_msg=str(d))
    # the grid carries a NaN beta z-score (undefined until its history fills, todo 564) as None,
    # and a date with neither beta as no record
    normalized = {}
    for d, record in want_beta.items():
        pair = tuple(None if v is None or math.isnan(v) else v for v in record)
        if pair != (None, None):
            normalized[d] = pair
    want_beta = normalized
    assert got_beta == want_beta


def _gap_z(config, opens_override=None, n=400):
    inputs = synthetic_bars(n)
    if opens_override is not None:
        inputs["open"] = opens_override(inputs["open"].copy())
    return compute_kernels(default_registry(), inputs, config, outputs=["gap_z"])["gap_z"]


def test_gap_z_row_ignores_the_next_bars_open():
    """RED before the fix: row 300 moved when bar 301's open changed (off-by-one alignment)."""
    config = ref.build_config(MANIFEST["synthetic_config"])

    def bump(opens):
        opens[301] *= 1.02
        return opens

    base, alt = _gap_z(config), _gap_z(config, bump)
    assert base[300] == alt[300]
    assert base[301] != alt[301]  # the bar whose open changed does read it


def test_gap_z_last_row_is_computed():
    """The old alignment left the final row at 0.0 in every batch (and in every live call)."""
    config = ref.build_config(MANIFEST["synthetic_config"])
    assert _gap_z(config)[-1] != 0.0


def _short_gap_z(n):
    from src.intelligence.features.kernels.price import _gap_z_series_full

    opens = np.array([100.0, 101.0, 103.0, 102.0])[:n]
    closes = np.array([100.5, 101.5, 102.0, 102.5])[:n]
    atr_padded = np.full(n, 2.0)
    atr_valid = np.ones(n, dtype=bool)
    return _gap_z_series_full(opens, closes, atr_padded, atr_valid, 20), opens, closes


def test_gap_z_three_bars_scores_bar_two_gap():
    """gap at bar 2 = (103 - 101.5) / 2 = 0.75; z against [0, 0.75] (mean .375, sd .375)
    is exactly +1. Rows 0-1 are NaN: no gap yet at row 0, and a single-gap window defines
    no z-score (D1 rule 5, todo 584)."""
    out, _, _ = _short_gap_z(3)
    assert np.isnan(out[:2]).all()
    assert out[2] == pytest.approx(1.0)


def test_gap_z_four_bars_scores_each_gap_against_its_trailing_window():
    out, opens, closes = _short_gap_z(4)
    g = [(opens[2] - closes[1]) / 2.0, (opens[3] - closes[2]) / 2.0]  # 0.75, 0.0
    series = np.array([0.0, g[0], g[1]])
    expected_bar3 = (series[2] - series[:3].mean()) / series[:3].std()
    assert np.isnan(out[:2]).all()  # the rule-5 warmup (see the three-bar test)
    assert out[2] == pytest.approx(1.0)
    assert out[3] == pytest.approx(expected_bar3)


# ---------------------------------------------------------------------------
# Ragged symbol starts, NaN holes and the daily as-of index (186-15 review)
# ---------------------------------------------------------------------------

RAGGED_PROBE_ROWS = np.array([150, 199, 201, 260, 330, 449, 452, 700, 1800, 2999])


@pytest.mark.parametrize("config_key", ["synthetic_config", "real_config"])
def test_daily_grid_kernels_are_causal_when_symbols_start_late_and_have_holes(config_key):
    """TIP, HYG and LQD start at rows 200, 320 and 450 and each has NaN holes, so the
    cross-asset coverage guard (a spread is NaN, the rest of the record is not) runs both ways.
    The probe rows sit on both sides of every start."""
    config = ref.build_config(MANIFEST[config_key])
    available = with_derived_inputs(daily_grid_inputs(PROBE_DAILY_ROWS, ragged=True))
    registry = KernelRegistry.from_kernels(
        daily_grid_kernels(default_registry().kernels), default_registry().external_inputs
    )
    statuses = probe_registry(registry, available, config, RAGGED_PROBE_ROWS)
    assert statuses == {
        "cross_asset_daily": "path_dependent_skipped_memory",
        "factor_beta_daily": "ok",
        "market_residual_daily": "ok",
        "distribution_daily": "ok",
        "dividend_yield_daily": "ok",
    }
    out = default_registry().by_name("cross_asset_daily").compute(available, config)
    # the guard branches were taken: the record exists from row 1 while each late spread is NaN;
    # a z-score is NaN until its history holds a full window (todo 564), then finite
    # (realized vol enters its history over a full cross_asset_rv_window of returns, D1 rule 5, so
    # the vix z-score fills rv_window + vix_zscore_window - 1 rows after the first return)
    warm = config.cross_asset_rv_window + config.vix_zscore_window - 1
    assert np.isnan(out["_xa_vix_z"][:warm]).all()
    assert np.isfinite(out["_xa_vix_z"][warm:]).all()
    assert np.isnan(out["_xa_tip_tlt_ret_z"][1:201]).all()
    assert np.isfinite(out["_xa_tip_tlt_ret_z"][1800])
    assert np.isnan(out["_xa_hyg_lqd_ret_z"][1:451]).all()
    assert np.isfinite(out["_xa_hyg_lqd_ret_z"][1800])


ASOF_TFS = ("1m", "5m", "15m", "1h", "1d")


def _asof_case(tf: str):
    """Rows on a (ts, tf) grid over ~14 sessions with a weekend and a holiday gap, and ragged
    daily records: the first 25 dates have no value (a late-starting symbol), every 7th is a NaN
    hole, and two weekdays have no record at all."""
    from datetime import date, timedelta

    from src.intelligence.features.kernels.macro import daily_close_availability

    sessions, d = [], date(2022, 6, 1)
    while len(sessions) < 60:
        if d.weekday() < 5 and d not in (date(2022, 6, 20), date(2022, 7, 4)):
            sessions.append(d)
        d += timedelta(days=1)
    dates = sessions[:40] + sessions[42:]
    values = np.arange(len(dates), dtype=np.float64) + 1.0
    values[:25] = np.nan
    values[25::7] = np.nan
    step = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1d": 1440}[tf]
    rows = []
    for day in sessions[30:44]:
        start = datetime(
            day.year,
            day.month,
            day.day,
            0 if tf == "1d" else 13,
            0 if tf == "1d" else 30,
            tzinfo=UTC,
        )
        count = 1 if tf == "1d" else 390 // step
        rows += [ref.dt_to_ns(start + timedelta(minutes=step * k)) for k in range(count)]
    return np.array(rows, dtype=np.int64), dates, values, daily_close_availability(dates)


@pytest.mark.parametrize("tf", ASOF_TFS)
def test_daily_asof_index_is_causal_and_needs_no_memory_on_a_ragged_grid(tf):
    from src.intelligence.features.contract.registry import Kernel
    from src.intelligence.features.kernels.macro import daily_asof_indices

    ts, _dates, values, available = _asof_case(tf)
    column = np.append(values, np.nan)  # the trailing default is what index -1 reads

    def compute(x, _config):
        idx = daily_asof_indices(x["ts"], tf, available)
        return {"idx": idx.astype(np.float64), "value": column[idx]}

    kernel = Kernel(
        name="daily_asof_probe",
        outputs=("idx", "value"),
        inputs=("ts",),
        memory=lambda config: 0,
        compute=compute,
    )
    rows = np.unique(np.linspace(0, len(ts) - 1, 8).astype(int))
    causality_probe(kernel, {"ts": ts}, object(), rows)
    memory_check(kernel, {"ts": ts}, object(), rows)
    duration_ns = {"1m": 0, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400}[tf] * 1_000_000_000
    # the vector form is the scalar rule row by row: the latest record closed by the bar end
    scalar = [bisect_right(available, int(t) + duration_ns) - 1 for t in ts.tolist()]
    full = daily_asof_indices(ts, tf, available)
    assert scalar == full.tolist()
    # records that become available after row t's bar end do not change rows <= t
    for t in rows:
        known = [a for a in available if a <= int(ts[t]) + duration_ns]
        np.testing.assert_array_equal(daily_asof_indices(ts[: t + 1], tf, known), full[: t + 1])


def test_group1_ratio_helpers_are_nan_where_undefined() -> None:
    """D1 rule 5 (todo 584 4b-2): the 0/0 ratio family yields NaN wherever its
    window does not define the ratio - cold, degenerate, or zero denominator -
    never a fabricated 1.0."""
    from src.intelligence.features.kernels.price import (
        _hv_ratio_series_full,
        _intraday_noise_ratio_series_full,
        _realized_var_ratio_series_full,
        _updown_ratio_series_full,
        _variance_ratio_series_full,
    )
    from src.intelligence.features.kernels.volume import (
        _vol_acceleration_series_full,
    )

    flat = np.full(12, 100.0)
    assert np.isnan(_updown_ratio_series_full(flat, 5)).all()  # no down bars anywhere
    assert math.isnan(_updown_ratio_series_full(np.array([100.0]), 5)[0])
    assert np.isnan(_realized_var_ratio_series_full(flat, 3, 8)).all()
    assert np.isnan(_variance_ratio_series_full(flat, 4, 8)).all()
    assert np.isnan(_hv_ratio_series_full(flat, 5, 5)).all()  # flat window, mean HV 0
    assert math.isnan(_hv_ratio_series_full(np.array([100.0]), 5, 5)[0])
    noise = _intraday_noise_ratio_series_full(flat, 6)  # net progress zero
    assert np.isnan(noise).all()
    assert np.isnan(_intraday_noise_ratio_series_full(np.array([1.0, 2.0]), 6)).all()  # warmup
    va = _vol_acceleration_series_full(np.array([0.0, 100.0, 0.0]))
    assert np.isnan(va[:2]).all()  # prior volume zero (or no prior bar)
    assert va[2] == 0.0  # zero CURRENT volume over a positive prior is measured


def test_group2_oscillator_helpers_are_nan_where_undefined() -> None:
    """D1 rule 5 (todo 584 4b-2 group 2): the oscillator/percentile family and
    the three lead-ruled ratios yield NaN wherever the window defines no
    statistic; genuine measurements (flat-window aroon 0.0, symmetric
    vol_asymmetry 1.0, zero-rising-flow mfi 0.0) stay."""
    from src.intelligence.features.kernels.price import (
        _aroon_windowed,
        _bar_close_pos,
        _bb_pct_b_series_full,
        _body_ratio,
        _cci_windowed,
        _efficiency_ratio_series_full,
        _lower_wick_ratio,
        _price_percentile_series_full,
        _stoch_k_series_full,
        _upper_wick_ratio,
        _vol_asymmetry_ratio,
        _vol_asymmetry_z_series_full,
    )
    from src.intelligence.features.kernels.volume import (
        _mfi_series_full,
        _vol_range_ratio_series_full,
    )

    flat = np.full(12, 100.0)
    rising = np.linspace(100.0, 112.0, 13)

    # zero-range bar anatomy: undefined, not 0.5/0.0
    assert math.isnan(_bar_close_pos(10.0, 10.0, 10.0))
    assert math.isnan(_body_ratio(10.0, 10.0, 10.0, 10.0))
    assert math.isnan(_upper_wick_ratio(10.0, 10.0, 10.0, 10.0))
    assert math.isnan(_lower_wick_ratio(10.0, 10.0, 10.0, 10.0))

    # stoch_k: degenerate rolling range is 0/0
    assert np.isnan(_stoch_k_series_full(flat, flat, flat, 5)).all()

    # price_percentile: cold and all-equal windows define no rank
    pp = _price_percentile_series_full(flat, 5)
    assert np.isnan(pp).all()

    # efficiency_ratio: zero movement is 0/0 (updown_ratio precedent)
    assert np.isnan(_efficiency_ratio_series_full(flat, 5)).all()

    # bb_pct_b: degenerate band is 0/0
    assert np.isnan(_bb_pct_b_series_full(flat, 5)).all()

    # cci: zero MAD defines no channel; cold is NaN
    assert math.isnan(cci(flat, flat, flat, 7))
    assert np.isnan(_cci_windowed((flat + flat + flat) / 3.0, 7)).all()

    # aroon: cold rows NaN; a flat FULL window keeps its measured 0.0
    assert math.isnan(aroon_osc(flat[:6], flat[:6], 7))  # fewer than period + 1 bars
    aw = _aroon_windowed(flat, flat, 7)
    assert np.isnan(aw[:7]).all()
    assert (aw[7:] == 0.0).all()

    # mfi: cold and zero-flow NaN; flat tp with positive volume is a measured 0.0
    mf = _mfi_series_full(flat, flat, flat, np.full(12, 100.0), 5)
    assert math.isnan(mf[0])
    assert (mf[1:] == 0.0).all()

    # vol_range_ratio: a degenerate bar is undefined and its window recovers
    v = np.full(8, 100.0)
    h = np.full(8, 101.0)
    lo = np.full(8, 99.0)
    h[4] = lo[4] = 100.0
    vr = _vol_range_ratio_series_full(v, h, lo, 3)
    assert np.isnan(vr[4:7]).all()  # degenerate bar inside the trailing window
    assert vr[7] == 1.0  # window fully past the bad bar: measured again

    # vol_asymmetry: cold NaN; degenerate down-std NaN; symmetric stays measured
    assert math.isnan(_vol_asymmetry_ratio(np.array([0.01, 0.02])))  # no down obs
    assert math.isnan(_vol_asymmetry_ratio(np.array([0.01, -0.01, 0.01])))  # 1 down only
    assert math.isnan(_vol_asymmetry_ratio(np.array([0.01, -0.01, -0.01, 0.02])))  # 0 down std
    assert _vol_asymmetry_ratio(np.array([0.01, 0.03, -0.01, -0.03])) == 1.0  # symmetric
    az = _vol_asymmetry_z_series_full(flat, 5)
    assert np.isnan(az).all()  # cold all the way on a flat series


def test_group3_bars_since_event_is_nan_when_censored() -> None:
    """D1 rule 2 (todo 584 4b-2 group 3): bars since an event is right-censored
    -> NaN when no event is known inside the trailing window, and an unknown
    (NaN) event row newer than the newest known True censors the count too
    (todo 560); unknowns older than the newest True leave it a measurement."""
    from src.intelligence.features.kernels.price import _bars_since_event_series_full

    w = 5
    # no-event and single-event recency semantics live in
    # test_feature_factory_batch.py::TestBarsSinceEventSeriesFull.

    # an unknown row NEWER than the newest True censors the count
    ev = np.zeros(10)
    ev[2] = 1.0
    ev[4] = np.nan
    out = _bars_since_event_series_full(ev, w)
    assert out[3] == 1.0  # True at 2 is the newest known fact
    assert np.isnan(out[4:8]).all()  # unknown at 4 shadows the True at 2

    # an unknown row OLDER than the newest True leaves the count measured
    ev2 = np.zeros(10)
    ev2[4] = 1.0
    ev2[2] = np.nan
    out2 = _bars_since_event_series_full(ev2, w)
    assert out2[4] == 0.0
    assert out2[6] == 2.0

    # a bool event array (the legacy caller shape) behaves identically
    evb = np.zeros(8, dtype=bool)
    evb[2] = True
    assert np.array_equal(
        _bars_since_event_series_full(evb, w),
        _bars_since_event_series_full(np.where(evb, 1.0, 0.0), w),
        equal_nan=True,
    )

    # the extreme_move producer emits unknown (NaN) for both NaN sources: a
    # NaN close (NaN abs_log_ret) and any window still holding it (NaN
    # rolling_std); neither may read as "no event" (lead ruling 2026-11-03,
    # mirroring _compute_vol_spike_events).
    from src.intelligence.features.kernels.price import _compute_extreme_move_events

    ret = np.array([0.01, 0.02, np.nan, 0.03, 0.0, 0.01, 0.02, 0.0])
    ev3 = _compute_extreme_move_events(ret, 1.5, 4)
    assert np.isnan(ev3[2:6]).all()  # row 2 plus every window still holding it
    assert np.isfinite(ev3[[0, 1, 6, 7]]).all()  # windows fully past recover


def test_log_returns_helper_is_the_expression_every_kernel_used_inline():
    """Todo 680 item 9: one `_log_returns`, bit-identical to the inline floor-then-log-then-diff,
    including zero, negative and NaN closes."""
    from src.intelligence.features.kernels._primitives import EPS, _log_returns

    closes = np.array([100.0, 101.5, 0.0, -3.0, np.nan, 50.0, 1e-12, 51.0])
    old = np.diff(np.log(np.maximum(closes.astype(float), 1e-10)))
    assert EPS == 1e-10
    assert np.array_equal(_log_returns(closes), old, equal_nan=True)
    assert np.array_equal(_log_returns(closes.astype(float)).view(np.uint64), old.view(np.uint64))
