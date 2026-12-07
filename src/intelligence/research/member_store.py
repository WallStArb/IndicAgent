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
# The [n, m] float64 planes a ridge_multi run holds at S8's peak: S1's residual bar and target,
# vol, the combined forecast, the construction weights, the horizon-held weights and the
# timing test's per-cell products (two), counted from runner.run_book and book timing.
N_M_PLANES = 8
AVAILABILITY_FILE = "availability.bits"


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

    def availability(self) -> np.ndarray:
        """The bit-packed finite mask [n, m, ceil(K / 8)] (np.unpackbits along axis 2)."""
        return np.load(self.directory / AVAILABILITY_FILE, mmap_mode="r", allow_pickle=False)


def book_run_peak_bytes(n: int, m: int, k: int, *, block_rows: int, buffer_rows: int) -> int:
    """The estimated peak of a ridge_multi run's S7 and S8 on the store (plan 2 T10, risk 2's
    terms), in bytes: the prefix moments over every row and one block's kernel output (cnt, four
    [k] sums and two packed [k(k+1)/2] pair sums a row, float64), the walker's rolling buffer
    and the block read into it (float32 [rows, m, k]), the [n, m] float64 planes and the uint8
    present counts. The ridge solves are [k, k] and are not counted."""
    pairs = k * (k + 1) // 2
    moments_row = (1 + 4 * k + 2 * pairs) * 8
    moments = (n + 1 + block_rows + 1) * moments_row
    rows = (buffer_rows + block_rows) * m * k * 4
    planes = N_M_PLANES * n * m * 8 + n * m
    return moments + rows + planes


def mem_available_bytes(meminfo: Path = Path("/proc/meminfo")) -> int:
    """MemAvailable from /proc/meminfo, in bytes; raises when the line is absent."""
    for line in meminfo.read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError(f"no MemAvailable line in {meminfo}")
