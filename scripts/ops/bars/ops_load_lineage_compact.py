"""Todo 733 backfill: move the Massive loads' file lists from ohlcv_load.detail to ohlcv_load_file.

Each batch runs in its own transaction through `compact_load_lineage` (the ingress contract, the
sole ohlcv_load writer): the rows are rewritten, read back through the join and checked to
reconstruct their old detail byte for byte before the commit; a mismatch raises and the batch
rolls back.

The proof log (JSON lines, each fsynced) opens with a header holding one cutoff for every run of
the backfill: the first run's start, or the first load the new writer stored compact if that is
earlier (a row compacted at write time is not the backfill's and never enters a batch's proof).
Before each batch's commit a `planned` line records its first and last load_id, the number n of
rows it compacts and the sha256 of their old details in load_id order (compact_detail is pure, so
all of it is known before the write); after the commit a `committed` line follows. A resume reads
the cutoff from the header and starts after the last committed range, or after a planned range
whose rows are found compacted (a commit whose `committed` line was lost); a planned range found
not compacted gets a `rolled_back` line. `--verify` re-derives every planned digest from the
compact rows and the join, then checks that the compacted rows it covered are all of them.

A heavy job: it rewrites about 7.3M rows (about 18.6 GB of TOAST). Run it in a quiet window under
the host gate, never while a tier load or a corpus run is live. The dead space is reusable after
the next VACUUM; returning it to the disk needs a rewrite (VACUUM FULL) in a later quiet window.

    .venv/bin/python -m scripts.ops.bars.ops_load_lineage_compact                # count only
    .venv/bin/python -m scripts.ops.bars.ops_load_lineage_compact --apply [--batch-rows 5000]
    .venv/bin/python -m scripts.ops.bars.ops_load_lineage_compact --verify
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any

import psycopg

from services.ohlcv_ingress_contract import (
    compact_detail,
    compact_load_lineage,
    reconstruct_detail,
)
from src.config.settings import get_settings
from src.core.service_utils import format_iso_ts

CALLERS = ("massive-1d-load", "massive-5m-load")
DEFAULT_LOG = Path("logs/ops_load_lineage_compact.jsonl")

_CANDIDATES_SQL = (
    "SELECT load_id, detail FROM ohlcv_load WHERE load_id > %s AND caller = ANY(%s) "
    "AND lineage_file_ids IS NULL AND loaded_at < %s AND detail LIKE 'lineage: {%%' "
    "ORDER BY load_id LIMIT %s"
)
_COUNT_SQL = (
    "SELECT count(*) FROM ohlcv_load WHERE caller = ANY(%s) AND lineage_file_ids IS NULL "
    "AND detail LIKE 'lineage: {%%\"files\": [%%'"
)
# the earliest load the writer stored compact: before the first run, only the new writer has
_FIRST_COMPACT_SQL = (
    "SELECT min(loaded_at) FROM ohlcv_load WHERE caller = ANY(%s) AND lineage_file_ids IS NOT NULL"
)
_COMPACTED_COUNT_SQL = (
    "SELECT count(*) FROM ohlcv_load WHERE caller = ANY(%s) AND lineage_file_ids IS NOT NULL "
    "AND loaded_at < %s"
)
_RANGE_COUNT_SQL = _COMPACTED_COUNT_SQL + " AND load_id BETWEEN %s AND %s"
_VERIFY_SQL = (
    "SELECT l.load_id, l.detail, array_agg(ARRAY[f.file_date, f.etag, f.sha256, f.last_modified] "
    "ORDER BY u.ord) FROM ohlcv_load l CROSS JOIN LATERAL unnest(l.lineage_file_ids) "
    "WITH ORDINALITY AS u(id, ord) JOIN ohlcv_load_file f ON f.file_id = u.id "
    "WHERE l.load_id BETWEEN %s AND %s AND l.caller = ANY(%s) AND l.loaded_at < %s "
    "GROUP BY l.load_id, l.detail ORDER BY l.load_id"
)
_NIL = "00000000-0000-0000-0000-000000000000"


def digest(details: Sequence[str]) -> str:
    """sha256 over the details in order, each length-prefixed so no two lists collide."""
    h = hashlib.sha256()
    for d in details:
        b = d.encode()
        h.update(len(b).to_bytes(8, "big") + b)
    return h.hexdigest()


def _write(out: IO[str], line: dict[str, Any]) -> None:
    out.write(json.dumps(line) + "\n")
    out.flush()
    os.fsync(out.fileno())


def _read_log(log: Path) -> tuple[datetime | None, list[dict[str, Any]]]:
    """The header's cutoff (None for a new log) and the lines after it."""
    lines = (
        [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
    )
    if not lines:
        return None, []
    if lines[0].get("kind") != "header":
        raise SystemExit(f"{log}: no header line; not a proof log of this tool")
    return datetime.fromisoformat(lines[0]["cutoff"]), lines[1:]


def _query(conn: Any, sql: str, params: tuple) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _range_count(conn: Any, cutoff: datetime, line: dict[str, Any]) -> int:
    params = (list(CALLERS), cutoff, line["first"], line["last"])
    return int(_query(conn, _RANGE_COUNT_SQL, params)[0][0])


def _resume_after(conn: Any, cutoff: datetime, lines: list[dict[str, Any]], out: IO[str]) -> str:
    """The keyset start: after the last committed range, or a planned range found compacted.
    Only a run's last planned line can lack its `committed` line; one found not compacted is
    marked rolled back. NIL only when nothing was ever committed: kept-whole rows stay NULL, so a
    start before a committed range would span compacted rows."""
    after, pending = _NIL, None
    for line in lines:
        if line["kind"] == "planned":
            if pending is not None:  # resolved as committed by an earlier resume
                after = pending["last"]
            pending = line
        elif line["kind"] == "committed":
            after, pending = line["last"], None
        elif line["kind"] == "rolled_back":
            pending = None
    if pending is not None:
        if _range_count(conn, cutoff, pending):
            after = pending["last"]
        else:
            _write(out, {"kind": "rolled_back", "first": pending["first"], "last": pending["last"]})
    return after


def batches(
    conn: Any, cutoff: datetime, size: int, after: str = _NIL
) -> Iterator[list[tuple[Any, str]]]:
    """Keyset pages of candidate rows loaded before the cutoff (a load written later is already
    compact, and is never in a planned range's proof)."""
    while True:
        rows = _query(conn, _CANDIDATES_SQL, (after, list(CALLERS), cutoff, size))
        if not rows:
            return
        yield rows
        after = rows[-1][0]


def apply(conn: Any, log: Path, size: int) -> int:
    cutoff, lines = _read_log(log)
    total = kept = 0
    with log.open("a") as out:
        if cutoff is None:
            now = datetime.now(UTC)
            first_compact = _query(conn, _FIRST_COMPACT_SQL, (list(CALLERS),))[0][0]
            cutoff = now if first_compact is None else min(now, first_compact.astimezone(UTC))
            _write(out, {"kind": "header", "cutoff": format_iso_ts(cutoff)})
        after = _resume_after(conn, cutoff, lines, out)
        for rows in batches(conn, cutoff, size, after):
            old = [detail for _, detail in rows if compact_detail(detail) is not None]
            span = {"first": str(rows[0][0]), "last": str(rows[-1][0])}
            with conn.transaction(), conn.cursor() as cur:
                _write(out, {"kind": "planned", **span, "n": len(old), "sha256": digest(old)})
                compacted, k = compact_load_lineage(cur, rows)
                if compacted != len(old):
                    raise RuntimeError(f"batch {span}: compacted {compacted}, planned {len(old)}")
            _write(out, {"kind": "committed", **span})
            total += compacted
            kept += k
    print(f"compacted {total} rows, kept {kept} (no files, or not reconstructible); log {log}")
    return 0


def verify(conn: Any, log: Path) -> int:
    """Every planned range's compact rows reconstruct to its n old details and digest; a planned
    range with no rows and no `committed` line rolled back. Then the verified n sum to every
    compacted row loaded before the cutoff, so a commit missing from the log is caught."""
    cutoff, lines = _read_log(log)
    if cutoff is None:
        print(f"{log}: empty proof log", file=sys.stderr)
        return 1
    bad = covered = n_planned = n_rolled_back = 0
    for i, line in enumerate(lines):
        if line["kind"] != "planned":
            continue
        n_planned += 1
        # a planned line's outcome is the line after it: committed, rolled_back, or none
        outcome = lines[i + 1]["kind"] if i + 1 < len(lines) else None
        span = (line["first"], line["last"])
        if outcome == "rolled_back":
            n_rolled_back += 1
            continue
        found = _query(conn, _VERIFY_SQL, (*span, list(CALLERS), cutoff))
        if not found and line["n"] and outcome != "committed":
            n_rolled_back += 1
            continue
        details = [reconstruct_detail(d, f) for _, d, f in found]
        if len(details) != line["n"] or digest(details) != line["sha256"]:
            bad += 1
            print(f"MISMATCH batch {span[0]}..{span[1]}", file=sys.stderr)
            continue
        covered += line["n"]
    total = int(_query(conn, _COMPACTED_COUNT_SQL, (list(CALLERS), cutoff))[0][0])
    if total != covered:
        bad += 1
        print(f"COVERAGE {total} compacted rows, {covered} proved by the log", file=sys.stderr)
    print(
        f"verified {n_planned} batches ({n_rolled_back} rolled back), {covered} of {total} "
        f"compacted rows proved, {bad} mismatched"
    )
    return 1 if bad else 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify", action="store_true")
    ap.add_argument("--batch-rows", type=int, default=5000)
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    args = ap.parse_args(argv)
    with psycopg.connect(get_settings().database_url) as conn:
        if args.verify:
            return verify(conn, args.log)
        if args.apply:
            return apply(conn, args.log, args.batch_rows)
        with conn.cursor() as cur:
            cur.execute(_COUNT_SQL, (list(CALLERS),))
            print(f"{cur.fetchone()[0]} rows to compact (count only; --apply to write)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
