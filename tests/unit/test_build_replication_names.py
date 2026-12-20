"""The auction-hold replication list draw is deterministic and drawn from the filtered pool only."""

import asyncio
import hashlib

from scripts.research import build_replication_names as build

PINNED_HEAD = ["S0001", "S0002", "S0024"]
PINNED_SHA = "82c329ae29f9ce9c9af389b655a746cd13a8f74792a0e7b87e5bcc90db0a46fc"
POOL = [f"S{i:04d}" for i in range(1269)]


def test_draw_has_the_list_size_and_is_a_subset_of_the_pool():
    names = build.draw_names(POOL)
    assert len(names) == 201 == len(set(names))
    assert set(names) <= set(POOL)
    assert names == sorted(names)


def test_draw_ignores_input_order_and_duplicates():
    assert build.draw_names(list(reversed(POOL)) + POOL[:5]) == build.draw_names(POOL)


def test_draw_is_pinned_for_the_declared_seed():
    names = build.draw_names(POOL)
    assert build.SEED == 20261220
    assert names[:3] == PINNED_HEAD
    assert hashlib.sha256(build.file_text(names).encode()).hexdigest() == PINNED_SHA


def test_a_different_seed_gives_a_different_list():
    assert build.draw_names(POOL, seed=1) != build.draw_names(POOL)


def test_a_pool_no_larger_than_the_size_is_returned_whole():
    assert build.draw_names(POOL[:50]) == POOL[:50]


def test_the_reads_are_existence_only_and_by_flag():
    assert build._FIVE_MIN_SQL == (
        "SELECT DISTINCT symbol FROM market_data_ohlcv_tradeable WHERE timeframe = '5m' "
        "AND timestamp >= $1 AND timestamp < $2 AND symbol = ANY($3)"
    )
    assert build._POOL_SQL == (
        "SELECT symbol FROM instruments "
        "WHERE is_active AND compute_eligible_1d AND NOT compute_eligible ORDER BY symbol"
    )


def test_the_window_is_half_open_and_read_in_utc():
    assert build.FIVE_MIN_WINDOW == ("2025-12-01", "2025-12-10")
    lo, hi = build.window_bounds()
    assert lo.isoformat() == "2025-12-01T00:00:00+00:00"
    assert hi.isoformat() == "2025-12-10T00:00:00+00:00"


class _FakeConnection:
    """The two reads the builder makes: the flag pool, and which of the asked symbols hold a 5m bar."""

    def __init__(self, pool, with_5m):
        self._pool = pool
        self._with_5m = set(with_5m)
        self.chunk_sizes = []
        self.bounds = []
        self.closed = False

    async def fetch(self, sql, *args):
        if sql == build._POOL_SQL:
            return [{"symbol": s} for s in reversed(self._pool)]
        assert sql == build._FIVE_MIN_SQL
        lo, hi, symbols = args
        self.chunk_sizes.append(len(symbols))
        self.bounds.append((lo, hi))
        return [{"symbol": s} for s in symbols if s in self._with_5m]

    async def close(self):
        self.closed = True


def _connect(monkeypatch, conn):
    async def connect(_dsn):
        return conn

    monkeypatch.setattr(build, "connect_with_codecs", connect)


def test_pool_reads_in_chunks_and_returns_sorted_sets(monkeypatch):
    pool = [f"S{i:04d}" for i in range(450)]
    conn = _FakeConnection(pool, pool[::3])
    _connect(monkeypatch, conn)
    flag_pool, filtered = asyncio.run(build._pool("dsn"))
    assert flag_pool == sorted(pool)
    assert filtered == sorted(set(pool[::3]))
    assert conn.chunk_sizes == [200, 200, 50]
    assert conn.bounds == [build.window_bounds()] * 3
    assert conn.closed


def test_main_draws_from_the_filtered_pool_and_never_overwrites(tmp_path, monkeypatch, capsys):
    pool = [f"S{i:04d}" for i in range(500)]
    _connect(monkeypatch, _FakeConnection(pool, pool[1::2]))
    out = tmp_path / "names.txt"
    assert build.main(["--out", str(out), "--dsn", "dsn"]) == 0
    names = out.read_text().splitlines()
    assert len(names) == 201 == len(set(names))
    assert names == build.draw_names(pool[1::2])
    assert names != build.draw_names(pool)
    assert (
        f"path={out} pool_before=500 pool_after_5m=250 window={build.FIVE_MIN_WINDOW} "
        f"drawn=201 seed=20261220 "
        f"sha256={hashlib.sha256(out.read_bytes()).hexdigest()}"
    ) in capsys.readouterr().out
    before = out.read_text()
    assert build.main(["--out", str(out), "--dsn", "dsn"]) == build.EXIT_OUTPUT_EXISTS
    assert out.read_text() == before
    assert "exists" in capsys.readouterr().err


def test_main_refuses_a_short_pool_and_writes_nothing(tmp_path, monkeypatch, capsys):
    pool = [f"S{i:04d}" for i in range(400)]
    _connect(monkeypatch, _FakeConnection(pool, pool[:200]))
    out = tmp_path / "names.txt"
    assert build.main(["--out", str(out), "--dsn", "dsn"]) == build.EXIT_SHORT_POOL
    assert not out.exists()
    assert (
        "pool_before=400 pool_after_5m=200 is below 201; no list written" in capsys.readouterr().err
    )


def test_main_refuses_an_empty_pool_and_writes_nothing(tmp_path, monkeypatch):
    _connect(monkeypatch, _FakeConnection([], []))
    out = tmp_path / "names.txt"
    assert build.main(["--out", str(out), "--dsn", "dsn"]) == build.EXIT_SHORT_POOL
    assert not out.exists()
