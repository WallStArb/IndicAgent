"""ShortInterestWriter: the one writer of `short_interest` and `short_interest_publication`.

Post-sweep queue family 1 (`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`), Lane B.
Oneshot batch. Reads two raw records from disk, never a vendor:

- FINRA's schedule pages (`data/finra/short_interest_schedule/`, captured by
  scripts/infrastructure/finra/finra_schedule_capture.py), each checked against its manifest
  sha256, parsed and resolved into the publication calendar in force;
- every Massive short interest capture (`data/massive/reference/short_interest/<capture>/`),
  each file checked against its capture manifest's sha256, streamed oldest capture first.

It builds the calendar's change rows and the record versions (src/intelligence/short_interest.py)
and appends what is not yet stored, in one transaction. The symbol is not stored: the view
`short_interest_current` resolves it through the Massive ticker spans on read.

Deterministic and append only. A second run recomputes everything and compares in the database:
a stored row whose recomputed twin differs in any column, or has none, raises (the files moved
under a stored row; a changed rule is a new migration, never an edit). The one tolerated drift is
conservative: a stored availability later than the recomputed one (a calendar entry confirmed by
a later capture, or a lowered buffer) is kept, since moving it earlier would rewrite what a past
read could see; one earlier than recomputed (FINRA moved a date later) raises. Only rows not yet stored are inserted. Before committing, the load proof: for the latest
capture, per file key, the file's record count equals the number of its (ticker, settlement date)
keys whose current stored version carries the file's values. Any mismatch raises and nothing is
written. A run without `--apply` does everything and rolls back (the rehearsal).

    .venv/bin/python -m services.short_interest_writer            # rehearsal
    .venv/bin/python -m services.short_interest_writer --apply

Run from the main checkout (the data directories are under it), or pass --finra-root and
--massive-root. Not to be applied before the lead rules (migration 660).
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import asyncpg

from services.batch_support.config import cfg
from services.batch_support.db import load_apr_dict_async
from src.config.settings import Settings
from src.core.agent.base_batch import BaseBatch
from src.core.service_utils import parse_iso_ts
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.short_interest import (
    CalendarEntry,
    MassiveCaptureRecord,
    ShortInterestRecord,
    ShortInterestVersionRecord,
    build_versions,
    effective_publication_date,
    parse_massive_page,
    parse_schedule,
    resolve_calendar,
)
from src.observability.otel import OTelInitError, init_otel_providers

_JOB = "short-interest-writer"
_RULE = "short-interest-v1"
_LOCK_KEY = 6540001  # advisory lock: one run at a time (the tables' one writer)
_REPO = Path(__file__).resolve().parents[1]
FINRA_ROOT = _REPO / "data" / "finra" / "short_interest_schedule"
MASSIVE_ROOT = _REPO / "data" / "massive" / "reference"
_ENDPOINT = "short_interest"
_BUFFER_KEY = "feature.short_interest.unconfirmed_buffer_sessions"

_CALENDAR_COLUMNS = (
    "settlement_date",
    "capture_id",
    "due_date",
    "publication_date",
    "source_sha256",
)
_COLUMNS = (
    "ticker",
    "settlement_date",
    "capture_id",
    "file_key",
    "short_interest",
    "avg_daily_volume",
    "days_to_cover",
    "publication_date",
    "available_at",
    "revised",
)
_STORED_CALENDAR_SQL = f"SELECT {', '.join(_CALENDAR_COLUMNS)} FROM short_interest_publication"
_TEMP_SQL = """
CREATE TEMP TABLE _si_computed (LIKE short_interest INCLUDING DEFAULTS) ON COMMIT DROP;
ALTER TABLE _si_computed DROP COLUMN recorded_at;
CREATE TEMP TABLE _si_latest (
    file_key text NOT NULL, ticker text NOT NULL, settlement_date date NOT NULL,
    short_interest bigint NOT NULL, avg_daily_volume bigint NOT NULL,
    days_to_cover double precision NOT NULL
) ON COMMIT DROP;
"""
_COLS = ", ".join(_COLUMNS)
# a stored row with no recomputed twin, or a twin that differs in any column
# A stored row with no recomputed twin, or whose twin differs. publication_date and available_at
# may only differ in the conservative direction: a stored value later than the recomputed one
# (a calendar entry confirmed since the row was written, or a buffer lowered) is kept, never moved;
# a stored value earlier than the recomputed one (FINRA moved a date later) is lookahead and raises.
_EXACT = tuple(c for c in _COLUMNS if c not in ("publication_date", "available_at"))
_STALE_SQL = f"""
SELECT s.ticker, s.settlement_date, s.capture_id
  FROM short_interest s
  LEFT JOIN _si_computed c USING (ticker, settlement_date, capture_id)
 WHERE c.ticker IS NULL
    OR ({", ".join("s." + c for c in _EXACT)}) IS DISTINCT FROM
       ({", ".join("c." + c for c in _EXACT)})
    OR s.publication_date < c.publication_date OR s.available_at < c.available_at
 LIMIT 3
"""
_INSERT_SQL = f"""
INSERT INTO short_interest ({_COLS})
SELECT {_COLS} FROM _si_computed c
 WHERE NOT EXISTS (SELECT 1 FROM short_interest s
                    WHERE (s.ticker, s.settlement_date, s.capture_id)
                        = (c.ticker, c.settlement_date, c.capture_id))
"""
# per file key of the latest capture: records, and records whose current version matches
_PROOF_SQL = """
WITH cur AS (
    SELECT DISTINCT ON (ticker, settlement_date)
           ticker, settlement_date, short_interest, avg_daily_volume, days_to_cover
      FROM short_interest
     ORDER BY ticker, settlement_date, capture_id DESC
)
SELECT l.file_key, count(*) AS records,
       count(*) FILTER (WHERE (cur.short_interest, cur.avg_daily_volume, cur.days_to_cover)
                              = (l.short_interest, l.avg_daily_volume, l.days_to_cover)) AS matched
  FROM _si_latest l
  LEFT JOIN cur USING (ticker, settlement_date)
 GROUP BY l.file_key
"""


def finra_pages(root: Path) -> list[tuple[str, bytes, str]]:
    """(capture id, page bytes, sha256) for every recorded page, oldest first; a page that does
    not match its manifest raises."""
    manifest = root / "manifest.jsonl"
    if not manifest.exists():
        raise RuntimeError(f"no FINRA schedule capture at {root}; run finra_schedule_capture")
    out = []
    for line in manifest.read_text().splitlines():
        if not line:
            continue
        record = json.loads(line)
        body = (root / f"{record['capture_id']}.html").read_bytes()
        digest = hashlib.sha256(body).hexdigest()
        if digest != record["sha256"]:
            raise RuntimeError(f"FINRA page {record['capture_id']} does not match its manifest")
        out.append((record["capture_id"], body, digest))
    return sorted(out)


def calendar_rows(
    pages: list[tuple[str, bytes, str]],
) -> tuple[dict[date, CalendarEntry], list[tuple], int, int]:
    """The calendar in force, one row per (settlement date, capture that lists it) so the table
    only grows and `confirmed` is derivable from the latest listing, the change count between
    captures, and the pages with no schedule."""
    parsed = [(capture_id, parse_schedule(body)) for capture_id, body, _ in pages]
    calendar, changes = resolve_calendar(parsed)
    sha = {capture_id: digest for capture_id, _, digest in pages}
    rows = [
        (row.settlement_date, capture_id, row.due_date, row.publication_date, sha[capture_id])
        for capture_id, schedule in parsed
        for row in sorted(set(schedule), key=lambda r: r.settlement_date)
    ]
    empty = sum(1 for _, schedule in parsed if not schedule)
    return calendar, rows, len(changes), empty


@dataclass
class _CaptureFiles:
    """One Massive capture's short interest files with their manifest digests."""

    capture_id: str
    fetched_at: datetime
    files: dict[str, str]  # file name -> sha256


def massive_captures(root: Path) -> list[_CaptureFiles]:
    """Every Massive capture of the endpoint, oldest first, with each file's manifest sha256.
    A file on disk with no manifest line, or a manifest line with no file, raises."""
    out = []
    for directory in sorted((root / _ENDPOINT).iterdir()):
        capture_id = directory.name
        files: dict[str, str] = {}
        fetched: list[datetime] = []
        manifest = root / "manifest" / f"{capture_id}.jsonl"
        for line in manifest.read_text().splitlines():
            if not line:
                continue
            record = json.loads(line)
            if record.get("endpoint") != _ENDPOINT:
                continue
            name = Path(record["path"]).name
            if record.get("status") != 200:
                raise RuntimeError(f"{capture_id}/{name}: HTTP {record.get('status')}")
            stamp = parse_iso_ts(record.get("fetched_at"))
            if stamp is None:
                raise RuntimeError(f"{capture_id}/{name}: unreadable fetched_at")
            files[name] = record["sha256"]
            fetched.append(stamp)
        on_disk = {p.name for p in directory.iterdir()}
        if on_disk != set(files):
            raise RuntimeError(
                f"capture {capture_id}: {len(on_disk - set(files))} file(s) without a manifest "
                f"line, {len(set(files) - on_disk)} manifest line(s) without a file"
            )
        out.append(_CaptureFiles(capture_id, max(fetched), files))
    if not out:
        raise RuntimeError(f"no Massive {_ENDPOINT} capture under {root}")
    return out


def _file_key(name: str) -> str:
    return unquote(name.split("__")[0])


def stream_records(
    root: Path, capture: _CaptureFiles, per_file: Counter[str] | None = None
) -> Iterator[tuple[str, ShortInterestRecord]]:
    """The capture's records, file by file in name order, each file checked against its
    manifest sha256; counts records per file key into `per_file` when given."""
    for name in sorted(capture.files):
        # the capture manifest's sha256 is of the response body, not of the gzip file
        body = gzip.decompress((root / _ENDPOINT / capture.capture_id / name).read_bytes())
        if hashlib.sha256(body).hexdigest() != capture.files[name]:
            raise RuntimeError(f"{capture.capture_id}/{name} does not match its manifest")
        key = _file_key(name)
        records = parse_massive_page(json.loads(body), key)
        if per_file is not None:
            per_file[key] += len(records)
        for record in records:
            yield key, record


def version_row(version: ShortInterestVersionRecord) -> tuple:
    rec = version.record
    return (
        rec.ticker,
        rec.settlement_date,
        version.capture_id,
        version.file_key,
        rec.short_interest,
        rec.avg_daily_volume,
        rec.days_to_cover,
        version.publication_date,
        version.available_at,
        version.revision,
    )


def new_calendar_rows(computed: list[tuple], stored: list[tuple]) -> list[tuple]:
    """The computed calendar rows not yet stored; a stored row not among them raises."""
    computed_set = set(computed)
    stale = [row for row in stored if row not in computed_set]
    if stale:
        raise RuntimeError(
            f"{len(stale)} stored short_interest_publication row(s) differ from the recomputed "
            f"rows, first {stale[:3]}; nothing written"
        )
    stored_set = set(stored)
    return [row for row in computed if row not in stored_set]


class ShortInterestWriter(BaseBatch):
    """Appends FINRA calendar changes and Massive short interest versions not yet stored."""

    job_name = _JOB
    compute_version = _RULE

    def __init__(
        self,
        db_dsn: str,
        apply: bool = False,
        finra_root: Path = FINRA_ROOT,
        massive_root: Path = MASSIVE_ROOT,
    ) -> None:
        super().__init__(db_dsn)
        self._apply = apply
        self._finra_root = finra_root
        self._massive_root = massive_root

    async def execute(self, pool: asyncpg.Pool) -> None:
        async with pool.acquire() as conn:
            tx = conn.transaction()
            await tx.start()
            try:
                if not await conn.fetchval("SELECT pg_try_advisory_xact_lock($1)", _LOCK_KEY):
                    self.completion_status = "lock_held"
                    await tx.rollback()
                    return
                written = await self.build_and_write(conn)
            except BaseException:
                await tx.rollback()
                raise
            if self._apply and written:
                await tx.commit()
            else:
                await tx.rollback()
            if not written:
                self.completion_status = "up_to_date"

    async def build_and_write(self, conn: asyncpg.Connection) -> bool:
        """Everything inside the caller's transaction; True when rows were inserted."""
        apr = await load_apr_dict_async(conn, ["feature.short_interest.%"])
        buffer_sessions = int(cfg(apr, _BUFFER_KEY, 1))
        calendar, calendar_computed, calendar_changes, empty_pages = calendar_rows(
            finra_pages(self._finra_root)
        )
        last = max(e.publication_date for e in calendar.values())
        sessions = sorted(nyse_sessions(min(calendar), last + timedelta(days=30)))
        effective = {
            settlement: effective_publication_date(entry, sessions, buffer_sessions)
            for settlement, entry in calendar.items()
        }
        captures = massive_captures(self._massive_root)
        per_file: Counter[str] = Counter()
        latest_rows: list[tuple] = []

        def _captures() -> Iterator[MassiveCaptureRecord]:
            for capture in captures:
                records = stream_records(
                    self._massive_root,
                    capture,
                    per_file if capture is captures[-1] else None,
                )
                if capture is captures[-1]:
                    records = _remember(records, latest_rows)
                yield MassiveCaptureRecord(capture.capture_id, capture.fetched_at, records)

        versions = build_versions(_captures(), calendar, effective)
        revisions = sum(1 for v in versions if v.revision)
        computed = [version_row(v) for v in versions]
        del versions

        calendar_new = new_calendar_rows(
            calendar_computed,
            [tuple(r) for r in await conn.fetch(_STORED_CALENDAR_SQL)],
        )
        await conn.execute(_TEMP_SQL)
        await conn.copy_records_to_table("_si_computed", records=computed, columns=list(_COLUMNS))
        stale = await conn.fetch(_STALE_SQL)
        if stale:
            raise RuntimeError(
                f"stored short_interest row(s) differ from the recomputed rows, first "
                f"{[tuple(r) for r in stale]}; nothing written"
            )
        if calendar_new:
            await conn.copy_records_to_table(
                "short_interest_publication", records=calendar_new, columns=list(_CALENDAR_COLUMNS)
            )
        inserted = int((await conn.execute(_INSERT_SQL)).split()[-1])
        await conn.copy_records_to_table(
            "_si_latest",
            records=latest_rows,
            columns=[
                "file_key",
                "ticker",
                "settlement_date",
                "short_interest",
                "avg_daily_volume",
                "days_to_cover",
            ],
        )
        await self._load_proof(conn, per_file, captures[-1].capture_id)
        unconfirmed = sorted(s for s, e in calendar.items() if not e.confirmed)
        self.logger.info(
            "short_interest.built",
            rule=_RULE,
            calendar_settlement_dates=len(calendar),
            calendar_unconfirmed=len(unconfirmed),
            calendar_unconfirmed_first=[d.isoformat() for d in unconfirmed[:10]],
            calendar_changes_between_captures=calendar_changes,
            calendar_pages_without_schedule=empty_pages,
            calendar_rows_new=len(calendar_new),
            buffer_sessions=buffer_sessions,
            captures=[c.capture_id for c in captures],
            versions=len(computed),
            revisions=revisions,
            rows_new=inserted,
            apply=self._apply,
        )
        return bool(calendar_new or inserted)

    async def _load_proof(
        self, conn: asyncpg.Connection, per_file: Counter[str], capture_id: str
    ) -> None:
        """Per file key of the latest capture: the file's record count equals the records in the
        proof table and the keys whose current stored version carries the file's values."""
        rows = {r["file_key"]: (r["records"], r["matched"]) for r in await conn.fetch(_PROOF_SQL)}
        files_with_records = {k: n for k, n in per_file.items() if n}
        wrong = [
            key
            for key in set(rows) | set(files_with_records)
            if rows.get(key) != (files_with_records.get(key), files_with_records.get(key))
        ]
        if wrong:
            raise RuntimeError(
                f"load proof: {len(wrong)} file(s) of capture {capture_id} do not match the "
                f"stored current versions, first {sorted(wrong)[:3]}; nothing written"
            )
        self.logger.info(
            "short_interest.load_proof",
            capture=capture_id,
            files=len(per_file),
            files_with_records=len(files_with_records),
            records=sum(per_file.values()),
        )


def _remember(
    records: Iterator[tuple[str, ShortInterestRecord]], into: list[tuple]
) -> Iterator[tuple[str, ShortInterestRecord]]:
    for file_key, record in records:
        into.append((file_key, record.ticker, record.settlement_date, *record.values))
        yield file_key, record


def main() -> None:
    parser = argparse.ArgumentParser(description="Load short interest, point in time")
    parser.add_argument(
        "--apply", action="store_true", help="write (default: rolled-back rehearsal)"
    )
    parser.add_argument("--finra-root", type=Path, default=FINRA_ROOT)
    parser.add_argument("--massive-root", type=Path, default=MASSIVE_ROOT)
    args = parser.parse_args()
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    db_dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    writer = ShortInterestWriter(db_dsn, args.apply, args.finra_root, args.massive_root)
    asyncio.run(writer.run())


if __name__ == "__main__":
    main()
