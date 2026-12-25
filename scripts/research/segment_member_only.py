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
from collections.abc import Iterator

import numpy as np

from src.intelligence.research import runner
from src.intelligence.research import segments as seg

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


@contextlib.contextmanager
def capture_segment_inputs() -> Iterator[list[SegmentInputs]]:
    """Collect the inputs of every `runner._segments_block` call inside the block. The runner's own
    block still runs and returns what it returned."""
    captured: list[SegmentInputs] = []
    original = runner._segments_block

    def wrapper(ctx, panel, residuals, weights, has_position, trade, cfg, **kwargs):
        if ctx.segments is None or panel.member is None or panel.bars_per_session != 1:
            raise ValueError("the member-only table needs settings and a daily membership panel")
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
            )
        )
        return original(ctx, panel, residuals, weights, has_position, trade, cfg, **kwargs)

    runner._segments_block = wrapper
    try:
        yield captured
    finally:
        runner._segments_block = original


def member_only_record(x: SegmentInputs) -> dict:
    """The `segments` block with the terciles cut over each session's members. Refuses a weight on
    a non-member: the segments would not add up to the pooled series."""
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
