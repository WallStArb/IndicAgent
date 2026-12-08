"""T17: the presence-only mask extractor (synthetic rows only; nothing reads the database)."""

from __future__ import annotations

import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from scripts.ops import extract_member_masks as em

REPO = Path(__file__).resolve().parents[3]
DAYS = [datetime(2020, 1, 2, tzinfo=UTC) + timedelta(days=k) for k in range(6)]
SESSIONS = np.array([d.replace(tzinfo=None) for d in DAYS], dtype="datetime64[ns]")
SYMBOLS = ["AAA", "BBB", "CCC"]


class _Poison:
    """A value that fails on any read: a row carrying one proves the mask path never reads it."""

    def __float__(self):
        raise AssertionError("a feature value was read")

    def __bool__(self):
        raise AssertionError("a feature value was read")

    def __eq__(self, other):
        raise AssertionError("a feature value was read")

    __hash__ = None


class _ListConn:
    """Answers each chunk with its symbols' rows; an unknown symbol's rows come with the first
    chunk, as off-grid rows."""

    def __init__(self, rows):
        self.rows, self.calls = rows, 0

    async def fetch(self, sql, symbols, start, end):
        self.calls += 1
        return [
            r for r in self.rows if r[0] in symbols or (self.calls == 1 and r[0] not in SYMBOLS)
        ]


def _presence(rows, chunk=2):
    """The extractor's placement of one read (`_read_presence`) on the rows the read returned."""
    import asyncio

    return asyncio.run(
        em._read_presence(_ListConn(rows), "sql", SESSIONS, SYMBOLS, None, None, chunk)
    )


def test_presence_mask_marks_the_rows_the_read_returned_and_reads_no_value():
    rows = [("AAA", DAYS[0]), ("BBB", DAYS[3])]
    mask = _presence(rows)
    expected = np.zeros((6, 3), dtype=bool)
    expected[0, 0] = expected[3, 1] = True
    assert mask.dtype == bool
    assert np.array_equal(mask, expected)
    poisoned = [(s, t, _Poison()) for s, t in rows]
    assert np.array_equal(_presence(poisoned), expected)


def test_off_grid_rows_are_counted_and_refused():
    rows = [
        ("AAA", DAYS[0]),
        ("ZZZ", DAYS[3]),  # unknown symbol
        ("AAA", DAYS[1] + timedelta(hours=1)),  # not a session stamp
    ]
    with pytest.raises(em.MaskExtractionRefused, match="2 read rows land on no grid slot"):
        _presence(rows)


def test_duplicate_slot_and_naive_timestamp_are_refused():
    with pytest.raises(em.MaskExtractionRefused, match="duplicate"):
        _presence([("AAA", DAYS[0]), ("AAA", DAYS[0])])
    with pytest.raises(em.MaskExtractionRefused, match="naive"):
        _presence([("AAA", DAYS[0].replace(tzinfo=None))])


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
    with pytest.raises(em.MaskExtractionRefused, match="named 'target'"):
        em.member_columns({"columns": ["a", em.TARGET_NAME]})


def _write_masks(out, masks, **kwargs):
    """The extractor's writers in its order: each mask as it completes, the manifest last."""
    out.mkdir(parents=True)
    shape = (len(kwargs["sessions"]), len(kwargs["symbols"]))
    files = {name: em.write_mask(out, name, masks[name], shape) for name in masks}
    return em.write_manifest(out, files, **kwargs)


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
    one = _write_masks(tmp_path / "one", masks, **kwargs)
    two = _write_masks(tmp_path / "two", masks, **kwargs)
    assert one == two
    assert (tmp_path / "one" / "manifest.json").read_bytes() == (
        tmp_path / "two" / "manifest.json"
    ).read_bytes()
    assert set(one["files"]) == {"target", "a_col"}
    assert one["target_mask"] == em.TARGET_MASK_NOTE and "upper bound" in one["target_mask"]
    blob = (tmp_path / "one" / "a_col.bits").read_bytes()
    assert np.array_equal(em.unpack(blob, (6, 3)), masks["a_col"])
    with pytest.raises(em.MaskExtractionRefused, match="shape"):
        _write_masks(tmp_path / "bad", {"x": np.zeros((2, 2), dtype=bool)}, **kwargs)


def test_the_extractor_imports_no_return_or_statistics_code():
    """Prereg 11: the extractor computes no return, target value, IC or correlation."""
    probe = (
        "import sys, scripts.ops.extract_member_masks as m\n"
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
    """No value leaves the database: both reads select (symbol, timestamp) only, and the member
    read's finite test is a SQL predicate."""
    assert "open" not in em._BAR_SQL and "close" not in em._BAR_SQL
    assert em._BAR_SQL.startswith("SELECT symbol, timestamp FROM market_data_ohlcv_tradeable")
    sql = em._FEATURE_SQL.format(column="a_col")
    assert sql == (
        "SELECT symbol, bar_ts FROM feature_vectors "
        "WHERE tf = '1d' AND symbol = ANY($1) AND bar_ts >= $2 AND bar_ts < $3 "
        'AND "a_col" IS NOT NULL '
        "AND \"a_col\"::float8 NOT IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8)"
    )
    select_list = sql.split(" FROM ", 1)[0]
    assert select_list == "SELECT symbol, bar_ts"


class _RecordingConn:
    """A connection that records every query and answers with (symbol, timestamp) rows only."""

    def __init__(self, bars, features):
        self.sql: list[str] = []
        self.bars, self.features = bars, features

    async def fetch(self, sql, symbols, start, end):
        self.sql.append(sql)
        source = self.bars if "market_data_ohlcv_tradeable" in sql else self.features
        return [r for r in source if r[0] in symbols]

    async def close(self):
        pass


def _patch_db(monkeypatch, conn, stage):
    import src.config.config_service as config_service
    import src.config.settings as settings
    import src.core.database_manager as database_manager

    class _Settings:
        database_url = "postgresql+asyncpg://x/y"
        guarded_stage = stage

    class _Config:
        def __init__(self, dsn):
            pass

        async def get(self, key, default=None):
            return 2

    async def _connect(dsn):
        return conn

    monkeypatch.setattr(settings, "Settings", _Settings)
    monkeypatch.setattr(config_service, "ConfigService", _Config)
    monkeypatch.setattr(database_manager, "connect_with_codecs", _connect)


def _args(tmp_path, columns=("a_col", "b_col")):
    import argparse
    import json

    grid = tmp_path / "grid.npz"
    np.savez(grid, sessions=SESSIONS, symbols=np.array(SYMBOLS))
    member_set = tmp_path / "member_set.json"
    member_set.write_text(json.dumps({"columns": list(columns)}))
    return argparse.Namespace(
        member_set=str(member_set),
        grid=str(grid),
        out=str(tmp_path / "out"),
        horizon=2,
        coverage_floor=0,
    )


def test_extract_reads_presence_only_through_the_pinned_sql(tmp_path, monkeypatch):
    """The whole database path on a recording connection: every member query is the pinned
    presence SQL, rows carry no value, and the masks are their presence."""
    import asyncio

    bars = [(s, d) for s in SYMBOLS for d in DAYS]
    features = [("AAA", DAYS[0]), ("CCC", DAYS[4])]
    conn = _RecordingConn(bars, features)
    _patch_db(monkeypatch, conn, em.GUARDED_STAGE)
    manifest = asyncio.run(em.extract(_args(tmp_path)))
    feature_sql = [q for q in conn.sql if "feature_vectors" in q]
    assert sorted(set(feature_sql)) == sorted(
        em._FEATURE_SQL.format(column=c) for c in ("a_col", "b_col")
    )
    assert all(q.split(" FROM ", 1)[0] == "SELECT symbol, bar_ts" for q in feature_sql)
    blob = (tmp_path / "out" / "a_col.bits").read_bytes()
    expected = np.zeros((6, 3), dtype=bool)
    expected[0, 0] = expected[4, 2] = True
    assert np.array_equal(em.unpack(blob, (6, 3)), expected)
    assert manifest["target_mask"] == em.TARGET_MASK_NOTE


def test_extract_refuses_outside_its_guarded_stage(tmp_path, monkeypatch):
    import asyncio

    conn = _RecordingConn([], [])
    _patch_db(monkeypatch, conn, "")
    with pytest.raises(SystemExit, match="GUARDED_STAGE=member_masks"):
        asyncio.run(em.extract(_args(tmp_path)))
    assert conn.sql == []


# Pinned at bf3be6107 (the whole-run implementation, before T17's streaming rewrite): the SHA-256
# of every file `extract` writes on `_pinned_case`. The streaming extractor must write the same
# bytes (lead ruling 2026-12-07: byte-identical output).
PINNED_SHA256 = {
    "a_col.bits": "0621f9dda1061688e2ca911969fc1240fe7d9b17cd012721829e9c8475ab5c07",
    "b_col.bits": "53994763327f7aa348a694c555e297a4940314a641bd20e9d6451698cea3af9b",
    "c_col.bits": "24f22c00ae73ee219f9cb7a5e3d3948473ab6d519263d1511d25466335ea38ea",
    "manifest.json": "6ed808757bd1964ab7645c1c0b22fc4ddb321426f2dfe15547633197d0fce6c2",
    "target.bits": "95040ecceafb532de64d996f6fccdf149d5d839e45612bf5ae8d041da4e04a47",
}


def _pinned_case(tmp_path, monkeypatch):
    """A richer fake run: 11 sessions x 5 names (55 bits, not a multiple of 8), three member
    columns listed out of order, a nonzero coverage floor and holes in the bars."""
    import argparse
    import json

    days = [datetime(2021, 3, 1, tzinfo=UTC) + timedelta(days=k) for k in range(11)]
    sessions = np.array([d.replace(tzinfo=None) for d in days], dtype="datetime64[ns]")
    symbols = ["AAA", "BBB", "CCC", "DDD", "EEE"]
    rng = np.random.default_rng(442)
    bars = [(s, d) for s in symbols for d in days if rng.random() < 0.85]
    columns = ("c_col", "a_col", "b_col")
    features = [(s, d, c) for c in columns for s in symbols for d in days if rng.random() < 0.5]

    class _Conn(_RecordingConn):
        async def fetch(self, sql, syms, start, end):
            self.sql.append(sql)
            if "market_data_ohlcv_tradeable" in sql:
                return [r for r in self.bars if r[0] in syms]
            return [(s, d) for s, d, c in self.features if s in syms and f'"{c}"' in sql]

    conn = _Conn(bars, features)
    _patch_db(monkeypatch, conn, em.GUARDED_STAGE)

    class _Done:
        stdout = "0" * 40 + "\n"

    monkeypatch.setattr(em.subprocess, "run", lambda *a, **k: _Done())
    grid = tmp_path / "grid.npz"
    np.savez(grid, sessions=sessions, symbols=np.array(symbols))
    member_set = tmp_path / "member_set.json"
    member_set.write_text(json.dumps({"columns": list(columns)}))
    return argparse.Namespace(
        member_set=str(member_set),
        grid=str(grid),
        out=str(tmp_path / "out"),
        horizon=2,
        coverage_floor=2,
    )


def test_extract_writes_the_pinned_bytes(tmp_path, monkeypatch):
    import asyncio
    import hashlib

    asyncio.run(em.extract(_pinned_case(tmp_path, monkeypatch)))
    got = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((tmp_path / "out").iterdir())
    }
    assert got == PINNED_SHA256
    target = em.unpack((tmp_path / "out" / "target.bits").read_bytes(), (11, 5))
    assert 0 < target.sum() < target.size  # the floor and the holes both bite


def test_a_refusal_part_way_leaves_no_manifest(tmp_path, monkeypatch):
    """Masks are written as they complete; an off-grid row in a later column refuses the run, and
    the stale manifest of an earlier run in the same directory is gone, so no manifest vouches for
    the half-written files. Off-grid rows are counted over every chunk of the read."""
    import asyncio

    args = _pinned_case(tmp_path, monkeypatch)
    asyncio.run(em.extract(args))
    assert (tmp_path / "out" / "manifest.json").exists()
    late = datetime(2030, 1, 1, tzinfo=UTC)

    class _Conn(_RecordingConn):
        async def fetch(self, sql, syms, start, end):
            self.sql.append(sql)
            if '"b_col"' in sql:
                return [(s, late) for s in syms]
            return []

    conn = _Conn([], [])
    _patch_db(monkeypatch, conn, em.GUARDED_STAGE)
    with pytest.raises(em.MaskExtractionRefused, match="5 read rows land on no grid slot"):
        asyncio.run(em.extract(args))
    assert not (tmp_path / "out" / "manifest.json").exists()
    # b_col is read last (columns c, a, b) over all three chunks of two names before it refuses
    assert len([q for q in conn.sql if "feature_vectors" in q]) == 3 * 3


def test_a_duplicate_slot_across_reads_of_one_chunk_is_refused(tmp_path, monkeypatch):
    import asyncio

    class _Conn(_RecordingConn):
        async def fetch(self, sql, syms, start, end):
            self.sql.append(sql)
            return [(s, DAYS[0]) for s in syms] * (2 if "feature_vectors" in sql else 1)

    _patch_db(monkeypatch, _Conn([], []), em.GUARDED_STAGE)
    with pytest.raises(em.MaskExtractionRefused, match="duplicate"):
        asyncio.run(em.extract(_args(tmp_path)))
