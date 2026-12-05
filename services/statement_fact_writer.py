"""StatementFactWriter: the one writer of `statement_fact` and `statement_seen` (DRAFT, unapplied).

Fundamentals lane (`docs/ideas/2026-12-05-fundamentals-lane-charter.md`). Oneshot batch. Reads
every Massive income statement, balance sheet and cash flow capture from disk
(`data/massive/reference/<endpoint>/<capture>/`), each file checked against its capture manifest's
sha256, oldest capture first, and appends what is not yet stored in one transaction: a value set
of a key not seen before (statement_fact) and one observation per (key, capture)
(statement_seen). The draft migration is `production/migrations_draft/statement_fact.sql`.

Deterministic and append only. A second run recomputes everything and compares in the database:
a stored observation whose value set differs from the file's, or whose file no longer holds the
key, raises (the files moved under a stored row). A key served twice in one capture with two value
sets raises. A run without `--apply` does everything and rolls back (the rehearsal).

    .venv/bin/python -m services.statement_fact_writer            # rehearsal
    .venv/bin/python -m services.statement_fact_writer --apply
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import asyncpg

from services.batch_support.config import cfg
from services.batch_support.db import load_apr_dict_async
from src.config.settings import Settings
from src.core.agent.base_batch import BaseBatch
from src.intelligence.statements import ENDPOINT_KINDS, StatementRecord, parse_statement_page
from src.observability.otel import OTelInitError, init_otel_providers

_JOB = "statement-fact-writer"
_RULE = "statement-fact-v1"
_LOCK_KEY = 6550001  # advisory lock: one run at a time (the tables' one writer)
MASSIVE_ROOT = Path(__file__).resolve().parents[1] / "data" / "massive" / "reference"

_KEY = "kind, cik, period_end, timeframe, fiscal_year, fiscal_quarter"
_TEMP_SQL = """
CREATE TEMP TABLE _sf (
    kind text, cik text, period_end date, timeframe text, fiscal_year integer,
    fiscal_quarter integer, lines_hash text, usable_hash text, filing_date date, first_capture_id text,
    lines text, excluded_lines text, labels text
) ON COMMIT DROP;
CREATE TEMP TABLE _ss (
    kind text, cik text, period_end date, timeframe text, fiscal_year integer,
    fiscal_quarter integer, capture_id text, lines_hash text, usable_hash text
) ON COMMIT DROP;
"""
_STALE_SQL = f"""
SELECT s.cik, s.period_end, s.timeframe, s.fiscal_year, s.fiscal_quarter
  FROM statement_seen s
  LEFT JOIN _ss t USING ({_KEY}, capture_id)
 WHERE s.kind = $1 AND s.capture_id = $2 AND (t.cik IS NULL OR t.usable_hash <> s.usable_hash)
 LIMIT 3
"""
_FACT_SQL = f"""
INSERT INTO statement_fact ({_KEY}, lines_hash, usable_hash, filing_date, first_capture_id, lines, excluded_lines, labels)
SELECT {_KEY}, lines_hash, usable_hash, filing_date, first_capture_id, lines::jsonb, excluded_lines::jsonb, labels::jsonb FROM _sf
ON CONFLICT DO NOTHING
"""
_SEEN_SQL = f"""
INSERT INTO statement_seen ({_KEY}, capture_id, lines_hash, usable_hash)
SELECT {_KEY}, capture_id, lines_hash, usable_hash FROM _ss
ON CONFLICT DO NOTHING
"""
_CAPTURE_SQL = """
INSERT INTO statement_capture (kind, capture_id, records, fields, status)
VALUES ($1, $2, $3, $4, $5)
ON CONFLICT (kind, capture_id) DO NOTHING
"""
_PREVIOUS_SQL = """
SELECT capture_id, records, fields FROM statement_capture
 WHERE kind = $1 AND capture_id < $2 AND status = 'ok' ORDER BY capture_id DESC LIMIT 1
"""
_STORED_SQL = "SELECT 1 FROM statement_capture WHERE kind = $1 AND capture_id = $2"
_DROP_KEY = "infra.statement_fact.max_record_drop_share"
_ANALYZE_TABLES = ("statement_capture", "statement_fact", "statement_seen")
_PROOF_SQL = """
SELECT count(*) AS stored FROM statement_seen WHERE kind = $1 AND capture_id = $2
"""


@dataclass
class _Capture:
    capture_id: str
    files: dict[str, str]  # file name -> sha256 of the response body


def captures(root: Path, endpoint: str) -> list[_Capture]:
    """Every capture of the endpoint, oldest first, with each file's manifest sha256. A file on
    disk with no manifest line, or a manifest line with no file, raises."""
    out = []
    for directory in sorted((root / endpoint).iterdir()):
        files: dict[str, str] = {}
        for line in (root / "manifest" / f"{directory.name}.jsonl").read_text().splitlines():
            if not line:
                continue
            record = json.loads(line)
            if record.get("endpoint") != endpoint:
                continue
            if record.get("status") != 200:
                raise RuntimeError(
                    f"{directory.name}/{record['path']}: HTTP {record.get('status')}"
                )
            files[Path(record["path"]).name] = record["sha256"]
        on_disk = {p.name for p in directory.iterdir()}
        if on_disk != set(files):
            raise RuntimeError(
                f"{endpoint} capture {directory.name}: {len(on_disk - set(files))} file(s) without a "
                f"manifest line, {len(set(files) - on_disk)} manifest line(s) without a file"
            )
        out.append(_Capture(directory.name, files))
    if not out:
        raise RuntimeError(f"no capture of {endpoint} under {root}")
    return out


def stream_records(root: Path, endpoint: str, capture: _Capture) -> Iterator[StatementRecord]:
    """The capture's records file by file in name order, each file checked against its manifest."""
    kind = ENDPOINT_KINDS[endpoint]
    for name in sorted(capture.files):
        body = gzip.decompress((root / endpoint / capture.capture_id / name).read_bytes())
        if hashlib.sha256(body).hexdigest() != capture.files[name]:
            raise RuntimeError(
                f"{endpoint}/{capture.capture_id}/{name} does not match its manifest"
            )
        yield from parse_statement_page(kind, json.loads(body))


def capture_rows(
    records: Iterator[StatementRecord], capture_id: str
) -> tuple[list[tuple], list[tuple], int, list[str]]:
    """(fact rows, seen rows, duplicate records) of one capture. A key served twice with the same
    value set counts once (listed under several tickers); with two value sets it raises."""
    seen: dict[tuple, tuple[str, str]] = {}
    fields: set[str] = set()
    facts: dict[tuple, tuple] = {}
    duplicates = 0
    for r in records:
        if r.key in seen:
            if seen[r.key][0] != r.lines_hash:
                raise RuntimeError(f"{capture_id}: key {r.key} served with two value sets")
            duplicates += 1
            continue
        seen[r.key] = (r.lines_hash, r.usable_hash)
        fields.update(r.lines, r.excluded_lines)
        facts[(*r.key, r.lines_hash)] = (
            *r.key,
            r.lines_hash,
            r.usable_hash,
            r.filing_date,
            capture_id,
            json.dumps(r.lines, sort_keys=True),
            json.dumps(r.excluded_lines, sort_keys=True),
            json.dumps(r.labels, sort_keys=True),
        )
    seen_rows = [(*k, capture_id, *h) for k, h in seen.items()]
    return list(facts.values()), seen_rows, duplicates, sorted(fields)


class StatementFactWriter(BaseBatch):
    """Appends statement value sets and observations not yet stored."""

    job_name = _JOB
    compute_version = _RULE

    def __init__(
        self,
        db_dsn: str,
        apply: bool = False,
        root: Path = MASSIVE_ROOT,
        acknowledged: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__(db_dsn)
        self._apply = apply
        self._root = root
        self._acknowledged = (
            acknowledged  # "kind:capture_id" whose drop or field change is accepted
        )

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
                # a fresh bulk load leaves the planner guessing: one statement_fact_pit call ran
                # past 17 minutes on the real captures before ANALYZE, 49 to 83 s after
                # (rehearsal 2026-12-05); outside the transaction so a rollback never spends it
                for table in _ANALYZE_TABLES:
                    await conn.execute(f"ANALYZE {table}")
            else:
                await tx.rollback()
            if not written:
                self.completion_status = "up_to_date"

    def _check_capture(
        self,
        previous: asyncpg.Record | None,
        kind: str,
        capture_id: str,
        records: int,
        fields: list[str],
        max_drop: float,
    ) -> None:
        """The loud checks on a capture not yet registered: records against the previous capture
        of the kind (a truncated answer that is still HTTP 200) and the field set against it (a
        renamed or added vendor field changes every usable hash). Raises unless acknowledged."""
        if previous is None or f"{kind}:{capture_id}" in self._acknowledged:
            return
        drop = 1 - records / previous["records"] if previous["records"] else 0.0
        if drop > max_drop:
            raise RuntimeError(
                f"{kind} capture {capture_id} has {records} records, {drop:.1%} fewer than "
                f"{previous['capture_id']} ({previous['records']}), past {max_drop:.1%}; "
                f"acknowledge with --acknowledge {kind}:{capture_id}"
            )
        if set(fields) != set(previous["fields"]):
            raise RuntimeError(
                f"{kind} capture {capture_id} field set differs from {previous['capture_id']}: "
                f"added {sorted(set(fields) - set(previous['fields']))}, missing "
                f"{sorted(set(previous['fields']) - set(fields))}; acknowledge with "
                f"--acknowledge {kind}:{capture_id}"
            )

    async def build_and_write(self, conn: asyncpg.Connection) -> bool:
        """Everything inside the caller's transaction; True when rows were inserted."""
        await conn.execute(_TEMP_SQL)
        apr = await load_apr_dict_async(conn, ["infra.statement_fact.%"])
        max_drop = float(cfg(apr, _DROP_KEY, 0.02))
        inserted = 0
        for endpoint, kind in ENDPOINT_KINDS.items():
            caps = captures(self._root, endpoint)
            for capture in caps:
                facts, seen, duplicates, fields = capture_rows(
                    stream_records(self._root, endpoint, capture), capture.capture_id
                )
                if not seen:
                    # registered and flagged, never silently dropped; excluded from the ordinal
                    inserted += int(
                        (
                            await conn.execute(
                                _CAPTURE_SQL, kind, capture.capture_id, 0, [], "empty"
                            )
                        ).split()[-1]
                    )
                    self.logger.warning(
                        "statement_fact.empty_capture", kind=kind, capture=capture.capture_id
                    )
                    continue
                if not await conn.fetchval(_STORED_SQL, kind, capture.capture_id):
                    self._check_capture(
                        await conn.fetchrow(_PREVIOUS_SQL, kind, capture.capture_id),
                        kind,
                        capture.capture_id,
                        len(seen),
                        fields,
                        max_drop,
                    )
                await conn.execute("TRUNCATE _sf, _ss")
                await conn.copy_records_to_table("_sf", records=facts)
                await conn.copy_records_to_table("_ss", records=seen)
                stale = await conn.fetch(_STALE_SQL, kind, capture.capture_id)
                if stale:
                    raise RuntimeError(
                        f"stored {kind} observation(s) of capture {capture.capture_id} differ from "
                        f"the files, first {[tuple(r) for r in stale]}; nothing written"
                    )
                # the registry row first: statement_seen references it
                inserted += int(
                    (
                        await conn.execute(
                            _CAPTURE_SQL, kind, capture.capture_id, len(seen), fields, "ok"
                        )
                    ).split()[-1]
                )
                await conn.execute(_FACT_SQL)
                inserted += int((await conn.execute(_SEEN_SQL)).split()[-1])
                stored = await conn.fetchval(_PROOF_SQL, kind, capture.capture_id)
                if stored != len(seen):
                    raise RuntimeError(
                        f"load proof: {kind} capture {capture.capture_id} has {stored} stored "
                        f"observations, the files {len(seen)}; nothing written"
                    )
                self.logger.info(
                    "statement_fact.capture",
                    kind=kind,
                    capture=capture.capture_id,
                    keys=len(seen),
                    value_sets=len(facts),
                    duplicate_records=duplicates,
                )
        self.logger.info("statement_fact.built", rule=_RULE, rows_new=inserted, apply=self._apply)
        return bool(inserted)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load statement facts, point in time")
    parser.add_argument(
        "--apply", action="store_true", help="write (default: rolled-back rehearsal)"
    )
    parser.add_argument("--root", type=Path, default=MASSIVE_ROOT)
    parser.add_argument(
        "--acknowledge",
        action="append",
        default=[],
        metavar="KIND:CAPTURE",
        help="accept a record drop or a field-set change of that capture (repeatable)",
    )
    args = parser.parse_args()
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    db_dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    asyncio.run(
        StatementFactWriter(db_dsn, args.apply, args.root, frozenset(args.acknowledge)).run()
    )


if __name__ == "__main__":
    main()
