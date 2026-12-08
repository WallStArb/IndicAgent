"""Presence-only availability masks for the combined-feature power study (todo 442 plan 2, T17).

For each member column of the member-set file this reads which stored 1d values on the run's grid
(sessions x symbols) are present and finite, and writes only a bit-packed mask `[n, m]`. The
finite test runs in SQL (`_FEATURE_SQL`): the read returns (symbol, bar_ts) of the qualifying rows
and never a value, so no feature value reaches Python. The target
mask comes from tradeable-bar presence alone: a cell (t, i) has a target when name i has a
tradeable 1d bar at sessions t+1 and t+h+1 (the entry and exit opens of `panel.forward_returns`),
and a session whose count of such names is below the coverage floor has none. The target mask is
an upper bound on the run's target availability: it ignores whether the opens are finite and S0's
label_inputs and quarantine exclusions (manifest field `target_mask`). No price is read,
no return, target value, IC or correlation is computed, and nothing is imported from
`panel.forward_returns` or `src.intelligence.statistics` (a test asserts it). Reading these masks
is not a look (lead ruling 2026-12-07, plan section 1).

Output, under `--out` (the scratch store volume): `<column>.bits` per member, `target.bits`, and
`manifest.json` with the grid shape, the grid and member-set hashes, the extractor's commit and
each file's SHA-256, which T18's record cites. The grid (`--grid`, an .npz with `sessions` as
datetime64[ns] UTC and `symbols`) is the run's S0 grid, so the masks align with the panel. A
read row that lands on no grid slot refuses the run, never silently left out of a mask.

A heavy job (a feature-table scan per column): scripts/ops/heavy_jobs.txt lists it, and the
database read refuses unless a guarded launcher started it with the stage label `member_masks`
(`require_heavy_slot`, the GUARDED_STAGE label run_guarded exports, after host_gate).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

MASK_SUFFIX = ".bits"
TARGET_NAME = "target"
_COLUMN_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_CHUNK_KEY = "infra.research.snapshot_feature_chunk_symbols"
# Presence of a finite value, decided in SQL: the read returns (symbol, bar_ts) only. Feature
# columns are real; the float8 cast keeps the test exact for any numeric type, and Postgres
# NaN equals itself, so NOT IN removes it.
_FEATURE_SQL = (
    "SELECT symbol, bar_ts FROM feature_vectors "
    "WHERE tf = '1d' AND symbol = ANY($1) AND bar_ts >= $2 AND bar_ts < $3 "
    'AND "{column}" IS NOT NULL '
    "AND \"{column}\"::float8 NOT IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8)"
)
# The target mask's upper-bound disclosure, written into the manifest (review nit d).
TARGET_MASK_NOTE = (
    "upper bound: tradeable 1d bar presence at the entry and exit opens and the coverage floor; "
    "open finiteness and S0's label_inputs and quarantine exclusions are not applied"
)
# run_guarded's stage label for this job; its environment carries it (Settings.guarded_stage).
GUARDED_STAGE = "member_masks"
_BAR_SQL = (
    "SELECT symbol, timestamp FROM market_data_ohlcv_tradeable "
    "WHERE timeframe = '1d' AND symbol = ANY($1) AND timestamp >= $2 AND timestamp < $3"
)


class MaskExtractionRefused(RuntimeError):
    """A grid, column or row set the extractor will not turn into a mask."""


def require_heavy_slot(guarded_stage: str, expected: str) -> None:
    """Refuse the database reads unless a guarded launcher (host_gate, then run_guarded with the
    stage label `expected`) started this job; heavy_jobs.txt keeps other heavy jobs out."""
    if guarded_stage != expected:
        raise SystemExit(
            f"a heavy read: start it under host_gate and run_guarded with GUARDED_STAGE={expected} "
            f"(got {guarded_stage!r}); scripts/ops/heavy_jobs.txt lists it"
        )


def _ns(value: Any) -> np.datetime64:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise MaskExtractionRefused(f"naive timestamp {value!r}")
        return np.datetime64(value.astimezone(UTC).replace(tzinfo=None), "ns")
    return np.datetime64(value, "ns")


def place(
    rows: Sequence[Sequence[Any]], sessions: np.ndarray, symbols: Sequence[str]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(grid rows, grid cols) of the rows shaped (symbol, ts, ...), each landing exactly on a grid
    slot. A duplicate slot raises; so does any row off the grid (an unknown symbol or a stamp that
    is not a session), with the count, because the read covers only the grid's span and symbols."""
    if not len(rows):
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty
    stamps = np.asarray(sessions, dtype="datetime64[ns]")
    ts = np.array([_ns(r[1]) for r in rows], dtype="datetime64[ns]")
    pos = np.clip(np.searchsorted(stamps, ts), 0, max(len(stamps) - 1, 0))
    ts_ok = (stamps[pos] == ts) if len(stamps) else np.zeros(len(ts), dtype=bool)
    col_of = {s: j for j, s in enumerate(symbols)}
    col = np.fromiter((col_of.get(str(r[0]), -1) for r in rows), dtype=np.int64, count=len(rows))
    ok = ts_ok & (col >= 0)
    off_grid = int((~ok).sum())
    if off_grid:
        raise MaskExtractionRefused(f"{off_grid} read rows land on no grid slot")
    flat = pos * len(symbols) + col
    if len(np.unique(flat)) != len(flat):
        raise MaskExtractionRefused("duplicate (timestamp, symbol) rows in the read")
    return pos.astype(np.int64), col


def presence_mask(
    rows: Sequence[Sequence[Any]], sessions: np.ndarray, symbols: Sequence[str]
) -> np.ndarray:
    """bool [n, m]: the slots that received a row. Rows carry (symbol, timestamp) only: a bar's
    existence, or a member value's presence and finiteness as `_FEATURE_SQL` decided it."""
    out = np.zeros((len(sessions), len(symbols)), dtype=bool)
    grid_rows, grid_cols = place(rows, sessions, symbols)
    out[grid_rows, grid_cols] = True
    return out


def target_presence(bar_present: np.ndarray, horizon: int, coverage_floor: int) -> np.ndarray:
    """bool [n, m]: a target exists at (t, i) when bars exist at t+1 and t+h+1, the entry and exit
    opens of the executable target; a session with fewer than `coverage_floor` such names has no
    target at all (the coverage rule). The last h+1 sessions have none. An upper bound on the
    run's target availability (`TARGET_MASK_NOTE`): open finiteness and S0's label_inputs and
    quarantine exclusions are not applied."""
    if horizon < 1 or coverage_floor < 0:
        raise MaskExtractionRefused(f"horizon {horizon} and coverage {coverage_floor} are invalid")
    n = bar_present.shape[0]
    out = np.zeros_like(bar_present, dtype=bool)
    if n > horizon + 1:
        out[: n - horizon - 1] = bar_present[1 : n - horizon] & bar_present[horizon + 1 :]
    out[out.sum(axis=1) < coverage_floor] = False
    return out


def pack(mask: np.ndarray) -> bytes:
    """Row-major bit-packed bytes of a bool [n, m] mask (`np.packbits`, big-endian bit order)."""
    if mask.dtype != bool or mask.ndim != 2:
        raise MaskExtractionRefused(f"a mask is bool [n, m], got {mask.dtype} {mask.shape}")
    return np.packbits(mask, axis=None).tobytes()


def unpack(blob: bytes, shape: tuple[int, int]) -> np.ndarray:
    """The inverse of `pack` for a known shape."""
    bits = np.unpackbits(np.frombuffer(blob, dtype=np.uint8), count=shape[0] * shape[1])
    return bits.astype(bool).reshape(shape)


def grid_hash(sessions: np.ndarray, symbols: Sequence[str]) -> str:
    h = hashlib.sha256()
    h.update(np.asarray(sessions, dtype="datetime64[ns]").astype(np.int64).tobytes())
    h.update("\n".join(symbols).encode())
    return h.hexdigest()


def member_columns(member_set: dict[str, Any]) -> tuple[str, ...]:
    """The member-set file's columns, each checked as a plain identifier before it is quoted."""
    cols = tuple(member_set.get("columns") or ())
    if not cols:
        raise MaskExtractionRefused("the member-set file names no columns: rerun the resolver")
    bad = [c for c in cols if not _COLUMN_RE.match(c)]
    if bad:
        raise MaskExtractionRefused(f"member columns that are not identifiers: {bad[:5]}")
    return cols


def write_masks(
    out: Path,
    masks: dict[str, np.ndarray],
    *,
    sessions: np.ndarray,
    symbols: Sequence[str],
    member_set_sha256: str,
    commit: str,
    horizon: int,
    coverage_floor: int,
) -> dict[str, Any]:
    """Write each mask as `<name>.bits` and the manifest; returns the manifest."""
    out.mkdir(parents=True, exist_ok=True)
    shape = (len(sessions), len(symbols))
    files = {}
    for name in sorted(masks):
        if masks[name].shape != shape:
            raise MaskExtractionRefused(f"{name} has shape {masks[name].shape}, grid {shape}")
        blob = pack(masks[name])
        if not np.array_equal(unpack(blob, shape), masks[name]):
            raise MaskExtractionRefused(f"{name} does not round-trip through pack and unpack")
        (out / f"{name}{MASK_SUFFIX}").write_bytes(blob)
        files[name] = hashlib.sha256(blob).hexdigest()
    manifest = {
        "commit": commit,
        "coverage_floor": coverage_floor,
        "files": files,
        "grid_sha256": grid_hash(sessions, symbols),
        "horizon": horizon,
        "member_set_sha256": member_set_sha256,
        "shape": list(shape),
        "target_mask": TARGET_MASK_NOTE,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


async def _chunked(
    conn: Any, sql: str, symbols: Sequence[str], start: datetime, end: datetime, chunk: int
) -> list[Any]:
    rows: list[Any] = []
    for k in range(0, len(symbols), chunk):
        rows.extend(await conn.fetch(sql, list(symbols[k : k + chunk]), start, end))
    return rows


async def extract(args: argparse.Namespace) -> dict[str, Any]:
    from src.config.config_service import ConfigService
    from src.config.settings import Settings
    from src.core.database_manager import connect_with_codecs

    require_heavy_slot(Settings().guarded_stage, GUARDED_STAGE)
    member_set_raw = Path(args.member_set).read_bytes()
    columns = member_columns(json.loads(member_set_raw))
    grid = np.load(args.grid, allow_pickle=False)
    sessions = np.asarray(grid["sessions"], dtype="datetime64[ns]")
    symbols = [str(s) for s in grid["symbols"]]
    if list(symbols) != sorted(set(symbols)) or np.any(np.diff(sessions.astype(np.int64)) <= 0):
        raise MaskExtractionRefused("the grid's symbols and sessions must be sorted and unique")
    start = sessions[0].astype("datetime64[us]").item().replace(tzinfo=UTC)
    end = (sessions[-1] + np.timedelta64(1, "ns")).astype("datetime64[us]").item()
    end = end.replace(tzinfo=UTC)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    chunk = int(await ConfigService(dsn).get(_CHUNK_KEY, default=500))
    conn = await connect_with_codecs(dsn)
    try:
        bars = await _chunked(conn, _BAR_SQL, symbols, start, end, chunk)
        masks = {
            TARGET_NAME: target_presence(
                presence_mask(bars, sessions, symbols), args.horizon, args.coverage_floor
            )
        }
        for column in columns:
            rows = await _chunked(
                conn, _FEATURE_SQL.format(column=column), symbols, start, end, chunk
            )
            masks[column] = presence_mask(rows, sessions, symbols)
    finally:
        await conn.close()
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    return write_masks(
        Path(args.out),
        masks,
        sessions=sessions,
        symbols=symbols,
        member_set_sha256=hashlib.sha256(member_set_raw).hexdigest(),
        commit=commit,
        horizon=args.horizon,
        coverage_floor=args.coverage_floor,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--member-set", required=True)
    parser.add_argument("--grid", required=True, help=".npz with sessions and symbols (S0 grid)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--horizon", type=int, required=True)
    parser.add_argument("--coverage-floor", type=int, required=True)
    args = parser.parse_args(argv)
    manifest = asyncio.run(extract(args))
    print(json.dumps({"files": len(manifest["files"]), "shape": manifest["shape"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
