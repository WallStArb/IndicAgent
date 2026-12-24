"""The member store (plan 2 T9): a ridge_multi book's member stack [n, m, K] on disk.

At full size (K about 240, n 5,530 sessions, m 12,857 names) the float32 stack is about 68 GB and
never fits in memory. S2 writes one member at a time as a float32 plane [n, m] (`write`), so only
one member's plane is resident; `finish` then transposes the planes, one row block at a time, into
a single row-major slab file [n, m, K] (one memmap) that the walker reads in increasing row blocks,
counts the present members per cell (`present`, the record's member coverage) and writes the
bit-packed availability [n, m, ceil(K / 8)]; the planes are deleted afterwards.

The float32 cast is the one `np.stack(columns, axis=2).astype(np.float32)` applies, member by
member, so the slab-backed stack equals the in-memory stack bit for bit. Storage only: no
statistic is computed here, and the store reads nothing but the planes S2 hands it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

SLAB_FILE = "stack.f32"
AVAILABILITY_FILE = "availability.bits"  # [n, m, ceil(K / 8)] uint8, np.unpackbits on axis 2


def _plane_path(directory: Path, k: int) -> Path:
    return directory / f"member_{k:04d}.f32"


class MemberStore:
    """Writes K member planes, then `finish` builds the row slabs. Planes must all be written,
    each exactly once, before `finish`."""

    def __init__(self, directory: Path, n: int, m: int, k: int) -> None:
        if n < 1 or m < 1 or k < 1:
            raise ValueError(f"a member store needs a positive shape, not {(n, m, k)}")
        if k > np.iinfo(np.uint8).max:
            raise ValueError(f"present counts are uint8: K {k} is too many members")
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise FileExistsError(f"the member store directory is not empty: {directory}")
        self.directory = directory
        self.shape = (n, m, k)
        self._written = np.zeros(k, dtype=bool)

    def write(self, k: int, plane: np.ndarray) -> None:
        """Member k's plane [n, m], cast to float32 and written to its own file."""
        n, m, _ = self.shape
        if plane.shape != (n, m):
            raise ValueError(f"member {k}: plane {plane.shape} is not {(n, m)}")
        if self._written[k]:
            raise ValueError(f"member {k} was already written")
        out = np.lib.format.open_memmap(
            _plane_path(self.directory, k), mode="w+", dtype=np.float32, shape=(n, m)
        )
        out[:] = plane.astype(np.float32)
        out.flush()
        del out
        self._written[k] = True

    def finish(self, block_rows: int) -> StoredStack:
        """Transposes the planes into the slab file block by block, then deletes them."""
        if not self._written.all():
            missing = np.flatnonzero(~self._written)
            raise ValueError(f"members not written before finish: {missing[:10].tolist()}")
        if block_rows < 1:
            raise ValueError(f"block_rows must be positive, not {block_rows}")
        n, m, k = self.shape
        planes = [
            np.load(_plane_path(self.directory, j), mmap_mode="r", allow_pickle=False)
            for j in range(k)
        ]
        slab = np.lib.format.open_memmap(
            self.directory / SLAB_FILE, mode="w+", dtype=np.float32, shape=(n, m, k)
        )
        bits = np.lib.format.open_memmap(
            self.directory / AVAILABILITY_FILE,
            mode="w+",
            dtype=np.uint8,
            shape=(n, m, (k + 7) // 8),
        )
        present = np.zeros((n, m), dtype=np.uint8)
        for lo in range(0, n, block_rows):
            hi = min(lo + block_rows, n)
            block = np.empty((hi - lo, m, k), dtype=np.float32)
            for j, plane in enumerate(planes):
                block[:, :, j] = plane[lo:hi]
            finite = np.isfinite(block)
            present[lo:hi] = finite.sum(axis=2, dtype=np.uint8)
            bits[lo:hi] = np.packbits(finite, axis=2)
            slab[lo:hi] = block
        slab.flush()
        bits.flush()
        del slab, bits, planes
        for j in range(k):
            _plane_path(self.directory, j).unlink()
        return StoredStack(self.directory, present)


class StoredStack:
    """A finished store as a `combiner_multi.RowSource`: rows [lo, hi) are read from the slab
    memmap into memory, so only the walker's blocks are resident."""

    def __init__(self, directory: Path, present: np.ndarray) -> None:
        self._slab = np.load(directory / SLAB_FILE, mmap_mode="r", allow_pickle=False)
        self.directory = directory
        self.present = present  # [n, m] uint8: the finite members of every cell

    @property
    def shape(self) -> tuple[int, int, int]:
        n, m, k = self._slab.shape
        return n, m, k

    def rows(self, lo: int, hi: int) -> np.ndarray:
        return np.array(self._slab[lo:hi])


# The run's memory estimate (plan 2 T10; review B4 of 2026-12-07). Each phase's term is the
# arrays it allocates, counted from the code and checked against tracemalloc at reduced shapes
# (tests/unit/research/test_book_run_memory.py: every phase within [1.0, 1.5] of its traced peak).
# Bytes per [n, m] cell the parent holds from S1 to the end: the Panel's open, close, volume, high
# and low (float64), its point-in-time member (bool) and sector (int16) grids, S1's residual bar
# and target (float64), R1's vol (float64), the store's present counts (uint8) and the power
# path's target and vol masks (bool).
_RESIDENT_CELL_BYTES = 5 * 8 + 1 + 2 + 2 * 8 + 8 + 1 + 2
# S2, per member, on top of the resident arrays: compute_members' float64 output, the float32
# plane written, and the member guards' temporaries (about two float64 planes); code read.
_S2_CELL_BYTES = 8 + 4 + 2 * 8
# persistent_book_timing past the combiner (construction weights, the horizon rule, the persistent
# HAC's per-cell products), the combined forecast included: 14.26 planes measured at 900 x 600 and
# 14.25 at 700 x 1,500, rounded up.
TIMING_PLANES = 15
# book_diagnostics.timing_excess: 5.13 planes measured at both shapes, rounded up (review N7).
EXCESS_PLANES = 6
# The walker's inner cross-validation holds, per held-out block, the float64 rows taken from the
# ring, the previous block's z still bound while the next is built, x - mu and the np.where
# output (four float64 copies) plus the isfinite mask (bool), so 4 * 8 + 1 bytes a cell.
_INNER_CV_CELL_BYTES = 4 * 8 + 1
# A replicate's own [n, m] float64 planes around the walker: its target and its vol.
_REPLICATE_PLANES = 2
# synthetic_members.replicate's transient while a calibration replicate is built: null_target's
# shock rows, their stack, the cumsum and the differenced plane (four float64 planes).
_CALIBRATION_TRANSIENT_PLANES = 4
# A calibration replicate held for common random numbers: combined, signal and null (float64)
# and valid (bool), per cell (plan 2 Group B sizing notes).
_CALIBRATION_REPLICATE_CELL_BYTES = 3 * 8 + 1
# S0 (todo 442; re-derived for the streamed read of plan 2 T9b). `snapshot._stream_stored` reads
# the stored feature columns in blocks of `column_block` columns, each block in symbol chunks of
# `chunk` names, and spills every finished column to a memmap (page cache, not counted). Its
# working set is one block's float32 [n, m] accumulators plus one chunk's rows and arrays. A row
# is an asyncpg Record of block + 2 fields: about 64 bytes of record and 32 a field (a Python
# float and its slot), at most one row per [n, m] cell. Per row, the scatter and slot-map index
# arrays and the float64 column around the float32 grids (code read, inside the traced bound),
# and per row and column the float32 array and its warmup-masked copy.
_S0_RECORD_BYTES = 64
_S0_FIELD_BYTES = 32
_S0_ROW_SCRATCH_BYTES = 96
# Held for all of S0, per [n, m] cell: build_panel's fetched per-symbol bar arrays (ts, open,
# close, volume, high, low), the book grid's five float64 price planes, and the dividend grid
# (two float64, one bool), built before the streaming for the coverage denominator (code read).
_S0_HELD_CELL_BYTES = 6 * 8 + 5 * 8 + 2 * 8 + 1
# After the streaming, per cell: the sector grid (int16), the member mask (bool), the two short
# interest planes and their np.where copies, and the traded mask (code read).
_S0_ASSEMBLY_CELL_BYTES = 2 + 1 + 4 * 8 + 1
# The shift diagnostic (runner._shift_diagnostic -> evaluate -> portfolio.plan_covariance) keeps
# one inverse covariance per refit position, at most [m, m] float64, and at a position builds the
# covariance, its condition check and the inverse (about four [m, m] float64 temporaries); code
# read, review of 2026-12-07. Past one worker evaluate pickles the plan into every task: the
# parent's copy, the feeder's pickled copy and one per worker, and each worker holds its own
# alpha, target and vol planes and its process. The [n, m] planes alive in the parent while it
# runs: the booked combined and weights, a shift's shifted alpha, the construction's rank and vol
# temporaries, plan_covariance's log returns and their ratio temporary, and the null series with
# its concatenate and median copies (about ten float64 planes, code read; no traced test yet:
# the shift diagnostic is being rerouted around the plan, its own lane, lead 2026-12-07).
_SHIFT_TRANSIENT_SQUARES = 4
_SHIFT_PLANES = 10
_SHIFT_WORKER_PLANES = 3


def walker_peak_bytes(
    n: int,
    m: int,
    k: int,
    *,
    block_rows: int,
    buffer_rows: int,
    inner_rows: int,
    read_cell_bytes: int = 4,
) -> int:
    """The peak of one `combiner_multi.walk_forward_ridge_multi` over a row source, in bytes: the
    prefix moments over every row plus one block's kernel output (cnt, four [k] sums and two
    packed [k(k+1)/2] pair sums a row, float64), the combined forecast (float64 [n, m]), the ring
    (float32 [buffer_rows, m, k]), one block read into it (`read_cell_bytes` a cell: 4 from the
    store, 12 from the member plant, whose rows are float64 cast to float32) and the inner
    cross-validation's copies of its largest held-out block (`inner_rows` rows). The ridge solves
    are [k, k] and not counted."""
    pairs = k * (k + 1) // 2
    moments_row = (1 + 4 * k + 2 * pairs) * 8
    moments = (n + 1 + block_rows + 1) * moments_row
    ring = buffer_rows * m * k * 4
    read = block_rows * m * k * read_cell_bytes
    inner = inner_rows * m * k * _INNER_CV_CELL_BYTES
    return moments + n * m * 8 + ring + read + inner


def replicate_peak_bytes(n: int, m: int, k: int, **walker) -> int:
    """One member-plant power replicate (power.run_member_replicate): its target and vol planes
    plus the larger of the walker on the plant's rows and the timing phase."""
    plane = n * m * 8
    walk = walker_peak_bytes(n, m, k, read_cell_bytes=12, **walker)
    return _REPLICATE_PLANES * plane + max(walk, TIMING_PLANES * plane)


def calibration_peak_bytes(n: int, m: int, k: int, *, panels: int, block_rows: int) -> int:
    """synthetic_members.calibrate: `panels` replicates held at once, plus the larger of one
    replicate's build transient and the member rows block (float64 [block_rows, m, k])."""
    held = panels * _CALIBRATION_REPLICATE_CELL_BYTES * n * m
    return held + max(_CALIBRATION_TRANSIENT_PLANES * n * m * 8, block_rows * m * k * 8)


def s0_stream_bytes(n: int, m: int, k: int, *, chunk: int, column_block: int) -> int:
    """The streamed read's working set (`snapshot._stream_stored`) of K stored columns on a
    [n, m] grid: one column block's accumulators and one symbol chunk's rows and arrays."""
    block = min(column_block, k)
    rows = n * min(chunk, m)
    record = _S0_RECORD_BYTES + (block + 2) * _S0_FIELD_BYTES
    return 4 * block * n * m + rows * (record + _S0_ROW_SCRATCH_BYTES + 2 * 4 * block)


def s0_peak_bytes(n: int, m: int, k: int, *, chunk: int, column_block: int) -> int:
    """S0's peak for a K-member book of stored features at the book's timeframe: the bars held
    throughout, plus the larger of the streamed read and the assembly after it. Kernel members
    and other timeframes are not derived; the runner refuses them before the ledger."""
    stream = s0_stream_bytes(n, m, k, chunk=chunk, column_block=column_block)
    return _S0_HELD_CELL_BYTES * n * m + max(stream, _S0_ASSEMBLY_CELL_BYTES * n * m)


def book_run_estimate(
    n: int,
    m: int,
    k: int,
    *,
    block_rows: int,
    buffer_rows: int,
    inner_rows: int,
    calibration_panels: int,
    workers: int,
    process_bytes: int,
    count_s0: bool = True,
    s0_read: tuple[int, int] | None = None,
    s0_names: int | None = None,
    shift_positions: int = 0,
) -> dict[str, int]:
    """The estimated peak of a ridge_multi run, in bytes, by phase (plan 2 T10). The phases run
    in turn, so the peak is the arrays held throughout plus the largest phase:
    - `s0`: the stored-feature read (before the resident arrays exist; counted alone);
    - `s2`: one member at a time into the store;
    - `calibration`: the power calibration's replicates, in the parent;
    - `power`: `workers` replicates; at one worker they run in the parent, at more each runs in
      its own process, which adds `process_bytes` (the interpreter and imports, the parent's own
      RSS at the check) per worker;
    - `s8`: S8's walker or its timing phase, whichever is larger, then the fold sinks;
    - `diagnostics`: the booked planes, the timing excess, a row block's copies and the sinks;
    - `shift`: the shift diagnostic's covariance plan, `shift_positions` [m, m] inverses at the
      bound of every name kept, plus a position's temporaries (in the parent, and past one
      worker also the pickled copy and one per worker), the parent's planes and, past one
      worker, each worker's planes and process.
    S0 reads `s0_names` names (the universe; m by default) with `s0_read`, its (symbol chunk,
    column block) sizes. `count_s0` False is the check after S0 has run (its arrays are gone by
    then; the `s0` term is 0).
    Memmapped pages (the slab, the masks) are page cache, which MemAvailable counts as
    available, and are not counted. S1's own transient is not counted (it runs before S2 on the
    resident arrays and is bounded by the replicate phase at this shape, derived)."""
    plane = n * m * 8
    walker = dict(block_rows=block_rows, buffer_rows=buffer_rows, inner_rows=inner_rows)
    replicate = replicate_peak_bytes(n, m, k, **walker)
    refits = -(-n // max(block_rows, 1))
    sinks = refits * (k * k + 4 * k) * 8
    phases = {
        "s2": _S2_CELL_BYTES * n * m,
        "calibration": calibration_peak_bytes(
            n, m, k, panels=calibration_panels, block_rows=block_rows
        ),
        "power": replicate if workers <= 1 else workers * (replicate + process_bytes),
        "s8": max(walker_peak_bytes(n, m, k, **walker), TIMING_PLANES * plane) + sinks,
        "diagnostics": (3 + EXCESS_PLANES) * plane + 4 * block_rows * m * k * 8 + sinks,
        # no refit position means no plan (a plan-free rule), so none of its [m, m] squares
        "shift": (shift_positions + _SHIFT_TRANSIENT_SQUARES if shift_positions else 0)
        * m
        * m
        * 8
        * (1 if workers <= 1 else workers + 2)
        + _SHIFT_PLANES * plane
        + (0 if workers <= 1 else workers * (_SHIFT_WORKER_PLANES * plane + process_bytes)),
    }
    resident = _RESIDENT_CELL_BYTES * n * m
    s0 = 0
    if count_s0:
        if s0_read is None:
            raise ValueError("counting S0 needs its chunk and column block sizes (s0_read)")
        chunk, column_block = s0_read
        names = m if s0_names is None else s0_names
        s0 = s0_peak_bytes(n, names, k, chunk=chunk, column_block=column_block)
    peak = max(s0, resident + max(phases.values()))
    return {"peak": peak, "s0": s0, "resident": resident, **phases}


def process_rss_bytes(status: Path = Path("/proc/self/status")) -> int:
    """This process's VmRSS, in bytes: the per-worker baseline of a forkserver pool's process
    (the interpreter and the research imports), read at the check."""
    for line in status.read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError(f"no VmRSS line in {status}")


def mem_available_bytes(meminfo: Path = Path("/proc/meminfo")) -> int:
    """MemAvailable from /proc/meminfo, in bytes; raises when the line is absent."""
    for line in meminfo.read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError(f"no MemAvailable line in {meminfo}")
