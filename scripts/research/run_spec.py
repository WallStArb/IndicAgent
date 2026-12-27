"""Run a committed research spec through the runner (architecture step 4).

The only layer of the research runner that imports services (the worker pool) and reads APR;
src/intelligence/research stays Ring 1. Every real-data number goes through here and lands in
the research_run ledger.

    .venv/bin/python scripts/research/run_spec.py --spec research/specs/<spec>.yaml
    .venv/bin/python scripts/research/run_spec.py --mode synthetic --spec <file> --panel <dir>
    .venv/bin/python scripts/research/run_spec.py --mode exploration --spec research/specs/<spec>.yaml

A ridge_multi book (todo 442, plan 2 T13) starts through scripts/ops/ic_sweep_launch.sh: `book-run`
passes --member-store-dir and --mem-floor-gib (APR infra.run_guarded.mem_floor_gib.book_run), and
`book-smoke` runs it synthetic with --book-smoke on a saved panel that carries the members'
stored-feature arrays. Its pool runs one BLAS thread a worker and the parent pins its own BLAS to
one thread before any numpy work (plan 2 section 1, thread pinning), and it carries no
contribution accounting (run_book refuses subset refits for the kind). A real ridge_multi run
passes `book_launch_check.counted_run_refusals` (the launcher's stage label and every book-run
refusal: the bind commit, the certificate, the battery pass, T18's share and planted IC) before
APR, the ledger or the snapshot is touched, so a direct call cannot skip the launcher's checks
and spend the spec hash (review finding B5).

Exit codes: 0 when every row reached a terminal status (completed, guard_failed and refused
are recorded outcomes), 2 when the run was refused before any row was written, 1 on an error.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import functools
import json
import sys
from collections.abc import Callable
from pathlib import Path

import numpy  # noqa: F401  -- loaded before threadpool_limits, which reaches loaded BLAS only
import threadpoolctl

sys.path.insert(0, ".")

from scripts.ops import book_launch_check  # noqa: E402
from services.batch_support.pool import make_worker_pool  # noqa: E402
from src.config.config_service import ConfigService  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.intelligence import position_cap
from src.intelligence.research import panel as panel_mod  # noqa: E402
from src.intelligence.research.evidence import (  # noqa: E402
    TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY,
    segments_of,
)
from src.intelligence.research.families.intraday_periodicity import SameSlotPlant  # noqa: E402
from src.intelligence.research.ledger import PostgresLedger  # noqa: E402
from src.intelligence.research.pod import run_pod  # noqa: E402
from src.intelligence.research.provenance import repo_root  # noqa: E402
from src.intelligence.research.runner import (  # noqa: E402
    BudgetConfig,
    ContributionConfig,
    InputSources,
    RunContext,
    RunRefused,
    run_book,
    run_family,
)
from src.intelligence.research.segments import SEGMENT_KEYS, SegmentConfig  # noqa: E402
from src.intelligence.research.spec import (  # noqa: E402
    BookSpec,
    PodBookSpec,
    load_spec_from_file,
    load_spec_from_head,
)
from src.intelligence.research.synthetic import (  # noqa: E402
    synthetic_price_panel,
)
from tools import check_apr_guard  # noqa: E402

# Plan 2 T13 (R16): the book smoke's power and calibration seed bases, disjoint from the counted
# run's (6,442,000 and 6,443,000), T18's study (6,452,000 and 6,453,000) and the battery's
# declared and smoke bases (4,420,000 to 4,541,000; 9,442,000; 9,462,000; 9,472,000). A smoke is
# synthetic and records nothing; its own bases keep its draws off every counted range.
SMOKE_POWER_SEED = 6_462_000
SMOKE_CALIBRATION_SEED = 6_463_000

_BUDGET_KEYS = (
    "alpha.research.vintage_id",
    "alpha.research.budget_m",
    "alpha.research.screen_alpha",
)


# Contribution accounting (migration 538, plan 187-14): handed to run_book, never read inside it.
_CONTRIBUTION_KEYS = ("alpha.research.contribution.shapley_exact_max_families",)


# Every APR key the launcher reads, by what carries it (todo 813; tests/unit/research/test_run_spec_apr_keys.py):
# RECIPE keys are in the recipe's apr_values or the run's vintage, EVIDENCE keys are recorded in the evidence
# or the snapshot manifest, EXECUTION keys only size the pool; run_spec logs neither (the launcher logs the worker
# count and pins BLAS itself).
# The per-name position limit of ledger 2026-12-26b (migration 711), by NetCapConfig field.
_NET_CAP_KEYS = {
    "book_gross_usd": "alpha.validation.book_gross_usd",
    "max_position_adv_fraction": "alpha.validation.max_position_adv_fraction",
    "execution_window": "alpha.validation.execution_window",
}
APR_RECIPE_KEYS = _BUDGET_KEYS
APR_EVIDENCE_KEYS = (
    *_CONTRIBUTION_KEYS,
    *SEGMENT_KEYS.values(),
    TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY,
    *_NET_CAP_KEYS.values(),
)
APR_EXECUTION_KEYS = ("infra.research_runner.workers", "infra.blas_threads_per_worker")


async def _apr(dsn: str) -> dict:
    cfg = ConfigService(dsn)
    await cfg.initialize()
    try:
        keys = (*APR_RECIPE_KEYS, *APR_EVIDENCE_KEYS, *APR_EXECUTION_KEYS)
        values = {k: await cfg.get(k) for k in keys}
    finally:
        await cfg.close()
    missing = [k for k in (*_BUDGET_KEYS, *_CONTRIBUTION_KEYS) if values[k] is None]
    if missing:
        raise SystemExit(f"APR keys missing (migrations 366, 538): {missing}")
    return values


def _segment_config(apr: dict) -> SegmentConfig | None:
    """The segment disclosure settings, or None while none of migration 664's keys is set (a run
    before 664 writes no table). A partly set group raises: never a table under half a config."""
    if all(apr[key] is None for key in SEGMENT_KEYS.values()):
        print("segment settings not set (migration 664): no segment table", file=sys.stderr)
        return None
    return SegmentConfig.from_apr(apr)


def _net_expectation(apr: dict) -> Callable[..., dict] | None:
    """None while none of migration 711's keys is set; a partly set group raises."""
    missing = [key for key in _NET_CAP_KEYS.values() if apr.get(key) is None]
    if len(missing) == len(_NET_CAP_KEYS):
        return None
    if missing:
        raise SystemExit(f"APR keys missing (migration 711): {missing}")
    return position_cap.net_expectation(
        position_cap.NetCapConfig(**{name: apr[key] for name, key in _NET_CAP_KEYS.items()})
    )


def _print_book(result: dict, loaded, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    ev = result["evidence"] or {}
    print(
        "RESULT "
        + json.dumps(
            {
                "book": loaded.model.book,
                "status": result["status"],
                "run_id": result["run_id"],
                "t": (ev.get("decision") or {}).get("t"),
                "p": (ev.get("decision") or {}).get("p"),
                "p_below_bar": (ev.get("screen") or {}).get("p_below_bar"),
                "powered": (ev.get("power") or {}).get("powered"),
            }
        ),
        flush=True,
    )
    (out_dir / f"{loaded.spec_hash[:16]}_{loaded.model.book}.json").write_text(
        json.dumps(result, indent=2, sort_keys=True)
    )


def _ridge_multi(loaded) -> bool:
    model = loaded.model
    return isinstance(model, BookSpec) and model.combiner.kind == "ridge_multi"


def _counted_book_gate(root: Path, spec: str) -> None:
    """A real ridge_multi run's pre-ledger gate (B5): the launch check's refusals, one source with
    `ic_sweep_launch.sh book-run`. A refusal raises before APR, the ledger or the snapshot."""
    refusals = book_launch_check.counted_run_refusals(root, spec, Settings().guarded_stage)
    if refusals:
        raise RunRefused("; ".join(refusals))


def _blas_pin(ridge_multi: bool):
    """The parent's BLAS at one thread for a ridge_multi book, as its goldens were captured (the
    pool pins only its workers; plan 2 section 1). Scoped, so an in-process caller gets its
    limits back; numpy and the runner's scipy are loaded at import, before the limit."""
    return threadpoolctl.threadpool_limits(limits=1) if ridge_multi else contextlib.nullcontext()


def _smoke_spec(loaded):
    """The book with the smoke-only power and calibration seed bases (plan 2 T13, R16)."""
    if not isinstance(loaded.model, BookSpec) or loaded.model.power is None:
        raise SystemExit("--book-smoke runs a book with a power block")
    power = loaded.model.power.model_copy(
        update={"seed": SMOKE_POWER_SEED, "calibration_seed": SMOKE_CALIBRATION_SEED}
    )
    return dataclasses.replace(loaded, model=loaded.model.model_copy(update={"power": power}))


def _synthetic_panel(args: argparse.Namespace, loaded):
    fam = loaded.families[0].model if loaded.families else loaded.model
    if args.panel:
        panel = panel_mod.load(Path(args.panel))
        feature_members = any(m.input is not None for m in fam.members)
        if feature_members:  # S2b reads the members' arrays saved beside the panel
            panel = dataclasses.replace(
                panel, sources=InputSources(Path(args.panel), tuple(panel.symbols), {})
            )
        return panel
    power = getattr(loaded.model, "power", None)
    synth = SameSlotPlant(
        bars_per_session=fam.panel.bars_per_session,
        participation_ratio=power.participation_ratio if power else 60.0,
        n_common_factors=power.n_common_factors if power else 10,
        plant_lags_sessions=power.plant_lags_sessions if power else 40,
    )
    return synthetic_price_panel(
        synth,
        n_sessions=args.synthetic_sessions,
        n_names=args.synthetic_names,
        plant_coef=args.synthetic_plant,
        seed=args.synthetic_seed,
        start="2006-07-03",
        missing_fraction=0.02,
    )


def _print(results: dict, loaded, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for member, row in results.items():
        ev = row["evidence"] or {}
        print(
            "RESULT "
            + json.dumps(
                {
                    "member": member,
                    "status": row["status"],
                    "run_id": row["run_id"],
                    "t": (ev.get("decision") or {}).get("t"),
                    "p": (ev.get("decision") or {}).get("p"),
                }
            ),
            flush=True,
        )
        table = segments_of(ev) if ev else None
        if table and "axes" in table:
            print(
                "SEGMENTS "
                + json.dumps({"member": member, "axes": [a["axis"] for a in table["axes"]]}),
                flush=True,
            )
        record = {k: v for k, v in row.items() if k != "series"}  # the series lives in S6
        (out_dir / f"{loaded.spec_hash[:16]}_{member}.json").write_text(
            json.dumps(record, indent=2, sort_keys=True)
        )


async def _main(args: argparse.Namespace) -> int:
    snapshot_dir = Path(args.snapshot_dir)
    if args.mode == "synthetic":
        if args.informed_by:
            raise SystemExit("--informed-by names a recorded attempt; synthetic runs record none")
        loaded = load_spec_from_file(Path(args.spec), root=Path.cwd())
        if args.book_smoke:
            loaded = _smoke_spec(loaded)
        if isinstance(loaded.model, PodBookSpec):
            raise RunRefused("a pod sums recorded member series; it has no synthetic mode")
        workers = args.workers or 1
        ctx = RunContext(
            root=Path.cwd(),
            budget=BudgetConfig("synthetic", args.budget_m, 0.05),
            workers=workers,
            pool_factory=(
                functools.partial(make_worker_pool, blas_threads_per_worker=1)
                if workers > 1
                else None
            ),
        )
        panel = _synthetic_panel(args, loaded)
        runs = snapshot_dir.parent / "runs"
        if isinstance(loaded.model, BookSpec):
            # the smoke forces the power decision so it always reaches S8 and T19's diagnostics
            # (lead ruling 2026-12-07); its record says forced. Synthetic only (run_book refuses
            # it on a real book, and --book-smoke is refused outside synthetic mode).
            with _blas_pin(_ridge_multi(loaded)):
                result = await run_book(
                    loaded,
                    ctx,
                    mode="synthetic",
                    panel=panel,
                    power_replicates=args.power_replicates,
                    force_powered=args.book_smoke,
                )
            _print_book(result, loaded, runs)
        else:
            _print(await run_family(loaded, ctx, mode="synthetic", panel=panel), loaded, runs)
        return 0

    if args.power_replicates is not None:
        raise SystemExit("--power-replicates is synthetic-only: a real book uses its spec's R")
    if args.book_smoke:
        raise SystemExit("--book-smoke is synthetic-only")

    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    root = repo_root(Path.cwd())
    loaded = load_spec_from_head(root, args.spec)
    if args.mode == "exploration" and isinstance(loaded.model, BookSpec):
        raise RunRefused("exploration covers family specs; book exploration is phase 187 wave 3")
    ridge_multi = _ridge_multi(loaded)
    if ridge_multi:  # before APR, the ledger and the snapshot: nothing is touched on a refusal
        _counted_book_gate(root, args.spec)
    if args.mode != "synthetic":  # real and exploration are counted: start on a clean guard audit
        check_apr_guard.require_clean_guard(dsn)
    apr = await _apr(dsn)
    workers = args.workers or int(apr["infra.research_runner.workers"])
    # plan 2 section 1: a ridge_multi book runs single-threaded BLAS, as its goldens were captured
    blas = 1 if ridge_multi else int(apr["infra.blas_threads_per_worker"] or 1)
    ctx = RunContext(
        root=root,
        budget=BudgetConfig(
            vintage_id=str(apr["alpha.research.vintage_id"]),
            budget_m=int(apr["alpha.research.budget_m"]),
            screen_alpha=float(apr["alpha.research.screen_alpha"]),
        ),
        workers=workers,
        pool_factory=functools.partial(make_worker_pool, blas_threads_per_worker=blas),
        ledger=PostgresLedger(dsn),
        dsn=dsn,
        snapshot_dir=snapshot_dir,
        snapshot=Path(args.snapshot) if args.snapshot else None,
        # The APR values a book's bar depends on, recorded in its recipe (plan 187-11).
        apr_values={
            key: apr[key] for key in ("alpha.research.budget_m", "alpha.research.screen_alpha")
        },
        informed_by=args.informed_by,
        segments=_segment_config(apr),
        net_expectation=_net_expectation(apr),
        term_structure_min_band_shifts=apr.get(TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY),
        contribution=(
            None
            if ridge_multi
            else ContributionConfig(
                exact_max_families=int(
                    apr["alpha.research.contribution.shapley_exact_max_families"]
                ),
            )
        ),
        member_store_dir=Path(args.member_store_dir) if args.member_store_dir else None,
        mem_floor_gib=args.mem_floor_gib,
    )
    runs = snapshot_dir.parent / "runs"
    if isinstance(loaded.model, PodBookSpec):
        _print({"pod": await run_pod(loaded, ctx, mode=args.mode)}, loaded, runs)
    elif isinstance(loaded.model, BookSpec):
        with _blas_pin(ridge_multi):
            result = await run_book(loaded, ctx, mode="real")
        _print_book(result, loaded, runs)
    else:
        _print(await run_family(loaded, ctx, mode=args.mode), loaded, runs)
    return 0


def main() -> int:
    # no abbreviations: the launcher refuses a caller's --spec, --dsn and --panel by their full names
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--spec", required=True, help="repo-relative spec path")
    parser.add_argument("--mode", choices=("real", "exploration", "synthetic"), default="real")
    parser.add_argument("--snapshot-dir", default="logs/research/snapshots")
    parser.add_argument("--snapshot", default=None, help="reuse a built snapshot directory")
    parser.add_argument("--panel", default=None, help="synthetic mode: a saved panel directory")
    parser.add_argument("--workers", type=int, default=None, help="default: APR (throughput only)")
    parser.add_argument("--budget-m", type=int, default=1, help="synthetic mode only")
    parser.add_argument("--dsn", default=None, help="default: Settings().database_url")
    parser.add_argument(
        "--informed-by",
        default=None,
        metavar="RUN_ID",
        help="the terminal research_run whose result prompted this attempt (design 10.2.3)",
    )
    parser.add_argument("--synthetic-sessions", type=int, default=400)
    parser.add_argument("--synthetic-names", type=int, default=30)
    parser.add_argument("--synthetic-seed", type=int, default=0)
    parser.add_argument("--synthetic-plant", type=float, default=0.0)
    parser.add_argument(
        "--power-replicates", type=int, default=None, help="synthetic only: override the spec's R"
    )
    parser.add_argument(
        "--book-smoke",
        action="store_true",
        help=(
            "synthetic only: the book's power seeds become the smoke-only bases and the power "
            "decision is forced, recorded as forced (plan 2 T13)"
        ),
    )
    parser.add_argument(
        "--member-store-dir", default=None, help="a ridge_multi book's member store volume"
    )
    parser.add_argument(
        "--mem-floor-gib", type=float, default=None, help="the launcher's book_run memory floor"
    )
    args = parser.parse_args()
    try:
        return asyncio.run(_main(args))
    except RunRefused as error:
        print(f"REFUSED {error}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
