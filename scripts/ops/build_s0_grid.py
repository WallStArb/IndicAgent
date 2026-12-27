"""Write the run's S0 grid (sessions x symbols) as the .npz `extract_member_masks.py` reads.

Lead ruling R12 (2026-12-07, todo 442 plan 2): tradeable 1d bar presence is not a look, and
the grid is computed by `snapshot.build_grid`'s own code, never a reimplementation. The only
database read is (symbol, timestamp) from `market_data_ohlcv_tradeable` (the extractor's own
presence SQL); no price, volume or feature value is read. Each present bar is handed to
`build_grid` with unit placeholder arrays, so its session axis (the calendar from the first to
the last bar) and its symbol set are exactly S0's. As in `snapshot.build_panel`, the fetch
starts `warmup_sessions` before `start` (`snapshot.warmup_fetch_start`), symbols are taken in
sorted order and a symbol with no bar in the window is dropped. The prefix is S0's: the runner
sets it to `member_memory.warmup_prefix_sessions` over the member memories (`_warmup_prefix`), and
the member-set file carries those memories (reach plus `max_age_rows`, captured under the pin's
provenance projection, R14 and R18), so the prefix is derived from the file, never typed: it sets
the fetch start and so which stored rows S0's warmup counts.

The grid also carries S0's availability rules the mask extractor applies (finding B2 of the
group B review): `member`, the point-in-time membership mask [n, m] from
`snapshot.membership_inputs` and `membership.member_mask` over `snapshot.session_dates` (as
`build_panel` sets `Panel.member`; the symbols are `membership_inputs`' symbols, as
`runner._universe` hands them to S0), and in `s0` (a JSON string) the membership manifest (the
vintage pin: rule id, built months, last as_of, members hash, exclusion) and each member column's
warmup memory, `feature_inputs.column_memory_bars` under the config `snapshot.source_configs`
verifies from the provenance over S0's fetch span. Membership rows and provenance batches carry
no feature value or return: not a look (R4, R12).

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

from scripts.ops.extract_member_masks import (
    _BAR_SQL,
    _CHUNK_KEY,
    _chunked,
    member_columns,
    require_heavy_slot,
)
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.research import feature_inputs, membership, snapshot
from src.intelligence.research.member_memory import warmup_prefix_sessions
from src.intelligence.research.null_battery_combined_features import MemberSet
from src.intelligence.research.panel import Panel
from src.intelligence.research.spec import Eligibility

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


def grid_panel(rows: Iterable[Sequence[Any]]) -> Panel:
    """S0's 1d grid panel (`snapshot.build_grid`) from bar presence alone."""
    bars = presence_bars(rows)
    if not bars:
        raise ValueError("no tradeable 1d bar for any requested symbol")
    return snapshot.build_grid(bars, _TF)


def grid_axes(grid: Panel) -> tuple[np.ndarray, np.ndarray]:
    """(sessions as datetime64[ns], symbols) of a grid panel."""
    sessions = np.asarray(grid.timestamps).astype("datetime64[ns]")
    return sessions, np.asarray(grid.symbols, dtype=str)


def member_mask(grid: Panel, inputs: snapshot.MembershipInputs) -> np.ndarray:
    """bool [n, m]: S0's `Panel.member` for this grid (`build_panel`'s own call)."""
    return membership.member_mask(
        snapshot.session_dates(grid), grid.symbols, inputs.members_by_as_of
    )


def member_source_request(member_set: dict[str, Any]) -> snapshot.SourceRequest:
    """The 1d source request of the member set's stored columns under its provenance pin (the
    pin the generator writes into every member's input)."""
    pin = member_set.get("config_projection_hash")
    if not pin:
        raise ValueError("the member-set file names no config_projection_hash: rerun the resolver")
    members = tuple(
        snapshot.MemberSourceRequest(
            member=c,
            kind="feature",
            column=c,
            windows=None,
            max_age_rows=0,
            max_gap_rows=None,
            coverage_floor=None,
        )
        for c in member_columns(member_set)
    )
    return snapshot.SourceRequest(
        tf=_TF, pinned_config_projection_hash=str(pin), members=members, need_high_low=False
    )


def warmup_prefix(member_set: dict[str, Any]) -> int:
    """S0's warmup prefix in sessions: `warmup_prefix_sessions` over the member-set file's member
    memories, the values `runner._warmup_prefix` takes the largest of."""
    resolved = MemberSet.from_json(member_set)
    return warmup_prefix_sessions([m for _c, m in resolved.memory_sessions])


def column_memories(columns: Sequence[str], config: Any) -> dict[str, int]:
    """Each column's warmup memory in 1d bars, S0's own (`_feature_rows_to_grid`'s call)."""
    registry = default_registry()
    return {c: feature_inputs.column_memory_bars(c, config, registry, _TF) for c in columns}


def write_grid(
    path: Path,
    sessions: np.ndarray,
    symbols: np.ndarray,
    member: np.ndarray | None = None,
    s0: dict[str, Any] | None = None,
) -> None:
    """The grid file; `member` and `s0` are what the mask extractor requires (B2)."""
    extra: dict[str, np.ndarray] = {}
    if member is not None:
        if member.shape != (len(sessions), len(symbols)) or member.dtype != bool:
            raise ValueError(f"member mask {member.dtype} {member.shape} does not fit the grid")
        extra["member"] = member
    if s0 is not None:
        extra["s0"] = np.array(json.dumps(s0, sort_keys=True))
    np.savez(path, sessions=sessions, symbols=symbols, **extra)


async def produce(args: argparse.Namespace) -> dict[str, Any]:
    from src.config.apr_read import read_apr_value_async
    from src.config.settings import Settings
    from src.core.database_manager import connect_with_codecs

    require_heavy_slot(Settings().guarded_stage, GUARDED_STAGE)
    member_set = json.loads(Path(args.member_set).read_text())
    request = member_source_request(member_set)
    scored_lo, hi = (snapshot.utc(pd.Timestamp(x).to_pydatetime()) for x in (args.start, args.end))
    warmup = warmup_prefix(member_set)
    lo = snapshot.warmup_fetch_start(scored_lo, _TF, warmup)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    # runner._universe's call: the symbols S0 is handed and the point-in-time membership
    inputs = await snapshot.membership_inputs(
        dsn,
        args.universe,
        start=args.start,
        end_exclusive=args.end,
        exclusion=args.universe_exclusion,
        eligibility=(
            None if args.eligibility is None else Eligibility.model_validate_json(args.eligibility)
        ),
    )
    requested = sorted(inputs.symbols)
    # build_panel's provenance span for a source: the warmup fetch start to the end
    configs = await snapshot.source_configs(
        dsn, [request], lo.isoformat(), hi.isoformat(), symbols=requested
    )
    memory = column_memories([m.column for m in request.members], configs[_TF]["config"])
    conn = await connect_with_codecs(dsn)
    try:
        chunk = await read_apr_value_async(conn, _CHUNK_KEY, None)
        if not chunk or chunk < 1:
            raise ValueError(f"{_CHUNK_KEY} is not set")  # APR: no silent fallback
        rows = await _chunked(conn, _BAR_SQL, requested, lo, hi, chunk)
    finally:
        await conn.close()
    grid = grid_panel((r[0], r[1]) for r in rows)
    sessions, symbols = grid_axes(grid)
    member = member_mask(grid, inputs)
    s0 = {
        **inputs.manifest,
        "memory_bars": memory,
        "config_projection_hash": request.pinned_config_projection_hash,
        "universe": args.universe,
        "warmup_sessions": warmup,
        "fetch_start": lo.isoformat(),
        "start": args.start,
        "end_exclusive": args.end,
    }
    write_grid(Path(args.out), sessions, symbols, member, s0)
    return {
        "requested": len(requested),
        "symbols": len(symbols),
        "sessions": len(sessions),
        "first": str(sessions[0]),
        "last": str(sessions[-1]),
        "warmup_sessions": warmup,
        "member_cells": int(member.sum()),
        "membership": inputs.manifest["membership"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--universe", required=True, help="the spec's panel.universe")
    parser.add_argument("--universe-exclusion", default=None, help="panel.universe_exclusion")
    parser.add_argument("--eligibility", default=None, help="panel.eligibility, as JSON")
    parser.add_argument("--member-set", required=True, help="the resolver's member-set file")
    parser.add_argument("--start", required=True, help="the spec's start (ISO)")
    parser.add_argument("--end", required=True, help="the spec's end_exclusive (ISO)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(asyncio.run(produce(args))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
