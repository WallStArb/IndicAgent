"""Build a research panel snapshot for a spec, read-only, with timing and peak memory (a trial first).

The runner's own default build (`runner._default_build`), driven by hand: the universe, the source
configs and `snapshot.build_panel`, which reads the database through a read-only pool and writes
only the snapshot directory. No ledger row, no run. `--names N` builds the first N symbols of the
universe (a trial, to time and size the full build before it runs); the printed line carries rows,
wall seconds and peak resident memory.

Used for the timing kill test's exploration weights (`scripts/research/timing_exploration_weights.py`).
Run it under `nice -n 19 ionice -c3` and a memory cap, and only when the lead says so:

    systemd-run --user --scope -p MemoryMax=12G nice -n 19 ionice -c3 \
        .venv/bin/python -m scripts.research.build_panel_snapshot \
        --spec research/specs/family1_h2.yaml --out-dir logs/research/snapshots --names 20
"""

from __future__ import annotations

import argparse
import asyncio
import json
import resource
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np


def first_symbols(symbols: Sequence[str], count: int | None) -> list[str]:
    """The trial subset: the first `count` symbols, or all of them when `count` is None."""
    if count is not None and count < 2:
        raise ValueError(f"a trial needs at least 2 names, got {count}")
    return list(symbols) if count is None else list(symbols[:count])


async def _build(spec_path: str, out_dir: Path, names: int | None) -> dict:
    from src.config.settings import Settings
    from src.intelligence.research import snapshot
    from src.intelligence.research.runner import (
        _build_fields,
        _source_configs,
        _universe,
        _warmup_prefix,
    )
    from src.intelligence.research.spec import load_spec_from_file

    spec = load_spec_from_file(Path(spec_path)).model
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    started = time.monotonic()
    symbols, membership_inputs = await _universe(dsn, spec)
    symbols = first_symbols(symbols, names)
    sources, configs = await _source_configs(dsn, spec, symbols)
    inputs: dict = {}
    if sources:
        inputs = {"warmup_sessions": _warmup_prefix(spec, configs), "sources": sources}
    path = await snapshot.build_panel(
        dsn,
        out_dir,
        symbols=symbols,
        tf=spec.panel.tf,
        start=spec.panel.start,
        end_exclusive=spec.panel.end_exclusive,
        manifest_extra={"universe": spec.panel.universe},
        dividends=spec.panel.total_return is not None,
        suspect_yield=(
            None if spec.panel.total_return is None else spec.panel.total_return.suspect_yield
        ),
        fields=_build_fields(spec),
        membership_inputs=membership_inputs,
        **inputs,
    )
    close = np.load(Path(path) / "close.npy", mmap_mode="r")
    return {
        "snapshot": str(path),
        "names": len(symbols),
        "rows": int(close.shape[0]),
        "cells": int(close.size),
        "seconds": round(time.monotonic() - started, 1),
        "peak_rss_gib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 2),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--names", type=int, default=None, help="trial: first N universe symbols")
    args = parser.parse_args(argv)
    print(json.dumps(asyncio.run(_build(args.spec, args.out_dir, args.names))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
