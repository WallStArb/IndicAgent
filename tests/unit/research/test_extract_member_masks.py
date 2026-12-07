"""T17: the presence-only mask extractor (synthetic rows only; nothing reads the database)."""

from __future__ import annotations

import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from scripts.research import extract_member_masks as em

REPO = Path(__file__).resolve().parents[3]
DAYS = [datetime(2020, 1, 2, tzinfo=UTC) + timedelta(days=k) for k in range(6)]
SESSIONS = np.array([d.replace(tzinfo=None) for d in DAYS], dtype="datetime64[ns]")
SYMBOLS = ["AAA", "BBB", "CCC"]


def test_finite_mask_marks_only_present_finite_values():
    rows = [
        ("AAA", DAYS[0], 1.5),
        ("BBB", DAYS[0], None),
        ("CCC", DAYS[1], float("nan")),
        ("CCC", DAYS[2], float("inf")),
        ("BBB", DAYS[3], -2.0),
        ("ZZZ", DAYS[3], 1.0),  # off the grid
        ("AAA", DAYS[0] + timedelta(hours=1), 1.0),  # off the grid
    ]
    mask = em.finite_mask(rows, SESSIONS, SYMBOLS)
    expected = np.zeros((6, 3), dtype=bool)
    expected[0, 0] = expected[3, 1] = True
    assert mask.dtype == bool
    assert np.array_equal(mask, expected)


def test_duplicate_slot_and_naive_timestamp_are_refused():
    with pytest.raises(em.MaskExtractionRefused, match="duplicate"):
        em.finite_mask([("AAA", DAYS[0], 1.0), ("AAA", DAYS[0], 2.0)], SESSIONS, SYMBOLS)
    with pytest.raises(em.MaskExtractionRefused, match="naive"):
        em.presence_mask([("AAA", DAYS[0].replace(tzinfo=None))], SESSIONS, SYMBOLS)


def test_target_presence_needs_entry_and_exit_bars_and_the_coverage_floor():
    bars = np.ones((6, 3), dtype=bool)
    bars[3, 2] = False
    got = em.target_presence(bars, horizon=2, coverage_floor=0)
    # t has a target when bars exist at t+1 and t+3; the last h+1 = 3 sessions have none.
    expected = np.zeros((6, 3), dtype=bool)
    expected[:3] = True
    expected[0, 2] = False  # exit bar at t+3 = 3 missing
    expected[2, 2] = False  # entry bar at t+1 = 3 missing
    assert np.array_equal(got, expected)
    floored = em.target_presence(bars, horizon=2, coverage_floor=3)
    assert np.array_equal(floored[[0, 2]], np.zeros((2, 3), dtype=bool))
    assert floored[1].all()
    with pytest.raises(em.MaskExtractionRefused):
        em.target_presence(bars, horizon=0, coverage_floor=0)


def test_pack_round_trip_on_odd_shapes():
    rng = np.random.default_rng(7)
    for shape in ((1, 1), (5, 3), (13, 11)):
        mask = rng.random(shape) < 0.4
        assert np.array_equal(em.unpack(em.pack(mask), shape), mask)
    with pytest.raises(em.MaskExtractionRefused):
        em.pack(np.zeros((2, 2), dtype=np.float32))


def test_member_columns_refuses_a_missing_or_unsafe_column():
    assert em.member_columns({"columns": ["a_1", "b"]}) == ("a_1", "b")
    with pytest.raises(em.MaskExtractionRefused):
        em.member_columns({"members": 3})
    with pytest.raises(em.MaskExtractionRefused):
        em.member_columns({"columns": ['x"; DROP TABLE t; --']})


def test_write_masks_manifest_hashes_each_file_and_is_deterministic(tmp_path):
    rng = np.random.default_rng(3)
    masks = {"target": rng.random((6, 3)) < 0.5, "a_col": rng.random((6, 3)) < 0.5}
    kwargs = dict(
        sessions=SESSIONS,
        symbols=SYMBOLS,
        member_set_sha256="m",
        commit="c",
        horizon=5,
        coverage_floor=20,
    )
    one = em.write_masks(tmp_path / "one", masks, **kwargs)
    two = em.write_masks(tmp_path / "two", masks, **kwargs)
    assert one == two
    assert (tmp_path / "one" / "manifest.json").read_bytes() == (
        tmp_path / "two" / "manifest.json"
    ).read_bytes()
    assert set(one["files"]) == {"target", "a_col"}
    blob = (tmp_path / "one" / "a_col.bits").read_bytes()
    assert np.array_equal(em.unpack(blob, (6, 3)), masks["a_col"])
    with pytest.raises(em.MaskExtractionRefused, match="shape"):
        em.write_masks(tmp_path / "bad", {"x": np.zeros((2, 2), dtype=bool)}, **kwargs)


def test_the_extractor_imports_no_return_or_statistics_code():
    """Prereg 11: the extractor computes no return, target value, IC or correlation."""
    probe = (
        "import sys, scripts.research.extract_member_masks as m\n"
        "m.main.__code__\n"
        "bad = [k for k in sys.modules if k.startswith('src.intelligence.statistics')"
        " or k.startswith('src.intelligence.research')]\n"
        "print(','.join(bad))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe], cwd=REPO, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == ""
    source = Path(em.__file__).read_text()
    for banned in ("forward_returns", "intelligence.statistics", "spearman", "corrcoef", "log("):
        assert banned not in source.split('"""', 2)[2], banned


def test_sql_reads_presence_columns_only():
    assert "open" not in em._BAR_SQL and "close" not in em._BAR_SQL
    assert em._BAR_SQL.startswith("SELECT symbol, timestamp FROM market_data_ohlcv_tradeable")
    sql = em._FEATURE_SQL.format(column="a_col")
    assert sql.startswith('SELECT symbol, bar_ts, "a_col" FROM feature_vectors')
