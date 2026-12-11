"""Determinism workloads for the Arm 2 capture (todo 746): small, seeded, database-free runs of
research code paths that no sweep record covers. Each workload maps a seed to named float or int
arrays; the capture digests them and the replay recomputes them under another tree.

Run as `python -m scripts.research.determinism.workloads --out DIR [--ids a,b] [--module M]`: it
writes DIR/<workload>/<output>.npy and prints one JSON line {"modules": [...]} naming every
first-party module file it loaded, so the parent can check the code under test is the tree it
meant. Fixed seeds, no wall clock, no database.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

Outputs = dict[str, np.ndarray]
SEED = 746  # the todo number; the workloads' only seed


def _timing_e17(seed: int) -> Outputs:
    """The E17 timing statistic and its influence series on a seeded panel (runner path)."""
    from src.intelligence.research.timing import timing_influence, timing_series

    rng = np.random.default_rng(seed)
    n, m = 400, 24
    weights = rng.normal(size=(n, m))
    fwd = rng.normal(0, 0.01, (n, m))
    fwd[rng.random((n, m)) < 0.05] = np.nan
    has = rng.random(n) > 0.1
    trade = np.ones(n, dtype=bool)
    trade[:3] = False
    kw = dict(warmup_sessions=10, memory_sessions=5, min_history_sessions=60)
    series = timing_series(weights, fwd, has, trade, bars_per_session=1, **kw)
    influence, total, count = timing_influence(weights, fwd, has, trade, **kw)
    return {
        "timing_series": np.asarray(series, dtype=np.float64),
        "influence": np.asarray(influence, dtype=np.float64),
        "influence_total": np.asarray([total], dtype=np.float64),
        "influence_count": np.asarray([count], dtype=np.float64),
    }


def _persistent_hac(seed: int) -> Outputs:
    """The persistence-robust HAC mean test on a seeded series (statistics path)."""
    from src.intelligence.statistics.hac_persistence import persistent_mean_test

    series = np.random.default_rng(seed).normal(0.001, 0.02, 600)
    out = {}
    for lags in (0, 3):
        result = persistent_mean_test(series, lags)
        out[f"lags{lags}"] = np.asarray([result.t, result.p, float(result.lag)], dtype=np.float64)
    return out


WORKLOADS: dict[str, Callable[[int], Outputs]] = {
    "timing_e17": _timing_e17,
    "persistent_hac": _persistent_hac,
}


def run(out: Path, ids: list[str], module: str | None = None, seed: int = SEED) -> dict:
    registry = importlib.import_module(module).WORKLOADS if module else WORKLOADS
    for workload in ids:
        directory = out / workload
        directory.mkdir(parents=True, exist_ok=True)
        for name, array in sorted(registry[workload](seed).items()):
            np.save(directory / f"{name}.npy", np.ascontiguousarray(array), allow_pickle=False)
    files = sorted(
        {
            str(Path(getattr(mod, "__file__", "") or "").resolve())
            for key, mod in list(sys.modules.items())
            if key.split(".")[0] in {"src", "services", "scripts"}
            and getattr(mod, "__file__", None)
        }
    )
    return {"modules": files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ids", default="")
    parser.add_argument("--module", default=None)
    args = parser.parse_args(argv)
    registry = importlib.import_module(args.module).WORKLOADS if args.module else WORKLOADS
    ids = [i for i in args.ids.split(",") if i] or sorted(registry)
    print(json.dumps(run(args.out, ids, args.module)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
