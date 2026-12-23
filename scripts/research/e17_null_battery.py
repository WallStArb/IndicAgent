"""E17 condition 2: the H0 battery for the timing statistic (methodology-change-ledger E17).

Runs `sims` simulations of each scenario of a battery module and reports, per scenario and
arm, the rejection rate of the one-sided HAC test at 0.05, 0.01 and 0.00167 and the mean and sd
of t. The default module is src/intelligence/research/null_battery.py (family 1's members and
equal-weight book); any module with scenarios(), simulate(scenario, seed) -> {arm: (t, p)} and
DIAGNOSTIC_CELLS works, so a family with its own panel shape brings its own cells. Size holds at
a level when the rejection count is at most the binomial quantile under that level that holds a
certificate's familywise false failure near 1 percent over 33 checks (a one-sided check: an
undersized test is conservative, an oversized one is not). Cells in DIAGNOSTIC_CELLS are reported
but do not gate (a documented limit, not a size claim). Writes one JSON record to the output path.

    .venv/bin/python scripts/research/e17_null_battery.py <out.json> [--sims 1000] [--workers 6]
        [--cells name,name] [--battery module.path] [--cell-dir DIR] [--merge-only]

Kill safety (`--cell-dir`): each finished cell is written to DIR/<cell>.json at once (its draws,
seed base, scenario and the commit it ran at, atomically); progress and elapsed time are logged
per cell and every tenth of a cell; a rerun with the same command skips the finished cells (a
cell file that disagrees with the command or the checkout refuses, it is never overwritten or
reused). The single record at `out` is then merged from the cell files and equals the record of a
run without `--cell-dir`. `--merge-only` writes it from the files without simulating, and
certify_fitted_books.py also takes a cell directory. Seeds are `--seed-base + 10,000 * k + i` for
the k-th selected cell, with or without `--cell-dir`: resume with the same `--cells` selection.
A run holds an exclusive lock on DIR/.lock for its whole length; a second run on the same DIR
refuses.

Member set (the multi-input ridge battery, todo 442): the cells' member count and longest memory
come from research/certificates/e17_member_set_ridge_multi.json. A run of that battery at any seed
base but a declared smoke base refuses while the file is absent, rather than run the plan's
fallback width; the start line logs the count and the memory the cells carry.
"""

from __future__ import annotations

import argparse
import dataclasses
import fcntl
import importlib
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from scipy.stats import binom

sys.path.insert(0, ".")
from services.batch_support.pool import make_worker_pool  # noqa: E402
from src.intelligence.research import certificate as cert  # noqa: E402
from src.intelligence.research.null_battery import ALPHAS  # noqa: E402

# A certificate's familywise false failure (lead rulings 2026-12-20 and 2026-12-21: it governs every certificate, the
# 442 book's first included, which runs after the Part C rerun):
# the combined-feature certificate makes 33 checks (11 gating cells, one arm, 3 levels), and a flat 0.99 a check failed
# a correctly sized book with probability 0.212. 1 - 0.01 / 33 holds it near 1 percent: bounds 75, 22 and 8 at 1,000
# simulations. A battery with another number of checks has another achieved size; the declaration names it.
CERTIFICATE_FAMILYWISE_SIZE = 0.01
CERTIFICATE_CHECKS = 33
_BOUND_QUANTILE = 1 - CERTIFICATE_FAMILYWISE_SIZE / CERTIFICATE_CHECKS
CELL_SCHEMA = "e17_null_cell_v1"
_SEED_STRIDE = 10_000
# The smoke bases of the 442 battery (docs/plans/2026-12-06-442-task5-drafts.md, items 7 and smoke
# 3): the only bases at which it may run on the plan's fallback member set.
SMOKE_SEED_BASES = frozenset({9_442_000, 9_472_000})
_LOCK_NAME = ".lock"


def _run(args: tuple) -> tuple[str, dict]:
    module, sc, seed = args
    return sc.name, importlib.import_module(module).simulate(sc, seed)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cert.CODE_ROOT), *args], check=True, capture_output=True, text=True
    ).stdout


def _provenance(battery_name: str) -> dict:
    """What a certificate needs from the checkout the cells ran in."""
    return {
        # Provenance for certify_fitted_books.py: the commit the cells ran at and any
        # uncommitted change to the certified code (which refuses certification).
        "commit": _git("rev-parse", "HEAD").strip(),
        "dirty_certified_code": _git(
            "status",
            "--porcelain",
            "--",
            *cert.certified_paths(cert.kind_of_battery(battery_name) or "ridge"),
        ).split(),
        # The whole tracked tree at the run: a stored pass record (research/battery_passes) refuses a
        # run made with an uncommitted edit anywhere.
        "dirty_tracked": _git("status", "--porcelain", "--untracked-files=no").split(),
    }


def _summarise(
    draws: dict[tuple[str, str], list[tuple[float, float]]], diagnostic
) -> tuple[list[dict], list[str]]:
    """Per (cell, arm): the rejection counts against the binomial bounds and the t moments."""
    report, failures = [], []
    for (name, arm), tps in sorted(draws.items()):
        ts = [t for t, _ in tps]
        n = len(tps)
        levels = {}
        for a in ALPHAS:
            rejected = sum(p < a for _, p in tps)
            bound = int(binom.ppf(_BOUND_QUANTILE, n, a))
            levels[str(a)] = {"rate": rejected / n, "rejected": rejected, "bound": bound}
            if rejected > bound and name not in diagnostic:
                failures.append(f"{name}/{arm} at {a}: {rejected} > {bound}")
        report.append(
            {
                "cell": name,
                "arm": arm,
                "sims": n,
                "mean_t": statistics.mean(ts),
                "sd_t": statistics.stdev(ts),
                "levels": levels,
            }
        )
        print(
            f"{name:28s} {arm:10s} mean_t {statistics.mean(ts):6.2f} sd_t "
            f"{statistics.stdev(ts):5.2f} "
            + " ".join(
                f"{a}:{levels[str(a)]['rejected']}/{levels[str(a)]['bound']}" for a in ALPHAS
            ),
            flush=True,
        )
    return report, failures


def _record(
    battery_name: str,
    provenance: dict,
    seed_base: int,
    sims: int,
    scenarios: list[dict],
    draws: dict[tuple[str, str], list[tuple[float, float]]],
    diagnostic,
    seconds: float,
) -> dict:
    report, failures = _summarise(draws, diagnostic)
    return {
        "schema": "e17_null_battery_v1",
        "battery": battery_name,
        **provenance,
        "seed_base": seed_base,
        "sims_per_cell": sims,
        "bound_quantile": _BOUND_QUANTILE,
        "scenarios": scenarios,
        "report": report,
        "failures": failures,
        "seconds": seconds,
    }


def _log(message: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {message}", flush=True)


def member_set_refusal(battery_name: str, seed_base: int, root: Path | None = None) -> str | None:
    """Why the multi-input ridge battery must not run at this seed base (its member-set file is
    absent, so the cells would fall back to the plan's 199 at 1,164), or None. `root` defaults
    to the checkout the battery module reads (`cert.CODE_ROOT`, read at call time)."""
    if cert.kind_of_battery(battery_name) != "ridge_multi" or seed_base in SMOKE_SEED_BASES:
        return None
    if ((root or cert.CODE_ROOT) / cert.MEMBER_SET_FILE).exists():
        return None
    return (
        f"{cert.MEMBER_SET_FILE} is absent: run scripts/research/resolve_combined_member_set.py "
        f"on the landed head and commit the file before the battery at seed base {seed_base} "
        f"(only the smoke bases {sorted(SMOKE_SEED_BASES)} may run on the fallback member set)"
    )


def dirty_code_refusal(battery_name: str, seed_base: int, provenance: dict) -> str | None:
    """Why the multi-input ridge battery must not start at this seed base: its certified code
    (the member-set file included) has uncommitted changes, so certification would refuse the
    record. Smoke bases run regardless."""
    if cert.kind_of_battery(battery_name) != "ridge_multi" or seed_base in SMOKE_SEED_BASES:
        return None
    dirty = provenance["dirty_certified_code"]
    if not dirty:
        return None
    return (
        f"certified code has uncommitted changes, so certification would refuse this run at "
        f"seed base {seed_base}; commit or revert first: {dirty}"
    )


def _width_note(cells) -> str:
    """The member count and longest memory the cells carry, for the start line."""
    widths = sorted(
        {(sc.members, sc.max_member_memory) for sc in cells if hasattr(sc, "max_member_memory")}
    )
    return "".join(f", members {m}, longest memory {mem}" for m, mem in widths)


def _lock_cell_dir(cell_dir: Path):
    """An exclusive lock on the cell directory for the run; a second run refuses."""
    handle = (cell_dir / _LOCK_NAME).open("a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise SystemExit(
            f"{cell_dir} is in use by another battery run (lock {_LOCK_NAME})"
        ) from None
    return handle


def _write_atomic(path: Path, text: str) -> None:
    """A whole file or none: a per-process tmp, fsynced, then renamed over `path`."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with tmp.open("w") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
    tmp.replace(path)


def _check_cell_file(path: Path, expect: dict) -> None:
    """A finished cell file may be skipped only when it is the cell this command would run, at
    this checkout; anything else refuses."""
    have = json.loads(path.read_text())
    for field, want in expect.items():
        if have.get(field) != want:
            raise SystemExit(
                f"{path}: {field} is {have.get(field)!r}, this command has {want!r}; "
                "use a fresh --cell-dir"
            )


def _run_cells(args, cells, provenance: dict, cell_dir: Path) -> None:
    """Run the cells one at a time, each written whole when it finishes; finished cells skip."""
    cell_dir.mkdir(parents=True, exist_ok=True)
    with _lock_cell_dir(cell_dir):
        _run_locked_cells(args, cells, provenance, cell_dir)


def _run_locked_cells(args, cells, provenance: dict, cell_dir: Path) -> None:
    started = time.time()
    _log(
        f"e17 battery start: {len(cells)} cells, {args.sims} sims each, workers {args.workers}"
        f"{_width_note(cells)}"
    )
    for k, sc in enumerate(cells):
        path = cell_dir / f"{sc.name}.json"
        expect = {
            "schema": CELL_SCHEMA,
            "battery": args.battery,
            "cell": sc.name,
            "k": k,
            "n_cells": len(cells),
            "seed_base": args.seed_base,
            "sims": args.sims,
            "scenario": dataclasses.asdict(sc),
            **provenance,
        }
        if path.exists():
            _check_cell_file(path, expect)
            _log(f"cell {k + 1}/{len(cells)} {sc.name}: finished earlier, skipped")
            continue
        cell_start = time.time()
        draws: dict[str, list[list[float]]] = {}
        seeds = [args.seed_base + _SEED_STRIDE * k + i for i in range(args.sims)]
        step = max(len(seeds) // 10, 1)
        with make_worker_pool(args.workers, blas_threads_per_worker=1) as pool:
            jobs = [(args.battery, sc, seed) for seed in seeds]
            for done, (_, out) in enumerate(pool.map(_run, jobs, chunksize=1), 1):
                for arm, tp in out.items():
                    draws.setdefault(arm, []).append(list(tp))
                if done % step == 0 or done == len(jobs):
                    _log(
                        f"cell {k + 1}/{len(cells)} {sc.name}: {done}/{len(jobs)} sims, "
                        f"{time.time() - cell_start:.0f} s in cell, "
                        f"{time.time() - started:.0f} s total"
                    )
        _write_atomic(
            path, json.dumps({**expect, "seconds": time.time() - cell_start, "draws": draws})
        )
        _log(f"cell {k + 1}/{len(cells)} {sc.name}: written {path}")


def merge_cell_records(cell_dir: Path) -> dict:
    """The single battery record from a directory of cell files; refuses an incomplete set, or
    cell files that disagree on the battery, seeds, sims or checkout."""
    files = sorted(cell_dir.glob("*.json"))
    if not files:
        raise SystemExit(f"{cell_dir} holds no cell files")
    parts = [json.loads(f.read_text()) for f in files]
    if any(p.get("schema") != CELL_SCHEMA for p in parts):
        raise SystemExit(f"{cell_dir}: a file is not a {CELL_SCHEMA} cell record")
    parts.sort(key=lambda p: p["k"])
    first = parts[0]
    for field in (
        "battery",
        "seed_base",
        "sims",
        "n_cells",
        "commit",
        "dirty_certified_code",
        "dirty_tracked",
    ):
        if len({json.dumps(p[field]) for p in parts}) != 1:
            raise SystemExit(f"{cell_dir}: cells disagree on {field}")
    if [p["k"] for p in parts] != list(range(first["n_cells"])):
        raise SystemExit(
            f"{cell_dir}: cells {[p['k'] for p in parts]} of {first['n_cells']} are present"
        )
    diagnostic = importlib.import_module(first["battery"]).DIAGNOSTIC_CELLS
    draws = {
        (p["cell"], arm): [(t, q) for t, q in tps] for p in parts for arm, tps in p["draws"].items()
    }

    return _record(
        first["battery"],
        {
            "commit": first["commit"],
            "dirty_certified_code": first["dirty_certified_code"],
            "dirty_tracked": first["dirty_tracked"],
        },
        first["seed_base"],
        first["sims"],
        [p["scenario"] for p in parts],
        draws,
        diagnostic,
        sum(p["seconds"] for p in parts),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--sims", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--cells", default=None, help="comma-separated scenario names")
    parser.add_argument(
        "--battery",
        default="src.intelligence.research.null_battery",
        help="module with scenarios(), simulate(scenario, seed) and DIAGNOSTIC_CELLS",
    )
    parser.add_argument(
        "--seed-base",
        type=int,
        default=0,
        help="added to every simulation seed (default 0: the seeds of every earlier run)",
    )
    parser.add_argument(
        "--sessions",
        type=int,
        default=None,
        help="override every cell's panel length (default: each cell's own)",
    )
    parser.add_argument(
        "--cell-dir",
        default=None,
        help="write each finished cell here and skip the ones already there (kill safety)",
    )
    parser.add_argument(
        "--merge-only",
        action="store_true",
        help="with --cell-dir: write the single record from the cell files, simulate nothing",
    )
    args = parser.parse_args()
    if args.merge_only and not args.cell_dir:
        raise SystemExit("--merge-only needs --cell-dir")
    battery = importlib.import_module(args.battery)
    diagnostic = battery.DIAGNOSTIC_CELLS
    cells = battery.scenarios()
    if args.sessions is not None:
        cells = tuple(dataclasses.replace(sc, sessions=args.sessions) for sc in cells)
    if args.cells:
        wanted = set(args.cells.split(","))
        cells = tuple(sc for sc in cells if sc.name in wanted)
        if {sc.name for sc in cells} != wanted:
            raise SystemExit(f"unknown cells: {wanted - {sc.name for sc in cells}}")
    if not args.merge_only and (refusal := member_set_refusal(args.battery, args.seed_base)):
        raise SystemExit(refusal)
    start = time.time()
    provenance = _provenance(args.battery)
    if not args.merge_only and (
        refusal := dirty_code_refusal(args.battery, args.seed_base, provenance)
    ):
        raise SystemExit(refusal)
    if args.cell_dir:
        if not args.merge_only:
            _run_cells(args, cells, provenance, Path(args.cell_dir))
        record = merge_cell_records(Path(args.cell_dir))
    else:
        _log(f"e17 battery start: {len(cells)} cells, {args.sims} sims each{_width_note(cells)}")
        draws: dict[tuple[str, str], list[tuple[float, float]]] = {}
        jobs = [
            (args.battery, sc, args.seed_base + _SEED_STRIDE * k + i)
            for k, sc in enumerate(cells)
            for i in range(args.sims)
        ]
        with make_worker_pool(args.workers, blas_threads_per_worker=1) as pool:
            for name, out in pool.map(_run, jobs, chunksize=4):
                for arm, tp in out.items():
                    draws.setdefault((name, arm), []).append(tp)
        record = _record(
            args.battery,
            provenance,
            args.seed_base,
            args.sims,
            [dataclasses.asdict(sc) for sc in cells],
            draws,
            diagnostic,
            time.time() - start,
        )
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(record, indent=2))
    failures = record["failures"]
    print("SIZE HOLDS" if not failures else "SIZE FAILS:\n  " + "\n  ".join(failures))
    if hasattr(battery, "arms_for"):
        # The exit code and the list above judge every arm jointly; a chain reads battery_pass.
        print(
            "NOTE: this battery passes or fails per configuration (battery_pass.problems with its "
            "arms); the joint verdict and exit code above are not the pass rule"
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
