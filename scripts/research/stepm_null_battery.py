"""StepM through the E17 H0 battery (phase 187 plan 05; todo 448 item 4, todo 432).

Each simulation of a battery cell yields every arm's null D_s series on one calendar (family 1's
four members and their equal-weight book: a small, highly correlated null universe; the default
battery, `null_battery_stepm`, adds the plain daily family at every 1d horizon of the vintage, todo
669). StepM runs over them; a simulation is a family-wise error when StepM selects any arm. Per cell, the
family-wise rejection count must be at most the upper binomial quantile under `fwer` at the
Bonferroni level 1 - 0.01 / 20 (step B), and the pooled gating rate at most 6%. Cells in the battery's DIAGNOSTIC_CELLS are reported but do not
gate. Synthetic only: no ledger, and the database is read only for APR: the block mean when
--block-mean is not given (todo 698: the attestation select_books accepts must match the APR
value, so the default follows it instead of a literal), and for a battery that names a
`HORIZONS_KEY` (the plain universe and the persistent mixture) the 1d horizons its plain daily
family simulates, read as the IC measure reads them. The record carries `horizons`, every holding
horizon its cells simulated, and select_books refuses an attempt at any other. Writes one JSON
record.

    .venv/bin/python scripts/research/stepm_null_battery.py <out.json> [--sims 1000]
        [--workers 20] [--reps 500] [--block-mean <APR>] [--fwer 0.05] [--cells a,b]
        [--studentize draw|sample] [--sessions 4000] [--dsn <url>]

Run it through the guarded launcher (`scripts/ops/ic_sweep_launch.sh battery`), which applies the
host gate, the DIMM watchdog and the APR worker count.

The attestation select_books accepts is a complete run at REAL_SESSIONS, the real panel length
(owner decision 2026-10-27: on the battery's 1,500-session default panels E17's short-panel
excess pushes two cells over the bound; at 4,000 sessions they hold).
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import hashlib
import importlib
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.stats import binom

sys.path.insert(0, ".")
from scripts.research.e17_null_battery import (  # noqa: E402
    _check_cell_file,
    _lock_cell_dir,
    _write_atomic,
)
from services.batch_support.pool import make_worker_pool  # noqa: E402
from src.intelligence.statistics import stepm as stepm_module  # noqa: E402
from src.intelligence.statistics.stepm import stepm  # noqa: E402
from src.intelligence.statistics.stepm_persistent import (  # noqa: E402
    overlap_studentization,
    stepm_persistent,
)

# Step B pass rule (owner decision 2026-10-27, todo 549; written before the run it judges, and
# judged on that run only): each cell's family-wise rejection count is at most the upper binomial
# quantile at a Bonferroni level over the battery's 20 cells (1 - 0.01 / 20), and the rejection
# rate pooled over the gating cells is at most _POOLED_TOLERANCE.
_BATTERY_CELLS = 20
_BOUND_QUANTILE = 1 - 0.01 / _BATTERY_CELLS
_POOLED_TOLERANCE = 0.06
# The panel length the attestation is judged at (owner decision 2026-10-27, methodology-change
# ledger E18 implementation note): about the real span of the vintage-1 panels.
REAL_SESSIONS = 4000
# The battery's target is the next bar's return: the longest holding horizon is one session.
_MAX_HORIZON_SESSIONS = 1
BLOCK_MEAN_KEY = "alpha.selection.stepm.block_mean_sessions"
# The battery a run attests by default: the plain universe at every 1d horizon of the vintage (todo
# 669), the one select_books accepts for a plain selection.
DEFAULT_BATTERY = "src.intelligence.research.null_battery_stepm"


# Overlap-lag studentization (ledger draft 2026-12-14f): each arm at lags h - 1 of its own horizon,
# without and with the bootstrap's block-length bias correction.
OVERLAP_STUDENTIZE = ("draw_overlap", "draw_overlap_kappa")
# The persistent battery's modes (todo 669 Part C): `persistent` studentizes a plain arm at the
# plain lag; `persistent_overlap_kappa` at its own overlap h - 1 with the block-length correction,
# as `draw_overlap_kappa` does for the plain universe, persistent attempts at their stored lags.
PERSISTENT_STUDENTIZE = ("persistent", "persistent_overlap_kappa")


def simulate_stepm(args: tuple) -> tuple:
    """(cell, any arm selected, smallest adjusted p) for one null simulation, plus in persistent mode
    the persistent universe it simulated (attempt count, overlap lags, largest persistence lag).
    `studentize` is
    "persistent" for a battery that returns each arm's overlap and persistence lags
    (`simulate_series_lags`): StepM then runs `stepm_persistent` (todo 669)."""
    module, sc, seed, reps, block_mean, fwer, studentize = args
    battery = importlib.import_module(module)
    # a mixture cell knows its longest horizon; a fixed battery declares it, or it is one session
    max_horizon = getattr(
        sc,
        "max_horizon_sessions",
        getattr(battery, "MAX_HORIZON_SESSIONS", _MAX_HORIZON_SESSIONS),
    )
    if studentize in PERSISTENT_STUDENTIZE:
        series, lags = battery.simulate_series_lags(sc, seed)
        arms = sorted(series)
        if studentize == "persistent":
            columns = {
                "persistent": np.array([lags[arm][0] for arm in arms]),
                "overlap_lags": np.array([lags[arm][1] for arm in arms]),
                "persistence_lags": np.array([lags[arm][2] for arm in arms]),
            }
        else:  # a plain arm at its own overlap, a persistent attempt at its stored lags
            columns = overlap_studentization(
                battery.arm_horizons(arms),
                [(lags[arm][1], lags[arm][2]) if lags[arm][0] else None for arm in arms],
            )
        kappa = studentize == "persistent_overlap_kappa"
        out = stepm_persistent(
            np.column_stack([series[arm] for arm in arms]),
            **columns,
            bias_correct=kappa,
            block_mean=block_mean,
            max_horizon_sessions=max_horizon,
            reps=reps,
            fwer=fwer,
            seed=seed,
            **({"reject_degenerate": True} if kappa else {}),
        )
        # as the plain overlap modes: a non-positive observed variance counts as a familywise
        # rejection and is counted (ledger 2026-12-15c); the `persistent` mode is unchanged
        degenerate = kappa and bool(np.isposinf(out.t).any())
        persistent = [lags[arm][2] for arm in arms if lags[arm][0]]
        return (
            sc.name,
            degenerate or bool(out.selected.any()),
            float(out.adjusted_p.min()),
            {
                "attempts": len(persistent),
                "overlaps": sorted({lags[arm][1] for arm in arms if lags[arm][0]}),
                "max_persistence_lag": max(persistent, default=0),
                **({"degenerate": degenerate} if kappa else {}),
            },
        )
    series = battery.simulate_series(sc, seed)
    arms = sorted(series)
    matrix = np.column_stack([series[arm] for arm in arms])
    if studentize in OVERLAP_STUDENTIZE:
        out = stepm_persistent(
            matrix,
            **overlap_studentization(battery.arm_horizons(arms)),
            block_mean=block_mean,
            max_horizon_sessions=max_horizon,
            reps=reps,
            fwer=fwer,
            seed=seed,
            bias_correct=studentize == "draw_overlap_kappa",
            reject_degenerate=True,
        )
        # a non-positive observed variance counts as a familywise rejection, and is counted
        degenerate = bool(np.isposinf(out.t).any())
        selected = degenerate or bool(out.selected.any())
        return sc.name, selected, float(out.adjusted_p.min()), degenerate
    out = stepm(
        matrix,
        block_mean=block_mean,
        max_horizon_sessions=max_horizon,
        reps=reps,
        fwer=fwer,
        seed=seed,
        studentize=studentize,
    )
    return sc.name, bool(out.selected.any()), float(out.adjusted_p.min())


def resolve_block_mean(flag: float | None, read_apr) -> tuple[float, str]:
    """(block mean, source): an explicit --block-mean wins; otherwise the APR value, read once."""
    if flag is not None:
        return float(flag), "flag"
    return float(read_apr()), "apr"


def _apr_value(dsn: str | None, key: str):
    from services.batch_support.db import (  # noqa: PLC0415
        load_config_service_sync,
        short_lived_conn,
    )
    from src.config.settings import Settings  # noqa: PLC0415

    url = dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    with short_lived_conn(url) as conn:
        value = load_config_service_sync(conn).get_sync(key)
    if value is None:
        raise SystemExit(f"{key} is not in APR")
    return value


def with_plain_horizons(cells: tuple, battery, read_apr) -> tuple:
    """The cells with `plain_horizons` set from APR when the battery names a `HORIZONS_KEY` (its 1d
    entry, through the IC measure's own reader, so the battery simulates the horizons the vintage
    is measured at); other batteries' cells unchanged and APR unread."""
    key = getattr(battery, "HORIZONS_KEY", None)
    if key is None:
        return cells
    from services.ic_measure import HORIZONS_KEY, horizons_for  # noqa: PLC0415

    if key != HORIZONS_KEY:  # the battery (Ring 1) cannot import the measure's key; catch drift
        raise ValueError(f"{battery.__name__}.HORIZONS_KEY {key!r} is not the IC measure's")
    horizons = horizons_for({key: read_apr(key)}, "1d")
    return tuple(dataclasses.replace(sc, plain_horizons=horizons) for sc in cells)


def simulated_horizons(cells: tuple) -> list[int] | None:
    """Every holding horizon in sessions the cells simulated (each cell's `horizons`), or None when
    a cell does not declare them: the record then carries no `horizons` and attests none."""
    if not cells or not all(hasattr(sc, "horizons") for sc in cells):
        return None
    return sorted({h for sc in cells for h in sc.horizons})


def stepm_source_sha256(persistent: bool = False, studentize: str = "draw") -> str:
    """The content hash of the StepM code a battery record attests: stepm.py alone (the plain
    attestation, unchanged); with `persistent` or an overlap studentization, one sha256 over the
    import closure of that battery and `stepm_persistent` (every module the procedure, its lag
    mapping and its simulated series run through) and this driver (todo 669)."""
    overlap = studentize in OVERLAP_STUDENTIZE and not persistent
    if not persistent and not overlap:
        return hashlib.sha256(Path(stepm_module.__file__).read_bytes()).hexdigest()
    from src.core.code_identity import code_key, import_closure, normalized_source_for_hash

    # code_key normalizes source (a comment or docstring does not move it) and hashes I/O boundary
    # modules by name only, as every other code identity in the repo does; the driver goes through
    # the same normalization, so a comment edit here does not void a Part C record either.
    battery = "null_battery_stepm" if overlap else "null_battery_persistent_h5_stepm"
    closure = import_closure(
        [
            f"src.intelligence.research.{battery}",
            "src.intelligence.statistics.stepm_persistent",
        ]
    )
    digest = hashlib.sha256(code_key(closure).encode())
    digest.update(normalized_source_for_hash(Path(__file__).read_bytes()))
    return digest.hexdigest()


def pooled_rate(report: list[dict]) -> float:
    """Family-wise rejection rate over every simulation of every gating cell."""
    gating = [r for r in report if r["gating"]]
    return sum(r["familywise_rejections"] for r in gating) / sum(r["sims"] for r in gating)


def summarize(name: str, hits: list[bool], fwer: float, diagnostic: frozenset) -> dict:
    n = len(hits)
    rejected = sum(hits)
    bound = int(binom.ppf(_BOUND_QUANTILE, n, fwer))
    return {
        "cell": name,
        "sims": n,
        "familywise_rejections": rejected,
        "rate": rejected / n,
        "bound": bound,
        "gating": name not in diagnostic,
        "holds": rejected <= bound,
    }


CELL_SCHEMA = "stepm_null_cell_v1"


def cell_result(cell_dir: Path | None, expect: dict, compute) -> tuple[dict, list]:
    """(report row, persistent ranges) of one cell. Without a cell directory, `compute()`. With one, a
    finished cell file is read back when it is the cell this command would run (every field of
    `expect` equal; anything else refuses), else `compute()` runs and its result is written whole
    at once: a killed run resumes with the same command and loses at most the cell in flight."""
    if cell_dir is None:
        return compute()
    expect = json.loads(json.dumps(expect))  # as a file holds it: a tuple reads back as a list
    path = cell_dir / f"{expect['cell']}.json"
    if path.exists():
        _check_cell_file(path, expect)
        saved = json.loads(path.read_text())
        return saved["row"], saved["ranges"]
    started = time.time()
    row, ranges = compute()
    _write_atomic(
        path, json.dumps({**expect, "seconds": time.time() - started, "row": row, "ranges": ranges})
    )
    return row, ranges


def cell_code_identity(battery_module: str) -> str:
    """What a finished cell file must have been run on, whatever the mode: one hash over the import
    closure of the battery module and both StepM procedures, plus this driver's normalized source.
    It judges cell files only; the record's `stepm_sha256` is unchanged."""
    from src.core.code_identity import code_key, import_closure, normalized_source_for_hash

    closure = import_closure(
        [
            battery_module,
            "src.intelligence.statistics.stepm",
            "src.intelligence.statistics.stepm_persistent",
        ]
    )
    digest = hashlib.sha256(code_key(closure).encode())
    digest.update(normalized_source_for_hash(Path(__file__).read_bytes()))
    return digest.hexdigest()


def cell_expectation(args, sc, k: int, n_cells: int, stepm_sha256: str, code_identity: str) -> dict:
    """Every field a finished cell file must equal before a rerun may skip the cell."""
    return {
        "schema": CELL_SCHEMA,
        "cell": sc.name,
        "k": k,
        "n_cells": n_cells,
        "battery": args.battery,
        "studentize": args.studentize,
        "seed_base": args.seed_base,
        "sims": args.sims,
        "reps": args.reps,
        "block_mean": args.block_mean,
        "fwer": args.fwer,
        "sessions": args.sessions,
        "stepm_sha256": stepm_sha256,
        "code_identity": code_identity,
        "scenario": dataclasses.asdict(sc),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--sims", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=20)
    parser.add_argument("--reps", type=int, default=500)
    parser.add_argument(
        "--block-mean",
        type=float,
        default=None,
        help=f"default: the live APR {BLOCK_MEAN_KEY}; the record carries the value and its source",
    )
    parser.add_argument(
        "--dsn", default=None, help="database URL for the APR read (default Settings)"
    )
    parser.add_argument("--fwer", type=float, default=0.05)
    parser.add_argument("--cells", default=None)
    parser.add_argument(
        "--studentize",
        choices=("draw", "sample", *PERSISTENT_STUDENTIZE, *OVERLAP_STUDENTIZE),
        default="draw",
    )
    parser.add_argument("--battery", default=DEFAULT_BATTERY)
    parser.add_argument(
        "--seed-base",
        type=int,
        default=0,
        help="added to every simulation seed; a new base is a fresh run (0 reproduces the "
        "2026-10-27 run's seeds)",
    )
    parser.add_argument(
        "--sessions", type=int, default=REAL_SESSIONS, help="override every cell's panel length"
    )
    parser.add_argument(
        "--cell-dir",
        default=None,
        help="write each finished cell to DIR/<cell>.json and skip finished cells on a rerun of the "
        "same command (same --cells, seed base and settings; a different one refuses)",
    )
    args = parser.parse_args()
    args.block_mean, block_mean_source = resolve_block_mean(
        args.block_mean, lambda: float(_apr_value(args.dsn, BLOCK_MEAN_KEY))
    )
    battery = importlib.import_module(args.battery)
    cells = with_plain_horizons(
        tuple(dataclasses.replace(sc, sessions=args.sessions) for sc in battery.scenarios()),
        battery,
        lambda key: _apr_value(args.dsn, key),
    )
    if args.cells:
        wanted = set(args.cells.split(","))
        cells = tuple(sc for sc in cells if sc.name in wanted)
    # Read the StepM source now: a missing or unreadable file fails in seconds, not after the last
    # cell (todo 561: a deleted scratch worktree lost a finished 3,000-simulation cell's record).
    persistent = args.studentize in PERSISTENT_STUDENTIZE
    if persistent != hasattr(battery, "simulate_series_lags"):
        parser.error(
            f"--studentize {args.studentize} does not fit {args.battery}: the persistent mode "
            "needs a battery with simulate_series_lags, and such a battery runs only in it"
        )
    stepm_sha256 = stepm_source_sha256(persistent, args.studentize)
    start = time.time()
    jobs = [
        (
            args.battery,
            sc,
            args.seed_base + 10_000 * k + i,
            args.reps,
            args.block_mean,
            args.fwer,
            args.studentize,
        )
        for k, sc in enumerate(cells)
        for i in range(args.sims)
    ]
    report = []
    ranges: list[dict] = []  # the persistent universes the cells simulated (persistent mode)
    progress = Path(args.out).with_suffix(".partial.jsonl")
    progress.parent.mkdir(parents=True, exist_ok=True)
    # One cell at a time, each cell's row appended as it finishes: a stopped run keeps every
    # finished cell (rerun the rest with --cells).
    cell_dir = Path(args.cell_dir) if args.cell_dir else None
    code_identity = cell_code_identity(args.battery) if cell_dir is not None else ""
    if cell_dir is not None:
        cell_dir.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as stack:
        if cell_dir is not None:  # the lock is held for the whole run
            stack.enter_context(contextlib.closing(_lock_cell_dir(cell_dir)))
        pool = stack.enter_context(make_worker_pool(args.workers, blas_threads_per_worker=1))
        for k, sc in enumerate(cells):
            cell_jobs = [j for j in jobs if j[1].name == sc.name]

            def compute(sc=sc, cell_jobs=cell_jobs):
                results = list(pool.map(simulate_stepm, cell_jobs, chunksize=4))
                row = summarize(
                    sc.name, [r[1] for r in results], args.fwer, battery.DIAGNOSTIC_CELLS
                )
                row["median_min_adjusted_p"] = float(np.median([r[2] for r in results]))
                cell_ranges: list = []
                if persistent:
                    cell_ranges = [r[3] for r in results]
                    if args.studentize == "persistent_overlap_kappa":
                        row["degenerate_sims"] = sum(r[3]["degenerate"] for r in results)
                elif args.studentize in OVERLAP_STUDENTIZE:
                    row["degenerate_sims"] = sum(r[3] for r in results)
                return row, cell_ranges

            expect = cell_expectation(args, sc, k, len(cells), stepm_sha256, code_identity)
            row, cell_ranges = cell_result(cell_dir, expect, compute)
            ranges.extend(cell_ranges)
            report.append(row)
            with progress.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
            print(
                f"{sc.name:22s} {'gate' if row['gating'] else 'diag'} "
                f"{row['familywise_rejections']}/{row['bound']} rate {row['rate']:.3f}",
                flush=True,
            )
    failures = [r["cell"] for r in report if r["gating"] and not r["holds"]]
    pooled = pooled_rate(report)
    if pooled > _POOLED_TOLERANCE:
        failures.append("pooled")
    record = {
        "schema": "stepm_null_battery_v1",
        "battery": args.battery,
        # select_books accepts a record as its attestation only when it covers every cell and
        # was run on the StepM code it is about to use.
        "complete": args.cells is None,
        "sessions": args.sessions,
        "stepm_sha256": stepm_sha256,
        "sims_per_cell": args.sims,
        "reps": args.reps,
        "block_mean": args.block_mean,
        "block_mean_source": block_mean_source,
        "fwer": args.fwer,
        "studentize": args.studentize,
        "bound_quantile": _BOUND_QUANTILE,
        "seed_base": args.seed_base,
        "pooled_rate": pooled,
        "pooled_tolerance": _POOLED_TOLERANCE,
        "report": report,
        "failures": failures,
        "seconds": time.time() - start,
    }
    if ranges:  # what a persistent attestation covers (select_books refuses a universe outside it)
        record["persistent_attempts"] = max(r["attempts"] for r in ranges)
        record["overlap_lags"] = sorted({q for r in ranges for q in r["overlaps"]})
        record["max_persistence_lag"] = max(r["max_persistence_lag"] for r in ranges)
    horizons = simulated_horizons(cells)
    if horizons is not None:
        record["horizons"] = horizons
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(record, indent=2))
    verdict = "FWER HOLDS" if not failures else f"FWER FAILS: {failures}"
    print(verdict if record["complete"] else f"{verdict} (partial run: not an attestation)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
