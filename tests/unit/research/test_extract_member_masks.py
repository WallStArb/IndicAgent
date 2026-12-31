"""T17: the presence-only mask extractor (synthetic rows only; nothing reads the database)."""

from __future__ import annotations

import functools
import re
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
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
    everyone = np.ones((6, 3), dtype=bool)
    got = em.target_presence(bars, horizon=2, exit_wait=0, coverage_floor=0, member=everyone)
    # t has a target when a bar exists at t+1 (the exit always resolves); the last 3 have none.
    expected = np.zeros((6, 3), dtype=bool)
    expected[:3] = True
    expected[2, 2] = False  # entry bar at t+1 = 3 missing
    assert np.array_equal(got, expected)
    floored = em.target_presence(bars, horizon=2, exit_wait=0, coverage_floor=3, member=everyone)
    assert floored[:2].all() and not floored[2].any()  # session 2 has two entries
    with pytest.raises(em.MaskExtractionRefused):
        em.target_presence(bars, horizon=0, exit_wait=0, coverage_floor=0, member=everyone)


def test_target_presence_is_membership_gated_before_the_coverage_floor():
    """compute_residuals masks the target by membership; the floor counts members only."""
    bars = np.ones((6, 3), dtype=bool)
    member = np.ones((6, 3), dtype=bool)
    member[0, 0] = member[1, :2] = False
    got = em.target_presence(bars, horizon=2, exit_wait=0, coverage_floor=2, member=member)
    assert not got[0, 0] and got[0, 1:].all()  # one non-member; two members still meet the floor
    assert not got[1].any()  # one member left: below the floor
    assert got[2].all()
    with pytest.raises(em.MaskExtractionRefused, match="member"):
        em.target_presence(bars, horizon=2, exit_wait=0, coverage_floor=0, member=member[:2])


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
        exit_wait=5,
        coverage_floor=20,
        memory_bars={"a_col": 3},
        s0={"membership": {"rule_id": "r"}},
    )
    one = _write_masks(tmp_path / "one", masks, **kwargs)
    two = _write_masks(tmp_path / "two", masks, **kwargs)
    assert one == two
    assert (tmp_path / "one" / "manifest.json").read_bytes() == (
        tmp_path / "two" / "manifest.json"
    ).read_bytes()
    assert set(one["files"]) == {"target", "a_col"}
    assert one["target_mask"] == em.TARGET_MASK_NOTE and "upper bound" in one["target_mask"]
    assert one["memory_bars"] == {"a_col": 3} and one["s0"]["membership"]["rule_id"] == "r"
    blob = (tmp_path / "one" / "a_col.bits").read_bytes()
    assert np.array_equal(em.unpack(blob, (6, 3)), masks["a_col"])
    with pytest.raises(em.MaskExtractionRefused, match="shape"):
        _write_masks(tmp_path / "bad", {"x": np.zeros((2, 2), dtype=bool)}, **kwargs)


def test_the_extractor_imports_no_return_or_statistics_code():
    """Prereg 11: the extractor computes no return, target value, IC or correlation. Of the
    research package it loads only S0's pure feature-read decisions (`feature_inputs`, for the
    warmup rule), which load no statistics module."""
    probe = (
        "import sys, scripts.ops.extract_member_masks as m\n"
        "m.main.__code__\n"
        "ok = {'src.intelligence.research', 'src.intelligence.research.feature_inputs'}\n"
        "bad = [k for k in sys.modules if k.startswith('src.intelligence.statistics')"
        " or (k.startswith('src.intelligence.research') and k not in ok)]\n"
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
    """No value leaves the database: every read selects (symbol, timestamp) only, and the member
    read's finite test is a SQL predicate. The stored-row read has no value predicate: S0's
    warmup counts a row whose value is NULL."""
    assert em._ROWS_SQL == (
        "SELECT symbol, bar_ts FROM feature_vectors "
        "WHERE tf = '1d' AND symbol = ANY($1) AND bar_ts >= $2 AND bar_ts < $3"
    )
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
        if "AS bits" in sql:
            return _batch_answer(sql, lambda _c: [r for r in self.features if r[0] in symbols])
        source = self.bars if "market_data_ohlcv_tradeable" in sql else self.features
        return [r for r in source if r[0] in symbols]

    async def close(self):
        pass


def _batch_answer(sql, per_column):
    """Answer `em.batch_sql` as Postgres would: (symbol, bar_ts, bits) for the rows where any of
    the batch's columns is finite, bit j set when column j (in the batch's order) is.
    `per_column(column)` gives that column's finite rows as (symbol, ts) pairs."""
    names = list(dict.fromkeys(re.findall(r'\("([a-z0-9_]+)" IS NOT NULL', sql)))
    # the bit each column carries is the literal in its CASE, read from the SQL, not its position
    literals = re.findall(r"CASE WHEN \(\"([a-z0-9_]+)\" IS NOT NULL.*?THEN (\d+) ELSE 0", sql)
    assert [c for c, _ in literals] == names
    bits: dict = {}
    for name, literal in literals:
        for key in per_column(name):
            bits[key] = bits.get(key, 0) | int(literal)
    return [(s, d, b) for (s, d), b in sorted(bits.items())]


def _write_grid(path, sessions, symbols, columns, memory=0):
    """A grid file as build_s0_grid writes it: every name a member, one memory for each column."""
    from scripts.ops import build_s0_grid

    member = np.ones((len(sessions), len(symbols)), dtype=bool)
    s0 = {"membership": {"rule_id": "test"}, "memory_bars": {c: memory for c in columns}}
    build_s0_grid.write_grid(path, sessions, np.array(symbols), member, s0)


def _patch_db(monkeypatch, conn, stage):
    import src.config.apr_read as apr_read
    import src.config.settings as settings
    import src.core.database_manager as database_manager

    class _Settings:
        database_url = "postgresql+asyncpg://x/y"
        guarded_stage = stage

    async def _apr(conn, key, default=None):
        assert key == "infra.research.snapshot_feature_chunk_symbols"
        return 2

    async def _connect(dsn):
        return conn

    monkeypatch.setattr(settings, "Settings", _Settings)
    monkeypatch.setattr(apr_read, "read_apr_value_async", _apr)
    monkeypatch.setattr(database_manager, "connect_with_codecs", _connect)


def _args(tmp_path, columns=("a_col", "b_col")):
    import argparse
    import json

    grid = tmp_path / "grid.npz"
    _write_grid(grid, SESSIONS, SYMBOLS, columns)
    member_set = tmp_path / "member_set.json"
    member_set.write_text(json.dumps({"columns": list(columns)}))
    return argparse.Namespace(
        member_set=str(member_set),
        grid=str(grid),
        out=str(tmp_path / "out"),
        horizon=2,
        exit_wait=1,
        coverage_floor=0,
        batch_columns=em.DEFAULT_BATCH_COLUMNS,
        verify_existing=False,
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
    columns = em.member_columns({"columns": ["a_col", "b_col"]})
    assert sorted(set(feature_sql)) == sorted([em._ROWS_SQL, em.batch_sql(columns)])
    assert all(q.split(" FROM ", 1)[0].startswith("SELECT symbol, bar_ts") for q in feature_sql)
    assert all(" AS bits FROM" in q for q in feature_sql if q != em._ROWS_SQL)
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
# bytes (lead ruling 2026-12-07: byte-identical output). The B2 fix (S0's membership and warmup)
# leaves every mask's bytes unchanged on this case (every name a member, memory 0); only the
# manifest, which now names the memories and the grid's s0 block, is re-pinned. Driver review B
# (S1 warm-up from presence, run here at window 3, refit 2, floor 1) re-pins the target and the
# manifest and adds resid_bar.
PINNED_SHA256 = {
    "a_col.bits": "0621f9dda1061688e2ca911969fc1240fe7d9b17cd012721829e9c8475ab5c07",
    "b_col.bits": "53994763327f7aa348a694c555e297a4940314a641bd20e9d6451698cea3af9b",
    "c_col.bits": "24f22c00ae73ee219f9cb7a5e3d3948473ab6d519263d1511d25466335ea38ea",
    "resid_bar.bits": "df03757830390fdee0e57234a7c27d587a4f9d1a0cd360108bdf8d35a29c87d1",
    "manifest.json": "4f1faae703d527d9bdaab8a44bb8278a996c49d95f8eb6a11efdc357e2f83a0d",
    "target.bits": "fed51a4acd8903dfd3d0c5c621c0ddb9627b22867a8d176e10aeb4c1ef83d06a",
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
            if sql == em._ROWS_SQL:  # a stored row for any column's present value
                return sorted({(s, d) for s, d, _c in self.features if s in syms})
            return _batch_answer(
                sql,
                lambda name: [(s, d) for s, d, c in self.features if s in syms and c == name],
            )

    conn = _Conn(bars, features)
    _patch_db(monkeypatch, conn, em.GUARDED_STAGE)
    # 11 sessions: S1 numbers small enough that the target and resid_bar masks are not all empty
    monkeypatch.setattr(
        em, "s1_masks", functools.partial(em.s1_masks, window=3, refit=2, min_rows=1)
    )

    class _Done:
        stdout = "0" * 40 + "\n"

    monkeypatch.setattr(em.subprocess, "run", lambda *a, **k: _Done())
    grid = tmp_path / "grid.npz"
    _write_grid(grid, sessions, symbols, columns)
    member_set = tmp_path / "member_set.json"
    member_set.write_text(json.dumps({"columns": list(columns)}))
    return argparse.Namespace(
        member_set=str(member_set),
        grid=str(grid),
        out=str(tmp_path / "out"),
        horizon=2,
        exit_wait=1,
        coverage_floor=2,
        batch_columns=em.DEFAULT_BATCH_COLUMNS,
        verify_existing=False,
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
            if "AS bits" in sql:
                return [(s, late, 1) for s in syms]
            return []

    conn = _Conn([], [])
    _patch_db(monkeypatch, conn, em.GUARDED_STAGE)
    with pytest.raises(em.MaskExtractionRefused, match="5 read rows land on no grid slot"):
        asyncio.run(em.extract(args))
    assert not (tmp_path / "out" / "manifest.json").exists()
    # the stored-row read, then the one batch, each over all three chunks of two names, before the
    # batch refuses with the off-grid total
    assert len([q for q in conn.sql if "feature_vectors" in q]) == 2 * 3


def test_a_duplicate_slot_across_reads_of_one_chunk_is_refused(tmp_path, monkeypatch):
    import asyncio

    class _Conn(_RecordingConn):
        async def fetch(self, sql, syms, start, end):
            self.sql.append(sql)
            return [(s, DAYS[0]) for s in syms] * (2 if "feature_vectors" in sql else 1)

    _patch_db(monkeypatch, _Conn([], []), em.GUARDED_STAGE)
    with pytest.raises(em.MaskExtractionRefused, match="duplicate"):
        asyncio.run(em.extract(_args(tmp_path)))


# --- B2: the masks equal S0's availability (presence AND warmup AND membership), bit for bit ---

_MEMORY = {"a_col": 3, "b_col": 0, "c_col": 7}


def _s0_fixture():
    """Bars on every trading day for five names; stored rows with real values, NULLs, NaN and
    +-Inf; a name whose first stored row is mid-span; a membership that flips mid-span and is
    empty on and before the first as_of."""
    from src.intelligence.research import snapshot

    days = snapshot._trading_days(np.datetime64("2024-01-02"), np.datetime64("2024-03-28"))
    stamps = [datetime.fromisoformat(str(d)).replace(tzinfo=UTC) for d in days]
    names = ["AAA", "BBB", "CCC", "DDD", "EEE"]
    bars = [(s, t) for s in names for t in stamps]
    rng = np.random.default_rng(2002)
    specials = [None, float("nan"), float("inf"), float("-inf")]
    rows = []
    for t_i, t in enumerate(stamps):
        for s in names:
            if s == "DDD" and t_i < 20:  # first stored row mid-span
                continue
            if rng.random() < 0.15:  # no stored row at all
                continue
            values = []
            for _c in _MEMORY:
                u = rng.random()
                values.append(specials[int(u * 40) % 4] if u < 0.2 else float(rng.normal()))
            rows.append((s, t, *values))
    # AAA's first stored row has a NULL a_col: S0's warmup still counts it (row presence)
    first_aaa = next(k for k, r in enumerate(rows) if r[0] == "AAA")
    rows[first_aaa] = (rows[first_aaa][0], rows[first_aaa][1], None, *rows[first_aaa][3:])
    members = {
        date(2024, 1, 3): frozenset({"AAA", "BBB", "CCC"}),
        date(2024, 1, 31): frozenset({"AAA", "CCC", "DDD", "EEE"}),
        date(2024, 2, 29): frozenset({"BBB", "DDD", "EEE"}),
    }
    return bars, rows, members


def _sql_conn(bars, rows):
    """Answers each pinned SQL as Postgres would on the fixture: the bar read, the stored-row read
    (any row, NULL values included) and a column's finite-value read."""
    columns = list(_MEMORY)

    class _Conn(_RecordingConn):
        async def fetch(self, sql, syms, start, end):
            self.sql.append(sql)
            if "market_data_ohlcv_tradeable" in sql:
                return [r for r in bars if r[0] in syms]
            if sql == em._ROWS_SQL:
                return [(r[0], r[1]) for r in rows if r[0] in syms]

            def finite(name):
                k = columns.index(name)
                return [
                    (r[0], r[1])
                    for r in rows
                    if r[0] in syms and r[2 + k] is not None and np.isfinite(r[2 + k])
                ]

            return _batch_answer(sql, finite)

    return _Conn([], [])


def test_masks_equal_s0_availability_bit_for_bit(tmp_path, monkeypatch):
    """The extractor's mask of each member equals S0's effective availability: the stored array
    `snapshot._feature_rows_to_grid` builds (scatter, row presence, warmup by declared memory)
    finite, AND `membership.member_mask` over `snapshot.session_dates`, as build_panel sets
    `Panel.member` and compute_members applies it. The grid file comes from build_s0_grid's own
    functions, so the producer's membership and memory calls are covered too."""
    import argparse
    import asyncio
    import json

    from scripts.ops import build_s0_grid as producer
    from src.intelligence.research import feature_inputs, membership, snapshot

    memory_of = lambda column, config, registry, tf: _MEMORY[column]  # noqa: E731
    monkeypatch.setattr(feature_inputs, "column_memory_bars", memory_of)
    bars, rows, members = _s0_fixture()
    columns = tuple(_MEMORY)
    grid = producer.grid_panel(bars)
    sessions, symbols = producer.grid_axes(grid)
    inputs = snapshot.MembershipInputs(list(symbols), members, {"membership": {"rule_id": "t"}})
    member = producer.member_mask(grid, inputs)
    memory = producer.column_memories(columns, config=None)
    producer.write_grid(
        tmp_path / "grid.npz", sessions, symbols, member, {**inputs.manifest, "memory_bars": memory}
    )
    # S0's side, on the same rows with their values
    scored = np.ones(len(sessions), dtype=bool)
    lo = datetime.fromisoformat(str(sessions[0])).replace(tzinfo=UTC)
    masked, _present, unmatched, _warm = snapshot._feature_rows_to_grid(
        rows, grid, list(symbols), list(columns), None, None, scored, lo
    )
    assert unmatched == 0
    s0_member = membership.member_mask(snapshot.session_dates(grid), grid.symbols, members)
    # the extractor's side, through its database path
    conn = _sql_conn(bars, rows)
    _patch_db(monkeypatch, conn, em.GUARDED_STAGE)
    member_set = tmp_path / "member_set.json"
    member_set.write_text(json.dumps({"columns": list(columns)}))
    args = argparse.Namespace(
        member_set=str(member_set),
        grid=str(tmp_path / "grid.npz"),
        out=str(tmp_path / "out"),
        horizon=2,
        exit_wait=1,
        coverage_floor=0,
        batch_columns=em.DEFAULT_BATCH_COLUMNS,
        verify_existing=False,
    )
    manifest = asyncio.run(em.extract(args))
    shape = (len(sessions), len(symbols))
    for column in columns:
        expected = np.isfinite(masked[column]) & s0_member
        got = em.unpack((tmp_path / "out" / f"{column}.bits").read_bytes(), shape)
        assert np.array_equal(got, expected), column
    assert manifest["memory_bars"] == _MEMORY
    assert manifest["s0"]["membership"] == {"rule_id": "t"}
    # each S0 rule bites on the fixture, so the equality is not vacuous
    finite_a = np.isfinite(
        feature_inputs.scatter_rows(rows, grid.timestamps, list(symbols), list(columns))[0]["a_col"]
    )
    a_mask = np.isfinite(masked["a_col"]) & s0_member
    assert not np.array_equal(a_mask, finite_a & s0_member)  # warmup
    assert not np.array_equal(a_mask, np.isfinite(masked["a_col"]))  # membership
    assert not s0_member[:2].any()  # sessions on and before the first as_of
    # warmup counts the NULL row: counting finite values only would leave a different mask
    present = feature_inputs.present_mask(rows, grid.timestamps, list(symbols))
    wrong, _ = feature_inputs.warmup_mask(
        np.where(finite_a, 1.0, np.nan), 3, present=finite_a & present
    )
    assert not np.array_equal(np.isfinite(wrong) & s0_member, a_mask)


# --- Driver review B: S1 availability from presence equals S1 itself ---


def test_s1_numbers_are_vintage_1():
    from src.intelligence.research.factors import VINTAGE_1
    from src.intelligence.research.panel import fwd_span

    assert em.S1_WINDOW_SESSIONS == VINTAGE_1.window_sessions
    assert em.S1_REFIT_SESSIONS == VINTAGE_1.refit_sessions
    assert em.S1_MIN_SESSIONS == VINTAGE_1.min_finite_sessions
    assert fwd_span(5) == 1 + 5  # the lag `s1_masks` passes for the forward target


def test_s1_masks_equal_compute_residuals_availability():
    """Random prices on a random presence and membership pattern. Nine names, so the causal
    clusters give no group and the group factor's NaN edge cannot arise."""
    from src.intelligence.research.factors import FactorSpec
    from src.intelligence.research.panel import Panel
    from src.intelligence.research.runner import compute_residuals

    n, m, h, wait = 120, 9, 5, 2
    rng = np.random.default_rng(442)
    bars = rng.random((n, m)) < 0.9
    bars[:, :2] = True  # the leave-one-out market is always there
    bars[:30, 2] = False  # a late listing
    bars[40:75, 3] = False  # a long hole: the loadings lapse and come back
    member = rng.random((n, m)) < 0.9
    member[:, :2] = True
    member[:50, 4] = False  # enters mid-span with its history unseen
    member[80:, 5] = False  # leaves and stays in S1
    close = np.where(bars, np.exp(rng.normal(0, 0.02, (n, m)).cumsum(axis=0)) * 50, np.nan)
    days = np.datetime64("2020-01-02", "ns") + np.arange(n) * np.timedelta64(1, "D")
    panel = Panel(
        tf="1d",
        timestamps=days,
        symbols=tuple(f"S{j}" for j in range(m)),
        open=close * np.exp(rng.normal(0, 0.005, (n, m))),
        close=close,
        volume=np.ones((n, m)),
        valid=np.ones(n, dtype=bool),
        bars_per_session=1,
        manifest={"target_window": {"exit_wait_sessions": wait}},
        member=member,
        window_price=close,
    )
    spec = FactorSpec(window_sessions=20, refit_sessions=5, min_finite_sessions=10, n_components=2)
    residuals = compute_residuals(panel, horizon=h, factor_spec=spec)
    resid_bar, fitted = em.s1_masks(bars, h, wait, member=member, window=20, refit=5, min_rows=10)
    target = em.target_presence(bars, h, wait, 0, member=member, fitted=fitted)
    assert np.array_equal(resid_bar, np.isfinite(residuals.bar))
    assert np.array_equal(target, np.isfinite(residuals.fwd))
    # the warm-up bites: both are strictly narrower than presence alone
    assert 0 < target.sum() < em.target_presence(bars, h, wait, 0, member=member).sum()
    assert not resid_bar[:19].any() and resid_bar[60:].any()


# --- the batched member read equals the per-column read ---


def test_batched_read_places_exactly_what_the_per_column_read_places():
    """One scan for several columns (`batch_sql`) leaves each column's mask equal to its own
    per-column read (`_FEATURE_SQL`), on values with NULL, NaN and +-Inf, with chunks smaller than
    the symbol list and a batch narrower than the column list."""
    import asyncio

    bars, rows, _members = _s0_fixture()
    columns = list(_MEMORY)
    names = sorted({r[0] for r in rows})
    sessions = np.array(sorted({r[1] for r in bars}), dtype="datetime64[ns]")
    start, end = bars[0][1], bars[-1][1] + timedelta(days=1)

    def finite(name, syms):
        k = columns.index(name)
        return [
            (r[0], r[1])
            for r in rows
            if r[0] in syms and r[2 + k] is not None and np.isfinite(r[2 + k])
        ]

    class _Conn:
        async def fetch(self, sql, syms, lo, hi):
            if "AS bits" in sql:
                return _batch_answer(sql, lambda name: finite(name, syms))
            (name,) = [c for c in columns if sql == em._FEATURE_SQL.format(column=c)]
            return finite(name, syms)

    conn = _Conn()
    for chunk in (2, len(names)):
        single = {
            c: asyncio.run(
                em._read_presence(
                    conn, em._FEATURE_SQL.format(column=c), sessions, names, start, end, chunk
                )
            )
            for c in columns
        }
        for width in (1, 2, 3):
            for b in range(0, len(columns), width):
                batch = columns[b : b + width]
                got = asyncio.run(
                    em._read_presence_batch(conn, batch, sessions, names, start, end, chunk)
                )
                for c, mask in zip(batch, got, strict=True):
                    assert np.array_equal(mask, single[c]), (c, chunk, width)
    assert all(m.any() and not m.all() for m in single.values())  # the fixture bites


def test_batch_size_does_not_change_the_files_and_verify_existing_refuses_a_difference(
    tmp_path, monkeypatch
):
    import asyncio
    import hashlib

    def run(batch_columns, out, verify=False):
        args = _pinned_case(tmp_path / out, monkeypatch)
        args.batch_columns, args.verify_existing = batch_columns, verify
        return args, asyncio.run(em.extract(args))

    (tmp_path / "wide").mkdir()
    (tmp_path / "one").mkdir()
    _, wide = run(em.DEFAULT_BATCH_COLUMNS, "wide")
    _, one = run(1, "one")
    assert wide["files"] == one["files"]
    # a finished run's files are verified, not replaced: same bytes pass, a changed byte refuses
    args, again = run(2, "wide", verify=True)
    assert again["files"] == wide["files"]
    victim = tmp_path / "wide" / "out" / "b_col.bits"
    victim.write_bytes(bytes(b ^ 1 for b in victim.read_bytes()))
    assert hashlib.sha256(victim.read_bytes()).hexdigest() != wide["files"]["b_col"]
    args.verify_existing = True
    damaged = victim.read_bytes()
    with pytest.raises(em.MaskExtractionRefused, match="b_col: the existing file differs"):
        asyncio.run(em.extract(args))
    assert victim.read_bytes() == damaged  # the finished run's file is left as it was


def test_batch_sql_refuses_an_empty_or_oversized_batch():
    with pytest.raises(em.MaskExtractionRefused, match="1 to 62"):
        em.batch_sql([])
    with pytest.raises(em.MaskExtractionRefused, match="1 to 62"):
        em.batch_sql([f"c{i}" for i in range(63)])


def test_a_duplicate_slot_in_the_batched_read_is_refused(tmp_path, monkeypatch):
    import asyncio

    class _Conn(_RecordingConn):
        async def fetch(self, sql, syms, start, end):
            self.sql.append(sql)
            if "AS bits" in sql:
                return [(s, DAYS[0], 1) for s in syms] * 2
            if "market_data_ohlcv_tradeable" in sql:
                return [(s, d) for s in syms for d in DAYS]
            return [(s, DAYS[0]) for s in syms]

    _patch_db(monkeypatch, _Conn([], []), em.GUARDED_STAGE)
    with pytest.raises(em.MaskExtractionRefused, match="duplicate"):
        asyncio.run(em.extract(_args(tmp_path)))


def test_batch_width_argument_is_bounded():
    with pytest.raises(SystemExit):
        em.main(
            [
                "--member-set",
                "m",
                "--grid",
                "g",
                "--out",
                "o",
                "--horizon",
                "5",
                "--coverage-floor",
                "1",
                "--batch-columns",
                "-1",
            ]
        )
    assert em._batch_width("62") == 62
