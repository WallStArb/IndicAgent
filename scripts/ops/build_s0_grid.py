"""Write the run's S0 grid (sessions x symbols) as the .npz `extract_member_masks.py` reads.

Lead ruling R12 (2026-12-07, todo 442 plan 2): tradeable 1d bar presence is not a look, and
the grid is computed by `snapshot.build_grid`'s own code, never a reimplementation. The only
database read is (symbol, timestamp) from `market_data_ohlcv_tradeable` (the extractor's own
presence SQL); no price, volume or feature value is read. Each present bar is handed to
`build_grid` with unit placeholder arrays, so its session axis (the calendar from the first to
the last bar) and its symbol set are exactly S0's. As in `snapshot.build_panel`, the fetch
starts `warmup_sessions` before `start` (`snapshot.warmup_fetch_start`), symbols are taken in
sorted order and a symbol with no bar in the window is dropped.

A heavy job (a bar-table read over the whole universe and span): scripts/ops/heavy_jobs.txt
lists it, and the database read refuses unless a guarded launcher started it with the stage
label `s0_grid` (`extract_member_masks.require_heavy_slot`, after host_gate).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.ops.extract_member_masks import _BAR_SQL, _CHUNK_KEY, _chunked, require_heavy_slot
from src.intelligence.research import snapshot

_TF = "1d"
GUARDED_STAGE = "s0_grid"  # run_guarded's stage label for this job


def presence_bars(rows: Iterable[Sequence[Any]]) -> dict[str, tuple[np.ndarray, ...]]:
    """(symbol, timestamp) rows -> `build_grid` bars with unit placeholders, symbols sorted."""
    stamps: dict[str, list[Any]] = defaultdict(list)
    for symbol, ts in rows:
        stamps[symbol].append(ts)
    bars: dict[str, tuple[np.ndarray, ...]] = {}
    for symbol in sorted(stamps):
        index = pd.DatetimeIndex(sorted(stamps[symbol]))
        if index.tz is not None:
            index = index.tz_convert("UTC").tz_localize(None)
        ones = np.ones(len(index))
        bars[symbol] = (index.values.astype("datetime64[ns]"), ones, ones, ones)
    return bars


def grid_from_presence(rows: Iterable[Sequence[Any]]) -> tuple[np.ndarray, np.ndarray]:
    """The S0 1d grid's (sessions as datetime64[ns], symbols) from bar presence alone."""
    bars = presence_bars(rows)
    if not bars:
        raise ValueError("no tradeable 1d bar for any requested symbol")
    grid = snapshot.build_grid(bars, _TF)
    sessions = np.asarray(grid.timestamps).astype("datetime64[ns]")
    return sessions, np.asarray(grid.symbols, dtype=str)


def write_grid(path: Path, sessions: np.ndarray, symbols: np.ndarray) -> None:
    np.savez(path, sessions=sessions, symbols=symbols)


async def produce(args: argparse.Namespace) -> dict[str, Any]:
    from src.config.config_service import ConfigService
    from src.config.settings import Settings
    from src.core.database_manager import connect_with_codecs

    require_heavy_slot(Settings().guarded_stage, GUARDED_STAGE)
    requested = sorted(set(json.loads(Path(args.symbols).read_text())))
    scored_lo, hi = (snapshot.utc(pd.Timestamp(x).to_pydatetime()) for x in (args.start, args.end))
    lo = snapshot.warmup_fetch_start(scored_lo, _TF, args.warmup_sessions)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    chunk = int(await ConfigService(dsn).get(_CHUNK_KEY, default=500))
    conn = await connect_with_codecs(dsn)
    try:
        rows = await _chunked(conn, _BAR_SQL, requested, lo, hi, chunk)
    finally:
        await conn.close()
    sessions, symbols = grid_from_presence((r[0], r[1]) for r in rows)
    write_grid(Path(args.out), sessions, symbols)
    return {
        "requested": len(requested),
        "symbols": len(symbols),
        "sessions": len(sessions),
        "first": str(sessions[0]),
        "last": str(sessions[-1]),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--symbols", required=True, help="JSON list of the run's symbols")
    parser.add_argument("--start", required=True, help="the spec's start (ISO)")
    parser.add_argument("--end", required=True, help="the spec's end_exclusive (ISO)")
    parser.add_argument("--warmup-sessions", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(asyncio.run(produce(args))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
