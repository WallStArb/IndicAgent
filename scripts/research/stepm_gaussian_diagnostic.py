"""Per-arm StepM null size on one battery cell, lag 9 against overlap lags (ledger draft
2026-12-14f). A diagnostic: it attests nothing and writes no certificate.

Each simulation is `null_battery_stepm`'s cell at the battery's own seed rule. Both
studentizations run on the same series and the same bootstrap index draw, and the per-arm t and t*
are stored, so the bias correction (a per-arm scale of t*, `stepm_persistent.bias_scale`) is scored
afterwards on the same draws. Run through the guarded launcher or with the heavy slot free.

    .venv/bin/python scripts/research/stepm_gaussian_diagnostic.py <out.npz> --seed-base N
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.research.stepm_null_battery import (  # noqa: E402
    BLOCK_MEAN_KEY,
    REAL_SESSIONS,
    _apr_value,
    with_plain_horizons,
)
from services.batch_support.pool import make_worker_pool  # noqa: E402
from src.intelligence.research import null_battery_stepm as battery  # noqa: E402
from src.intelligence.statistics.stepm import _step_down_p  # noqa: E402
from src.intelligence.statistics.stepm_persistent import (  # noqa: E402
    bias_scale,
    bootstrap_t,
    overlap_studentization,
)


def simulate(job: tuple) -> tuple:
    """(t [2, K], t* [2, reps, K], finite sessions [K], block, horizons) of one simulation;
    variant 0 is lag 9 for every arm, variant 1 each arm's overlap lags h - 1."""
    sc, seed, reps, block_mean = job
    series = battery.simulate_series(sc, seed)
    arms = sorted(series)
    x = np.column_stack([series[arm] for arm in arms])
    horizons = np.array(battery.arm_horizons(arms))
    t, t_star, block = [], [], block_mean
    for studied in (np.ones_like(horizons), horizons):  # every arm at h = 1 is lag 9
        obs, star, block = bootstrap_t(
            x,
            **overlap_studentization(studied),
            reject_degenerate=True,
            block_mean=block_mean,
            reps=reps,
            seed=seed,
        )
        t.append(obs)
        t_star.append(star.astype(np.float32))
    return np.stack(t), np.stack(t_star), np.isfinite(x).sum(axis=0), block, horizons, arms


def score(t: np.ndarray, t_star: np.ndarray, horizons: np.ndarray, fwer: float) -> dict:
    """Size of one variant: t [sims, K], t* [sims, reps, K]. Per horizon the share of (sim, arm)
    rejected alone, and the familywise StepM rejection share."""
    reps = t_star.shape[1]
    degenerate = np.isposinf(t)  # a non-positive observed variance: a rejection, as in the battery
    alone = ((t_star >= t[:, None, :]).sum(axis=1) + 1) / (reps + 1) <= fwer
    alone |= degenerate
    family = [
        bool(flag.any() or (_step_down_p(a, b) <= fwer).any())
        for a, b, flag in zip(t, t_star, degenerate)
    ]
    return {
        "arm_size_by_horizon": {
            int(h): float(alone[:, horizons == h].mean()) for h in np.unique(horizons)
        },
        "familywise": float(np.mean(family)),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out")
    parser.add_argument("--seed-base", type=int, required=True)
    parser.add_argument("--cell", default="gaussian")
    parser.add_argument("--sims", type=int, default=1000)
    parser.add_argument("--reps", type=int, default=500)
    parser.add_argument("--fwer", type=float, default=0.05)
    parser.add_argument("--sessions", type=int, default=REAL_SESSIONS)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    if Path(args.out).exists():
        raise SystemExit(f"{args.out} exists: one run a declared seed base")
    cells = battery.scenarios()
    position = [c.name for c in cells].index(args.cell)
    sc = with_plain_horizons((cells[position],), battery, lambda key: _apr_value(None, key))[0]
    sc = dataclasses.replace(sc, sessions=args.sessions)
    block_mean = float(_apr_value(None, BLOCK_MEAN_KEY))
    jobs = [
        (sc, args.seed_base + 10_000 * position + i, args.reps, block_mean)
        for i in range(args.sims)
    ]
    with make_worker_pool(args.workers, blas_threads_per_worker=1) as pool:
        results = list(pool.map(simulate, jobs, chunksize=4))
    t = np.stack([r[0] for r in results])  # [sims, 2, K]
    t_star = np.stack([r[1] for r in results])  # [sims, 2, reps, K]
    counts, block, horizons, arms = results[0][2], results[0][3], results[0][4], results[0][5]
    scale = bias_scale(counts, block).astype(np.float32)
    summary = {
        f"{name}{suffix}": score(t[:, v], t_star[:, v] / divide, horizons, args.fwer)
        for v, name in enumerate(("lag9", "overlap"))
        for suffix, divide in (("", np.float32(1)), ("_kappa", scale))
    }
    np.savez(
        args.out,
        t=t,
        t_star=t_star,
        counts=counts,
        horizons=horizons,
        arms=np.array(arms),
        bias_scale=scale,
    )
    meta = dict(cell=args.cell, block_mean=block, seed_base=args.seed_base, fwer=args.fwer)
    Path(args.out).with_suffix(".json").write_text(json.dumps({**meta, **summary}, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
