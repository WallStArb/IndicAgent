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
        is not an int at or above its floor raises ValueError. Nothing is defaulted."""
        values = {}
        for field, key in SEGMENT_KEYS.items():
            value = apr.get(key)
            if value is None:
                raise KeyError(f"APR key {key} is not set (migration 664)")
            floor = 2 if field == "idio_vol_window_sessions" else 1  # a sample sd needs two
            if isinstance(value, bool) or not isinstance(value, int) or value < floor:
                raise ValueError(f"APR key {key} must be an int of at least {floor}, got {value!r}")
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
    over names to `timing_series` up to rounding. In a session the book scores on some names, a
    held name with no observed target contributes nothing, so its term there is zero (alone that
    name reads missing); the book's own series is missing only when every held name is."""
    kw = dict(
        bars_per_session=bars_per_session,
        warmup_sessions=warmup_sessions,
        memory_sessions=memory_sessions,
        min_history_sessions=min_history_sessions,
    )
    terms = np.column_stack(
        [
            timing_series(weights[:, j : j + 1], fwd[:, j : j + 1], has_position, trade, **kw)
            for j in range(weights.shape[1])
        ]
    ).reshape(-1, weights.shape[1])
    tested = np.isfinite(timing_series(weights, fwd, has_position, trade, **kw))
    return np.where(np.isnan(terms) & tested[:, None], 0.0, terms)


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
    # What each label means, when the labels are stored states rather than terciles (label order).
    label_names: tuple[str, ...] = ()
    note: str | None = None  # header text a reader needs (the state axis says what it is not)

    def as_record(self) -> dict:
        """The scalars of the table; the per-session series stay out of the record."""
        record = {
            "axis": self.axis,
            "series": self.series,
            "tested_sessions": self.tested_sessions,
            "pooled_mean": self.pooled_mean,
            "rows": [row.as_record() for row in self.rows],
        }
        if self.label_names:
            record["label_names"] = list(self.label_names)
        if self.note:
            record["note"] = self.note
        return record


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
    label_names: tuple[str, ...] = (),
    note: str | None = None,
    terms: np.ndarray | None = None,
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
    if terms is None:  # a caller with several axes passes the one set of terms
        terms = timing_terms(
            weights, fwd, has_position, trade, bars_per_session=bars_per_session, **kw
        )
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
    return SegmentTable(axis, rule.series, n_tested, pooled_mean, tuple(rows), label_names, note)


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


STATE_AXIS = "volatility_state"
STATES = ("calm", "turbulent")  # a definition (K = 2), not a tunable
STATE_NOTE = (
    "The state is the volatility HMM's (K=2): turbulent where the stored hmm_vol_prob_turbulent "
    "exceeds 0.5, which is not always the stored regime_volatility label. "
    "The trend HMM is not an axis: its states "
    "separate on realized volatility and volatility of volatility, not on direction (up and down "
    "labels match the sign of the day's return on 51 percent of days), so a volatility state must "
    "not be read as a direction state."
)


# APR-exempt: a numerical tolerance, not a gate. Stored as float32 in places; two probabilities of a K = 2 model sum to one within that rounding.
_PROBABILITY_SUM_ATOL = 1e-4


def _checked_probability(array: np.ndarray, name: str) -> np.ndarray:
    if array.dtype.kind != "f":
        raise ValueError(f"the state is read from {name}, a float probability, got {array.dtype}")
    if np.isinf(array).any():
        raise ValueError(f"{name} must be finite or NaN")
    finite = array[np.isfinite(array)]
    if finite.size and (finite.min() < 0.0 or finite.max() > 1.0):
        raise ValueError(f"{name} must lie in [0, 1]; a label or a scale is not one")
    return array


def state_codes(
    turbulent_probability: np.ndarray, calm_probability: np.ndarray
) -> tuple[np.ndarray, tuple[str, ...]]:
    """[sessions, m] stored hmm_vol_prob_turbulent to int8 codes into STATES, UNCLASSIFIED where
    no probability is stored, with the state names.

    The state is read from the two stored probabilities of a K = 2 model, and both are required:
    turbulent above 0.5 is the argmax only when the calm probability is its complement, so a
    row where they do not sum to one (a third state's mass, or a column that is not the pair)
    refuses instead of becoming "calm". The stored regime_volatility label is not this rule (todo
    747 label check, 2026-12-14), so a label array refuses (non-float, outside [0, 1], or an
    inf). The values cannot show which of two probability columns is which: the caller names the
    columns (hmm_vol_prob_turbulent, hmm_vol_prob_calm); a test pinning those names is owed with the
    S0 wiring (no runner path passes the states yet).
    The two must be stored together: NaN in one and not the other refuses."""
    turbulent = _checked_probability(turbulent_probability, "the turbulent probability")
    calm = _checked_probability(calm_probability, "the calm probability")
    if turbulent.shape != calm.shape:
        raise ValueError(f"the turbulent {turbulent.shape} and calm {calm.shape} shapes differ")
    unstored = np.isnan(turbulent)
    if not np.array_equal(unstored, np.isnan(calm)):
        raise ValueError("the turbulent and calm probabilities are not stored together")
    both = ~unstored
    if np.any(
        np.abs(turbulent[both].astype(np.float64) + calm[both] - 1.0) > _PROBABILITY_SUM_ATOL
    ):
        raise ValueError(
            "the turbulent and calm probabilities do not sum to one: not a K = 2 state pair"
        )
    # APR-exempt: 0.5 is the argmax of two states, a definition of the state, not a threshold.
    codes = (turbulent > 0.5).astype(np.int8)
    codes[unstored] = UNCLASSIFIED
    return codes, STATES


def lag_one_session(labels: np.ndarray) -> np.ndarray:
    """Labels as known before each session: row s holds the label formed through session s - 1."""
    return np.vstack([np.full((1, labels.shape[1]), UNCLASSIFIED, dtype=labels.dtype), labels[:-1]])


def session_view(array: np.ndarray, bars_per_session: int) -> np.ndarray:
    """[n, m] rows -> [sessions, bars_per_session, m]."""
    n, m = array.shape
    return array.reshape(n // bars_per_session, bars_per_session, m)


def daily_variables(
    close: np.ndarray, volume: np.ndarray, residual_bar: np.ndarray, bars_per_session: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The daily close, volume and residual return of each name-session, [sessions, m] each.

    A daily panel is its own daily variable. On an intraday grid the session's close is its last
    bar's close, its volume the sum of its bars (NaN if none), and its residual return the sum of
    its bars' residual returns (NaN if any bar is missing, so a partial session is unclassified
    rather than a label from fewer bars). Lead ruling 2026-12-07: labels come from the daily
    variable per name-session, never from intraday rows."""
    if bars_per_session == 1:
        return close, volume, residual_bar
    closes, volumes, bars = (
        session_view(a, bars_per_session) for a in (close, volume, residual_bar)
    )
    any_volume = np.isfinite(volumes).any(axis=1)
    return (
        closes[:, -1],
        np.where(any_volume, np.nansum(volumes, axis=1), np.nan),
        np.where(np.isfinite(bars).all(axis=1), bars.sum(axis=1), np.nan),
    )


def session_has_position(has_position: np.ndarray, bars_per_session: int) -> np.ndarray:
    """The rows' position flag ([n] or [n, m]) at session resolution: True when any bar of the
    session holds a position."""
    n = has_position.shape[0]
    shape = (n // bars_per_session, bars_per_session, *has_position.shape[1:])
    return has_position.reshape(shape).any(axis=1)


def attempt_segments(
    config: SegmentConfig,
    *,
    close: np.ndarray,
    volume: np.ndarray,
    residual_bar: np.ndarray,
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    rule: HacRule,
    states: np.ndarray | None = None,
    calm_states: np.ndarray | None = None,
) -> dict:
    """The evidence record's `segments` block for one scored attempt (member or book).

    Both axes (liquidity, idiosyncratic volatility), their overlap matrix over the tested
    sessions' name-days, and the settings. Labels are formed once from the daily variables. On a
    daily panel the label at row d reads bars through d, the same information the weight at d has.
    On an intraday panel a session's weights are placed before the session ends, so the label of
    session s is the one formed from sessions through s - 1 (the first session is unclassified).
    `states` is the stored turbulent probability per name-session ([sessions, m] of float, NaN
    where none is stored) and `calm_states` the stored calm probability, both required for the
    state axis (see `state_codes`); no runner path passes them yet (S0 refuses the column as path
    dependent). The label at row d is the causal decode at d, so it is lagged on an intraday panel like the others and a row with no
    stored state is unclassified, never filled. The pooled statistic is not touched: this reads
    the scored arrays and returns a new dict."""
    daily_close, daily_volume, daily_residual = daily_variables(
        close, volume, residual_bar, bars_per_session
    )
    flag = session_has_position(has_position, bars_per_session)
    variables = {
        "liquidity": liquidity_variable(
            daily_close, daily_volume, window=config.liquidity_window_sessions
        ),
        "idio_vol": idio_vol_variable(daily_residual, window=config.idio_vol_window_sessions),
    }
    labels = {
        axis: tercile_labels(variable, flag, min_names=config.min_names)
        for axis, variable in variables.items()
    }
    if bars_per_session > 1:
        labels = {axis: lag_one_session(label) for axis, label in labels.items()}
    terms = timing_terms(
        weights,
        fwd,
        has_position,
        trade,
        bars_per_session=bars_per_session,
        warmup_sessions=warmup_sessions,
        memory_sessions=memory_sessions,
    )
    tables = [
        segment_table(
            weights,
            fwd,
            has_position,
            trade,
            labels[axis],
            axis=axis,
            rule=rule,
            bars_per_session=bars_per_session,
            warmup_sessions=warmup_sessions,
            memory_sessions=memory_sessions,
            min_tested_sessions=config.min_tested_sessions,
            terms=terms,
        )
        for axis in ("liquidity", "idio_vol")
    ]
    if (states is None) != (calm_states is None):
        raise ValueError("the state axis needs both the turbulent and the calm probability")
    if states is not None and calm_states is not None:
        codes, names = state_codes(states, calm_states)
        tables.append(
            segment_table(
                weights,
                fwd,
                has_position,
                trade,
                lag_one_session(codes) if bars_per_session > 1 else codes,
                axis=STATE_AXIS,
                rule=rule,
                bars_per_session=bars_per_session,
                warmup_sessions=warmup_sessions,
                memory_sessions=memory_sessions,
                min_tested_sessions=config.min_tested_sessions,
                label_set=tuple(range(len(names))),
                label_names=names,
                note=STATE_NOTE,
                terms=terms,
            )
        )
    tested = np.isfinite(tables[0].rows[0].series)  # NaN on an untested session
    overlap = overlap_matrix(labels["liquidity"][tested], labels["idio_vol"][tested])
    return segments_record(config, tables, overlap)
