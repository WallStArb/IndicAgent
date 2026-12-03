"""IC targets: the research kernel on S0 panels built in symbol chunks (D-18, D-19).

Every target is `panel.forward_returns`, never a return computed here (UD-25). Panels are built
with `end_exclusive = oos_start`; the kernel leaves the last `1 + horizon` rows NaN, so no target
exit row reaches the panel end, which is what makes D-19 hold by construction.

Forward returns are column-independent, so targets of symbol chunks stacked onto the union time
grid equal the targets of one unchunked panel exactly, provided each chunk's rows are adjacent in
the union grid (an interior skipped row would change which open the kernel pairs, so it raises).
"""

from __future__ import annotations

import dataclasses
import resource
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import structlog

from src.intelligence.measure.params import MeasureParams
from src.intelligence.research import snapshot
from src.intelligence.research.membership import apply_member_mask
from src.intelligence.research.panel import Panel, forward_returns

_logger = structlog.get_logger(__name__)


def check_horizon(tf: str, bars_per_session: int, horizon: int) -> None:
    """Refuse a horizon that cannot be measured cleanly on this clock."""
    if horizon < 1:
        raise ValueError(f"horizon must be >= 1, got {horizon}")
    if bars_per_session > 1 and horizon >= bars_per_session:
        raise ValueError(
            f"{tf} horizon {horizon} >= {bars_per_session} bars per session crosses a session; "
            "decay beyond a session is measured on the 1d clock (D-18)"
        )


def chunk_targets(panel: Panel, horizon: int) -> np.ndarray:
    """[n, m] kernel targets of one panel; intraday targets never cross a session. On a
    membership panel a non-member cell is NaN (no_fill), so it is out of every cross-section."""
    check_horizon(panel.tf, panel.bars_per_session, horizon)
    session = panel.session if panel.bars_per_session > 1 else None
    targets = forward_returns(np.asarray(panel.open), horizon, session=session)
    if panel.member is None:
        return targets
    return apply_member_mask(targets, panel.member, panel.bars_per_session)


@dataclasses.dataclass(frozen=True)
class TargetStack:
    tf: str
    bars_per_session: int
    timestamps: np.ndarray  # [n] union grid
    symbols: tuple[str, ...]
    session: np.ndarray  # [n] int session index on the union grid
    horizon: int
    targets: np.ndarray  # [n, m] float64
    valid: np.ndarray  # [n] bool, some chunk traded the slot
    end_exclusive: np.datetime64

    def valid_grid(self) -> np.ndarray:
        """[n, m] bool view of `valid` broadcast across symbols."""
        return np.broadcast_to(self.valid[:, None], self.targets.shape)

    def max_target_end(self) -> np.datetime64 | None:
        """Timestamp of the exit-open row of the latest finite target (row t + 1 + horizon)."""
        finite_rows = np.flatnonzero(np.isfinite(self.targets).any(axis=1))
        if finite_rows.size == 0:
            return None
        return self.timestamps[int(finite_rows[-1]) + 1 + self.horizon]


def stride(stack: TargetStack, params: MeasureParams) -> tuple[int, int]:
    """(row stride, bar stride) of a pooled cell at this stack's horizon, `pooled_rank_ic`'s
    `stride` and `bar_stride`: the bar stride is the horizon, so no two kept targets of one symbol
    overlap in time, and params.min_stride thins the kept rows."""
    return params.min_stride, stack.horizon


@dataclasses.dataclass(frozen=True)
class StackGrid:
    """The union grid of a panel set, before any target: everything a stack holds that does not
    depend on the horizon (`valid` is the union of the chunks' traded slots)."""

    tf: str
    bars_per_session: int
    timestamps: np.ndarray  # [n] union grid
    symbols: tuple[str, ...]
    session: np.ndarray  # [n] int session index on the union grid
    valid: np.ndarray  # [n] bool, some chunk traded the slot
    end_exclusive: np.datetime64
    chunk_rows: tuple[np.ndarray, ...]  # per panel, its rows on the union grid

    def valid_grid(self) -> np.ndarray:
        """[n, m] bool view of `valid` broadcast across symbols."""
        return np.broadcast_to(self.valid[:, None], (len(self.timestamps), len(self.symbols)))


def stack_grid(panels: list[Panel], end_exclusive: str | np.datetime64) -> StackGrid:
    """Validate the chunks and build their union grid; horizon-free, so a caller measuring
    several horizons builds it once and calls `stack_at_horizon` per horizon."""
    if not panels:
        raise ValueError("no panels to stack")
    tf, bps = panels[0].tf, panels[0].bars_per_session
    for panel in panels:
        if panel.tf != tf or panel.bars_per_session != bps:
            raise ValueError(
                f"chunks disagree on the clock: {panel.tf}/{panel.bars_per_session} "
                f"vs {tf}/{bps}"
            )
    symbols = tuple(s for panel in panels for s in panel.symbols)
    if len(set(symbols)) != len(symbols):
        raise ValueError("a symbol appears in more than one chunk")
    union = np.unique(np.concatenate([np.asarray(p.timestamps) for p in panels]))
    if len(union) % bps:
        raise ValueError(f"union grid of {len(union)} rows is not whole {bps}-bar sessions")
    n = len(union)
    valid = np.zeros(n, dtype=bool)
    chunk_rows = []
    for panel in panels:
        stamps = np.asarray(panel.timestamps)
        expected = union[(union >= stamps[0]) & (union <= stamps[-1])]
        if not np.array_equal(stamps, expected):
            missing = np.setdiff1d(expected, stamps)
            raise ValueError(
                f"chunk starting {panel.symbols[0]} skips grid row {missing[0]} inside its span; "
                "stacking would shift its targets"
            )
        rows = np.searchsorted(union, stamps)
        valid[rows] |= np.asarray(panel.valid)
        chunk_rows.append(rows)
    return StackGrid(
        tf=tf,
        bars_per_session=bps,
        timestamps=union,
        symbols=symbols,
        session=np.repeat(np.arange(n // bps), bps),
        valid=valid,
        end_exclusive=_as_datetime64(end_exclusive),
        chunk_rows=tuple(chunk_rows),
    )


def stack_at_horizon(grid: StackGrid, panels: list[Panel], horizon: int) -> TargetStack:
    """The grid's targets at one horizon: each chunk's kernel targets on its grid rows."""
    targets = np.full((len(grid.timestamps), len(grid.symbols)), np.nan)
    col = 0
    for panel, rows in zip(panels, grid.chunk_rows, strict=True):
        m = len(panel.symbols)
        targets[rows, col : col + m] = chunk_targets(panel, horizon)
        col += m
    return TargetStack(
        tf=grid.tf,
        bars_per_session=grid.bars_per_session,
        timestamps=grid.timestamps,
        symbols=grid.symbols,
        session=grid.session,
        horizon=horizon,
        targets=targets,
        valid=grid.valid,
        end_exclusive=grid.end_exclusive,
    )


def chunk_targets_rows(panel: Panel, horizon: int, lo: int, hi: int) -> np.ndarray:
    """Rows [lo, hi) of `chunk_targets(panel, horizon)`, bit for bit, from the panel's own rows
    [lo, hi + 1 + horizon): a target at row t reads opens at t + 1 and t + 1 + horizon only, so the
    chunk needs that overlap and nothing past it. `lo` and `hi` are whole sessions."""
    check_horizon(panel.tf, panel.bars_per_session, horizon)
    bps = panel.bars_per_session
    if lo % bps or hi % bps:
        raise ValueError(f"rows [{lo}, {hi}) are not whole {bps}-bar sessions")
    n = np.asarray(panel.open).shape[0]
    end = min(hi + 1 + horizon, n)
    opens = np.asarray(panel.open)[lo:end]
    # the session index only matters by equality, so the slice's own indices serve
    session = np.repeat(np.arange(lo // bps, -(-end // bps)), bps)[: end - lo] if bps > 1 else None
    targets = forward_returns(opens, horizon, session=session)[: hi - lo]
    if panel.member is None:
        return targets
    return apply_member_mask(targets, panel.member[lo // bps : hi // bps], bps)


def stack_rows_at_horizon(
    grid: StackGrid, panels: list[Panel], horizon: int, a: int, b: int
) -> np.ndarray:
    """[b - a, m] equal to `stack_at_horizon(grid, panels, horizon).targets[a:b]`, built from the
    panels' rows near [a, b) alone: the chunk's memory, not the grid's (todo 667). `a` and `b` are
    whole sessions of the union grid."""
    targets = np.full((b - a, len(grid.symbols)), np.nan)
    col = 0
    for panel, rows in zip(panels, grid.chunk_rows, strict=True):
        m = len(panel.symbols)
        lo, hi = int(np.searchsorted(rows, a)), int(np.searchsorted(rows, b))
        if hi > lo:
            targets[rows[lo:hi] - a, col : col + m] = chunk_targets_rows(panel, horizon, lo, hi)
        col += m
    return targets


def stack_targets(
    panels: list[Panel], horizon: int, end_exclusive: str | np.datetime64
) -> TargetStack:
    return stack_at_horizon(stack_grid(panels, end_exclusive), panels, horizon)


def _as_datetime64(value: str | np.datetime64) -> np.datetime64:
    if isinstance(value, np.datetime64):
        return value
    return np.datetime64(_utc(value).replace(tzinfo=None))


def _utc(text: str) -> datetime:
    return snapshot.utc(datetime.fromisoformat(text))


async def build_target_panels(
    dsn: str,
    out_dir: Path,
    symbols: list[str],
    tf: str,
    start: str,
    end_exclusive: str,
    oos_start: str,
    params: MeasureParams,
    membership_inputs: snapshot.MembershipInputs | None = None,
) -> list[Path]:
    """Build one read-only S0 panel per symbol chunk; returns the panel paths.

    The caller passes `end_exclusive = oos_start` (read from `alpha.validation.oos_start`). That
    is what makes D-19 hold by construction: the kernel leaves the last `1 + horizon` rows NaN,
    so no target window reaches oos_start. Later than oos_start is refused before any fetch
    (S0 refuses again). `membership_inputs` (todo 609 I1) gives every chunk panel its per-session
    member mask, so `chunk_targets` leaves a non-member NaN.
    """
    if _utc(end_exclusive) > _utc(oos_start):
        raise ValueError(f"end_exclusive {end_exclusive} is later than oos_start {oos_start}")
    ordered = sorted(symbols)
    size = params.symbol_chunk_size
    # Intraday chunks share one axis from the whole universe (todo 708): a chunk deriving its own
    # skips a session none of its names traded (chunk 80, SF, 2003-11-05) and stack_grid refuses it.
    # The axis comes from the calendar and two edge probes, not a scan of every bar (todo 709).
    axis = None
    if tf != "1d" and len(ordered) > size:
        axis = await snapshot.calendar_axis(
            dsn, symbols=ordered, tf=tf, start=start, end_exclusive=end_exclusive, chunk=size
        )
    paths: list[Path] = []
    total = -(-len(ordered) // size)
    for index, i in enumerate(range(0, len(ordered), size), start=1):
        t0 = time.monotonic()
        paths.append(
            await snapshot.build_panel(
                dsn,
                out_dir,
                symbols=ordered[i : i + size],
                tf=tf,
                start=start,
                end_exclusive=end_exclusive,
                membership_inputs=membership_inputs,
                axis=axis,
            )
        )
        _logger.info(
            "measure.panel_built",
            tf=tf,
            panel=index,
            of=total,
            first_symbol=ordered[i],
            seconds=round(time.monotonic() - t0, 1),
            peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
        )
    return paths
