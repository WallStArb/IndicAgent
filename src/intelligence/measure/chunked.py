"""Pooled rank IC over time chunks, bit-identical to the whole-grid path (todo 667).

`pooled_rank_ic` reads a dense [bars, names, width] feature block and a dense [bars, names]
target per horizon. At 5m that is 435,666 bars x 5,192 names: one column is 18 GB. The statistic
itself touches far fewer rows: the stride keeps rows `complete[positions]` of a strided set, and
ranks, IC, p-value and bootstrap read only those. So a time-chunked run needs three things from
the whole set and nothing else:

1. the column std over every observation row, to decide which columns are live (below the
   degenerate threshold a column is dropped). `numpy.nanstd` over a block of two or more columns
   adds row by row, so a sequential accumulation across chunks (the running sum carried in as the
   first row of each chunk's reduction) reproduces its bits exactly; a single column sums
   pairwise and is refused (feature blocks never hold one, `ic_measure.feature_blocks`).
2. the global observation index of every row, so the bar stride (rows whose grid row is a
   multiple of the horizon) and the row stride (every `stride`-th kept row) keep exactly the rows
   the whole-grid positions keep: a running count of kept rows per horizon crosses chunk edges.
3. the strided complete rows, gathered (`cell_from_selection` then runs the unchanged statistic).

Memory is chunk rows x names x (width + horizons) plus the gathered strided N x live width per
horizon (todo 667 memory model), never bars x names. Chunks are time blocks of the grid;
a target at row t reads opens up to row t + 1 + horizon, so the chunk source builds each chunk's
targets with that overlap (rows past the chunk read, never scored twice: a row belongs to one
chunk by its own index).
"""

from __future__ import annotations

import dataclasses
import hashlib
import warnings
from collections.abc import Callable, Iterator, Mapping, Sequence

import numpy as np

from src.intelligence.measure.ic import (
    IcCell,
    _column_blocks,
    cell_from_selection,
    empty_cell,
)
from src.intelligence.measure.monitoring import MonitorWindow
from src.intelligence.measure.params import MeasureParams
from src.intelligence.measure.targets import (
    StackGrid,
    check_horizon,
    stack_grid,
    stack_rows_at_horizon,
)
from src.intelligence.measure.term_structure import TermStructure
from src.intelligence.research.panel import Panel


@dataclasses.dataclass(frozen=True)
class TimeChunk:
    """Grid rows [row0, row0 + n) of one feature block and the targets of those rows."""

    row0: int
    features: np.ndarray  # [n, m, k]
    existing: np.ndarray  # [n, m] bool: traded bar and a feature row (`existing_rows`)
    targets: Mapping[int, np.ndarray]  # horizon -> [n, m], NaN where no target

    def __post_init__(self) -> None:
        # numpy sums float32 in buffered blocks with a float64 accumulator, so only float64 rows
        # reproduce numpy's std bit for bit (and the measure's long-form fetch is float64).
        if self.features.dtype != np.float64:
            raise ValueError(f"time chunks hold float64 features, got {self.features.dtype}")

    def observations(self) -> np.ndarray:
        """[rows, k] features of the existing slots in (bar, symbol) row-major order."""
        n, m, k = self.features.shape
        return self.features.reshape(n * m, k)[self.existing.reshape(n * m)]


# A re-iterable source: every call yields the same chunks in time order. The passes below call
# it more than once (std, std again, gather), so it must refetch or replay, not consume.
ChunkSource = Callable[[], Iterator[TimeChunk]]


def _sequential_sum(running: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """`running + rows[0] + rows[1] + ...` added one row at a time, the order numpy uses for a
    multi-column `sum(axis=0)`: the running sum is the first row of the reduction."""
    stacked = np.empty((rows.shape[0] + 1, rows.shape[1]))
    stacked[0] = running
    stacked[1:] = rows
    out: np.ndarray = np.add.reduce(stacked, axis=0)
    return out


def column_std_chunked(source: ChunkSource, k: int) -> np.ndarray:
    """`np.nanstd(X, axis=0, dtype=float64)` of the observation rows of a block, bit for bit,
    computed over chunks in two passes of the source (`prepare_features`' column blocks, so the
    same calls on the same columns). NaN for a column with no finite value, as numpy gives."""
    if k < 2:
        raise ValueError(
            "a chunked std needs a block of at least two columns (numpy sums one pairwise)"
        )
    spans = list(_column_blocks(k))
    std = np.full(k, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=RuntimeWarning)
        total = np.zeros(k)
        count = np.zeros(k, dtype=np.int64)
        for chunk in source():
            obs = chunk.observations()
            nan = np.isnan(obs)
            count += (~nan).sum(axis=0)
            for first, stop in spans:
                total[first:stop] = _sequential_sum(
                    total[first:stop], np.where(nan[:, first:stop], 0.0, obs[:, first:stop])
                )
        mean = total / count
        squares = np.zeros(k)
        for chunk in source():
            obs = chunk.observations()
            nan = np.isnan(obs)
            for first, stop in spans:
                deviation = np.where(nan[:, first:stop], 0.0, obs[:, first:stop] - mean[first:stop])
                squares[first:stop] = _sequential_sum(squares[first:stop], deviation * deviation)
        variance = squares / count
        variance[count <= 0] = np.nan
        std[:] = np.sqrt(variance)
    return std


def family_complete_chunked(
    sources: Sequence[ChunkSource], widths: Sequence[int], params: MeasureParams
) -> np.ndarray:
    """The `FamilyCompleteness` of a feature family over chunks: per observation row, every live
    feature of every block finite, `live` judged per block over all rows as `prepare_features`
    judges it. One bool per observation row (0.6 GB at 5m)."""
    complete: np.ndarray | None = None
    for source, k in zip(sources, widths, strict=True):
        live = column_std_chunked(source, k) >= params.degenerate_std
        parts = [np.isfinite(c.observations()[:, live]).all(axis=1) for c in source()]
        block = np.concatenate(parts) if parts else np.zeros(0, dtype=bool)
        complete = block if complete is None else complete & block
    if complete is None:
        raise ValueError("FamilyCompleteness has no blocks")
    return complete


@dataclasses.dataclass
class _Gather:
    """One horizon's running selection."""

    kept: int = 0  # rows past the bar stride so far (global)
    n_full: int = 0  # complete finite pairs before the row stride
    parts_x: list[np.ndarray] = dataclasses.field(default_factory=list)
    parts_y: list[np.ndarray] = dataclasses.field(default_factory=list)


def pooled_cells_chunked(
    source: ChunkSource,
    names: tuple[str, ...],
    horizons: Sequence[int],
    bar_strides: Mapping[int, int],
    params: MeasureParams,
    *,
    stride: int,
    complete: np.ndarray | None = None,
    bootstrap: Callable[[int], bool] = lambda index: True,
) -> list[IcCell]:
    """`pooled_rank_ic_prepared` for each horizon, over chunks: same cells, same bits.

    `complete` is the family's row completeness (`family_complete_chunked`), one bool per
    observation row, or None to judge completeness from this block alone. `bar_strides[h]` is the
    horizon's bar stride (`targets.stride`); `bootstrap(index)` says whether the index-th horizon
    gets a bootstrap interval."""
    k = len(names)
    std = column_std_chunked(source, k)
    live = std >= params.degenerate_std
    n_degenerate = int((~live).sum())
    horizons = tuple(horizons)
    if not live.any():
        return [
            empty_cell(names, n_degenerate, stride=stride, bar_stride=bar_strides[h], k=k)
            for h in horizons
        ]
    gathers = {h: _Gather() for h in horizons}
    offset = 0
    for chunk in source():
        obs = chunk.observations()
        rows = obs.shape[0]
        finite = np.isfinite(obs[:, live]).all(axis=1)
        if complete is not None:
            mask = complete[offset : offset + rows]
            if (mask & ~finite).any():
                raise ValueError(
                    "complete admits a row with a non-finite live feature in this block"
                )
            family = mask
        else:
            family = finite
        n, m = chunk.existing.shape
        # grid row of each observation, row-major as `observation_bars`
        bars = np.repeat(np.arange(chunk.row0, chunk.row0 + n, dtype=np.int64), m)[
            chunk.existing.reshape(n * m)
        ]
        live_obs = obs[:, live]
        for h in horizons:
            gather = gathers[h]
            y = chunk.targets[h].reshape(n * m)[chunk.existing.reshape(n * m)]
            ok = np.isfinite(y) & family
            gather.n_full += int(ok.sum())
            bar_stride = bar_strides[h]
            kept = np.flatnonzero(bars % bar_stride == 0) if bar_stride > 1 else np.arange(rows)
            rank = gather.kept + np.arange(len(kept))  # position among all kept rows
            gather.kept += len(kept)
            strided = kept[rank % stride == 0]
            chosen = strided[ok[strided]]
            if len(chosen):
                gather.parts_x.append(live_obs[chosen])
                gather.parts_y.append(y[chosen])
        offset += rows
    if complete is not None and offset != len(complete):
        raise ValueError(f"complete has {len(complete)} rows, the chunks hold {offset}")
    cells = []
    for index, h in enumerate(horizons):
        gather = gathers[h]
        n_valid = sum(len(part) for part in gather.parts_y)
        selected = None
        if n_valid >= params.min_obs and n_valid > 2:
            # Column-major, as `ic._live_columns` lays it out: the downstream sums add along axis 0.
            x = np.empty((n_valid, int(live.sum())), dtype=np.float64, order="F")
            first = 0
            for i, part in enumerate(gather.parts_x):
                x[first : first + len(part)] = part
                first += len(part)
                gather.parts_x[i] = None  # type: ignore[call-overload]  # freed as it is copied
            selected = (x, np.concatenate(gather.parts_y))
        cells.append(
            cell_from_selection(
                names,
                live,
                n_degenerate,
                gather.n_full,
                n_valid,
                selected,
                stride=stride,
                bar_stride=bar_strides[h],
                params=params,
                bootstrap=bootstrap(index),
            )
        )
        gather.parts_x.clear()
        gather.parts_y.clear()
    return cells


def chunk_size(grid: StackGrid, rows_per_chunk: int) -> int:
    """Grid rows per time block: `rows_per_chunk` rounded up to whole sessions, at least two."""
    bps = grid.bars_per_session
    return max(-(-rows_per_chunk // bps), 2) * bps


def max_target_end_chunked(
    grid: StackGrid, panels: list[Panel], horizon: int, rows_per_chunk: int
) -> np.datetime64 | None:
    """`TargetStack.max_target_end` without the stack: the exit-open timestamp of the latest row
    with any finite target at this horizon, found block by block."""
    n, size, last = len(grid.timestamps), chunk_size(grid, rows_per_chunk), None
    for a in range(0, n, size):
        b = min(a + size, n)
        finite = np.flatnonzero(
            np.isfinite(stack_rows_at_horizon(grid, panels, horizon, a, b)).any(axis=1)
        )
        if finite.size:
            last = a + int(finite[-1])
    return None if last is None else grid.timestamps[last + 1 + horizon]


def grid_chunks(
    grid: StackGrid,
    panels: list[Panel],
    horizons: Sequence[int],
    present: np.ndarray,
    fetch_rows: Callable[[int, int], np.ndarray],
    rows_per_chunk: int,
) -> ChunkSource:
    """The chunk source of a stacked grid: time blocks of `rows_per_chunk` grid rows (rounded up
    to whole sessions), the feature rows `fetch_rows(a, b)` -> [b - a, m, k] of each, the slots
    that exist (traded bar and a feature row) and the kernel targets of each horizon from the
    panels' rows near the block (`stack_rows_at_horizon`)."""
    n = len(grid.timestamps)
    size = chunk_size(grid, rows_per_chunk)

    def source() -> Iterator[TimeChunk]:
        for a in range(0, n, size):
            b = min(a + size, n)
            yield TimeChunk(
                row0=a,
                features=fetch_rows(a, b),
                existing=grid.valid[a:b, None] & present[a:b],
                targets={h: stack_rows_at_horizon(grid, panels, h, a, b) for h in horizons},
            )

    return source


def term_structure_chunked(
    panels: list[Panel],
    feature_names: tuple[str, ...],
    horizons: tuple[int, ...],
    end_exclusive: str,
    params: MeasureParams,
    *,
    present: np.ndarray,
    fetch_rows: Callable[[int, int], np.ndarray],
    rows_per_chunk: int,
    complete: np.ndarray | None = None,
    wrap: Callable[[ChunkSource], ChunkSource] = lambda source: source,
) -> TermStructure:
    """`term_structure` over time chunks: the same TermStructure, bit for bit, holding
    `rows_per_chunk` grid rows of features and targets at a time instead of the whole grid."""
    for horizon in horizons:
        check_horizon(panels[0].tf, panels[0].bars_per_session, horizon)
    grid = stack_grid(panels, end_exclusive)
    source = wrap(grid_chunks(grid, panels, horizons, present, fetch_rows, rows_per_chunk))
    bar_strides = {h: h for h in horizons}  # `targets.stride`: the bar stride is the horizon
    cells = pooled_cells_chunked(
        source,
        tuple(feature_names),
        horizons,
        bar_strides,
        params,
        stride=params.min_stride,
        complete=complete,
        bootstrap=lambda index: index == 0,
    )
    k, n_h = len(feature_names), len(horizons)
    ic = np.full((k, n_h), np.nan)
    n_obs = np.zeros((k, n_h), dtype=np.int64)
    p_value = np.full((k, n_h), np.nan)
    for h_idx, cell in enumerate(cells):
        ic[:, h_idx], n_obs[:, h_idx], p_value[:, h_idx] = cell.ic, cell.n_independent, cell.p_value
    magnitude = np.where(np.isfinite(ic), np.abs(ic), -np.inf)
    best = np.argmax(magnitude, axis=1)
    has_any = np.isfinite(ic).any(axis=1)
    peak = np.where(has_any, np.asarray(horizons)[best], 0)
    return TermStructure(
        features=tuple(feature_names),
        horizons=tuple(horizons),
        ic=ic,
        n_obs=n_obs,
        p_value=p_value,
        peak_horizon=peak,
        proposer_cell=cells[0],
    )


def digesting(source: ChunkSource, names: Sequence[str], digests: dict[str, str]) -> ChunkSource:
    """The same chunks, with every feature column's digest taken as it streams by. The grid
    column `[n, m]` hashes the same bytes whether it arrives whole or by time blocks, because rows
    are the outer axis. After a full pass a name missing from `digests` is recorded; a name present
    must agree, else the feature rows moved between passes and the run stops (`ValueError`)."""

    def wrapped() -> Iterator[TimeChunk]:
        hashers = {name: hashlib.sha256(name.encode() + b"\x00") for name in names}
        for chunk in source():
            for i, name in enumerate(names):
                hashers[name].update(
                    np.ascontiguousarray(chunk.features[:, :, i], dtype=np.float64)
                )
            yield chunk
        for name, hasher in hashers.items():
            digest = hasher.hexdigest()
            if digests.setdefault(name, digest) != digest:
                raise ValueError(f"feature {name!r} changed between fetches; rerun")

    return wrapped


def masked(source: ChunkSource, mask_rows: Callable[[int, int], np.ndarray]) -> ChunkSource:
    """The same chunks over a subset of the rows that exist: `mask_rows(a, b)` [b - a, m] bool
    is ANDed into each chunk's `existing` (one regime label's rows, say), so the statistic runs on
    that row set exactly as `observation_rows(row_mask=...)` selects it."""

    def wrapped() -> Iterator[TimeChunk]:
        for chunk in source():
            n = chunk.features.shape[0]
            yield dataclasses.replace(
                chunk, existing=chunk.existing & mask_rows(chunk.row0, chunk.row0 + n)
            )

    return wrapped


def monitor_windows(
    grid: StackGrid,
    panels: list[Panel],
    horizon: int,
    present: np.ndarray,
    fetch_rows: Callable[[int, int], np.ndarray],
    per_window: int,
) -> Iterator[MonitorWindow]:
    """The monitoring windows of `member_ic_over_time` (`per_window` whole sessions, a short
    trailing one kept), one at a time: grid rows [lo, hi) of the members' features, the window's
    targets from the panels' rows near it, and the rows that exist."""
    bps = grid.bars_per_session
    n_sessions = len(grid.timestamps) // bps
    for first in range(0, n_sessions, per_window):
        last = min(first + per_window, n_sessions)
        lo, hi = first * bps, last * bps
        yield MonitorWindow(
            lo=lo,
            start=grid.timestamps[lo],
            sessions=last - first,
            features=fetch_rows(lo, hi),
            targets=stack_rows_at_horizon(grid, panels, horizon, lo, hi),
            valid=grid.valid[lo:hi, None] & present[lo:hi],
        )


def window_ends_chunked(
    grid: StackGrid, panels: list[Panel], horizon: int, per_window: int
) -> list[np.datetime64]:
    """The latest target exit bar of each monitoring window (`_window_ends`'s rule): the exit
    open of the last row with a finite target, else the window's last bar."""
    bps = grid.bars_per_session
    n_sessions = len(grid.timestamps) // bps
    ends = []
    for first in range(0, n_sessions, per_window):
        lo, hi = first * bps, min(first + per_window, n_sessions) * bps
        finite = np.flatnonzero(
            np.isfinite(stack_rows_at_horizon(grid, panels, horizon, lo, hi)).any(axis=1)
        )
        row = lo + int(finite[-1]) + 1 + horizon if finite.size else hi - 1
        ends.append(grid.timestamps[row])
    return ends


def digesting_windows(
    windows: Iterator[MonitorWindow], names: Sequence[str], digests: dict[str, str]
) -> Iterator[MonitorWindow]:
    """The same windows with each member column hashed as it streams by, compared on exhaustion
    exactly as `digesting` does (windows tile the grid rows in order, so the bytes are the
    whole-grid column's)."""
    hashers = {name: hashlib.sha256(name.encode() + b"\x00") for name in names}
    for window in windows:
        for i, name in enumerate(names):
            hashers[name].update(np.ascontiguousarray(window.features[:, :, i], dtype=np.float64))
        yield window
    for name, hasher in hashers.items():
        digest = hasher.hexdigest()
        if digests.setdefault(name, digest) != digest:
            raise ValueError(f"feature {name!r} changed between fetches; rerun")
