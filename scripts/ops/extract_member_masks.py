"""Presence-only availability masks for the combined-feature power study (todo 442 plan 2, T17).

For each member column of the member-set file this writes a bit-packed mask `[n, m]` on the run's
grid (sessions x symbols) equal, bit for bit, to S0's availability of that column: a stored value
present and finite, AND past S0's warmup, AND a point-in-time member (finding B2 of the group B
review; a test pins the equality against `snapshot._feature_rows_to_grid` and
`membership.member_mask`). The finite test runs in SQL (`_FEATURE_SQL`): the read returns
(symbol, bar_ts) of the qualifying rows and never a value, so no feature value reaches Python.
The warmup is S0's own `feature_inputs.warmup_mask`, counted from each symbol's first stored row
(`_ROWS_SQL`: row presence, a NULL value included, as `present_mask` counts) over the column's
memory; the membership mask and the memories come with the grid (`build_s0_grid.py` computes them
with S0's functions and pins the membership vintage, copied into this manifest). The target
mask comes from tradeable-bar presence alone: a cell (t, i) has a target when name i has a
tradeable 1d bar at sessions t+1 and t+h+1 (the entry and exit opens of `panel.forward_returns`)
and is a member at t (`runner.compute_residuals` masks the target by membership), and S1 has
loadings for it (below); a session whose count of such names is below the coverage floor has none.
A second mask, `resid_bar`, is the availability of S1's residual bar return (what R1's vol is
taken over). S1 availability comes from the same bar presence (`s1_presence`): a name's prices are
NaN to S1 before its first membership, and a residual exists only once a refit has seen
`S1_MIN_SESSIONS` present rows in its window. Both masks are upper bounds on the run's
availability (manifest fields `target_mask`, `resid_bar_mask`). No price is read, no return,
target value, IC or correlation is computed, and nothing is imported from `panel`, `factors` or
`src.intelligence.statistics` (a test asserts it), so S1's window numbers are restated here and a
test pins them to `factors.VINTAGE_1`. Reading these masks is not a look (lead ruling 2026-12-07,
plan section 1; R4, R12).

The masks are S0's availability, not S2's: the member input's `max_age_rows` carry (one row,
`align.align_index`) and the centred rank's row coverage floor act after S0 and are not applied.

Output, under `--out` (the scratch store volume): `<column>.bits` per member, `target.bits`,
`resid_bar.bits` and `manifest.json` with the grid shape, the grid and member-set hashes, the extractor's commit, each
file's SHA-256 (which T18's record cites), each column's warmup memory and the grid's `s0` block
(the membership vintage). The grid (`--grid`, written by `build_s0_grid.py`: `sessions` as
datetime64[ns] UTC, `symbols`, `member` and `s0`) is the run's S0 grid, so the masks align with
the panel. A read row that lands on no grid slot refuses the run, never silently left out of a
mask.

The extractor streams (lead ruling 2026-12-07): each read is placed one symbol chunk at a time and
each mask is written and released as soon as it is complete. Resident at once: the membership
mask, the bar presence (until the two S1 masks are written), the stored-row presence, one warmup keep mask (columns are taken in order of memory, so it
is rebuilt only when the memory changes, with `warmup_mask`'s float32 working planes while it is),
one chunk's rows and one column mask. The manifest is written last, after any stale one is
removed: a run refused part way leaves mask files and no manifest.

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

from src.intelligence.research import feature_inputs

MASK_SUFFIX = ".bits"
TARGET_NAME = "target"
RESID_BAR_NAME = "resid_bar"
# S1's fit window, refit step and row floor on a 1d panel: `factors.VINTAGE_1`, pinned by a test.
S1_WINDOW_SESSIONS = 252
S1_REFIT_SESSIONS = 21
S1_MIN_SESSIONS = 126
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
# The batched member read: one scan answers up to `BATCH_MAX` columns. Each column's finite test
# is the `_FEATURE_SQL` predicate; the read returns (symbol, bar_ts, bits) for the rows where any
# column is finite, bit j of `bits` being column j's test (the same SQL, so the masks are the
# per-column reads' masks bit for bit). No value leaves the database.
_FINITE_SQL = (
    '("{column}" IS NOT NULL '
    "AND \"{column}\"::float8 NOT IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8))"
)
_BATCH_SQL = (
    "SELECT symbol, bar_ts, ({bits})::int8 AS bits FROM feature_vectors "
    "WHERE tf = '1d' AND symbol = ANY($1) AND bar_ts >= $2 AND bar_ts < $3 AND ({any})"
)
BATCH_MAX = 62  # bits in an int8 that stay positive
DEFAULT_BATCH_COLUMNS = 16
# Stored-row presence, the rows S0's `present_mask` counts its warmup over: S0's feature read
# (`feature_inputs.feature_select_sql`) has no value predicate, so a row whose value is NULL counts.
_ROWS_SQL = (
    "SELECT symbol, bar_ts FROM feature_vectors "
    "WHERE tf = '1d' AND symbol = ANY($1) AND bar_ts >= $2 AND bar_ts < $3"
)
# The upper-bound disclosures, written into the manifest (review nit d; driver review B).
_S1_NOT_APPLIED = (
    "not applied: price finiteness, S0's label_inputs and quarantine exclusions, the total_return "
    "panel's uncovered sessions and segment splits, and a name's group factor having no other "
    "finite member"
)
TARGET_MASK_NOTE = (
    "upper bound: tradeable 1d bar presence at the entry session, point-in-time membership "
    "at the decision session, S1 forward-target warm-up from presence and the coverage floor; "
    + _S1_NOT_APPLIED
)
RESID_BAR_MASK_NOTE = (
    "upper bound: tradeable 1d bar presence at t and t-1 from first membership on and S1 "
    "bar-return warm-up from presence; " + _S1_NOT_APPLIED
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


def _locate(
    rows: Sequence[Sequence[Any]], sessions: np.ndarray, symbols: Sequence[str]
) -> tuple[np.ndarray, np.ndarray, int]:
    """(grid rows, grid cols, off-grid count) of rows shaped (symbol, ts, ...): a row carries a
    bar's existence, or a member value's presence and finiteness as `_FEATURE_SQL` decided it, and
    no value is read. The slots of off-grid rows (an unknown symbol or a stamp that is not a
    session) are meaningless."""
    stamps = np.asarray(sessions, dtype="datetime64[ns]")
    ts = np.array([_ns(r[1]) for r in rows], dtype="datetime64[ns]")
    pos = np.clip(np.searchsorted(stamps, ts), 0, max(len(stamps) - 1, 0))
    ts_ok = (stamps[pos] == ts) if len(stamps) else np.zeros(len(ts), dtype=bool)
    col_of = {s: j for j, s in enumerate(symbols)}
    col = np.fromiter((col_of.get(str(r[0]), -1) for r in rows), dtype=np.int64, count=len(rows))
    return pos.astype(np.int64), col, int((~(ts_ok & (col >= 0))).sum())


def s1_presence(
    present: np.ndarray,
    lag: int,
    *,
    window: int = S1_WINDOW_SESSIONS,
    refit: int = S1_REFIT_SESSIONS,
    min_rows: int = S1_MIN_SESSIONS,
) -> np.ndarray:
    """bool [n, m]: the cells `factors.residual_returns` leaves finite for a 1d return panel whose
    finite cells are `present`; `lag` is 0 for bar returns and the target span for forward returns. A
    row counts for a name only when another name is present (the leave-one-out market). At each
    refit row p a name has loadings when `min_rows` rows count in [p-lag-window+1, p-lag]; they
    hold to the next refit, and rows before the first refit have none."""
    usable = present & (present.sum(axis=1) >= 2)[:, None]
    out = np.zeros_like(present, dtype=bool)
    for p in range(window - 1 + lag, len(present), refit):
        fit = usable[p - lag - window + 1 : p - lag + 1].sum(axis=0) >= min_rows
        out[p : p + refit] = usable[p : p + refit] & fit
    return out


def s1_masks(
    bar_present: np.ndarray,
    horizon: int,
    exit_wait: int,
    *,
    member: np.ndarray,
    window: int = S1_WINDOW_SESSIONS,
    refit: int = S1_REFIT_SESSIONS,
    min_rows: int = S1_MIN_SESSIONS,
) -> tuple[np.ndarray, np.ndarray]:
    """(residual bar, residual forward target) availability, bool [n, m], from bar presence. S1
    sees a name's prices from its first membership session on (`runner._s1_input`), so a bar
    return at t needs bars at t and t-1, and a forward return an entry bar at t+1 on a seen
    session: a missing exit takes a later or earlier price (research/window_target)."""
    held = bar_present & np.maximum.accumulate(member, axis=0)
    n = len(held)
    bar_return = np.zeros_like(held)
    bar_return[1:] = held[1:] & held[:-1]
    forward = np.zeros_like(held)
    span = 1 + horizon + exit_wait  # window_target.target_span, restated (module doc)
    if n > span:
        forward[: n - span] = held[1 : n - span + 1]
    shape = {"window": window, "refit": refit, "min_rows": min_rows}
    return s1_presence(bar_return, 0, **shape), s1_presence(forward, span, **shape)


def target_presence(
    bar_present: np.ndarray,
    horizon: int,
    exit_wait: int,
    coverage_floor: int,
    *,
    member: np.ndarray,
    fitted: np.ndarray | None = None,
) -> np.ndarray:
    """bool [n, m]: a target exists at (t, i) when a bar exists at t+1, the entry session of the
    window target (its exit always resolves, research/window_target), and i is a member at t (`compute_residuals` masks the target
    by `member`) and `fitted` (S1's forward availability, `s1_masks`) allows it; a session with
    fewer than `coverage_floor` such names has no target at all (the coverage rule). The last
    1 + h + wait sessions have none. An upper bound on the run's target availability (`TARGET_MASK_NOTE`).
    """
    if horizon < 1 or exit_wait < 0 or coverage_floor < 0:
        raise MaskExtractionRefused(
            f"horizon {horizon}, exit wait {exit_wait} and coverage {coverage_floor} are invalid"
        )
    if member.shape != bar_present.shape:
        raise MaskExtractionRefused(f"member {member.shape} and bars {bar_present.shape} differ")
    n = bar_present.shape[0]
    out = np.zeros_like(bar_present, dtype=bool)
    span = 1 + horizon + exit_wait  # window_target.target_span, restated (module doc)
    if n > span:
        out[: n - span] = bar_present[1 : n - span + 1]
    out &= member
    if fitted is not None:  # before the floor, which counts only names that keep a target
        out &= fitted
    out[out.sum(axis=1) < coverage_floor] = False
    return out


def warmup_keep(rows_present: np.ndarray, memory_bars: int) -> np.ndarray:
    """bool [n, m]: the cells S0's warmup leaves unmasked for a column of `memory_bars` memory.
    S0's own `feature_inputs.warmup_mask` runs on a placeholder plane of ones (no value is read),
    counting each symbol's first `memory_bars` stored rows (`rows_present`) as S0 does."""
    masked, _counts = feature_inputs.warmup_mask(
        np.ones(rows_present.shape, dtype=np.float32), memory_bars, present=rows_present
    )
    return np.isfinite(masked)


def load_grid(path: str | Path) -> tuple[np.ndarray, list[str], np.ndarray, dict[str, Any]]:
    """(sessions, symbols, member, s0) of a grid file `build_s0_grid.py` wrote; refuses a grid
    without S0's membership mask and memories (B2), or an unsorted one."""
    grid = np.load(path, allow_pickle=False)
    missing = [k for k in ("sessions", "symbols", "member", "s0") if k not in grid.files]
    if missing:
        raise MaskExtractionRefused(f"the grid file lacks {missing}: rebuild it with build_s0_grid")
    sessions = np.asarray(grid["sessions"], dtype="datetime64[ns]")
    symbols = [str(s) for s in grid["symbols"]]
    if list(symbols) != sorted(set(symbols)) or np.any(np.diff(sessions.astype(np.int64)) <= 0):
        raise MaskExtractionRefused("the grid's symbols and sessions must be sorted and unique")
    member = np.asarray(grid["member"])
    if member.dtype != bool or member.shape != (len(sessions), len(symbols)):
        raise MaskExtractionRefused(f"the grid's member mask is {member.dtype} {member.shape}")
    return sessions, symbols, member, json.loads(str(grid["s0"]))


def column_memory(s0: dict[str, Any], columns: Sequence[str]) -> dict[str, int]:
    """Each member column's warmup memory from the grid's `s0` block; refuses a column the grid
    was not built for (a grid from another member set)."""
    memory = s0.get("memory_bars") or {}
    absent = [c for c in columns if c not in memory]
    if absent:
        raise MaskExtractionRefused(f"the grid has no warmup memory for {absent[:5]}")
    return {c: int(memory[c]) for c in columns}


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
    for reserved in (TARGET_NAME, RESID_BAR_NAME):  # its mask file would overwrite that mask's
        if reserved in cols:
            raise MaskExtractionRefused(f"a member column named {reserved!r}")
    return cols


def write_mask(out: Path, name: str, mask: np.ndarray, shape: tuple[int, int]) -> str:
    """Write one mask as `<name>.bits` after its shape and pack round-trip checks; returns the
    file's SHA-256 for the manifest."""
    if mask.shape != shape:
        raise MaskExtractionRefused(f"{name} has shape {mask.shape}, grid {shape}")
    blob = pack(mask)
    if not np.array_equal(unpack(blob, shape), mask):
        raise MaskExtractionRefused(f"{name} does not round-trip through pack and unpack")
    (out / f"{name}{MASK_SUFFIX}").write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def write_manifest(
    out: Path,
    files: dict[str, str],
    *,
    sessions: np.ndarray,
    symbols: Sequence[str],
    member_set_sha256: str,
    commit: str,
    horizon: int,
    exit_wait: int,
    coverage_floor: int,
    memory_bars: dict[str, int],
    s0: dict[str, Any],
) -> dict[str, Any]:
    """Write `manifest.json` last: it is the run's completion mark, naming each file's SHA-256,
    each column's warmup memory and the grid's `s0` block (the membership vintage)."""
    manifest = {
        "commit": commit,
        "coverage_floor": coverage_floor,
        "files": {name: files[name] for name in sorted(files)},
        "grid_sha256": grid_hash(sessions, symbols),
        "horizon": horizon,
        "exit_wait_sessions": exit_wait,
        "member_set_sha256": member_set_sha256,
        "memory_bars": {c: memory_bars[c] for c in sorted(memory_bars)},
        "s0": s0,
        "shape": [len(sessions), len(symbols)],
        "target_mask": TARGET_MASK_NOTE,
        "resid_bar_mask": RESID_BAR_MASK_NOTE,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


async def _chunked(
    conn: Any, sql: str, symbols: Sequence[str], start: datetime, end: datetime, chunk: int
) -> list[Any]:
    """Every row of a read, fetched one symbol chunk at a time (the S0 grid producer's read)."""
    rows: list[Any] = []
    for k in range(0, len(symbols), chunk):
        rows.extend(await conn.fetch(sql, list(symbols[k : k + chunk]), start, end))
    return rows


async def _read_presence(
    conn: Any,
    sql: str,
    sessions: np.ndarray,
    symbols: Sequence[str],
    start: datetime,
    end: datetime,
    chunk: int,
) -> np.ndarray:
    """bool [n, m] presence of one read, placed one symbol chunk at a time: a chunk's rows are
    released once placed, so no column's whole row list is ever held. Chunks are disjoint symbol
    sets, so a slot set twice is a duplicate within one chunk (`place` refuses it); off-grid rows
    are counted over the whole read and refuse it at the end with the total."""
    out = np.zeros((len(sessions), len(symbols)), dtype=bool)
    off_grid = 0
    for k in range(0, len(symbols), chunk):
        rows = await conn.fetch(sql, list(symbols[k : k + chunk]), start, end)
        if not len(rows):
            continue
        pos, col, off = _locate(rows, sessions, symbols)
        del rows
        if off:
            off_grid += off
            continue
        flat = pos * len(symbols) + col
        if len(np.unique(flat)) != len(flat) or out[pos, col].any():
            raise MaskExtractionRefused("duplicate (timestamp, symbol) rows in the read")
        out[pos, col] = True
    if off_grid:
        raise MaskExtractionRefused(f"{off_grid} read rows land on no grid slot")
    return out


def batch_sql(columns: Sequence[str]) -> str:
    """The batched member read for `columns` (each already checked by `member_columns`)."""
    if not 1 <= len(columns) <= BATCH_MAX:
        raise MaskExtractionRefused(f"a batch holds 1 to {BATCH_MAX} columns, got {len(columns)}")
    tests = [_FINITE_SQL.format(column=c) for c in columns]
    bits = " | ".join(f"(CASE WHEN {t} THEN {1 << j} ELSE 0 END)" for j, t in enumerate(tests))
    return _BATCH_SQL.format(bits=bits, any=" OR ".join(tests))


async def _read_presence_batch(
    conn: Any,
    columns: Sequence[str],
    sessions: np.ndarray,
    symbols: Sequence[str],
    start: datetime,
    end: datetime,
    chunk: int,
) -> list[np.ndarray]:
    """bool [n, m] presence for each of `columns`, one scan and one placement per symbol chunk;
    the refusals (off-grid rows over the whole read, a duplicate slot within a chunk) are
    `_read_presence`'s."""
    sql = batch_sql(columns)
    outs = [np.zeros((len(sessions), len(symbols)), dtype=bool) for _ in columns]
    off_grid = 0
    for k in range(0, len(symbols), chunk):
        rows = await conn.fetch(sql, list(symbols[k : k + chunk]), start, end)
        if not len(rows):
            continue
        pos, col, off = _locate(rows, sessions, symbols)
        if off:
            off_grid += off
            continue
        bits = np.fromiter((r[2] for r in rows), dtype=np.int64, count=len(rows))
        del rows
        flat = pos * len(symbols) + col
        if len(np.unique(flat)) != len(flat):
            raise MaskExtractionRefused("duplicate (timestamp, symbol) rows in the read")
        for j, out in enumerate(outs):
            hit = ((bits >> j) & 1).astype(bool)
            if out[pos[hit], col[hit]].any():
                raise MaskExtractionRefused("duplicate (timestamp, symbol) rows in the read")
            out[pos[hit], col[hit]] = True
    if off_grid:
        raise MaskExtractionRefused(f"{off_grid} read rows land on no grid slot")
    return outs


def _write_or_verify(
    out: Path, name: str, mask: np.ndarray, shape: tuple[int, int], verify: bool
) -> str:
    """`write_mask`; with `verify`, an existing file is compared first and never replaced: it
    must hold the bytes this read produces, else the run refuses with the file untouched."""
    path = out / f"{name}{MASK_SUFFIX}"
    if verify and path.exists():
        if mask.shape != shape:
            raise MaskExtractionRefused(f"{name} has shape {mask.shape}, grid {shape}")
        blob = pack(mask)
        if path.read_bytes() != blob:
            raise MaskExtractionRefused(f"{name}: the existing file differs from this read")
        return hashlib.sha256(blob).hexdigest()
    return write_mask(out, name, mask, shape)


async def extract(args: argparse.Namespace) -> dict[str, Any]:
    from src.config.apr_read import read_apr_value_async
    from src.config.settings import Settings
    from src.core.database_manager import connect_with_codecs

    require_heavy_slot(Settings().guarded_stage, GUARDED_STAGE)
    member_set_raw = Path(args.member_set).read_bytes()
    columns = member_columns(json.loads(member_set_raw))
    sessions, symbols, member, s0 = load_grid(args.grid)
    memory = column_memory(s0, columns)
    start = sessions[0].astype("datetime64[us]").item().replace(tzinfo=UTC)
    end = (sessions[-1] + np.timedelta64(1, "ns")).astype("datetime64[us]").item()
    end = end.replace(tzinfo=UTC)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # a stale manifest would vouch for this run's half-written files: the new one is written last
    (out / "manifest.json").unlink(missing_ok=True)
    shape = (len(sessions), len(symbols))
    files: dict[str, str] = {}
    conn = await connect_with_codecs(dsn)
    try:  # each mask is written and released as soon as it is complete (module doc: residency)
        chunk = await read_apr_value_async(conn, _CHUNK_KEY, None)
        if not chunk or chunk < 1:
            raise ValueError(f"{_CHUNK_KEY} is not set")  # APR: no silent fallback
        bars = await _read_presence(conn, _BAR_SQL, sessions, symbols, start, end, chunk)
        resid_bar, fitted = s1_masks(bars, args.horizon, args.exit_wait, member=member)
        files[RESID_BAR_NAME] = _write_or_verify(
            out, RESID_BAR_NAME, resid_bar, shape, args.verify_existing
        )
        del resid_bar
        target = target_presence(
            bars,
            args.horizon,
            args.exit_wait,
            args.coverage_floor,
            member=member,
            fitted=fitted,
        )
        del bars, fitted
        files[TARGET_NAME] = _write_or_verify(out, TARGET_NAME, target, shape, args.verify_existing)
        del target
        rows = await _read_presence(conn, _ROWS_SQL, sessions, symbols, start, end, chunk)
        keep, keep_memory = np.zeros(0, dtype=bool), -1
        ordered = sorted(columns, key=memory.__getitem__)  # stable: one keep per memory
        size = args.batch_columns
        verify = args.verify_existing
        for b in range(0, len(ordered), size):
            batch = ordered[b : b + size]
            masks = await _read_presence_batch(conn, batch, sessions, symbols, start, end, chunk)
            for column, mask in zip(batch, masks, strict=True):
                if memory[column] != keep_memory:
                    keep, keep_memory = warmup_keep(rows, memory[column]), memory[column]
                if np.any(mask & ~rows):
                    raise MaskExtractionRefused(
                        f"{column} has finite rows the stored-row read did not return: the table "
                        "changed between reads"
                    )
                mask &= keep
                mask &= member
                files[column] = _write_or_verify(out, column, mask, shape, verify)
            del masks
    finally:
        await conn.close()
    return write_manifest(
        out,
        files,
        sessions=sessions,
        symbols=symbols,
        member_set_sha256=hashlib.sha256(member_set_raw).hexdigest(),
        commit=commit,
        horizon=args.horizon,
        exit_wait=args.exit_wait,
        coverage_floor=args.coverage_floor,
        memory_bars=memory,
        s0=s0,
    )


def _batch_width(text: str) -> int:
    width = int(text)
    if not 1 <= width <= BATCH_MAX:
        raise argparse.ArgumentTypeError(f"must be 1 to {BATCH_MAX}")
    return width


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--member-set", required=True)
    parser.add_argument("--grid", required=True, help="the S0 grid .npz build_s0_grid.py wrote")
    parser.add_argument("--out", required=True)
    parser.add_argument("--horizon", type=int, required=True)
    parser.add_argument("--exit-wait", type=int, required=True, help="the spec's target_window")
    parser.add_argument("--coverage-floor", type=int, required=True)
    parser.add_argument(
        "--batch-columns",
        type=_batch_width,
        default=DEFAULT_BATCH_COLUMNS,
        help="member columns answered by one scan of the feature table",
    )
    parser.add_argument(
        "--verify-existing",
        action="store_true",
        help="a file already in --out must hold the bytes this read produces, else refuse (never replaced); the old manifest is still removed first",
    )
    args = parser.parse_args(argv)
    manifest = asyncio.run(extract(args))
    print(json.dumps({"files": len(manifest["files"]), "shape": manifest["shape"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
