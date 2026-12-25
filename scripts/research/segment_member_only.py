"""The member-only segment table of ledger 2026-12-25f: the disclosure of record for 442.

The run record's own table cuts its terciles over every panel column with a finite window. This one
cuts them over the names that are members on each session, with the same axes, windows, floors and
standard-error rule. It reads the scored arrays and writes nothing to the run: no statistic, gate or
record moves. `capture_segment_inputs` takes those arrays from the runner's own segment call, so no
file on the approved chain changes. Producing that call for an already counted run (a replay) is not
built here.
"""

from __future__ import annotations

import contextlib
import dataclasses
import math
from collections.abc import Iterator, Mapping

import numpy as np

from src.intelligence.research import runner
from src.intelligence.research import segments as seg
from src.intelligence.research.timing import timing_series

# The replay entry of ledger 2026-12-25h, not yet written, calls these two.
__all__ = ["capture_segment_inputs", "member_only_record"]

AXES = ("liquidity", "idio_vol")


@dataclasses.dataclass(frozen=True)
class SegmentInputs:
    config: seg.SegmentConfig
    close: np.ndarray
    volume: np.ndarray
    residual_bar: np.ndarray
    weights: np.ndarray
    fwd: np.ndarray
    has_position: np.ndarray
    trade: np.ndarray
    member: np.ndarray
    warmup_sessions: int
    memory_sessions: int
    rule: seg.HacRule
    sessions: np.ndarray  # datetime64[D], one per panel row


@contextlib.contextmanager
def capture_segment_inputs() -> Iterator[list[SegmentInputs]]:
    """Collect the inputs of every `runner._segments_block` call inside the block. The runner's own
    block runs first and its result is returned unchanged; a failed capture is raised when the
    context exits, never inside the run."""
    captured: list[SegmentInputs] = []
    errors: list[Exception] = []
    original = runner._segments_block

    def wrapper(ctx, panel, residuals, weights, has_position, trade, cfg, **kwargs):
        result = original(ctx, panel, residuals, weights, has_position, trade, cfg, **kwargs)
        try:
            if ctx.segments is None or panel.member is None or panel.bars_per_session != 1:
                raise ValueError("the member-only table needs settings and a daily member panel")
            captured.append(
                SegmentInputs(
                    config=ctx.segments,
                    close=np.array(panel.close),
                    volume=np.array(panel.volume),
                    residual_bar=np.array(residuals.bar),
                    weights=np.array(weights),
                    fwd=np.array(residuals.fwd),
                    has_position=np.array(has_position),
                    trade=np.array(trade),
                    member=np.array(panel.member),
                    warmup_sessions=cfg.warmup_sessions,
                    memory_sessions=kwargs["memory_sessions"],
                    rule=kwargs["rule"],
                    sessions=np.array(panel.timestamps, dtype="datetime64[D]"),
                )
            )
        except Exception as error:  # held for the context's exit, so the run is not failed
            errors.append(error)
        return result

    runner._segments_block = wrapper
    try:
        yield captured
    finally:
        runner._segments_block = original
    if errors:
        raise errors[0]


def _check_stored(x: SegmentInputs, sessions: np.ndarray, values: np.ndarray) -> None:
    """Refuse unless the captured arrays give the run's stored pooled series, session for session."""
    series = timing_series(
        x.weights,
        x.fwd,
        x.has_position,
        x.trade,
        bars_per_session=1,
        warmup_sessions=x.warmup_sessions,
        memory_sessions=x.memory_sessions,
    )
    tested, finite = np.isfinite(series), np.isfinite(values)
    if not np.array_equal(x.sessions[tested], sessions.astype("datetime64[D]")[finite]):
        raise ValueError("the captured arrays test other sessions than the stored series")
    # APR-exempt: float round-off between two runs of one computation, not a gate.
    if not np.allclose(series[tested], values[finite], rtol=1e-9, atol=1e-12):
        raise ValueError("the captured arrays do not give the stored series")


def _same(a: object, b: object) -> bool:
    """Two segment records agree; floats to round-off, None (the stored form of NaN) with NaN."""
    if isinstance(a, Mapping):
        return isinstance(b, Mapping) and a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(map(_same, a, b))
    if a is None or (isinstance(a, float) and math.isnan(a)):
        return b is None or (isinstance(b, float) and math.isnan(b))
    if isinstance(a, float):
        # APR-exempt: float round-off between two runs of one computation, not a gate.
        return isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return a == b


def _check_as_built(x: SegmentInputs, stored_segments: Mapping | None) -> None:
    """Refuse unless the captured arrays rebuild the run record's own segment table. The pooled
    series does not read close, volume or the residual bar return, which set the labels."""
    if not stored_segments or "axes" not in stored_segments:
        raise ValueError("the run record holds no segment table to check the arrays against")
    rebuilt = seg.attempt_segments(
        x.config,
        close=x.close,
        volume=x.volume,
        residual_bar=x.residual_bar,
        weights=x.weights,
        fwd=x.fwd,
        has_position=x.has_position,
        trade=x.trade,
        bars_per_session=1,
        warmup_sessions=x.warmup_sessions,
        memory_sessions=x.memory_sessions,
        rule=x.rule,
    )
    if not _same(rebuilt, stored_segments):
        raise ValueError("the captured arrays do not rebuild the run record's segment table")


def member_only_record(
    x: SegmentInputs,
    stored_sessions: np.ndarray,
    stored_values: np.ndarray,
    stored_segments: Mapping | None,
) -> dict:
    """The `segments` block with the terciles cut over each session's members. Refuses arrays that
    do not give the run's stored series and segment table, and a weight on a non-member (the segments would not add
    up to the pooled series)."""
    _check_stored(x, stored_sessions, stored_values)
    _check_as_built(x, stored_segments)
    member = x.member.astype(bool)
    if member.shape != x.weights.shape:
        raise ValueError(f"member {member.shape} and weights {x.weights.shape} differ")
    if np.any((np.nan_to_num(x.weights) != 0) & ~member):
        raise ValueError("a non-member holds a weight: the segments would not add to the pooled")
    eligible = member & x.has_position[:, None]
    variables = {
        "liquidity": seg.liquidity_variable(
            x.close, x.volume, window=x.config.liquidity_window_sessions
        ),
        "idio_vol": seg.idio_vol_variable(x.residual_bar, window=x.config.idio_vol_window_sessions),
    }
    labels = {
        axis: seg.tercile_labels(variables[axis], eligible, min_names=x.config.min_names)
        for axis in AXES
    }
    kw = dict(
        bars_per_session=1,
        warmup_sessions=x.warmup_sessions,
        memory_sessions=x.memory_sessions,
    )
    terms = seg.timing_terms(x.weights, x.fwd, x.has_position, x.trade, **kw)
    tables = [
        seg.segment_table(
            x.weights,
            x.fwd,
            x.has_position,
            x.trade,
            labels[axis],
            axis=axis,
            rule=x.rule,
            min_tested_sessions=x.config.min_tested_sessions,
            terms=terms,
            **kw,
        )
        for axis in AXES
    ]
    tested = np.isfinite(tables[0].rows[0].series)
    overlap = seg.overlap_matrix(labels["liquidity"][tested], labels["idio_vol"][tested])
    return seg.segments_record(x.config, tables, overlap)
