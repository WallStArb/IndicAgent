"""S0 streams stored-feature columns by column block and symbol chunk (todo 442 plan 2 T9b).

The golden hashes below were captured from the one-statement `_whole_source` before the streaming
edit (base 45d580923, the R19 head) and must hold byte for byte after it: the snapshot hash, and
the sha256 of every stored-feature and kernel `.npy`. Until todo 746 replaces the frozen-artifact
replay, this pinned-hash test is the determinism evidence for the edit (lead ruling T9b).
"""

from __future__ import annotations

import asyncio
import gc
import hashlib
import tracemalloc
import zlib
from datetime import UTC, datetime

import numpy as np
import pytest

from src.config.apr_read import APR_BY_KEYS_ASYNC_SQL
from src.core.service_utils import format_iso_ts
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import snapshot, store
from src.intelligence.research.snapshot import MemberSourceRequest, SourceRequest
from tests.unit._apr_rows import apr_records
from tests.unit.research.test_feature_inputs import SNAP_HASH, _batch, _real_config
from tests.unit.research.test_snapshot_features import FeaturePool, fv
from tests.unit.research.test_snapshot_features import build as build  # noqa: F401  (fixture)
from tests.unit.research.test_snapshot_mtf import _rows

REG = default_registry()
OOS = datetime(2025, 1, 1, tzinfo=UTC)
FAR = (datetime(2000, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC))
_BLOCK_KEY = "infra.research.snapshot_feature_column_block"
_CHUNK_KEY = "infra.research.snapshot_feature_chunk_symbols"
DAYS = [
    datetime(d.year, d.month, d.day, tzinfo=UTC)
    for d in snapshot._trading_days(
        np.datetime64("2024-08-01"), np.datetime64("2024-12-31")
    ).tolist()
]

# Columns with short memory on 1d (0 to 25 bars), so a warmup mask leaves values to compare.
COLUMNS = (
    "above_wk_vwap",
    "adx",
    "bar_close_pos",
    "body_ratio",
    "close_vs_open_direction",
    "ctf_vwap_align",
    "cvd_slope_z",
    "day_of_month_cos",
    "garch_ratio",
    "high_low_spread",
    "hurst",
    "intraday_ret",
    "max_daily_return",
    "momentum_reversal_z",
    "momentum_z_fast",
    "ofi_z",
    "rel_volume",
    "ret_lag_1",
    "ret_lag_2",
    "true_range_pct",
)


def value(sym_index: int, day: int, column: str) -> float:
    """A stored cell keyed by column name (never by its position in a select)."""
    return (zlib.crc32(column.encode()) % 1000) / 7.0 + sym_index * 3.1 + day * 0.137 + 1 / 3


class StreamPool:
    """A fake asyncpg pool over a synthetic 1d panel: `listed` maps a late lister to its first
    bar index; `no_rows` names have bars but no stored feature row; `nulls` are (symbol, day,
    column) NULL cells; `extra_rows` are (symbol, bar_ts, only_with_column or None) rows served
    beyond the grid (an unmatched prefix row, or a row planted before a provenance floor)."""

    def __init__(
        self,
        symbols,
        *,
        chunk,
        block,
        listed=None,
        no_rows=(),
        nulls=(),
        extra_rows=(),
        batches=None,
        days=None,
        collect=False,
    ):
        self.days = DAYS if days is None else days
        self.collect = collect
        self.symbols = list(symbols)
        self.chunk, self.block = chunk, block
        self.listed = listed or {}
        self.no_rows, self.nulls, self.extra_rows = set(no_rows), set(nulls), list(extra_rows)
        self.batches = batches or [_batch(symbols=tuple(self.symbols), start=FAR[0], end=FAR[1])]
        self.calls: list = []
        self.feature_fetches: list = []  # (via, in_transaction, n_columns, n_symbols)
        self.transactions: list = []
        self._in_tx = False

    def apr(self) -> dict:
        apr = {
            "alpha.validation.oos_start": format_iso_ts(OOS),
            _CHUNK_KEY: self.chunk,
            _BLOCK_KEY: self.block,
        }
        return {k: v for k, v in apr.items() if v is not None}

    def _days(self, sym):
        return range(self.listed.get(sym, 0), len(self.days))

    async def fetch(self, sql, *args, via="pool"):
        self.calls.append((sql, args))
        if sql == APR_BY_KEYS_ASYNC_SQL:
            apr = self.apr()
            return apr_records({key: apr[key] for key in args[0] if key in apr})
        if sql.startswith("SELECT timestamp, open"):
            sym, _tf, lo, hi = args
            j = self.symbols.index(sym)
            return [
                (self.days[i], 50.0 + j + i * 0.1, 50.5 + j + i * 0.1, 1000.0 + i)
                for i in self._days(sym)
                if lo <= self.days[i] < hi
            ]
        if sql.startswith("SELECT symbol FROM instruments"):
            return [{"symbol": s} for s in self.symbols]
        if sql.startswith("SELECT batch_key"):
            return self.batches
        if sql.startswith("SELECT symbol, bar_ts"):
            if self.collect:
                gc.collect()
            _tf, names, lo, hi = args
            columns = [c.strip().strip('"') for c in sql.split(" FROM ")[0].split(", ")[2:]]
            self.feature_fetches.append((via, self._in_tx, len(columns), len(names)))
            out = []
            for sym in sorted(names):
                if sym in self.no_rows:
                    continue
                j = self.symbols.index(sym)
                for i in self._days(sym):
                    if lo <= self.days[i] < hi:
                        cells = [
                            None if (sym, i, c) in self.nulls else value(j, i, c) for c in columns
                        ]
                        out.append((sym, self.days[i], *cells))
            for sym, ts, only in self.extra_rows:
                if sym in names and lo <= ts < hi and (only is None or only in columns):
                    out.append((sym, ts, *(value(9, 0, c) for c in columns)))
            out.sort(key=lambda r: (r[1], r[0]))
            return out
        return []

    def acquire(self):
        return _Conn(self)

    async def close(self):
        pass


class _Conn:
    def __init__(self, pool):
        self.pool = pool

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def fetch(self, sql, *args):
        return await self.pool.fetch(sql, *args, via="conn")

    def transaction(self, **kw):
        self.pool.transactions.append(kw)
        return _Tx(self.pool)


class _Tx:
    def __init__(self, pool):
        self.pool = pool

    async def __aenter__(self):
        self.pool._in_tx = True
        return self

    async def __aexit__(self, *exc):
        self.pool._in_tx = False
        return False


def feature(column, floor=None, name=None):
    return MemberSourceRequest(name or f"f_{column}", "feature", column, None, 1, None, floor)


KERNEL = MemberSourceRequest(
    "k", "kernel", "rk_price_percentile_w3", {"rk_price_percentile": 3}, 1, 0, None
)


def run_build(monkeypatch, out, pool, members, *, start, end, warmup_sessions=0, **kw):
    async def fake_pool(dsn):
        return pool

    async def fake_label_inputs(conn, **_):
        return None

    monkeypatch.setattr(snapshot, "read_only_pool", fake_pool)
    monkeypatch.setattr(snapshot, "load_label_inputs", fake_label_inputs)
    monkeypatch.setattr(snapshot.data_quality, "snapshot_manifest", lambda *a, **k: {})
    return asyncio.run(
        snapshot.build_panel(
            "dsn",
            out,
            symbols=pool.symbols,
            tf="1d",
            start=start,
            end_exclusive=end,
            sources=[SourceRequest("1d", SNAP_HASH, tuple(members), False)],
            warmup_sessions=warmup_sessions,
            **kw,
        )
    )


def test_a_predicate_panel_keeps_each_members_dollar_volume(monkeypatch, tmp_path):
    """Ledger 2026-12-26b: the position limit reads it, decided at the earlier month-end."""
    pool = StreamPool(_syms(3), chunk=2, block=16)
    as_of = DAYS[2].date()
    inputs = snapshot.MembershipInputs(
        pool.symbols,
        {as_of: frozenset(pool.symbols[:2])},
        {},
        {as_of: {pool.symbols[0]: 2e6, pool.symbols[1]: 3e6}},
    )
    path = run_build(
        monkeypatch,
        tmp_path / "p",
        pool,
        [feature("ret_lag_2")],
        start=str(DAYS[0].date()),
        end=str((DAYS[9]).date()),
        membership_inputs=inputs,
    )
    panel = panel_mod.load(path)
    assert panel.dollar_volume.dtype == np.float32
    assert np.isnan(panel.dollar_volume[:3]).all()  # on and before the month-end
    np.testing.assert_array_equal(panel.dollar_volume[3], [2e6, 3e6, np.nan])


def _syms(m):
    return [f"S{j:02d}" for j in range(m)]


# --- the golden cases ----------------------------------------------------------------------------


def _one_column():
    return StreamPool(_syms(5), chunk=2, block=16), [feature("ret_lag_2")], {}


def _multiple_of_block():
    return StreamPool(_syms(6), chunk=3, block=4), [feature(c) for c in COLUMNS[:8]], {}


def _wide():
    """K 19 above the block of 16 with a remainder of 3; 7 names in chunks of 3 (m not divisible);
    a name with no stored row; a late lister with an R19 floor; NULL cells; warmup longer than
    the late lister's present rows for some columns; an unmatched prefix row; coverage floors;
    a kernel member; a warmup prefix."""
    syms = _syms(7)
    late = DAYS[-4]  # S05 lists four sessions before the end: memory 19+ masks all of its rows
    batches = [
        _batch("b_all", symbols=tuple(s for s in syms if s != "S05"), start=FAR[0], end=FAR[1]),
        _batch("b_late", symbols=("S05",), start=late, end=FAR[1]),
    ]
    weekend = datetime(2024, 11, 16, tzinfo=UTC)  # a Saturday inside the warmup prefix
    pool = StreamPool(
        syms,
        chunk=3,
        block=16,
        listed={"S05": len(DAYS) - 4},
        no_rows={"S06"},
        nulls={("S01", len(DAYS) - 2, "adx"), ("S04", len(DAYS) - 1, "ret_lag_2")},
        extra_rows=[("S02", weekend, None)],
        batches=batches,
    )
    members = [feature(c, floor=0.5 if c in ("adx", "ret_lag_1") else None) for c in COLUMNS[:19]]
    return pool, [*members, KERNEL], {"warmup_sessions": 10}


START, END = "2024-11-25", "2025-01-01"
CASES = {"one_column": _one_column, "multiple_of_block": _multiple_of_block, "wide": _wide}

# Captured on the one-statement code (45d580923) before the edit; see the module docstring.
GOLDEN: dict[str, dict] = {
    "coarser": {
        "arrays": {
            "feature__1d__bar_close_pos": "4f6298023facba917192993df0db9a34e29b19ba068a59cffcff7a736fb38db1",
            "feature__1d__body_ratio": "4e90d5603e10deb66201249b09b34c792b2ff6fcf0213355074179567aa35f88",
            "feature__1d__ret_lag_1": "ffbbb93410ffd994a86d1bde69dcf74d4108ef5e9093835168a76ded97cedcde",
        },
        "book": "14681ef0784249c24423095a07e6d7ff631d5f2711e4f1fc7443811abb18a692",
        "child": "6ef98c9119ca52edad29df9dc8ca090e0e688e1547d15d31c18cbe02d41852fb",
    },
    "multiple_of_block": {
        "arrays": {
            "feature__1d__above_wk_vwap": "fd6c8a958e34f931c1c051c1ccfa6247fd2956a0838d5d17f6122a0f4d536546",
            "feature__1d__adx": "820c2051c7a8c808e86064432aabfd45c367c69c9edca3787bb5da69dbff5d77",
            "feature__1d__bar_close_pos": "e01f694df87d275dda8277f00021c564fb343383a844146cfdebf66f39b4d97f",
            "feature__1d__body_ratio": "96be00cf8969063f41bc3906bd1251941fa7630aff3f69a4ac2c177e1cb8a606",
            "feature__1d__close_vs_open_direction": "218205102dd71b940fb348984ae0b47c82598591cb2e5c872d86d4304be1c066",
            "feature__1d__ctf_vwap_align": "0f2662358a0310a0fcef15c4782e3a880aecda86eee263238c102905e7ab2273",
            "feature__1d__cvd_slope_z": "6341b9c5f63b6cae19ef2d0487afed5d7c4d77ec3fa9b83d613717b24f7bacca",
            "feature__1d__day_of_month_cos": "f5ff3c5279c1f5677fe1a14b4c144abe3692537f52c07883764ca7d6b312e15c",
        },
        "snapshot": "7cd561913bb6e3562ddbf213db4829544fb93ed1b9c52eedd801d644d632a803",
    },
    "one_column": {
        "arrays": {
            "feature__1d__ret_lag_2": "a19ee21787f0cd5a6ec5b54691ba0efc10d0fcd741ed8a4ab31f94a0f3ed4972",
        },
        "snapshot": "774189353e0fc038e03820f31cf76bee17fac3d38c318259a690d057617b9387",
    },
    "wide": {
        "arrays": {
            "feature__1d__above_wk_vwap": "5d0ff763d2513bf157c51da19ab9e8656c2c4c482112e242c049bcf761776b32",
            "feature__1d__adx": "1d8cab717238743134fcb1732b0c2b157822a8f37a7c63e188a6a161852d298d",
            "feature__1d__bar_close_pos": "db3a4c74d1786406e76fbb2b0bca4166ed16be54ba15f25c7234042c0114ccae",
            "feature__1d__body_ratio": "a6998dc7e6671eeed1c00e5730838fb04350e8b6a4a87633a56e44409c129d71",
            "feature__1d__close_vs_open_direction": "f65aaac7c173efa22e09d324a73e8c9274fc493998be5a99aa6a0b7f7ad290d3",
            "feature__1d__ctf_vwap_align": "1778a717b2150620d9960cc279d189fa525a1cdff2a3168746dd614955cf4c4f",
            "feature__1d__cvd_slope_z": "0792c475340b911dd74ae08b708e3aa1321f111ebfdf442a47779de41520b7a1",
            "feature__1d__day_of_month_cos": "01292fef2882c956e0a67aa91595a501166cc3f3138c07acd7634cf8998a012a",
            "feature__1d__garch_ratio": "a9055165b82e82f08d926095f550943ff033395f7e0c71674f9efd87629c1f07",
            "feature__1d__high_low_spread": "e5c152bac90aa7b0f9799c8a9cd3bdbe2a8be051b92f0763e4adac17bc9460f0",
            "feature__1d__hurst": "4e33d381261e636e317a832eb3bb9d187255ebed1f2fb96c2ba5a2254f0d2363",
            "feature__1d__intraday_ret": "efe41b61dc21053f2f0d26b2129330bd10c2a7cd7ddf38073562554f4cb11a86",
            "feature__1d__max_daily_return": "88765dc45670741dbbbd061917247ba83672b8e5617400f9d3bb68451db72e0d",
            "feature__1d__momentum_reversal_z": "c4abbec23340f48d7bb84827ab3c49bf61a20a4d79de662436e4e48bcdae4a53",
            "feature__1d__momentum_z_fast": "5d0876e421e173de82bf5c0146d7da2640af561c5d1c0e19d9ac22abb198904e",
            "feature__1d__ofi_z": "3e0f64f6e9f7fb979a21be7fee5d9ea3bbd1b987e7dcad2a9b9351e36f6366f6",
            "feature__1d__rel_volume": "8c12e1753d6e25556d89e9148362ef18770375a2f16c50ecf0a08ec632ac71c7",
            "feature__1d__ret_lag_1": "bf78597947c26ecfa36cd70eacf7feb7700cfef72be3479d35db5a2cf6d0bf5c",
            "feature__1d__ret_lag_2": "ca953ae9c498070473d913412bf0d17b05f1b1926c04736df41b73689a522f27",
            "kernel__1d__k": "22d988a13c779621d6559f7ec65400bea2b422602e53774f0f6e056617036552",
        },
        "snapshot": "dc046bbc1f68c924af8178b3c5b95dfb35393bb3c8d877d13cec8c8944c711e5",
    },
}


def _digests(path):
    return {
        p.stem: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(path.glob("*.npy"))
        if p.stem.startswith(("feature__", "kernel__"))
    }


@pytest.mark.parametrize("case", sorted(CASES))
def test_snapshot_hash_is_unchanged_by_streaming(case, monkeypatch, tmp_path):
    pool, members, kw = CASES[case]()
    path = run_build(monkeypatch, tmp_path / case, pool, members, start=START, end=END, **kw)
    got = {"snapshot": store.verify(path), "arrays": _digests(path)}
    assert got == GOLDEN[case]


class ByName(FeaturePool):
    """The two-name FeaturePool with stored cells keyed by column name, in blocks of 2."""

    def apr(self):
        return super().apr() | {_BLOCK_KEY: 2}

    async def fetch(self, sql, *args):
        if not sql.startswith("SELECT symbol, bar_ts"):
            return await super().fetch(sql, *args)
        self.calls.append((sql, args))
        tf, symbols, lo, hi = args
        columns = [c.strip().strip('"') for c in sql.split(" FROM ")[0].split(", ")[2:]]
        return [
            (sym, r[0], *(fv(r[0], sym) + zlib.crc32(c.encode()) % 97 for c in columns))
            for r in _rows(tf, False)
            if lo <= r[0] < hi
            for sym in sorted(symbols)
        ]


def _coarser(build):
    members = [feature(c) for c in ("bar_close_pos", "body_ratio", "ret_lag_1")]
    return build(
        "1h",
        [SourceRequest("1d", SNAP_HASH, tuple(members), False)],
        pool=ByName("1h", chunk=1),
        start="2024-11-22",
        end="2024-12-04",
    )


def test_coarser_child_hash_is_unchanged_by_streaming(build):
    """A coarser 1d source under a 1h book, in two column blocks and two symbol chunks."""
    path, _ = _coarser(build)
    info = store.read_meta(path)["manifest"]["sources"]["1d"]
    child = path.parent / info["dir"]
    got = {"book": store.verify(path), "child": info["sha256"], "arrays": _digests(child)}
    assert got == GOLDEN["coarser"]


# --- the streamed read (new code only; the golden tests above also pass on the one-statement code)


def _built(monkeypatch, tmp_path, case):
    pool, members, kw = CASES[case]()
    path = run_build(monkeypatch, tmp_path / case, pool, members, start=START, end=END, **kw)
    return path, pool, members


@pytest.mark.parametrize(
    "case, blocks, chunks",
    [("one_column", 1, 3), ("multiple_of_block", 2, 2), ("wide", 2, 3)],
)
def test_golden_cases_stream_in_blocks_and_chunks(case, blocks, chunks, monkeypatch, tmp_path):
    """The golden cases are not one-fetch builds: a block or chunk skipped would show here."""
    _path, pool, members = _built(monkeypatch, tmp_path, case)
    k = sum(m.kind == "feature" for m in members)
    block = pool.block
    widths = [min(block, k - b) for b in range(0, k, block) for _ in range(chunks)]
    assert len(widths) == blocks * chunks
    assert [n for _v, _t, n, _m in pool.feature_fetches] == widths


def test_coarser_golden_case_streams_in_blocks_and_chunks(build):
    _path, pool = _coarser(build)
    assert len([c for c in pool.calls if c[0].startswith("SELECT symbol, bar_ts")]) == 2 * 2
    assert pool.transactions == [{"isolation": "repeatable_read", "readonly": True}]


def test_arrays_equal_one_pass_over_all_rows(monkeypatch, tmp_path):
    """Every streamed array equals _feature_rows_to_grid applied once to the full read."""
    path, pool, members = _built(monkeypatch, tmp_path, "wide")
    grid = panel_mod.load(path)
    columns = sorted(m.column for m in members if m.kind == "feature")
    meta = store.read_meta(path)["manifest"]
    lo = datetime.fromisoformat(meta["warmup_prefix"]["fetch_start"])
    scored_lo = datetime.fromisoformat(meta["warmup_prefix"]["scored_start"])
    sql = snapshot.feature_inputs.feature_select_sql(columns, REG, tf="1d")
    rows = asyncio.run(pool.fetch(sql, "1d", list(grid.symbols), lo, OOS))
    masked, _present, unmatched, warm = snapshot._feature_rows_to_grid(
        rows,
        grid,
        grid.symbols,
        columns,
        REG,
        _real_config(),
        snapshot._scored_rows(grid.timestamps, scored_lo),
        scored_lo,
    )
    info = meta["sources"]["1d"]
    assert unmatched == info["unmatched_rows"] == 1
    for c in columns:
        stored = store.read_array(path, f"feature__1d__{c}")
        assert stored.dtype == np.float32
        assert np.array_equal(stored, masked[c], equal_nan=True), c
        assert info["columns"][c]["warmup"] == warm[c], c


def test_one_repeatable_read_transaction_serves_every_feature_fetch(monkeypatch, tmp_path):
    _path, pool, _ = _built(monkeypatch, tmp_path, "wide")
    assert pool.transactions == [{"isolation": "repeatable_read", "readonly": True}]
    assert pool.feature_fetches and all(
        via == "conn" and in_tx for via, in_tx, _n, _m in pool.feature_fetches
    )


def test_r19_check_runs_on_every_fetch(monkeypatch, tmp_path):
    seen = []
    real = snapshot._check_rows_inside_provenance

    def spy(rows, tried):
        seen.append(len(rows))
        real(rows, tried)

    monkeypatch.setattr(snapshot, "_check_rows_inside_provenance", spy)
    _path, pool, _ = _built(monkeypatch, tmp_path, "wide")
    assert len(seen) == len(pool.feature_fetches) == 2 * 3


def test_row_before_floor_in_a_later_block_and_chunk_refuses(monkeypatch, tmp_path):
    """A row before S05's floor (the second symbol chunk), served only to the second column
    block, refuses."""
    pool, members, kw = _wide()
    last = COLUMNS[18]  # the second block holds the columns sorted after the first 16
    assert last in sorted(COLUMNS[:19])[16:]
    pool.extra_rows.append(("S05", DAYS[-10], last))
    with pytest.raises(ValueError, match="precede their symbol's provenance"):
        run_build(monkeypatch, tmp_path / "x", pool, members, start=START, end=END, **kw)
    assert pool.feature_fetches[-1][2] == 3  # refused on a second-block fetch
    assert len(pool.feature_fetches) == 3 + 2  # the second chunk of the second block


def _spills(out):
    return [p for p in out.iterdir() if p.name.startswith("s0_spill_")] if out.exists() else []


def test_spill_is_removed_after_success(monkeypatch, tmp_path):
    path, _pool, _ = _built(monkeypatch, tmp_path, "wide")
    assert _spills(tmp_path / "wide") == []
    assert {p.name for p in (tmp_path / "wide").iterdir()} == {path.name}


def test_spill_is_removed_after_a_coverage_refusal_mid_stream(monkeypatch, tmp_path):
    """A floor no column meets refuses after block 0, before block 1 is read."""
    pool, _members, kw = _wide()
    members = [feature(c, floor=0.99 if c == "adx" else None) for c in COLUMNS[:19]]
    with pytest.raises(ValueError, match="B1h"):
        run_build(monkeypatch, tmp_path / "x", pool, members, start=START, end=END, **kw)
    assert len(pool.feature_fetches) == 3  # block 0's three chunks only
    assert _spills(tmp_path / "x") == []


def test_unset_column_block_refuses(monkeypatch, tmp_path):
    pool, members, kw = _one_column()
    pool.block = None
    with pytest.raises(ValueError, match="snapshot_feature_column_block is not set"):
        run_build(monkeypatch, tmp_path / "x", pool, members, start=START, end=END, **kw)
    assert not pool.feature_fetches and _spills(tmp_path / "x") == []


# --- the streaming bound ------------------------------------------------------------------------

_BOUND_DAYS = [
    datetime(d.year, d.month, d.day, tzinfo=UTC)
    for d in snapshot._trading_days(
        np.datetime64("2024-04-01"), np.datetime64("2024-12-31")
    ).tolist()
]
_BOUND_M, _BOUND_CHUNK = 36, 18


def _usable_columns(k):
    out = []
    for c in sorted(REG.applicable_outputs("1d")):
        try:
            snapshot.feature_inputs.check_columns([c], REG, "1d")
            snapshot.feature_inputs.refuse_path_dependent(c, REG)
            snapshot.feature_inputs.column_memory_bars(c, _real_config(), REG, "1d")
        except snapshot.feature_inputs.FeatureInputRefused:
            continue
        if REG.by_output(c).origin != "regime" and not c.startswith("canary"):
            out.append(c)
    assert len(out) >= k
    return out[:k]


def _peak(monkeypatch, tmp_path, k, block):
    """tracemalloc's peak over one whole build. The fake collects cyclic garbage before each
    feature read (the registry's per-column walks leave cycles), so the peak measures live data,
    not the collector's timing; memmapped spill pages are not traced, which is the point."""
    pool = StreamPool(
        _syms(_BOUND_M), chunk=_BOUND_CHUNK, block=block, days=_BOUND_DAYS, collect=True
    )
    members = [feature(c) for c in _usable_columns(k)]
    gc.collect()
    tracemalloc.start()
    try:
        run_build(
            monkeypatch, tmp_path / f"{k}_{block}", pool, members, start="2024-06-03", end=END
        )
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_peak_memory_grows_with_the_block_not_with_k(monkeypatch, tmp_path):
    """Flat in K at a fixed block, larger with the block. The one-statement read held every
    column twice (scattered and masked), 2 K planes, so its peak grew with K."""
    plane = len(_BOUND_DAYS) * _BOUND_M * 4
    _peak(monkeypatch, tmp_path, 2, 8)  # warm the one-time caches (APR types, calendar)
    k16_b8 = _peak(monkeypatch, tmp_path, 16, 8)
    k32_b8 = _peak(monkeypatch, tmp_path, 32, 8)
    k32_b32 = _peak(monkeypatch, tmp_path, 32, 32)
    assert abs(k32_b8 - k16_b8) <= 0.10 * k16_b8, (k16_b8, k32_b8, plane)
    assert k32_b32 - k32_b8 >= 0.5 * 24 * plane, (k32_b8, k32_b32, plane)
