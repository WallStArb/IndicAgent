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

import dataclasses
import tracemalloc
from datetime import date

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from src.intelligence.research import book_diagnostics, dividends, evaluate, power
from src.intelligence.research import member_store as ms
from src.intelligence.research import runner as runner_mod
from src.intelligence.research import synthetic_members as sm
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec, walk_forward_ridge_multi
from src.intelligence.research.construction import RankVolNeutral
from src.intelligence.research.panel import Panel
from src.intelligence.research.timing_persistence import persistent_book_timing

N, M, K = 400, 300, 24
SPEC = MultiInputRidgeSpec(100, 10, 6, (0.1, 1.0, 10.0), 5, 0.08, 2)
BLOCK = SPEC.refit_rows
WALKER = dict(
    block_rows=BLOCK,
    buffer_rows=SPEC.training_rows + SPEC.refit_rows,
    inner_rows=-(-SPEC.window_rows // SPEC.inner_blocks) + 1,
)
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
        N, M, K, calibration_panels=4, workers=1, process_bytes=10**9, **WALKER
    )
    phases = ("s2", "calibration", "power", "s8", "diagnostics", "shift")
    assert terms["peak"] == max(terms["s0"], terms["resident"] + max(terms[p] for p in phases))
    assert terms["power"] == ms.replicate_peak_bytes(N, M, K, **WALKER)  # one worker: in process
    two = ms.book_run_estimate(
        N, M, K, calibration_panels=4, workers=2, process_bytes=10**9, **WALKER
    )
    assert two["power"] == 2 * (terms["power"] + 10**9)
    # S0 holds 2K float32 planes and the fetched rows: at a full book's shape it dominates, so a
    # real run refuses before the ledger until T9b streams S0 (lead ruling 2026-12-07)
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
    )
    assert full["peak"] == full["s0"] > 64 * 2**30


def test_the_estimate_grows_with_the_shape() -> None:
    """A pre-ledger pass on bounds n_pre >= n and m_pre >= m implies the post-S0 check passes."""
    base = dict(calibration_panels=4, workers=2, process_bytes=10**8, **WALKER)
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
    import asyncio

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

    monkeypatch.setattr(runner_mod, "_universe", universe)
    n, m, basis = asyncio.run(
        runner_mod._preflight_book_shape(family, _ctx(dsn="dsn"), _memories(family))
    )
    assert m == 7 and set(basis) == {"sessions", "warmup_prefix", "universe", "columns"}
    assert all(type(v) is int for v in basis.values())


def test_the_check_after_s0_leaves_s0_out() -> None:
    """The post-S0 backstop runs once S0's arrays are gone: S0 must not refuse it after the
    ledger opened the run."""
    full = dict(block_rows=21, buffer_rows=279, inner_rows=52, calibration_panels=4, workers=1)
    after = ms.book_run_estimate(6694, 12857, 240, process_bytes=0, count_s0=False, **full)
    phases = ("s2", "calibration", "power", "s8", "diagnostics", "shift")
    assert after["peak"] == after["resident"] + max(after[p] for p in phases) < after["s0"]


def test_the_shift_plan_counts_one_square_per_position_and_s0_reads_the_universe() -> None:
    base = dict(calibration_panels=4, workers=1, process_bytes=0, **WALKER)
    plain = ms.book_run_estimate(N, M, K, **base)
    shifted = ms.book_run_estimate(N, M, K, shift_positions=10, **base)
    assert shifted["shift"] - plain["shift"] == 10 * M * M * 8
    wide = ms.book_run_estimate(N, M, K, s0_names=2 * M, **base)
    assert wide["s0"] > plain["s0"] and wide["power"] == plain["power"]


def test_the_shift_plan_past_one_worker_counts_the_parent_feeder_and_worker_copies() -> None:
    base = dict(calibration_panels=4, process_bytes=10**8, shift_positions=10, **WALKER)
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
