"""Todo 733 backfill: move the Massive loads' file lists from ohlcv_load.detail to ohlcv_load_file.

Each batch runs in its own transaction through `compact_load_lineage` (the ingress contract, the
sole ohlcv_load writer): the rows are rewritten, read back through the join and checked to
reconstruct their old detail byte for byte before the commit; a mismatch raises and the batch
rolls back. Every committed batch appends one JSON line to the proof log (first and last load_id,
counts, the sha256 of the old details in load_id order). `--verify` re-derives every logged
digest from the compact rows and the join, so the proof covers all rows after the fact.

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
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

from services.ohlcv_ingress_contract import compact_load_lineage, reconstruct_detail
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


def batches(conn: Any, started: datetime, size: int) -> Iterator[list[tuple[Any, str]]]:
    """Keyset pages of candidate rows written before the run started (a load written later is
    already compact, and is never in a logged range's proof)."""
    after = _NIL
    while True:
        with conn.cursor() as cur:
            cur.execute(_CANDIDATES_SQL, (after, list(CALLERS), started, size))
            rows = cur.fetchall()
        conn.commit()
        if not rows:
            return
        yield rows
        after = rows[-1][0]


def apply(conn: Any, log: Path, size: int) -> int:
    started = datetime.now(UTC)
    total = kept = 0
    with log.open("a") as out:
        for rows in batches(conn, started, size):
            with conn.transaction(), conn.cursor() as cur:
                compacted, k = compact_load_lineage(cur, rows)
            n_read, sha = _compacted_digest(conn, rows, started) if compacted else (0, None)
            line = {
                "started": format_iso_ts(started),
                "first": str(rows[0][0]),
                "last": str(rows[-1][0]),
                "rows": len(rows),
                "compacted": compacted,
                "kept": k,
                "n_read": n_read,
                "sha256": sha,
            }
            out.write(json.dumps(line) + "\n")
            out.flush()
            total += compacted
            kept += k
    print(f"compacted {total} rows, kept {kept} (no files, or not reconstructible); log {log}")
    return 0


def _compacted_digest(conn: Any, rows: list[tuple[Any, str]], started: datetime) -> tuple[int, str]:
    """The compact rows of this batch's load_id range (this batch's, and an interrupted earlier
    run's), read back after the commit and reconstructed; each of this batch's rows must equal its
    old detail. The count and digest pin the state for `--verify`."""
    old = dict(rows)
    with conn.cursor() as cur:
        cur.execute(_VERIFY_SQL, (rows[0][0], rows[-1][0], list(CALLERS), started))
        found = cur.fetchall()
    conn.commit()
    details = []
    for load_id, detail, files in found:
        rebuilt = reconstruct_detail(detail, files)
        if load_id in old and rebuilt != old[load_id]:
            raise RuntimeError(f"ohlcv_load {load_id}: committed row does not reconstruct")
        details.append(rebuilt)
    return len(details), digest(details)


def verify(conn: Any, log: Path) -> int:
    lines = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    bad = 0
    for line in lines:
        if not line["compacted"]:
            continue
        started = datetime.fromisoformat(line["started"].replace("Z", "+00:00"))
        with conn.cursor() as cur:
            cur.execute(_VERIFY_SQL, (line["first"], line["last"], list(CALLERS), started))
            details = [reconstruct_detail(d, f) for _, d, f in cur.fetchall()]
        conn.commit()
        if len(details) != line["n_read"] or digest(details) != line["sha256"]:
            bad += 1
            print(f"MISMATCH batch {line['first']}..{line['last']}", file=sys.stderr)
    print(f"verified {len(lines)} batches, {bad} mismatched")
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
