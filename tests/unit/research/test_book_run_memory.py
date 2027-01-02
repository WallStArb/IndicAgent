"""Plan 2 T10's promised check (review B4): each phase of `member_store.book_run_estimate` bounds
the real code path's traced peak from above, and by no more than half again, at a reduced
synthetic shape. Each phase runs once untraced first (numba compiles, caches fill), then once
under tracemalloc, which sees numpy's and numba's arrays (memmapped pages are page cache, which
MemAvailable counts as available, and are not traced). Inputs a phase reads are allocated before
the trace starts: the estimate's resident term holds them.

Also review B3's column bound: from coverage dates alone, `runner._column_bound` equals
`dividends.total_return`'s column count when every event splits, and the yield-free margin is
the columns those events add."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import tracemalloc
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from src.intelligence.research import book_diagnostics, dividends, evaluate, power
from src.intelligence.research import member_store as ms
from src.intelligence.research import runner as runner_mod
from src.intelligence.research import snapshot as snapshot_mod
from src.intelligence.research import synthetic_members as sm
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec, walk_forward_ridge_multi
from src.intelligence.research.construction import RankVolNeutral
from src.intelligence.research.panel import Panel
from src.intelligence.research.spec import load_spec_from_file
from src.intelligence.research.timing_persistence import persistent_book_timing

N, M, K = 400, 300, 24
SPEC = MultiInputRidgeSpec(100, 10, 6, (0.1, 1.0, 10.0), 5, 0.08, 2)
BLOCK = SPEC.refit_rows
WALKER = dict(
    block_rows=BLOCK,
    buffer_rows=SPEC.training_rows + SPEC.refit_rows,
    inner_rows=-(-SPEC.window_rows // SPEC.inner_blocks) + 1,
)
S0_READ = (10, 4)  # S0's (symbol chunk, column block) at the reduced shape
MARGIN = 1.5  # the estimate may exceed the traced peak by at most half again


def _traced_peak(fn) -> int:
    fn()  # untraced: numba compiles, caches fill
    tracemalloc.start()
    try:
        fn()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def _bounds(estimate: int, measured: int) -> None:
    assert measured <= estimate <= MARGIN * measured, (estimate, measured, estimate / measured)


@dataclasses.dataclass(frozen=True)
class _Cfg:
    warmup_sessions: int = 5


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("book_run_memory")
    rng = np.random.default_rng(0)
    store = ms.MemberStore(tmp / "store", N, M, K)
    for j in range(K):
        plane = rng.standard_normal((N, M))
        plane[rng.random((N, M)) < 0.2] = np.nan
        store.write(j, plane)
    stored = store.finish(BLOCK)
    target = rng.standard_normal((N, M))
    target[rng.random((N, M)) < 0.05] = np.nan
    finite = np.lib.format.open_memmap(tmp / "f.npy", mode="w+", dtype=bool, shape=(N, M, K))
    finite[:] = rng.random((N, M, K)) > 0.2
    finite.flush()
    np.save(tmp / "t.npy", np.isfinite(target))
    np.save(tmp / "v.npy", np.ones((N, M), bool))
    return stored, target, tmp


def test_the_walker_term_bounds_the_walk_on_the_store(case) -> None:
    stored, target, _ = case
    with threadpool_limits(1):
        got = _traced_peak(lambda: walk_forward_ridge_multi(stored, target, SPEC, block_rows=BLOCK))
    _bounds(ms.walker_peak_bytes(N, M, K, **WALKER), got)


def test_the_timing_planes_bound_s8_past_the_combiner(case) -> None:
    stored, target, _ = case
    combined = walk_forward_ridge_multi(stored, target, SPEC, block_rows=BLOCK)

    class _Stub:  # the walker's output, so only the timing phase is traced
        def combine(self, stack, fwd, row_session_dates=None):
            return combined.copy()

    vol = np.abs(np.random.default_rng(1).standard_normal((N, M))) + 0.1
    with threadpool_limits(1):
        got = _traced_peak(
            lambda: persistent_book_timing(
                stored,  # type: ignore[arg-type]  # a RowSource, handed to the stub only
                target,
                vol,
                np.ones(N, bool),
                combiner=_Stub(),  # type: ignore[arg-type]
                rule=RankVolNeutral(direction=1, coverage_floor=10),
                bars_per_session=1,
                warmup_sessions=5,
                memory_sessions=120,
                overlap_sessions=4,
            )
        )
    _bounds(ms.TIMING_PLANES * N * M * 8, got)


def test_the_excess_planes_bound_the_diagnostics_excess(case) -> None:
    _, target, _ = case
    got = _traced_peak(
        lambda: book_diagnostics.timing_excess(
            target, np.ones(N, bool), warmup_sessions=5, memory_sessions=120
        )
    )
    _bounds(ms.EXCESS_PLANES * N * M * 8, got)


def test_the_replicate_term_bounds_one_member_plant_replicate(case, monkeypatch) -> None:
    _, _, tmp = case
    monkeypatch.setattr(evaluate, "trade_mask", lambda dates, cfg: np.ones(len(dates), bool))
    taus = tuple((5, 20, 60, 200)[j % 4] for j in range(K))
    problem = power.MemberPowerProblem(
        plant=sm.MemberPlant.draw(taus, 0.5, seed=2),
        plant_coef=0.1,
        finite_mask_path=str(tmp / "f.npy"),
        target_mask_path=str(tmp / "t.npy"),
        vol_mask_path=str(tmp / "v.npy"),
        dates=np.arange(N),
        valid=np.ones(N, dtype=bool),
        rule=RankVolNeutral(direction=1, coverage_floor=10),
        combiner=runner_mod._stored_combiner(SPEC, BLOCK),
        vol_window_rows=60,
        vol_min_finite=30,
        cfg=_Cfg(),
        memory_sessions=120,
        bar=0.05,
    )
    with threadpool_limits(1):
        got = _traced_peak(lambda: power.run_member_replicate(problem, 7))
    _bounds(ms.replicate_peak_bytes(N, M, K, **WALKER), got)


def test_the_calibration_term_bounds_calibrate(case) -> None:
    _, target, tmp = case
    finite = np.load(tmp / "f.npy", mmap_mode="r")
    plant = sm.MemberPlant.draw(tuple((5, 20, 60, 200)[j % 4] for j in range(K)), 0.5, seed=2)
    panels = 3
    got = _traced_peak(
        lambda: sm.calibrate(
            plant,
            finite,
            np.isfinite(target),
            target_ic=0.02,
            tolerance=0.5,
            n_panels=panels,
            seed=9,
            coverage_floor=10,
            block_rows=BLOCK,
        )
    )
    _bounds(ms.calibration_peak_bytes(N, M, K, panels=panels, block_rows=BLOCK), got)


def test_the_estimate_is_resident_plus_the_largest_phase_and_counts_s0() -> None:
    terms = ms.book_run_estimate(
        N, M, K, calibration_panels=4, workers=1, process_bytes=10**9, s0_read=S0_READ, **WALKER
    )
    phases = ("s2", "calibration", "power", "s8", "diagnostics", "shift")
    assert terms["peak"] == max(terms["s0"], terms["resident"] + max(terms[p] for p in phases))
    assert terms["power"] == ms.replicate_peak_bytes(N, M, K, **WALKER)  # one worker: in process
    two = ms.book_run_estimate(
        N, M, K, calibration_panels=4, workers=2, process_bytes=10**9, s0_read=S0_READ, **WALKER
    )
    assert two["power"] == 2 * (terms["power"] + 10**9)
    # S0 streamed: at a full book's shape it is the held bars and one column block, where the
    # one-read S0 was over 500 GiB. The 28 GiB book_run floor (migration 662) holds here without
    # the shift plan (shift_positions=0, a rule that ignores it), which alone would refuse it
    full = ms.book_run_estimate(
        6694,
        12857,
        240,
        block_rows=21,
        buffer_rows=279,
        inner_rows=52,
        calibration_panels=4,
        workers=1,
        process_bytes=0,
        s0_read=(100, 16),
    )
    assert 10 * 2**30 < full["s0"] <= full["peak"] < 28 * 2**30


def test_the_estimate_grows_with_the_shape() -> None:
    """A pre-ledger pass on bounds n_pre >= n and m_pre >= m implies the post-S0 check passes."""
    base = dict(calibration_panels=4, workers=2, process_bytes=10**8, s0_read=S0_READ, **WALKER)
    peak = ms.book_run_estimate(N, M, K, **base)["peak"]
    assert ms.book_run_estimate(N + 50, M, K, **base)["peak"] >= peak
    assert ms.book_run_estimate(N, M + 50, K, **base)["peak"] >= peak


def _dividend_case():
    """Four names on 40 sessions: A covered with two suspect events, B covered with a gap and a
    non-suspect event, C two coverage spans with a hole, D uncovered."""
    days = np.array([np.datetime64("2020-01-01") + i for i in range(40)], dtype="datetime64[D]")
    symbols = ("A", "B", "C", "D")
    covered = np.zeros((40, 4), dtype=bool)
    covered[:, 0] = True
    covered[5:, 1] = True
    covered[12:15, 1] = False
    covered[:11, 2] = covered[20:, 2] = True
    div_yield = np.zeros((40, 4))
    unconfirmed = np.zeros((40, 4))
    unconfirmed[[8, 30], 0] = 0.4  # suspect at 0.10
    div_yield[25, 1] = unconfirmed[25, 1] = 0.02  # an ordinary dividend: no split
    grid = dividends.DividendGrid(symbols, div_yield, unconfirmed, covered)
    ones = np.ones((40, 4))
    panel = Panel(
        tf="1d",
        symbols=symbols,
        timestamps=days,
        bars_per_session=1,
        valid=np.ones(40, dtype=bool),
        open=ones,
        close=ones,
        volume=ones,
    )
    return grid, panel


def test_the_column_count_is_total_returns_own() -> None:
    """The runner's restated segment rule (R20, interim duplication) gives the columns
    `dividends.total_return` makes: A 3, B 2, C 2, D dropped."""
    grid, panel = _dividend_case()
    count = runner_mod._total_return_columns(grid, 0.10)
    assert count == len(dividends.total_return(panel, grid, 0.10).symbols) == 7


def test_the_dividend_read_returns_the_scalar_and_logs_nothing(monkeypatch, caplog, capsys):
    """R20: the estimator may read dividend amounts only because nothing but the column count
    leaves it: `_dividend_columns` returns an int, prints and logs nothing, and the pre-ledger
    shape basis carries no per-name or amount field."""

    grid, _ = _dividend_case()

    class _Conn:
        async def fetch(self, sql, *args):
            if "config_key" in sql:
                keys = runner_mod.snapshot._DISPUTE_RULE_KEYS
                return [
                    {"config_key": k, "config_value": "0.1", "value_type": "float"} for k in keys
                ]
            return []

        async def close(self):
            pass

    async def connect(dsn):
        return _Conn()

    monkeypatch.setattr(runner_mod, "connect_with_codecs", connect)
    monkeypatch.setattr(runner_mod.dividends, "dividend_grid", lambda *a, **k: grid)
    caplog.set_level("DEBUG")
    got = asyncio.run(
        runner_mod._dividend_columns(
            "dsn",
            grid.symbols,
            np.arange(40).astype("datetime64[D]"),
            date(2020, 1, 1),
            date(2020, 3, 1),
            0.10,
        )
    )
    assert type(got) is int and got == 7
    assert [r for r in caplog.records if r.name != "asyncio"] == []
    assert capsys.readouterr() == ("", "")

    from tests.unit.research.test_runner_ridge_multi import _ctx, _family, _memories

    family = _family()
    from src.intelligence.research.spec import TotalReturnSpec

    total = TotalReturnSpec(suspect_yield=0.10)
    tr = family.panel.model_copy(update={"total_return": total})
    family = family.model_copy(update={"panel": tr})

    async def universe(dsn, spec):
        return list(grid.symbols), None

    async def sizes(dsn):
        return 100, 16

    monkeypatch.setattr(runner_mod, "_universe", universe)
    monkeypatch.setattr(runner_mod, "_s0_read_sizes", sizes)
    n, m, basis = asyncio.run(
        runner_mod._preflight_book_shape(family, _ctx(dsn="dsn"), _memories(family))
    )
    assert m == 7 and set(basis) == {
        "sessions",
        "warmup_prefix",
        "universe",
        "columns",
        "chunk",
        "column_block",
    }
    assert all(type(v) is int for v in basis.values())


class _FeatureConn:
    """A pool and its one connection over a full (symbol, bar_ts) grid of stored rows, built at
    each fetch so the trace holds them as it holds asyncpg's records."""

    def __init__(self, days: np.ndarray, columns: int) -> None:
        self.days, self.columns = days, columns

    def acquire(self):
        return _null_async(self)

    def transaction(self, **_kw):
        return _null_async(self)

    async def fetch(self, sql, tf, names, lo, hi):
        return [
            (
                s,
                datetime(d.year, d.month, d.day, tzinfo=UTC),
                *(i + 0.5 for i in range(self.columns)),
            )
            for s in names
            for d in self.days.tolist()
        ]


@contextlib.asynccontextmanager
async def _null_async(value):
    yield value


def test_s0_stream_term_bounds_the_streamed_read(tmp_path, monkeypatch) -> None:
    """S0 streams the stored columns in blocks and symbol chunks (T9b) and spills each finished
    column, so its working set is one block's arrays and one chunk's rows, never the K planes."""
    n, m, k, chunk, block = 250, 300, 10, 10, 4
    days = np.arange(n) + np.datetime64("2020-01-01")
    columns = [f"c{i}" for i in range(k)]
    conn = _FeatureConn(days, block)
    fi = snapshot_mod.feature_inputs
    monkeypatch.setattr(fi, "feature_select_sql", lambda block_cols, *a, **kw: "")
    monkeypatch.setattr(fi, "column_memory_bars", lambda *a, **kw: 20)
    monkeypatch.setattr(snapshot_mod, "_check_rows_inside_provenance", lambda rows, tried: None)
    names = tuple(f"S{j:04d}" for j in range(m))
    req = snapshot_mod.SourceRequest(
        tf="1d",
        pinned_config_projection_hash="",
        members=tuple(
            snapshot_mod.MemberSourceRequest(c, "feature", c, None, None, None, None)
            for c in columns
        ),
        need_high_low=False,
    )
    panel = dataclasses.make_dataclass("_Panel", ["symbols", "tf", "timestamps"])
    book = panel(names, "1d", days.astype("datetime64[ns]"))
    runs = iter(range(2))

    def run() -> None:
        spill = tmp_path / str(next(runs))
        spill.mkdir()
        ctx = snapshot_mod._Ctx(
            conn, None, book, None, datetime(2020, 1, 1, tzinfo=UTC), None, 0, chunk, block, spill
        )
        info = {"columns": {}}
        asyncio.run(
            snapshot_mod._stream_stored(
                ctx, req, {"config": None}, book, None, np.ones(n, bool), info
            )
        )

    _bounds(ms.s0_stream_bytes(n, m, k, chunk=chunk, column_block=block), _traced_peak(run))


def test_the_check_after_s0_leaves_s0_out() -> None:
    """The post-S0 backstop runs once S0's arrays are gone: S0 must not refuse it after the
    ledger opened the run."""
    full = dict(block_rows=21, buffer_rows=279, inner_rows=52, calibration_panels=4, workers=1)
    after = ms.book_run_estimate(6694, 12857, 240, process_bytes=0, count_s0=False, **full)
    phases = ("s2", "calibration", "power", "s8", "diagnostics", "shift")
    assert after["s0"] == 0
    assert after["peak"] == after["resident"] + max(after[p] for p in phases)


@pytest.mark.parametrize("change", [{"kind": "kernel"}, {"tf": "1h"}])
def test_the_preflight_refuses_a_source_the_s0_term_does_not_cover(change) -> None:
    from tests.unit.research.test_runner_ridge_multi import _ctx, _family, _memories

    family = _family()
    first = family.members[0]
    other = first.model_copy(update={"input": first.input.model_copy(update=change)})
    mixed = family.model_copy(update={"members": [other, *family.members[1:]]})
    with pytest.raises(runner_mod.RunRefused, match="S0 memory term"):
        asyncio.run(runner_mod._preflight_book_shape(mixed, _ctx(dsn="dsn"), _memories(family)))


@pytest.mark.parametrize(
    "values",
    [{}, {"infra.research.snapshot_feature_chunk_symbols": 100}],
)
def test_the_s0_read_sizes_refuse_an_unset_key(values, monkeypatch) -> None:
    class _Conn:
        async def close(self):
            pass

    async def connect(dsn):
        return _Conn()

    async def read(conn, keys):
        return values

    monkeypatch.setattr(runner_mod, "connect_with_codecs", connect)
    monkeypatch.setattr(runner_mod, "read_apr_async", read)
    with pytest.raises(runner_mod.RunRefused, match="is not set"):
        asyncio.run(runner_mod._s0_read_sizes("dsn"))


def test_counting_s0_without_its_read_sizes_raises() -> None:
    with pytest.raises(ValueError, match="s0_read"):
        ms.book_run_estimate(N, M, K, calibration_panels=4, workers=1, process_bytes=0, **WALKER)


def test_the_shift_plan_counts_one_square_per_position_and_s0_reads_the_universe() -> None:
    base = dict(calibration_panels=4, workers=1, process_bytes=0, s0_read=S0_READ, **WALKER)
    plain = ms.book_run_estimate(N, M, K, **base)
    shifted = ms.book_run_estimate(N, M, K, shift_positions=10, **base)
    assert shifted["shift"] - plain["shift"] == (10 + 4) * M * M * 8  # plan and its temporaries
    assert plain["shift"] == 10 * N * M * 8
    wide = ms.book_run_estimate(N, M, K, s0_names=2 * M, **base)
    assert wide["s0"] > plain["s0"] and wide["power"] == plain["power"]


def test_the_shift_plan_past_one_worker_counts_the_parent_feeder_and_worker_copies() -> None:
    base = dict(
        calibration_panels=4, process_bytes=10**8, shift_positions=10, s0_read=S0_READ, **WALKER
    )
    one = ms.book_run_estimate(N, M, K, workers=1, **base)
    two = ms.book_run_estimate(N, M, K, workers=2, **base)
    squares = (10 + 4) * M * M * 8
    assert one["shift"] == squares + 10 * N * M * 8
    assert two["shift"] == 4 * squares + 10 * N * M * 8 + 2 * (3 * N * M * 8 + 10**8)


def test_the_budget_after_s0_reads_the_admitted_memavailable(monkeypatch) -> None:
    """After S0 the panel is resident: a widened panel is judged against the MemAvailable the
    run was admitted on, never a second reading that would count the panel twice."""
    from tests.unit.research.test_runner_ridge_multi import _book, _ctx, _family

    def no_reading():
        raise AssertionError("MemAvailable read after S0")

    monkeypatch.setattr(runner_mod, "mem_available_bytes", no_reading)
    book = _book(_family())
    ctx = _ctx(mem_floor_gib=1e6)
    fits = runner_mod._book_memory_budget(
        book, 500, 300, 40, 1, 5, ctx, after_s0=True, available=2**50
    )
    tight = runner_mod._book_memory_budget(
        book, 500, 300, 40, 1, 5, ctx, after_s0=True, available=2**20
    )
    assert not fits["refused"] and tight["refused"] and fits["mem_available_bytes"] == 2**50


def test_price_where_unknown_keeps_every_name_and_session_and_still_splits_a_suspect_event():
    """Todo 846 option A: unknown dividends become price returns; recorded ones are unchanged."""
    from src.intelligence.research import dividends

    covered = np.array([[True, False], [False, False], [True, False]])
    yields = np.array([[0.0, 0.0], [0.0, 0.0], [0.5, 0.0]])
    grid = dividends.DividendGrid(("A", "B"), yields, yields.copy(), covered)
    priced = runner_mod._price_where_unknown(grid)
    assert priced.div_covered.all() and np.array_equal(priced.div_yield, yields)
    assert runner_mod._total_return_columns(grid, 0.10) == 2  # A splits twice; B is dropped
    assert runner_mod._total_return_columns(priced, 0.10) == 3  # A's suspect split, and B


def _family_442():
    path = Path(__file__).resolve().parents[3] / "research/specs/combined_features_h5.yaml"
    return load_spec_from_file(path).model


def _late_event_case():
    """Twelve sessions: M is covered and has a 50% event declared after its ex-date (session 3);
    U has no dividend on record. (panel, the rows S0's dividend SQL returns.)"""
    days = np.datetime64("2024-01-01") + np.arange(12)
    walk = 50 * np.exp(np.cumsum(np.random.default_rng(0).normal(0, 0.01, (12, 2)), axis=0))
    panel = Panel(
        tf="1d",
        symbols=("M", "U"),
        timestamps=days,
        bars_per_session=1,
        valid=np.ones(12, dtype=bool),
        open=walk,
        close=walk * 1.001,
        volume=np.ones((12, 2)),
        window_price=walk,
    )
    span = {"covered_from": date(2024, 1, 1), "covered_to": date(2024, 1, 12)}
    event = {"ex_date": date(2024, 1, 4), "dividend_yield": 0.5, "declared_on": date(2024, 1, 5)}
    rows = {
        snapshot_mod._DIV_COVERAGE_SQL: [{"symbol": "M", "source": dividends.MASSIVE, **span}],
        snapshot_mod._DIV_GAPS_SQL: [],
        snapshot_mod._MASSIVE_EVENTS_SQL: [{"symbol": "M", **event}],
        snapshot_mod._DIV_EVENTS_SQL: [],
        snapshot_mod._DISTRIBUTIONS_SQL: [],
    }
    return panel, rows


def _late_event_grid(panel, rows, distributions=(), suspect_yield=None):
    (cover,) = rows[snapshot_mod._DIV_COVERAGE_SQL]
    return dividends.dividend_grid(
        panel.timestamps,
        panel.symbols,
        {},
        [],
        dividends.DisputeRule(rel_tolerance=0.1, noise_margin=1.25),
        massive_coverage={"M": (cover["covered_from"], cover["covered_to"])},
        massive_events=[
            dividends.MassiveYieldEvent(**r) for r in rows[snapshot_mod._MASSIVE_EVENTS_SQL]
        ],
        distributions=distributions,
        suspect_yield=suspect_yield,
    )


def test_the_442_panel_keeps_an_uncovered_name_and_splits_at_a_late_declared_event() -> None:
    """Todo 846 option A, through `_prepare_panel` on the book's own spec."""
    source, rows = _late_event_case()
    spec, grid = _family_442(), _late_event_grid(source, rows)
    assert spec.panel.total_return.unknown_dividends == "price"
    panel, _ = runner_mod._prepare_panel(spec, source, source_hash=None, symbols=None, grid=grid)
    assert panel.symbols == ("M", "M~1", "U")
    made = panel.manifest["total_return"]
    assert made["events_applied"] == 0 and made["symbols_without_coverage"] == []
    assert made["splits"] == [["M~1", "2024-01-04"]]
    for name in ("open", "close"):  # price returns: no level is rescaled, no session is lost
        raw, got = getattr(source, name), getattr(panel, name)
        np.testing.assert_array_equal(got[:, 2], raw[:, 1])
        np.testing.assert_array_equal(got[:3, 0], raw[:3, 0])
        np.testing.assert_array_equal(got[3:, 1], raw[3:, 0])
        assert np.isnan(got[3:, 0]).all() and np.isnan(got[:3, 1]).all()


def test_the_preflight_counts_the_price_where_unknown_panels_columns(monkeypatch) -> None:
    """Todo 846 option A: the memory shape is the panel's, on the same dividend facts."""
    source, rows = _late_event_case()
    # an unknown distribution on M, so a reader that skips the read counts one column short
    unknown = {"symbol": "M", "ex_date": date(2024, 1, 9), "known": False}
    rows[snapshot_mod._DISTRIBUTIONS_SQL] = [unknown]

    class _Conn:
        async def fetch(self, sql, *args):
            return rows[sql]

        async def close(self):
            pass

    async def connect(dsn):
        return _Conn()

    async def rule(conn, keys):
        return dict(zip(keys, (0.1, 1.25), strict=True))

    monkeypatch.setattr(runner_mod, "connect_with_codecs", connect)
    monkeypatch.setattr(runner_mod, "read_apr_async", rule)
    panel, _ = runner_mod._prepare_panel(
        _family_442(),
        source,
        source_hash=None,
        symbols=None,
        grid=_late_event_grid(source, rows, [dividends.distribution_from_row(unknown)], 0.1),
    )
    args = ("dsn", source.symbols, source.timestamps, date(2024, 1, 1), date(2024, 1, 13), 0.10)
    priced = asyncio.run(runner_mod._dividend_columns(*args, price_where_unknown=True))
    assert priced == len(panel.symbols) == 4
    assert asyncio.run(runner_mod._dividend_columns(*args)) == 3  # U is dropped


def test_the_preflight_shape_passes_the_specs_unknown_dividend_rule(monkeypatch) -> None:
    from tests.unit.research.test_runner_ridge_multi import _ctx, _family, _memories

    family, seen, flags = _family(), [], []

    async def universe(dsn, spec):
        return ["M", "U"], None

    async def sizes(dsn):
        return 100, 16

    async def columns(*args, price_where_unknown, intraday):
        seen.append(price_where_unknown)
        flags.append(intraday)
        return 3

    monkeypatch.setattr(runner_mod, "_universe", universe)
    monkeypatch.setattr(runner_mod, "_s0_read_sizes", sizes)
    monkeypatch.setattr(runner_mod, "_dividend_columns", columns)
    rule = _family_442().panel.total_return
    for total in (rule, rule.model_copy(update={"unknown_dividends": None})):
        panel = family.panel.model_copy(update={"total_return": total})
        spec = family.model_copy(update={"panel": panel})
        asyncio.run(runner_mod._preflight_book_shape(spec, _ctx(dsn="dsn"), _memories(family)))
    assert seen == [True, False]
    assert flags == [family.panel.tf != "1d"] * 2


def test_the_snapshot_check_expects_no_source_for_a_blanked_member() -> None:
    """A source only a blanked member names is not requested, so the snapshot need not hold it."""
    spec = _family_442()
    blanked = next(m for m in spec.members if m.blanked)
    alone = blanked.model_copy(update={"input": blanked.input.model_copy(update={"tf": "1h"})})
    two = spec.model_copy(update={"members": [spec.members[0], alone]})
    assert [r.tf for r in runner_mod._source_requests(two)] == ["1d"]
    match = runner_mod._source_match(two, _late_event_case()[0])
    assert match["source_tfs"] == ([], ["1d"]) and "config_hash.1h" not in match


def test_member_guards_reports_a_blanked_member_without_reading_a_source() -> None:
    spec = _family_442()
    blanked = next(m for m in spec.members if m.blanked)
    source, _ = _late_event_case()  # no sources and no closes_at: any alignment raises
    alpha = {blanked.name: np.full(source.close.shape, np.nan)}
    one = spec.model_copy(update={"members": [blanked]})
    reports, reach, inputs = runner_mod.member_guards(source, one, alpha, None)
    assert list(reports) == [blanked.name]
    assert reach == {blanked.name: 0} and inputs == {blanked.name: {"kind": "blanked"}}


def test_a_blanked_member_reads_nothing_and_is_refused_outside_ridge_multi():
    """Todo 846 option A."""
    spec = _family_442()
    member = next(m for m in spec.members if m.blanked)
    assert member.name == "dividend_yield"
    panel = dataclasses.replace(_dividend_case()[1], sources=None)  # any source read raises
    got = runner_mod.member_input(spec, member, panel, None)
    assert got.shape == panel.close.shape and np.isnan(got).all()
    with pytest.raises(ValueError, match="no loaded source"):
        runner_mod.member_input(spec, spec.members[0], panel, None)
    assert [r for r in runner_mod._source_requests(spec) if r.tf == "1d"]
    assert all(
        m.column != "dividend_yield" for r in runner_mod._source_requests(spec) for m in r.members
    )
    other = spec.model_copy(
        update={
            "members": [
                member.model_copy(
                    update={"signal": "src.intelligence.research.families.features.centred"}
                )
            ]
        }
    )
    with pytest.raises(runner_mod.RunRefused, match="blanked"):
        runner_mod._check_input_members(other, "real", None)
