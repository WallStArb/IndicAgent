"""Cross-timeframe kernels: the CTF source series, the higher-timeframe (HTF) as-of join, the
CTF pass-through, and the ret_div divergences (D-25).

Higher-timeframe bars are stamped at their period start. A lower-timeframe (LTF) row with bar
start s and bar end e may read an HTF bar only if that bar is closed by e, and a bar is known
closed no later than the next HTF bar's start. `ctf_series_by_close` builds the CTF series and
keys each value by the time its bar closed in one step, so no caller can hold a start-keyed
dict; `ctf_row_inputs` does the as-of lookup for every row. (Todo 243 found the start-keyed join
selecting a still-forming bar; 186-15 proved the batch path causal and made the causal form the
only one.) The 1d self-referential case reads the row's own bar, available at the row's close.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from numpy.typing import ArrayLike

from src.intelligence.features.contract.registry import (
    Alignment,
    ExternalInput,
    Kernel,
    require_finite_volume,
)
from src.intelligence.features.kernels._primitives import (
    EPS,
    _log_returns,
    undefined_on,
    wilder_rsi_restarted_series,
)
from src.intelligence.features.kernels.macro import bar_ts_ns

if TYPE_CHECKING:
    from src.intelligence.features.feature_factory_config import FeatureFactoryConfig


class CtfRecord(NamedTuple):
    """3-field CTF payload keyed by HTF bar timestamp (Phase 151 Plan 05).

    Extends the original ctf_momentum/ctf_vwap_align payload (ctf_regime_align, a fixed-constant
    pseudo-HMM, was deleted in R2 item 4) with htf_last_log_ret (the HTF bar's own causal log
    return),
    consumed by the ret_div_5m_1h/ret_div_1h_1d cross-TF divergences.
    NamedTuple with keyword-construction-only at every call site (mirroring
    CrossAssetRecord, Phase 151 Plan 04) -- positional unpacking of a growing
    tuple is exactly the drift risk both changes remove (Codex review
    precedent, see 151-04-SUMMARY.md).
    """

    ctf_momentum: float
    ctf_vwap_align: float
    htf_last_log_ret: float


def _ctf_momentum(closes: np.ndarray, config: FeatureFactoryConfig) -> np.ndarray:
    """ctf_momentum per HTF bar: Wilder RSI normalized to [-1, +1], its recursion restarted
    `ctf_momentum_horizon` bars back at every bar (todo 601: the unbounded recursion made the
    column depend on where the series starts; the restart costs about 2.2e-8 relative)."""
    rsi_series = wilder_rsi_restarted_series(
        closes, config.rsi_mid_period, config.ctf_momentum_horizon
    )
    return np.clip((rsi_series - 50.0) / 50.0, -1.0, 1.0)


def _ctf_window_arrays(
    bars: Mapping[str, np.ndarray], ts: list, config: FeatureFactoryConfig
) -> tuple[np.ndarray, np.ndarray]:
    """(ctf_vwap_align, htf_last_log_ret) per HTF bar: the two series that read only a finite
    window of bars (the last `ctf_vwap_window` for the VWAP sign, two for the log return), so
    their value at bar k depends on no bar before k - ctf_vwap_window.

    ctf_vwap_align: sign(close - VWAP over the last `ctf_vwap_window` HTF bars). This series is
    built outside compute_kernels, so it carries the same loud check (todo 564). The window is
    rolling because a VWAP anchored at the series start is absorbing: after years of history a
    trending name sits on one side of it for good (84 names stuck at +1 and 5 at -1 on the 1h
    rows, todo 584 6b). NaN until a full window exists and NaN on a window with no volume
    (no_fill: no VWAP, no sign).

    htf_last_log_ret (Phase 151 Plan 05): the HTF bar's own causal log return, log(close[k] /
    close[k-1]), 0.0 at k=0 (no prior bar). Feeds ret_div_5m_1h/ret_div_1h_1d; distinct from
    ctf_momentum (Wilder RSI, a smoothed multi-bar oscillator).
    """
    closes, highs, lows, volumes = bars["close"], bars["high"], bars["low"], bars["volume"]
    n = len(closes)
    require_finite_volume(volumes, "_build_ctf_series", ts)
    window = config.ctf_vwap_window
    if window < 2:
        raise ValueError(f"feature.ctf.vwap_window must be at least 2, got {window}")
    typical = (highs + lows + closes) / 3.0
    vwap = np.full(n, np.nan)
    if n >= window:
        # Direct window sums, not a difference of prefix sums: on a long history the prefix
        # sums reach 1e11 and their difference cannot resolve a zero-volume window.
        window_vol = np.lib.stride_tricks.sliding_window_view(volumes, window).sum(axis=1)
        window_tp_vol = np.lib.stride_tricks.sliding_window_view(typical * volumes, window).sum(
            axis=1
        )
        has_volume = window_vol > EPS
        vwap[window - 1 :][has_volume] = window_tp_vol[has_volume] / window_vol[has_volume]
    ctf_vwap = np.where(
        np.isnan(vwap),
        np.nan,
        np.where(closes > vwap + EPS, 1.0, np.where(closes < vwap - EPS, -1.0, 0.0)),
    )

    log_rets = _log_returns(closes)
    log_rets = np.where(np.isfinite(log_rets), log_rets, 0.0)
    return ctf_vwap, np.concatenate(([0.0], log_rets))


def _htf_bar_arrays(htf_bars: list[dict]) -> dict[str, np.ndarray]:
    return {
        field: np.array([b[field] for b in htf_bars], dtype=float)
        for field in ("close", "high", "low", "volume")
    }


def _build_ctf_series(
    htf_bars: list[dict],
    config: FeatureFactoryConfig,
) -> dict:
    """Build {htf_bar_period_start: CtfRecord} in O(n).

    Single-pass streaming computation: Wilder RSI + rolling-window VWAP
    + causal HTF log return. Avoids O(n²) slice reprocessing. All values are
    causal — bar k uses only bars 0..k. Keys are period-start timestamps,
    matching `htf_bars[k]["ts"]` exactly; callers that need close-time keys (see
    `_compute_symbol_tf`'s todo-243 shift) remap after the fact.
    """
    n = len(htf_bars)
    if n < 2:
        return {}
    bars = _htf_bar_arrays(htf_bars)
    ctf_mom = _ctf_momentum(bars["close"], config)
    ctf_vwap, htf_last_log_ret = _ctf_window_arrays(bars, [b["ts"] for b in htf_bars], config)
    return {
        htf_bars[k]["ts"]: CtfRecord(
            ctf_momentum=float(ctf_mom[k]),
            ctf_vwap_align=float(ctf_vwap[k]),
            htf_last_log_ret=float(htf_last_log_ret[k]),
        )
        for k in range(n)
    }


def _rekey_ctf_series_to_actual_close(ctf_by_ts: dict, tf: str, htf_tf: str) -> CtfSeries:
    """Key `_build_ctf_series`'s period-start records by each bar's ACTUAL close (todo 243) --
    the next HTF bar's own start, not a flat nominal-duration offset -- as a `CtfSeries`.

    Only applies to genuine cross-timeframe pairs (`tf != htf_tf`, e.g. 5m/15m->1h,
    1h->1d): the as-of join (`CtfSeries.asof`) would otherwise select a still-forming HTF bar
    for LTF rows inside its still-open window -- real lookahead. A flat offset (`ts + nominal
    duration`) is wrong for real partial bars: confirmed against production data, the
    RTH-session-opening 1h bar is a genuine 30-minute partial (e.g. 13:30-14:00 UTC), and
    a flat offset would overshoot its true close by 30 minutes, silently routing LTF rows
    in that overshoot window to a stale, older bar instead of the correct, already-closed
    one. The last HTF bar has no known successor in this dict and is dropped -- its true
    close isn't knowable from data on hand; the next backfill run picks it up once its
    successor bar exists.

    1d's self-referential case (`tf == htf_tf`) keeps each bar's own key: re-keying it
    would select the *prior* day's bar instead of the current, already-closed one -- see
    `FeatureFactoryConfig.ctf_higher_tf_map`'s docstring (feature_factory.py).
    """
    if tf == htf_tf:
        return CtfSeries.from_close_keyed(ctf_by_ts)
    ts_sorted = sorted(ctf_by_ts.keys())
    return CtfSeries.from_close_keyed(
        {ts_sorted[i + 1]: ctf_by_ts[ts_sorted[i]] for i in range(len(ts_sorted) - 1)}
    )


class CtfSeries:
    """CTF values keyed by the time their HTF bar closed (the next HTF bar's start).

    Immutable: a sorted int64-ns close-time array and the three value arrays, read only through
    `asof`. `ctf_row_inputs` accepts only this type (the one type check, `require_ctf_series`),
    so a dict keyed by HTF period start, which would let a row read the bar still forming
    around it, is refused with TypeError rather than joined. Build one with
    `ctf_series_by_close`; `from_close_keyed` is for callers that already hold close-keyed
    records (tests). Keys convert with `bar_ts_ns`: a naive datetime is taken as UTC.
    """

    __slots__ = ("_close_ns", "_htf_last_log_ret", "_momentum", "_vwap_align")
    _close_ns: np.ndarray
    _momentum: np.ndarray
    _vwap_align: np.ndarray
    _htf_last_log_ret: np.ndarray
    _TOKEN = object()

    def __init__(
        self,
        close_ns: ArrayLike,
        momentum: ArrayLike,
        vwap_align: ArrayLike,
        htf_last_log_ret: ArrayLike,
        *,
        _token: object = None,
    ):
        if _token is not CtfSeries._TOKEN:
            raise TypeError(
                "build a CtfSeries with ctf_series_by_close or CtfSeries.from_close_keyed"
            )
        arrays = {
            "_close_ns": np.array(close_ns, dtype=np.int64),
            "_momentum": np.array(momentum, dtype=np.float64),
            "_vwap_align": np.array(vwap_align, dtype=np.float64),
            "_htf_last_log_ret": np.array(htf_last_log_ret, dtype=np.float64),
        }
        if len({len(array) for array in arrays.values()}) != 1:
            raise ValueError("CtfSeries arrays must have one length")
        if len(arrays["_close_ns"]) > 1 and not np.all(np.diff(arrays["_close_ns"]) > 0):
            raise ValueError("CtfSeries keys must be distinct, increasing instants")
        for name, array in arrays.items():
            array.setflags(write=False)
            object.__setattr__(self, name, array)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("CtfSeries is immutable")

    @classmethod
    def _reconstruct(cls, close_ns, momentum, vwap_align, htf_last_log_ret):
        """Rebuild from the four arrays (close times and three values) through the constructor's validation (pickle, copy)."""
        return cls(close_ns, momentum, vwap_align, htf_last_log_ret, _token=cls._TOKEN)

    def __reduce__(self):
        return (
            CtfSeries._reconstruct,
            (
                self._close_ns,
                self._momentum,
                self._vwap_align,
                self._htf_last_log_ret,
            ),
        )

    def __len__(self) -> int:
        return len(self._close_ns)

    @property
    def close_ns(self) -> np.ndarray:
        """The sorted close times, UTC int64 nanoseconds (read-only)."""
        return self._close_ns

    @classmethod
    def from_close_keyed(cls, records: Mapping[datetime, CtfRecord]) -> CtfSeries:
        """Wrap records the caller has already keyed by HTF bar close time.

        ValueError when two keys name the same instant (a naive and an aware datetime of one
        time), since the as-of lookup would have no defined answer.
        """
        keyed = sorted(
            ((bar_ts_ns(ts), value) for ts, value in records.items()), key=lambda kv: kv[0]
        )
        close_ns = np.array([ns for ns, _ in keyed], dtype=np.int64)
        if len(close_ns) > 1 and not np.all(np.diff(close_ns) > 0):
            raise ValueError("CtfSeries keys must be distinct instants")
        return cls(
            close_ns,
            [v.ctf_momentum for _, v in keyed],
            [v.ctf_vwap_align for _, v in keyed],
            [v.htf_last_log_ret for _, v in keyed],
            _token=cls._TOKEN,
        )

    def asof(self, row_ns: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(momentum, vwap_align, htf_last_log_ret, valid) for each row time.

        A row reads the latest value whose close key is at or before the row's time (a row is
        never given a bar that closes after it starts). Where `valid` is False (no close yet)
        every value is NaN.
        """
        row_ns = np.asarray(row_ns, dtype=np.int64)
        idx = np.searchsorted(self._close_ns, row_ns, side="right") - 1
        valid = idx >= 0
        if not len(self):
            nan = np.full(len(row_ns), np.nan)
            return nan, nan.copy(), nan.copy(), valid
        safe = np.where(valid, idx, 0)
        return (
            np.where(valid, self._momentum[safe], np.nan),
            np.where(valid, self._vwap_align[safe], np.nan),
            np.where(valid, self._htf_last_log_ret[safe], np.nan),
            valid,
        )


def require_ctf_series(ctf_by_ts: object) -> CtfSeries:
    """`ctf_by_ts` itself if it is a CtfSeries; TypeError for anything else, a plain dict included."""
    if not isinstance(ctf_by_ts, CtfSeries):
        raise TypeError(
            f"ctf_by_ts must be a CtfSeries built by ctf_series_by_close, got "
            f"{type(ctf_by_ts).__name__}: a dict keyed by HTF period start lets a row read the "
            "HTF bar still forming around it"
        )
    return ctf_by_ts


def ctf_series_by_close(
    htf_bars: list[dict], config: FeatureFactoryConfig, tf: str, htf_tf: str
) -> CtfSeries:
    """CTF records for `tf` rows keyed by HTF close time: build the series, then key each value by
    its bar's close (the next HTF bar's start). The only constructor of a CtfSeries from bars."""
    return _rekey_ctf_series_to_actual_close(_build_ctf_series(htf_bars, config), tf, htf_tf)


def ctf_row_inputs(row_ns: np.ndarray, ctf_by_ts: CtfSeries) -> dict[str, np.ndarray]:
    """The three HTF externals on the row grid (`row_ns`: bar starts as UTC int64 nanoseconds).

    `ext_ctf_*` are 0.0 before the first HTF close (`ext_ctf_vwap_align` is also NaN while its
    rolling window is not full or holds no volume); `ext_htf_last_log_ret` is NaN there. A plain
    dict is refused with TypeError (see `CtfSeries`).
    """
    momentum, vwap, htf_ret, valid = require_ctf_series(ctf_by_ts).asof(row_ns)
    return {
        "ext_ctf_momentum": np.where(valid, momentum, 0.0),
        "ext_ctf_vwap_align": np.where(valid, vwap, 0.0),
        "ext_htf_last_log_ret": htf_ret,
    }


EXTERNAL_INPUTS = (
    *(
        ExternalInput(name, np.dtype(np.float64), Alignment.HTF_ASOF_CLOSE)
        for name in (
            "ext_ctf_momentum",
            "ext_ctf_vwap_align",
            "ext_htf_last_log_ret",
        )
    ),
)


def _compute_ctf_rsi_source(x, config):
    close = np.asarray(x["close"], dtype=float)
    out = np.full(len(close), np.nan)
    if len(close) >= 2:  # the series is empty below two bars
        out[:] = _ctf_momentum(close, config)
    return {"_ctf_momentum_src": out}


def _compute_ctf_window_source(x, config):
    n = len(x["close"])
    out = {name: np.full(n, np.nan) for name in ("_ctf_vwap_align_src", "_htf_last_log_ret_src")}
    if n >= 2:
        bars = {f: np.asarray(x[f], dtype=float) for f in ("close", "high", "low", "volume")}
        vwap_align, htf_last_log_ret = _ctf_window_arrays(bars, list(range(n)), config)
        out["_ctf_vwap_align_src"][:] = vwap_align
        out["_htf_last_log_ret_src"][:] = htf_last_log_ret
    return out


def _compute_ctf_passthrough(x, config):
    return {
        "ctf_momentum": np.asarray(x["ext_ctf_momentum"], dtype=np.float64).copy(),
        "ctf_vwap_align": np.asarray(x["ext_ctf_vwap_align"], dtype=np.float64).copy(),
    }


def _compute_cross_tf_divergence(x, config):
    """The row's own log return minus the last closed higher-timeframe return. Both outputs hold
    the same difference; the kernel's `not_applicable` declaration keeps each on the one timeframe
    whose own return it names (the HTF external is the row timeframe's mapped HTF: 1h for 5m, 1d
    for 1h)."""
    divergence = np.asarray(x["ret_lag_1"], dtype=np.float64) - np.asarray(
        x["ext_htf_last_log_ret"], dtype=np.float64
    )
    return {"ret_div_5m_1h": divergence, "ret_div_1h_1d": divergence.copy()}


KERNELS = (
    Kernel(
        name="ctf_rsi_source",
        outputs=("_ctf_momentum_src",),
        inputs=("close",),
        # The Wilder recursion restarts `ctf_momentum_horizon` bars back at every bar, so the
        # series does not depend on where it starts (todo 601, group B2).
        memory=lambda config: config.ctf_momentum_horizon,
        compute=_compute_ctf_rsi_source,
    ),
    Kernel(
        name="ctf_window_source",
        outputs=("_ctf_vwap_align_src", "_htf_last_log_ret_src"),
        inputs=("high", "low", "close", "volume"),
        # The VWAP sign reads the last `ctf_vwap_window` HTF bars and the log return two, so the
        # series does not depend on where it starts (the split from the RSI builder, todo 601).
        memory=lambda config: config.ctf_vwap_window,
        compute=_compute_ctf_window_source,
    ),
    Kernel(
        name="ctf_passthrough",
        outputs=("ctf_momentum", "ctf_vwap_align"),
        inputs=("ext_ctf_momentum", "ext_ctf_vwap_align"),
        memory=lambda config: 0,
        compute=_compute_ctf_passthrough,
        # Each column reads only a finite window of HTF bars, so each declares that reach (HTF
        # bars, which are daily bars only on a 1d source; the member path refuses it elsewhere,
        # todo 674): ctf_vwap_align the last `ctf_vwap_window` bars, ctf_momentum the Wilder
        # recursion's restart horizon.
        builder_reach={
            "ctf_momentum": lambda c: c.ctf_momentum_horizon,
            "ctf_vwap_align": lambda c: c.ctf_vwap_window,
        },
    ),
    Kernel(
        name="cross_tf_divergence",
        outputs=("ret_div_5m_1h", "ret_div_1h_1d"),
        inputs=("ret_lag_1", "ext_htf_last_log_ret"),
        memory=lambda config: 0,
        compute=_compute_cross_tf_divergence,
        # ret_div_X_Y is the X-timeframe return minus the Y-timeframe return, so it exists on X
        # only: on a finer or coarser row the "own" return is another horizon and the name would
        # mislabel it (todo 584 item 6a; the schema has always documented the pinning).
        not_applicable={
            **undefined_on(("1m", "15m", "1h", "4h", "1d"), ("ret_div_5m_1h",)),
            **undefined_on(("1m", "5m", "15m", "4h", "1d"), ("ret_div_1h_1d",)),
        },
    ),
)
