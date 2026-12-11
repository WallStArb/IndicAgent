"""What an IC sweep costs the recorded selection: StepM on the recorded series plus null cells
(todo 670; ledger 2026-11-24i: a disclosure, not a gate).

The recorded universe (the counted attempts of the vintage that have a series) is read as
`select_books` reads it. To it are appended mean-zero null cells at the sweep's scale: each of
`--cells` base cells enters twice, as itself and as its negation (the long and the mirrored short
of ledger 2026-11-24i). The shipped `stepm.stepm` runs unchanged on the whole matrix; the report
says, per setting, how often each recorded series stays selected, its adjusted p, and how many
null cells were falsely selected. It opens no run, writes no database row and is no counted look:
it reads recorded series and draws synthetic ones.

The null cells are the only invented data. Each has mean exactly zero, so every one is true under
H0 and the check measures the price of multiplicity, never power. A cell at horizon h, one of the
1d IC horizons (`alpha.ic_measure.horizons`, its 1d entry, read through ConfigService at run time
and written to the report), is the moving sum of h session shocks (the MA(h - 1) overlap of
overlapping targets), shocks are Student t (5 degrees of freedom) or normal, cells are grouped so that the
`n_eff` groups are independent and cells inside a group correlate at WITHIN_GROUP_CORR (n_eff =
cells means independent cells, the bound), and each cell's first w sessions are missing (warmup,
w uniform to WARMUP_MAX) so the per-draw studentization sees unequal spans. This bounds the cost;
it does not predict real cell series.

The settings below are declared in a dated line of docs/plans/methodology-change-ledger.md before
a run and mirrored here as named constants (APR exempt: pre-registered gate constants); a new value
is a new dated line. `--seed-base` has no default for the same reason. The cell horizons are the
exception: they follow the IC horizons the sweep measures, so they are read from APR, never fixed.

StepM refuses a block mean (`alpha.selection.stepm.block_mean_sessions`) that does not exceed the
longest horizon in the universe, null cells included; the check refuses that before any draw and
names both values (`check_block_mean`), since raising the block mean is a methodology decision.

    .venv/bin/python scripts/research/stepm_sweep_scale_check.py <out.json> --seed-base N
        [--cells 1108] [--workers 4] [--replicates 8] [--n-eff 8,50,0] [--tails t5,normal]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import as_completed
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.research.select_books import attempt_universe  # noqa: E402
from scripts.research.stepm_null_battery import stepm_source_sha256  # noqa: E402
from src.intelligence.research import provenance  # noqa: E402
from src.intelligence.statistics.stepm import stepm  # noqa: E402

HORIZONS_KEY = "alpha.ic_measure.horizons"

# Declared settings (ledger line before the first run); changing one is a new dated line.
WITHIN_GROUP_CORR = 0.9
SCALE_RANGE = (0.02, 0.03)
WARMUP_MAX = 252
T_DF = 5
TAILS = ("t5", "normal")
DEFAULT_N_EFF = (8, 50, 0)  # 0 stands for independent cells (n_eff = cells)
DEFAULT_REPLICATES = 8
DEFAULT_CELLS = 1108


def _shocks(rng: np.random.Generator, shape: tuple[int, int], tail: str) -> np.ndarray:
    if tail == "normal":
        return rng.standard_normal(shape)
    if tail == "t5":
        return rng.standard_t(T_DF, size=shape) / np.sqrt(T_DF / (T_DF - 2))
    raise ValueError(f"tail must be one of {TAILS}, got {tail!r}")


def cell_horizons(configured: Mapping[str, Sequence[int]]) -> tuple[int, ...]:
    """The 1d entry of the `alpha.ic_measure.horizons` value: the null cells' horizons."""
    if "1d" not in configured:
        raise ValueError(f"{HORIZONS_KEY} has no 1d entry: {configured!r}")
    horizons = tuple(int(h) for h in configured["1d"])
    if not horizons or min(horizons) < 1:
        raise ValueError(f"{HORIZONS_KEY}['1d'] must be positive session counts: {horizons!r}")
    return horizons


def check_block_mean(block_mean: float, max_horizon: int, horizons: Sequence[int]) -> None:
    """Refuse, before any draw, a StepM block mean that `stepm` would refuse: it must exceed the
    longest holding horizon of the recorded attempts and of the null cells."""
    longest = max(max_horizon, *horizons)
    if not block_mean > longest:
        raise ValueError(
            f"block_mean {block_mean} (alpha.selection.stepm.block_mean_sessions) does not exceed "
            f"the longest horizon {longest} sessions (recorded attempts {max_horizon}, null cells "
            f"{list(horizons)}); StepM refuses this. Raising the block mean is an owner methodology "
            "decision, not something this check changes."
        )


def null_block(
    n_sessions: int,
    n_cells: int,
    *,
    n_eff: int,
    tail: str,
    seed: int,
    horizons: Sequence[int],
) -> np.ndarray:
    """[n_sessions, 2 * n_cells]: `n_cells` mean-zero null cells and their negations (columns
    n_cells onward), cell j at horizon horizons[j % len(horizons)]. n_eff = 0 or >= n_cells
    draws independent cells; otherwise cell j belongs to group j % n_eff and cells of a group
    share one factor at WITHIN_GROUP_CORR."""
    if not horizons or n_cells < 1 or n_sessions < max(horizons) + 2:
        raise ValueError(
            f"need horizons, n_cells >= 1 and enough sessions, got {list(horizons)}, "
            f"{n_cells}, {n_sessions}"
        )
    rng = np.random.default_rng(seed)
    lead = max(horizons) - 1
    rows = n_sessions + lead
    idio = _shocks(rng, (rows, n_cells), tail)
    if n_eff and n_eff < n_cells:
        factor = _shocks(rng, (rows, n_eff), tail)
        group = np.arange(n_cells) % n_eff
        shocks = (
            np.sqrt(WITHIN_GROUP_CORR) * factor[:, group] + np.sqrt(1 - WITHIN_GROUP_CORR) * idio
        )
    else:
        shocks = idio
    horizon = np.resize(np.array(horizons), n_cells)
    cumulative = np.vstack([np.zeros((1, n_cells)), np.cumsum(shocks, axis=0)])
    cells = np.empty((n_sessions, n_cells))
    for h in sorted(set(horizons)):
        cols = np.flatnonzero(horizon == h)
        # session t holds the sum of shocks t .. t + h - 1 (an h-session overlap), unit variance
        window = cumulative[h : n_sessions + h, cols] - cumulative[:n_sessions, cols]
        cells[:, cols] = window / np.sqrt(h)
    cells *= rng.uniform(*SCALE_RANGE, size=n_cells)
    warmup = rng.integers(0, WARMUP_MAX + 1, size=n_cells)
    cells[np.arange(n_sessions)[:, None] < warmup[None, :]] = np.nan
    return np.concatenate([cells, -cells], axis=1)


def bootstrap_seed(apr_seed: int, null_seed: int) -> int:
    """The StepM bootstrap seed of one replicate: a function of the APR seed and the replicate's
    null seed (seed base, setting and replicate index), so no two replicates share bootstrap
    draws and the replicates are independent in both the data and the bootstrap."""
    return int(np.random.SeedSequence([apr_seed, null_seed]).generate_state(1)[0])


def run_replicate(job: dict) -> dict:
    """One StepM run on [recorded | null block]; the shipped function, unchanged."""
    recorded = job["recorded"]
    k = recorded.shape[1]
    if job["n_cells"]:
        block = null_block(
            recorded.shape[0],
            job["n_cells"],
            n_eff=job["n_eff"],
            tail=job["tail"],
            seed=job["null_seed"],
            horizons=job["cell_horizons"],
        )
        # Nothing recorded (--null-only): the block is the matrix; concatenating an empty
        # recorded block would copy it (271 MB at full width) for the same values.
        matrix = np.concatenate([recorded, block], axis=1) if k else block
    else:
        matrix = recorded
    out = stepm(
        matrix,
        block_mean=job["block_mean"],
        # The null cells overlap by up to their longest horizon: the block length must exceed
        # that too, whatever the recorded attempts hold.
        max_horizon_sessions=max(job["max_horizon"], *job["cell_horizons"]),
        reps=job["reps"],
        fwer=job["fwer"],
        seed=(
            job["stepm_seed"]
            if not job["n_cells"]
            else bootstrap_seed(job["stepm_seed"], job["null_seed"])
        ),
    )
    return {
        "recorded_selected": out.selected[:k].tolist(),
        "recorded_adjusted_p": out.adjusted_p[:k].tolist(),
        "false_selections": int(out.selected[k:].sum()),
    }


def _jsonable(value):
    return json.loads(json.dumps(value))


def load_checkpoint(path: Path, header: dict) -> dict[int, dict]:
    """Finished replicates by null_seed from the checkpoint at `path`, or {} when there is none.

    The first line is the run's header (declared block, code commit, StepM settings, vintage);
    a header that differs from this run's refuses loudly: results of another declaration never
    mix. A final line without its newline (a crash mid-write) is dropped and truncated."""
    if not path.exists():
        return {}
    text = path.read_text()
    lines = text.splitlines()
    if not lines:
        return {}
    if json.loads(lines[0]) != _jsonable(header):
        raise SystemExit(
            f"refused: {path} holds a different declared block (seed base, columns, sessions, "
            "code commit, StepM settings or vintage); delete it or use another output path"
        )
    if not text.endswith("\n"):
        lines.pop()  # a torn final line (a crash mid-write): that replicate reruns
        path.write_text("".join(f"{line}\n" for line in lines))
    return {row["null_seed"]: row["result"] for row in map(json.loads, lines[1:])}


def run_checkpointed(jobs: list[dict], header: dict, path: Path, executor, log=print) -> list[dict]:
    """Results of `jobs` in job order. Each finished replicate is appended to `path` as one jsonl
    line keyed by null_seed; a restart skips those, so the union is what an uninterrupted run
    returns. One progress line per replicate: done, total, elapsed, eta."""
    path.parent.mkdir(parents=True, exist_ok=True)
    done = load_checkpoint(path, header)
    total = len(jobs)
    pending = [j for j in jobs if j["null_seed"] not in done]
    start = time.time()
    log(f"checkpoint {path}: {total - len(pending)}/{total} replicates already done")
    with path.open("a") as handle:
        if not path.stat().st_size:
            handle.write(json.dumps(_jsonable(header)) + "\n")
            handle.flush()
        futures = {executor.submit(run_replicate, job): job["null_seed"] for job in pending}
        for n, future in enumerate(as_completed(futures), start=1):
            seed = futures[future]
            done[seed] = future.result()
            handle.write(json.dumps({"null_seed": seed, "result": done[seed]}) + "\n")
            handle.flush()
            elapsed = time.time() - start
            eta = elapsed / n * (len(pending) - n)
            log(
                f"replicate {total - len(pending) + n}/{total} null_seed {seed} done, "
                f"elapsed {elapsed:.0f}s eta {eta:.0f}s"
            )
    return [done[j["null_seed"]] for j in jobs]


def summarize(replicates: list[dict], labels: list[str]) -> dict:
    """Per recorded series: the share of replicates that keep it selected and its adjusted p."""
    selected = np.array([r["recorded_selected"] for r in replicates], dtype=bool)
    adjusted = np.array([r["recorded_adjusted_p"] for r in replicates])
    return {
        "replicates": len(replicates),
        "false_selection_replicates": int(sum(r["false_selections"] > 0 for r in replicates)),
        "false_selections_total": int(sum(r["false_selections"] for r in replicates)),
        "series": [
            {
                "label": label,
                "share_selected": float(selected[:, i].mean()),
                "adjusted_p_median": float(np.median(adjusted[:, i])),
                "adjusted_p_min": float(adjusted[:, i].min()),
                "adjusted_p_max": float(adjusted[:, i].max()),
            }
            for i, label in enumerate(labels)
        ],
    }


# Independence for the band: each replicate draws its own null block (seed by setting and
# replicate) and its own bootstrap seed (`bootstrap_seed`), so the false-selection count is a sum of
# independent Bernoulli(fwer) outcomes under H0 and the binomial quantile applies.
BAND_LEVEL = 0.99  # the pass band: the binomial upper quantile at the stated size (fwer)


def false_selection_band(replicates: int, fwer: float) -> int:
    """Most false-selection replicates `replicates` mean-zero runs show at `BAND_LEVEL` when StepM
    has its stated size: Binomial(replicates, fwer) at the 0.99 quantile (declared in advance)."""
    from scipy.stats import binom  # noqa: PLC0415

    return int(binom.ppf(BAND_LEVEL, replicates, fwer))


def pooled_verdicts(report: list[dict], fwer: float) -> list[dict]:
    """Pooled false-selection replicate counts against the band: per tail, then over all runs."""
    groups = {
        tail: [r for r in report if r["tail"] == tail]
        for tail in dict.fromkeys(r["tail"] for r in report)
    }
    groups["all"] = report
    verdicts = []
    for name, rows in groups.items():
        n = sum(r["replicates"] for r in rows)
        count = sum(r["false_selection_replicates"] for r in rows)
        band = false_selection_band(n, fwer)
        verdicts.append(
            {
                "pool": name,
                "replicates": n,
                "false_selection_replicates": count,
                "band": band,
                "within_band": count <= band,
            }
        )
    return verdicts


async def _recorded(
    dsn: str, vintage: str | None, sessions: int | None = None, null_only: bool = False
):
    from scripts.research.select_books import _load, repo_root  # noqa: PLC0415

    rows, _others, apr, vintage = await _load(dsn, vintage)
    with_series = [r for r in rows if r["sessions"] is not None]
    if null_only or not with_series:
        # The null cells alone, on a declared number of sessions: the recorded series are not
        # read into the matrix (appending synthetic columns to the sweep's own would double-count
        # it), and no select_books baseline exists to compare against.
        if not sessions:
            raise SystemExit(
                "the null cells alone need --sessions N (the declared session count): "
                "pass it, or the vintage must hold recorded series"
            )
        return np.empty((sessions, 0)), 0, [], apr, vintage
    horizons, _calendar, matrix = attempt_universe(with_series, repo_root(Path.cwd()))
    labels = [f"{r['concept']}:{r['run_id'][:8]}" for r in with_series]
    return matrix, max(horizons), labels, apr, vintage


def code_commit(root: Path) -> str:
    """HEAD of the checkout the check runs from, refused when its checked code is dirty: the
    disclosure cites the commit, so the code must be exactly that commit (todo 690)."""
    provenance.require_clean(root)
    return provenance.head_commit(root)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--seed-base", type=int, required=True, help="declared in the ledger line")
    parser.add_argument("--cells", type=int, default=DEFAULT_CELLS)
    parser.add_argument("--replicates", type=int, default=DEFAULT_REPLICATES)
    parser.add_argument("--n-eff", default=",".join(map(str, DEFAULT_N_EFF)))
    parser.add_argument("--tails", default=",".join(TAILS))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--vintage", default=None)
    parser.add_argument(
        "--sessions",
        type=int,
        default=None,
        help="the null cells' session count; needed with --null-only or an empty vintage",
    )
    parser.add_argument(
        "--null-only",
        action="store_true",
        help="ignore the vintage's recorded series: StepM runs on the null cells alone",
    )
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()

    from services.batch_support.db import (  # noqa: PLC0415
        load_config_service_sync,
        short_lived_conn,
    )
    from services.batch_support.pool import make_worker_pool  # noqa: PLC0415
    from src.config.settings import Settings  # noqa: PLC0415

    commit = code_commit(provenance.repo_root(Path(__file__).resolve().parent))
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    with short_lived_conn(dsn) as conn:
        horizons = cell_horizons(load_config_service_sync(conn).get_sync(HORIZONS_KEY))
    recorded, max_horizon, labels, apr, vintage = asyncio.run(
        _recorded(dsn, args.vintage, args.sessions, args.null_only)
    )
    n_eff_settings = [int(v) for v in args.n_eff.split(",")]
    tails = args.tails.split(",")
    base = {
        "recorded": recorded,
        "max_horizon": max_horizon,
        "block_mean": float(apr["alpha.selection.stepm.block_mean_sessions"]),
        "reps": int(apr["alpha.selection.stepm.reps"]),
        "fwer": float(apr["alpha.selection.stepm.fwer"]),
        "stepm_seed": int(apr["alpha.selection.stepm.seed"]),
        "cell_horizons": horizons,
    }
    try:
        check_block_mean(base["block_mean"], max_horizon, horizons)
    except ValueError as error:
        raise SystemExit(f"refused: {error}") from error
    start = time.time()
    settings = [(n_eff, tail) for tail in tails for n_eff in n_eff_settings]
    jobs = [
        {
            **base,
            "n_cells": args.cells,
            "n_eff": n_eff,
            "tail": tail,
            "null_seed": args.seed_base + 10_000 * k + r,
        }
        for k, (n_eff, tail) in enumerate(settings)
        for r in range(args.replicates)
    ]
    # The recorded selection alone (no null cells), the reference the report reads against.
    # None when nothing is recorded: StepM on an empty matrix has no reference to report.
    baseline = run_replicate({**base, "n_cells": 0}) if recorded.shape[1] else None
    report = []
    declared = {
        "cells": args.cells,
        "columns_appended": 2 * args.cells,
        "replicates": args.replicates,
        "n_eff": n_eff_settings,
        "tails": tails,
        "within_group_corr": WITHIN_GROUP_CORR,
        "cell_horizons": list(horizons),
        "scale_range": list(SCALE_RANGE),
        "warmup_max": WARMUP_MAX,
        "seed_base": args.seed_base,
        "sessions": recorded.shape[0],
        "recorded_series": recorded.shape[1],
        "null_only": args.null_only,
        "bootstrap_seed": "np.random.SeedSequence([stepm_seed, null_seed]).generate_state(1)[0] "
        "per replicate, null_seed = seed_base + 10000 * setting_index + replicate_index; the "
        "baseline without null cells keeps stepm_seed",
        "band_level": BAND_LEVEL,
    }
    stepm_settings = {
        k: base[k] for k in ("block_mean", "reps", "fwer", "stepm_seed", "max_horizon")
    }
    header = {
        "vintage": vintage,
        "code_commit": commit,
        "stepm_sha256": stepm_source_sha256(),
        "declared": declared,
        "stepm": stepm_settings,
    }
    checkpoint = Path(args.out).with_suffix(".replicates.jsonl")
    with make_worker_pool(args.workers, blas_threads_per_worker=1) as pool:
        results = run_checkpointed(jobs, header, checkpoint, pool)
    for k, (n_eff, tail) in enumerate(settings):
        chunk = results[k * args.replicates : (k + 1) * args.replicates]
        report.append({"n_eff": n_eff or args.cells, "tail": tail, **summarize(chunk, labels)})
    record = {
        "schema": "stepm_sweep_scale_check_v1",
        **header,
        "recorded_labels": labels,
        "baseline_without_null_cells": baseline,
        "report": report,
        "pooled": pooled_verdicts(report, base["fwer"]),
        "seconds": time.time() - start,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(record, indent=2))
    for row in report:
        kept = ", ".join(
            f"{s['share_selected']:.2f}" for s in row["series"] if s["share_selected"] > 0
        )
        print(
            f"n_eff {row['n_eff']:5d} {row['tail']:6s} selected shares [{kept}] "
            f"false-selection replicates {row['false_selection_replicates']}/{row['replicates']}"
        )
    for row in record["pooled"]:
        print(
            f"pooled {row['pool']:6s} false-selection replicates {row['false_selection_replicates']}"
            f"/{row['replicates']} band <= {row['band']}: "
            f"{'within' if row['within_band'] else 'OUTSIDE'}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
