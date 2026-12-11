"""Segment disclosure (todo 747; design docs/plans/2026-12-06-segment-disclosure-design.md).

A segment is disclosure, never a test or a gate: the pooled statistic stays the test statistic,
and a segment's series is the pooled series' terms summed over the names that carry its label.

This module holds the labels (Task 1), the per-name terms of the tested series (Task 2), the
table (Task 3) and its record block with the APR settings it was built under (Task 4). Each axis
is a per-name variable at row d that reads bars through row d only, split per row into terciles
of the cross-section:

- liquidity: trailing median of close times volume (the stage 2 universe's own statistic);
- idiosyncratic volatility: trailing sample standard deviation of the S1 residual bar return.

A trailing statistic is masked (NaN) until its window holds `window` finite values, so a short
history, or a window that holds a missing bar, is `unclassified` rather than a label computed from
fewer bars. `window` counts panel rows: sessions on a daily panel. Pure functions over arrays.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from typing import Literal

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from src.intelligence.research.timing import MIN_HISTORY_SESSIONS, timing_influence, timing_series
from src.intelligence.statistics.hac import HacTestResult
from src.intelligence.statistics.hac_persistence import persistent_mean_test, persistent_total_test

UNCLASSIFIED = -1  # a name with no variable, without a position, or on a row with no split
# APR-exempt: a memory-blocking size that cannot change any output (every block is reduced alike).
_COLUMN_CHUNK = 256  # names per block, so the [rows, names, window] view stays small

# SegmentConfig field -> its APR key (migration 664). The caller (run_spec's APR read) reads them
# and builds the config with `SegmentConfig.from_apr`; this layer holds no default.
SEGMENT_KEYS = {
    "liquidity_window_sessions": "alpha.research.segment.liquidity_window_sessions",
    "idio_vol_window_sessions": "alpha.research.segment.idio_vol_window_sessions",
    "min_names": "alpha.research.segment.min_names",
    "min_tested_sessions": "alpha.research.segment.min_tested_sessions",
}


@dataclasses.dataclass(frozen=True)
class SegmentConfig:
    """The settings a table is built under, recorded beside it (a changed window is a new table)."""

    liquidity_window_sessions: int
    idio_vol_window_sessions: int
    min_names: int
    min_tested_sessions: int

    @classmethod
    def from_apr(cls, apr: Mapping[str, object]) -> SegmentConfig:
        """From {APR key: decoded value}. A missing or null key raises KeyError; a value that is
        not a positive int raises ValueError. Nothing is defaulted."""
        values = {}
        for field, key in SEGMENT_KEYS.items():
            value = apr.get(key)
            if value is None:
                raise KeyError(f"APR key {key} is not set (migration 664)")
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"APR key {key} must be a positive int, got {value!r}")
            values[field] = value
        return cls(**values)


def _trailing(
    values: np.ndarray, window: int, reduce: Callable[[np.ndarray], np.ndarray]
) -> np.ndarray:
    """[n, m] reduce over rows d-window+1 .. d of each column, NaN where that window is short or
    holds a non-finite value."""
    if window < 1:
        raise ValueError(f"window must be positive, got {window}")
    n, m = values.shape
    out = np.full((n, m), np.nan)
    if n < window:
        return out
    for start in range(0, m, _COLUMN_CHUNK):
        block = values[:, start : start + _COLUMN_CHUNK]
        view = sliding_window_view(block, window, axis=0)  # [n - window + 1, cols, window]
        full = np.isfinite(view).all(axis=-1)
        with np.errstate(invalid="ignore"):
            reduced = reduce(np.where(full[..., None], view, 0.0))
        out[window - 1 :, start : start + _COLUMN_CHUNK] = np.where(full, reduced, np.nan)
    return out


def liquidity_variable(close: np.ndarray, volume: np.ndarray, *, window: int) -> np.ndarray:
    """[n, m] trailing median of close * volume over the `window` rows ending at d."""
    return _trailing(close * volume, window, lambda view: np.median(view, axis=-1))


def idio_vol_variable(residual_bar: np.ndarray, *, window: int) -> np.ndarray:
    """[n, m] trailing sample standard deviation (ddof 1) of the residual bar return over the
    `window` rows ending at d."""
    if window < 2:
        raise ValueError(f"window must be at least 2 for a sample sd, got {window}")
    return _trailing(residual_bar, window, lambda view: np.std(view, axis=-1, ddof=1))


def tercile_labels(variable: np.ndarray, has_position: np.ndarray, *, min_names: int) -> np.ndarray:
    """[n, m] int8: 0, 1, 2 for the low, middle and high tercile of each row's cross-section,
    UNCLASSIFIED elsewhere.

    Eligible on row d: the name has a position there and a finite variable. `has_position` is the
    book's row flag [n] or a per-name flag [n, m]. Ties are ordered by the panel's symbol order (a
    stable sort), so the split is deterministic. Eligible name k of e in that order goes to
    tercile floor(3 k / e). A row with fewer than `min_names` eligible names has no split."""
    n, m = variable.shape
    if has_position.shape == (n,):
        has_position = np.broadcast_to(has_position[:, None], (n, m))
    elif has_position.shape != (n, m):
        raise ValueError(f"has_position must be [{n}] or [{n}, {m}], got {has_position.shape}")
    eligible = has_position & np.isfinite(variable)
    labels = np.full((n, m), UNCLASSIFIED, dtype=np.int8)
    for d in np.flatnonzero(eligible.sum(axis=1) >= max(min_names, 1)):
        names = np.flatnonzero(eligible[d])
        order = names[np.argsort(variable[d, names], kind="stable")]
        labels[d, order] = (3 * np.arange(order.size)) // order.size
    return labels


def timing_terms(
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    *,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
) -> np.ndarray:
    """[n_sessions, m] name j's part of the E17 tested series D_s, NaN rows on untested sessions.

    Column j is `timing_series` itself, called on name j's columns alone. That is exact, not a
    re-derivation: a cell's term w * (fwd - fbar_L) on a live cell reads only its own name's
    weights and returns (fbar_L, the history count and `live` are per name), and the tested
    sessions depend on `trade` alone. So the `live` rule and fbar_L have one source, the certified
    function, and timing.py stays untouched (it is in every battery pass's code key). A row sums
    over names to `timing_series` up to rounding."""
    return np.column_stack(
        [
            timing_series(
                weights[:, j : j + 1],
                fwd[:, j : j + 1],
                has_position,
                trade,
                bars_per_session=bars_per_session,
                warmup_sessions=warmup_sessions,
                memory_sessions=memory_sessions,
                min_history_sessions=min_history_sessions,
            )
            for j in range(weights.shape[1])
        ]
    ).reshape(-1, weights.shape[1])


def influence_terms(
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    *,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
) -> np.ndarray:
    """[scored sessions, m] name j's part of each psi_t of `timing_influence` (a daily series),
    by the same per-name call: rbar_j, count, `live` and the later-session share c_tj are all per
    name. A row sums over names to the influence series up to rounding."""
    if trade.shape != (weights.shape[0],):
        raise ValueError(
            f"trade must be [{weights.shape[0]}] (one row per session), got {trade.shape}"
        )
    return np.column_stack(
        [
            timing_influence(
                weights[:, j : j + 1],
                fwd[:, j : j + 1],
                has_position,
                trade,
                warmup_sessions=warmup_sessions,
                memory_sessions=memory_sessions,
                min_history_sessions=min_history_sessions,
            )[0]
            for j in range(weights.shape[1])
        ]
    ).reshape(-1, weights.shape[1])


TERCILES = (0, 1, 2)


@dataclasses.dataclass(frozen=True)
class HacRule:
    """The pooled statistic's own standard-error rule, which every segment t reuses (review focus 2).

    `series` is the series the pooled t is of: "timing" for D_s (hac_mean_test), "influence" for
    the daily influence series (hac_total_test with `overlap_lags`, the daily target overlap
    horizon - 1). `persistence_lags` is the pooled tested weights' P for `e17_persistent` (0 for
    `e17`): the segment reuses the pooled P, never one estimated on its own weights. With P = 0
    the hac_persistence tests are exactly hac_mean_test and hac_total_test."""

    series: Literal["timing", "influence"]
    overlap_lags: int = 0
    persistence_lags: int = 0


def hac_rule(
    statistic: Literal["e17", "e17_persistent"],
    *,
    bars_per_session: int,
    overlap_sessions: int | None,
    persistence_lags: int = 0,
) -> HacRule:
    """The rule the pooled statistic used, mirroring `timing.timing_test` (e17: the influence
    series only when `overlap_sessions` is given) and `timing_persistence.persistent_timing_test`
    (e17_persistent: the influence series on every daily series, overlap 0 when none is given;
    D_s on an intraday series)."""
    if statistic == "e17":
        if overlap_sessions is None:
            return HacRule("timing")
        return HacRule("influence", overlap_lags=overlap_sessions)
    if bars_per_session == 1:
        return HacRule("influence", overlap_sessions or 0, persistence_lags)
    return HacRule("timing", persistence_lags=persistence_lags)


@dataclasses.dataclass(frozen=True)
class SegmentRow:
    label: int
    name_days: int  # (tested session, name) cells carrying the label
    mean_names: float  # name_days / tested sessions
    active_sessions: int  # tested sessions on which the label holds at least one name
    mean: float  # the segment's contribution to D_s, a tested session
    share_of_pooled_mean: float  # mean / pooled mean (NaN when the pooled mean is 0)
    t: float | None  # None below min_tested_sessions active sessions, or a zero variance
    p: float | None
    lag: int | None
    hit_rate: float | None  # share of active sessions with a positive contribution
    series: np.ndarray = dataclasses.field(compare=False, repr=False)  # [n_sessions], NaN untested
    influence: np.ndarray | None = dataclasses.field(default=None, compare=False, repr=False)
    total: float | None = None  # the segment's sum of D_s (the influence rule only)

    def as_record(self) -> dict:
        """Every scalar field; `series` and `influence` (per-session arrays) stay out."""
        return {
            "label": self.label,
            "name_days": self.name_days,
            "mean_names": self.mean_names,
            "active_sessions": self.active_sessions,
            "mean": self.mean,
            "share_of_pooled_mean": self.share_of_pooled_mean,
            "t": self.t,
            "p": self.p,
            "lag": self.lag,
            "hit_rate": self.hit_rate,
            "total": self.total,
        }


@dataclasses.dataclass(frozen=True)
class SegmentTable:
    """One axis. A disclosure, never a test: the pooled statistic is not recomputed from it."""

    axis: str
    series: Literal["timing", "influence"]  # which series each segment t is of
    tested_sessions: int
    pooled_mean: float
    rows: tuple[SegmentRow, ...]

    def as_record(self) -> dict:
        """The scalars of the table; the per-session series stay out of the record."""
        return {
            "axis": self.axis,
            "series": self.series,
            "tested_sessions": self.tested_sessions,
            "pooled_mean": self.pooled_mean,
            "rows": [row.as_record() for row in self.rows],
        }


def _segment_test(
    rule: HacRule, series: np.ndarray, influence: np.ndarray | None, total: float, tested: int
) -> HacTestResult | None:
    if rule.series == "influence" and influence is None:
        raise RuntimeError("the influence rule needs the segment's influence series")
    try:
        if rule.series == "timing":
            return persistent_mean_test(series, rule.persistence_lags)
        return persistent_total_test(
            total, influence, tested, rule.overlap_lags, rule.persistence_lags
        )
    except ValueError:  # a zero long-run variance (a segment that never moves): no t
        return None


def segment_table(
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    labels: np.ndarray,
    *,
    axis: str,
    rule: HacRule,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    min_tested_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
    label_set: tuple[int, ...] = TERCILES,
) -> SegmentTable:
    """The disclosure table of one axis.

    `labels` is [n_sessions, m], one label per name-session (an intraday panel passes the daily
    label of each name-session, lead ruling 2026-12-07). A segment's D_s series is the Task 2
    terms summed over the names carrying its label that session, so the segment series (with
    UNCLASSIFIED) add up to the pooled D_s. Under the influence rule a segment's influence series
    is `timing_influence` on the weights masked to its label: D is linear in the weights and the
    mask is fixed before the returns it scores, so the segment influence series add up to the
    pooled one and each is the influence of its own segment total. Every t uses `rule`."""
    n, m = weights.shape
    s_n = n // bars_per_session
    if labels.shape != (s_n, m):
        raise ValueError(f"labels must be one per name-session [{s_n}, {m}], got {labels.shape}")
    if rule.series == "influence" and bars_per_session != 1:
        raise ValueError("the influence rule is the daily statistic: bars_per_session must be 1")
    kw = dict(
        warmup_sessions=warmup_sessions,
        memory_sessions=memory_sessions,
        min_history_sessions=min_history_sessions,
    )
    terms = timing_terms(weights, fwd, has_position, trade, bars_per_session=bars_per_session, **kw)
    tested = np.isfinite(terms).all(axis=1)
    n_tested = int(tested.sum())
    pooled_mean = float(np.nansum(terms[tested]) / n_tested) if n_tested else float("nan")
    rows = []
    for label in (*label_set, UNCLASSIFIED):
        mask = labels == label
        series = np.where(tested, np.where(mask, terms, 0.0).sum(axis=1), np.nan)
        active = tested & mask.any(axis=1)
        influence, total = None, None
        if rule.series == "influence":
            influence, total, _ = timing_influence(
                np.where(mask, weights, 0.0), fwd, has_position, trade, **kw
            )
        mean = float(series[tested].mean()) if n_tested else float("nan")
        result = None
        if int(active.sum()) >= max(min_tested_sessions, 2):
            result = _segment_test(rule, series, influence, total or 0.0, n_tested)
        rows.append(
            SegmentRow(
                label=label,
                name_days=int(mask[tested].sum()),
                mean_names=float(mask[tested].sum() / n_tested) if n_tested else float("nan"),
                active_sessions=int(active.sum()),
                mean=mean,
                share_of_pooled_mean=mean / pooled_mean if pooled_mean else float("nan"),
                t=None if result is None else result.t,
                p=None if result is None else result.p,
                lag=None if result is None else result.lag,
                hit_rate=float((series[active] > 0).mean()) if active.any() else None,
                series=series,
                influence=influence,
                total=total,
            )
        )
    return SegmentTable(axis, rule.series, n_tested, pooled_mean, tuple(rows))


@dataclasses.dataclass(frozen=True)
class OverlapMatrix:
    labels: tuple[int, ...]  # row labels of axis a and column labels of axis b, in this order
    shares: np.ndarray  # [k, k] share of name-days in each pair; 0 for an empty cell
    name_days: int

    def as_record(self) -> dict:
        return {
            "labels": list(self.labels),
            "shares": self.shares.tolist(),
            "name_days": self.name_days,
        }


def overlap_matrix(
    labels_a: np.ndarray, labels_b: np.ndarray, label_set: tuple[int, ...] = TERCILES
) -> OverlapMatrix:
    """Share of name-days in each (label of a, label of b) pair, UNCLASSIFIED included; the caller
    passes the tested name-sessions. No cell is divided by: an empty input gives zeros."""
    if labels_a.shape != labels_b.shape:
        raise ValueError(f"label arrays differ in shape: {labels_a.shape} and {labels_b.shape}")
    order = (*label_set, UNCLASSIFIED)
    counts = np.array(
        [[int(((labels_a == a) & (labels_b == b)).sum()) for b in order] for a in order],
        dtype=np.float64,
    )
    total = int(labels_a.size)
    shares = counts / total if total else np.zeros_like(counts)
    return OverlapMatrix(order, shares, total)


def state_labels(stored: np.ndarray, states: Sequence[str]) -> np.ndarray:
    """[n, m] int8 label codes of a stored per-name state column (Task 6, the volatility state).

    `stored` holds the state strings written by the walk-forward rebuild (None, "" or NaN where
    no state is stored); `states` is the declared state set, read by the caller from the column's
    vocabulary (two states for `regime_volatility` at K=2), never a name list written here. A
    state's code is its index in `states`, fixed by the declaration and not by the values seen,
    so a label never depends on other rows. A row with no stored state is UNCLASSIFIED, reported
    and never filled; a stored value outside `states` raises (a third state is a decision, not a
    silent bucket). The map is elementwise: row d of the output reads row d of the input only."""
    if len(set(states)) != len(states) or not states:
        raise ValueError(f"states must be a non-empty set of distinct names, got {list(states)}")
    code = {name: index for index, name in enumerate(states)}
    labels = np.full(stored.shape, UNCLASSIFIED, dtype=np.int8)
    present = {
        v
        for v in stored.ravel().tolist()
        if v is not None and v != "" and not (isinstance(v, float) and np.isnan(v))
    }
    for value in present:
        if value not in code:
            raise ValueError(
                f"stored state {value!r} is outside the declared states {list(states)}"
            )
        labels[stored == value] = code[value]
    return labels


def segments_record(
    config: SegmentConfig, tables: Sequence[SegmentTable], overlap: OverlapMatrix | None
) -> dict:
    """The evidence record's `segments` block: the settings, one table per axis and the overlap
    matrix of two axes (None with fewer than two). evidence_record makes it JSON-clean."""
    axes = [table.axis for table in tables]
    if len(set(axes)) != len(axes):
        raise ValueError(f"an axis appears more than once: {axes}")
    return {
        "config": dataclasses.asdict(config),
        "axes": [table.as_record() for table in tables],
        "overlap": None if overlap is None else overlap.as_record(),
    }


def disclosure_block(
    config: SegmentConfig,
    *,
    close: np.ndarray,
    volume: np.ndarray,
    residual_daily: np.ndarray,
    session_has_position: np.ndarray,
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    rule: HacRule,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
    state: tuple[np.ndarray, Sequence[str]] | None = None,
) -> dict:
    """The `segments` block of one scored attempt (Task 5): the liquidity and idiosyncratic
    volatility tables, the state table when `state` = (stored states [S, m], declared states) is
    given, and the liquidity x idiosyncratic-volatility overlap matrix.

    The label inputs are daily: `close`, `volume` and `residual_daily` are [S, m] per session, and
    `session_has_position` is [S], so an intraday attempt takes the daily label of each
    name-session (lead ruling 2026-12-07) and no window over intraday rows is built. `weights`,
    `fwd`, `has_position` and `trade` are the scored attempt's own bar-level inputs.
    `min_history_sessions` must be the pooled statistic's own floor.

    Causality on an intraday attempt (`bars_per_session` > 1): session d's close, volume and
    residual are known only at its end, so a bar of session d takes the label computed through
    session d-1 (labels shift one session; session 0 is UNCLASSIFIED). A daily attempt enters at
    the next open and keeps the label through d. The overlap matrix counts every name-session,
    warmup included, not only the tested ones. Called outside every runner statistic function, it
    adds no look and moves no pooled statistic."""
    liquidity = tercile_labels(
        liquidity_variable(close, volume, window=config.liquidity_window_sessions),
        session_has_position,
        min_names=config.min_names,
    )
    idio = tercile_labels(
        idio_vol_variable(residual_daily, window=config.idio_vol_window_sessions),
        session_has_position,
        min_names=config.min_names,
    )
    axes: list[tuple[str, np.ndarray, tuple[int, ...]]] = [
        ("liquidity", liquidity, TERCILES),
        ("idio_vol", idio, TERCILES),
    ]
    state_names: list[str] | None = None
    if state is not None:
        stored, names = state
        state_names = list(names)
        axes.append(("volatility_state", state_labels(stored, names), tuple(range(len(names)))))
    if bars_per_session > 1:
        axes = [(axis, _lag_one_session(labels), label_set) for axis, labels, label_set in axes]
        liquidity, idio = axes[0][1], axes[1][1]
    tables = [
        segment_table(
            weights,
            fwd,
            has_position,
            trade,
            labels,
            axis=axis,
            rule=rule,
            bars_per_session=bars_per_session,
            warmup_sessions=warmup_sessions,
            memory_sessions=memory_sessions,
            min_tested_sessions=config.min_tested_sessions,
            min_history_sessions=min_history_sessions,
            label_set=label_set,
        )
        for axis, labels, label_set in axes
    ]
    block = segments_record(config, tables, overlap_matrix(liquidity, idio))
    if state_names is not None:  # which code is which state, so the record reads on its own
        for axis in block["axes"]:
            if axis["axis"] == "volatility_state":
                axis["states"] = state_names
    return block


def _lag_one_session(labels: np.ndarray) -> np.ndarray:
    """Labels shifted down one session: row d holds the label computed through d-1."""
    lagged = np.full_like(labels, UNCLASSIFIED)
    lagged[1:] = labels[:-1]
    return lagged
