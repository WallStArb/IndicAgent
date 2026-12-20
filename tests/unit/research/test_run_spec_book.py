"""run_spec's ridge_multi book paths (todo 442, plan 2 T13): the counted run's context carries the launcher's member
store and memory floor, one BLAS thread a worker and no contribution accounting; the book smoke runs on the
smoke-only seed bases with its power decision forced (recorded as forced) and is refused outside synthetic
mode; a saved panel's member arrays reach S2b.
"""

from __future__ import annotations

import asyncio
import dataclasses
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import threadpoolctl

from scripts.research import run_spec
from src.intelligence.research.spec import BookSpec, CombinerSpec, LoadedSpec, PowerSpec
from tests.unit.research.test_runner_feature_members import book_panel

COUNTED_BASES = {6_442_000, 6_443_000, 6_452_000, 6_453_000, 4_420_000, 9_442_000, 9_462_000}


def _loaded(kind: str = "ridge_multi") -> LoadedSpec:
    power = PowerSpec.model_construct(seed=6_442_000, calibration_seed=6_443_000, signal_share=0.5)
    book = BookSpec.model_construct(
        book="cfr", combiner=CombinerSpec.model_construct(kind=kind), power=power
    )
    return LoadedSpec("research/specs/b.yaml", book, "", "h" * 64, None)


def _args(monkeypatch, *argv: str):
    """The namespace run_spec.main parses from `argv` (its _main replaced by a capture)."""
    captured = {}

    async def capture(args):
        captured["args"] = args
        return 0

    monkeypatch.setattr(run_spec, "_main", capture)
    monkeypatch.setattr(sys, "argv", ["run_spec.py", "--spec", "research/specs/b.yaml", *argv])
    run_spec.main()
    monkeypatch.undo()
    return captured["args"]


def test_the_smoke_spec_moves_only_the_power_and_calibration_seeds_to_the_smoke_bases() -> None:
    smoke = run_spec._smoke_spec(_loaded())
    power = smoke.model.power
    assert (power.seed, power.calibration_seed) == (
        run_spec.SMOKE_POWER_SEED,
        run_spec.SMOKE_CALIBRATION_SEED,
    )
    assert power.signal_share == 0.5 and smoke.model.book == "cfr"
    assert not {run_spec.SMOKE_POWER_SEED, run_spec.SMOKE_CALIBRATION_SEED} & COUNTED_BASES
    # the power replicates (seed + r, r < 100) stay off every other base's first hundred draws
    assert all(abs(run_spec.SMOKE_POWER_SEED - b) >= 100 for b in COUNTED_BASES)


def test_the_book_smoke_needs_a_book_with_a_power_block() -> None:
    loaded = _loaded()
    bare = dataclasses.replace(loaded, model=loaded.model.model_copy(update={"power": None}))
    with pytest.raises(SystemExit, match="--book-smoke runs a book with a power block"):
        run_spec._smoke_spec(bare)


def test_the_book_smoke_is_refused_outside_synthetic_mode(monkeypatch) -> None:
    args = _args(monkeypatch, "--book-smoke", "--mode", "real")
    with pytest.raises(SystemExit, match="--book-smoke is synthetic-only"):
        asyncio.run(run_spec._main(args))


def _real_ctx(monkeypatch, loaded: LoadedSpec, *argv: str):
    seen = {}

    def gate(root, spec, stage):
        seen["gate"] = (root, spec)
        return []

    async def apr(dsn):
        values = {k: 1 for k in (*run_spec._BUDGET_KEYS, *run_spec._CONTRIBUTION_KEYS)}
        unset = {k: None for k in run_spec.SEGMENT_KEYS.values()}  # a run before migration 664
        return {
            **values,
            **unset,
            "infra.research_runner.workers": 8,
            "infra.blas_threads_per_worker": 4,
        }

    async def run_book(loaded, ctx, *, mode):
        seen["ctx"], seen["mode"] = ctx, mode
        seen["blas"] = {pool["num_threads"] for pool in threadpoolctl.threadpool_info()}
        return {"status": "completed", "evidence": {}, "run_id": None}

    args = _args(monkeypatch, "--dsn", "postgresql://x", *argv)
    monkeypatch.setattr(run_spec.book_launch_check, "counted_run_refusals", gate)
    monkeypatch.setattr(run_spec, "_apr", apr)
    seen["guard"] = []
    monkeypatch.setattr(
        run_spec.check_apr_guard, "require_clean_guard", lambda dsn=None: seen["guard"].append(dsn)
    )
    monkeypatch.setattr(run_spec, "load_spec_from_head", lambda root, rel: loaded)
    monkeypatch.setattr(run_spec, "repo_root", lambda cwd: Path("/repo"))
    monkeypatch.setattr(run_spec, "PostgresLedger", lambda dsn: "ledger")
    monkeypatch.setattr(run_spec, "run_book", run_book)
    monkeypatch.setattr(run_spec, "_print_book", lambda *a: None)
    asyncio.run(run_spec._main(args))
    return seen["ctx"], seen


def test_the_counted_book_run_carries_the_launchers_store_and_floor(monkeypatch, tmp_path) -> None:
    before = threadpoolctl.threadpool_info()
    ctx, seen = _real_ctx(
        monkeypatch, _loaded(), "--member-store-dir", str(tmp_path), "--mem-floor-gib", "24"
    )
    assert seen["gate"] == (Path("/repo"), "research/specs/b.yaml")  # B5: the launch check ran
    assert seen["blas"] == {1}  # B5: the parent's own BLAS, every loaded library, pinned
    assert threadpoolctl.threadpool_info() == before  # scoped: the caller's limits come back
    assert ctx.member_store_dir == tmp_path and ctx.mem_floor_gib == 24.0
    assert ctx.contribution is None  # run_book refuses subset refits for a ridge_multi book
    assert ctx.pool_factory.keywords == {"blas_threads_per_worker": 1}  # plan 2 section 1


def test_a_real_run_audits_the_apr_guard_before_apr_and_the_ledger(monkeypatch, tmp_path) -> None:
    _, seen = _real_ctx(monkeypatch, _loaded(), "--mode", "real")
    assert seen["guard"] == ["postgresql://x"]  # the run's own dsn


def test_an_exploration_run_audits_the_guard_too(monkeypatch) -> None:
    def refuse(dsn=None):
        raise SystemExit("the APR guard audit failed")

    monkeypatch.setattr(run_spec.check_apr_guard, "require_clean_guard", refuse)
    args = _args(monkeypatch, "--dsn", "postgresql://x", "--mode", "exploration")
    monkeypatch.setattr(
        run_spec, "load_spec_from_head", lambda root, rel: SimpleNamespace(model=object())
    )
    monkeypatch.setattr(run_spec, "repo_root", lambda cwd: Path("/repo"))
    monkeypatch.setattr(run_spec, "_ridge_multi", lambda loaded: False)
    with pytest.raises(SystemExit, match="guard audit"):
        asyncio.run(run_spec._main(args))


def test_a_failed_guard_audit_stops_a_real_run(monkeypatch) -> None:
    def refuse(dsn=None):
        raise SystemExit("the APR guard audit failed")

    def apr(dsn):
        raise AssertionError("APR read after a refused audit")

    monkeypatch.setattr(run_spec.check_apr_guard, "require_clean_guard", refuse)
    monkeypatch.setattr(run_spec, "_apr", apr)
    args = _args(monkeypatch, "--dsn", "postgresql://x")
    monkeypatch.setattr(run_spec, "load_spec_from_head", lambda root, rel: _loaded())
    monkeypatch.setattr(run_spec, "repo_root", lambda cwd: Path("/repo"))
    monkeypatch.setattr(run_spec.book_launch_check, "counted_run_refusals", lambda *a: [])
    with pytest.raises(SystemExit):
        asyncio.run(run_spec._main(args))


def test_another_book_keeps_its_apr_blas_and_contribution(monkeypatch) -> None:
    ctx, seen = _real_ctx(monkeypatch, _loaded(kind="ridge"))
    assert "gate" not in seen  # only a ridge_multi book is gated (family10's runs are untouched)
    assert ctx.contribution is not None and ctx.member_store_dir is None
    assert ctx.pool_factory.keywords == {"blas_threads_per_worker": 4}


def test_a_saved_panel_attaches_its_member_arrays_for_a_feature_member_family(tmp_path) -> None:
    from src.intelligence.research import panel as panel_mod
    from src.intelligence.research.runner import InputSources

    path = panel_mod.save(book_panel("1d", ("1d",)), tmp_path / "panel")

    class _Fam:
        def __init__(self, inputs: bool) -> None:
            self.members = [type("M", (), {"input": object() if inputs else None})()]

    for inputs in (True, False):
        loaded = type("L", (), {"families": (), "model": _Fam(inputs)})()
        args = type("A", (), {"panel": str(path)})()
        panel = run_spec._synthetic_panel(args, loaded)
        if inputs:
            assert isinstance(panel.sources, InputSources) and panel.sources.path == path
            assert panel.sources.symbols == tuple(panel.symbols)
        else:
            assert not isinstance(panel.sources, InputSources)


def test_run_book_refuses_the_forced_power_decision_on_a_real_book() -> None:
    from src.intelligence.research import runner

    with pytest.raises(ValueError, match="force_powered is the synthetic book smoke's override"):
        asyncio.run(runner.run_book(_loaded(), None, mode="real", force_powered=True))


@pytest.mark.parametrize("smoke", [True, False])
def test_only_the_book_smoke_forces_the_power_decision(monkeypatch, smoke: bool) -> None:
    seen = {}

    async def run_book(loaded, ctx, *, mode, panel, power_replicates, force_powered):
        seen["mode"], seen["force_powered"] = mode, force_powered
        return {"status": "completed", "evidence": {}, "run_id": None}

    args = _args(monkeypatch, "--mode", "synthetic", *(["--book-smoke"] if smoke else []))
    monkeypatch.setattr(run_spec, "load_spec_from_file", lambda p, root=None: _loaded())
    monkeypatch.setattr(run_spec, "_synthetic_panel", lambda args, loaded: None)
    monkeypatch.setattr(run_spec, "run_book", run_book)
    monkeypatch.setattr(run_spec, "_print_book", lambda *a: None)
    asyncio.run(run_spec._main(args))
    assert seen == {"mode": "synthetic", "force_powered": smoke}


def _direct(monkeypatch, capsys, refusals: list[str], stage: str | None) -> tuple[int, str]:
    """`run_spec.py --mode real` on a ridge_multi book, called directly: APR, the ledger and
    run_book fail the test if reached; the book-run checks return `refusals`."""

    def untouched(*a, **k):
        raise AssertionError("reached past the pre-ledger gate")

    async def apr(dsn):
        untouched()

    if stage is None:
        monkeypatch.delenv("GUARDED_STAGE", raising=False)
    else:
        monkeypatch.setenv("GUARDED_STAGE", stage)
    monkeypatch.setattr(run_spec, "_apr", apr)
    monkeypatch.setattr(run_spec, "PostgresLedger", untouched)
    monkeypatch.setattr(run_spec, "run_book", untouched)
    monkeypatch.setattr(run_spec, "load_spec_from_head", lambda root, rel: _loaded())
    monkeypatch.setattr(run_spec, "repo_root", lambda cwd: Path("/repo"))
    monkeypatch.setattr(run_spec.book_launch_check, "book_run_refusals", lambda root, s: refusals)
    monkeypatch.setattr(
        sys, "argv", ["run_spec.py", "--spec", "research/specs/b.yaml", "--dsn", "postgresql://x"]
    )
    code = run_spec.main()
    return code, capsys.readouterr().err


def test_a_direct_counted_run_outside_the_launcher_refuses_before_the_ledger(
    monkeypatch, capsys
) -> None:
    """B5: without the launcher's stage label the run refuses (exit 2) before APR or the ledger."""
    code, err = _direct(monkeypatch, capsys, [], None)
    assert code == 2
    assert (
        "REFUSED a counted ridge_multi run starts only through ic_sweep_launch.sh book-run" in err
    )


def test_a_direct_counted_run_refuses_on_any_book_run_refusal_before_the_ledger(
    monkeypatch, capsys
) -> None:
    """B5: the stage label alone is not enough; every book-run refusal (the smoke share, the bind
    commit, the certificate) stops it before the ledger, through the one check function."""
    smoke = "book cfr: power.signal_share 0.123 is the smoke-only value (R16)"
    code, err = _direct(monkeypatch, capsys, [smoke, "the bind commit changes more"], "book_run")
    assert code == 2
    assert f"REFUSED {smoke}; the bind commit changes more" in err
