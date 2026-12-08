"""Plan 2 T9: the member store equals the in-memory stack bit for bit."""

from __future__ import annotations

import numpy as np
import pytest

from src.intelligence.research.combiner_multi import ArraySource
from src.intelligence.research.member_store import AVAILABILITY_FILE, MemberStore


def _columns(n=37, m=11, k=13, seed=3):
    rng = np.random.default_rng(seed)
    cols = []
    for _ in range(k):
        c = rng.standard_normal((n, m))  # float64, so the cast to float32 is exercised
        c[rng.random((n, m)) < 0.2] = np.nan
        cols.append(c)
    return cols


@pytest.mark.parametrize("block_rows", [1, 5, 37, 100])
def test_slabs_equal_the_in_memory_stack(tmp_path, block_rows):
    cols = _columns()
    expected = np.stack(cols, axis=2).astype(np.float32)
    store = MemberStore(tmp_path / "s", *expected.shape)
    for k in reversed(range(len(cols))):  # write order does not matter
        store.write(k, cols[k])
    stored = store.finish(block_rows)
    assert stored.shape == expected.shape
    n = expected.shape[0]
    whole = stored.rows(0, n)
    assert whole.dtype == np.float32
    assert np.array_equal(whole, expected, equal_nan=True)
    assert np.array_equal(stored.rows(4, 9), ArraySource(expected).rows(4, 9), equal_nan=True)
    assert np.array_equal(stored.present, np.isfinite(expected).sum(axis=2))
    packed = np.load(stored.directory / AVAILABILITY_FILE, allow_pickle=False)
    bits = np.unpackbits(packed, axis=2, count=expected.shape[2])
    assert np.array_equal(bits.astype(bool), np.isfinite(expected))
    # the planes are gone; only the slab and the availability remain
    assert sorted(p.name for p in (tmp_path / "s").iterdir()) == sorted(
        ["stack.f32", AVAILABILITY_FILE]
    )


def test_the_member_store_refusals(tmp_path):
    cols = _columns(k=2)
    store = MemberStore(tmp_path / "s", 37, 11, 2)
    with pytest.raises(ValueError, match="not"):
        store.write(0, cols[0][:5])
    store.write(0, cols[0])
    with pytest.raises(ValueError, match="already written"):
        store.write(0, cols[0])
    with pytest.raises(ValueError, match="not written before finish"):
        store.finish(4)
    with pytest.raises(FileExistsError):
        MemberStore(tmp_path / "s", 37, 11, 2)
    with pytest.raises(ValueError, match="uint8"):
        MemberStore(tmp_path / "t", 3, 3, 256)


def test_the_walker_term_counts_the_kernel_outputs_the_ring_and_the_inner_copies():
    """T10: the moments term equals the kernel's own outputs (prefix over every row plus one
    block's output); then the combined plane, the ring and one block of float32 rows, and the
    inner cross-validation's four float64 copies and mask of its held-out block. The traced
    peaks are tests/unit/research/test_book_run_memory.py's."""
    from src.intelligence.research.combiner_multi import _row_moments_multi_kernel
    from src.intelligence.research.member_store import walker_peak_bytes

    n, m, k, block, buffer, inner = 30, 7, 5, 4, 11, 3
    rng = np.random.default_rng(1)
    parts = _row_moments_multi_kernel(
        rng.standard_normal((block, m, k)).astype(np.float32), rng.standard_normal((block, m))
    )
    per_row = sum(p.nbytes for p in parts) // (block + 1)
    expected = (
        (n + 1 + block + 1) * per_row
        + n * m * 8
        + (buffer + block) * m * k * 4
        + inner * m * k * (4 * 8 + 1)
    )
    got = walker_peak_bytes(n, m, k, block_rows=block, buffer_rows=buffer, inner_rows=inner)
    assert got == expected


def test_process_rss_reads_status(tmp_path):
    from src.intelligence.research.member_store import process_rss_bytes

    f = tmp_path / "status"
    f.write_text("Name: x\nVmRSS:    2048 kB\n")
    assert process_rss_bytes(f) == 2048 * 1024
    f.write_text("Name: x\n")
    with pytest.raises(RuntimeError, match="VmRSS"):
        process_rss_bytes(f)


def test_mem_available_reads_meminfo(tmp_path):
    from src.intelligence.research.member_store import mem_available_bytes

    f = tmp_path / "meminfo"
    f.write_text("MemTotal: 10 kB\nMemAvailable:    2048 kB\n")
    assert mem_available_bytes(f) == 2048 * 1024
    f.write_text("MemTotal: 10 kB\n")
    with pytest.raises(RuntimeError, match="MemAvailable"):
        mem_available_bytes(f)
