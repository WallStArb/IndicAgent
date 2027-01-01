"""Reference raw writer: the one writer of ``reference_raw`` (admission design section 6, step 3).

Ingests every reference capture manifest under the reference roots once. A root is
``data/<vendor>/reference`` and its directory names the vendor of every row, which must be a CVR
``reference_vendor`` code (migration 587; an unknown root refuses the run). By default every
``data/*/reference`` root is loaded: Massive's, and the IBKR and OpenFIGI identity captures of
step 3b (``scripts/infrastructure/reference_identity_capture.py``). One row
per manifest line, lineage = manifest path + line + file path + the file's sha256 (verified
against the file's bytes, a mismatch fails the run). Bodies are loaded as the exact text served
and parsed by jsonb in the database; HTTP 404 NOT_FOUND answers are rows like any other.

One transaction per manifest, all or nothing. Idempotent: a line already present (by manifest
path and line) is skipped before its file is read, and its stored sha256 must equal the
manifest's; any unique conflict on a line that was not present is an anomaly and fails the run.
--endpoint NAME (repeatable) loads only those manifest lines, so one new list can be loaded
without the rest of a capture.
A run without --apply does everything inside the transaction and rolls it back.

    .venv/bin/python -m services.reference_raw_writer                    # rolled-back rehearsal
    .venv/bin/python -m services.reference_raw_writer --apply            # load every root
    .venv/bin/python -m services.reference_raw_writer --reference-root data/ibkr/reference --apply
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import asyncpg

from src.config.settings import Settings
from src.config.vocabulary_service import VocabularyService
from src.core.agent.base_batch import BaseBatch
from src.intelligence.bars.massive_reference import (
    ReferenceCapture,
    discover_manifests,
    manifest_layout,
    parse_manifest_line,
    read_body,
    vendor_of_root,
)
from src.observability.metrics import counter
from src.observability.otel import OTelInitError, init_otel_providers

_JOB = "reference-raw-writer"
_REPO_ROOT = Path(__file__).resolve().parents[1]
# Rows per INSERT. A body can reach a few hundred KB; this bounds one statement's memory.
_CHUNK = 200
_ROWS_TOTAL = counter(
    "reference_raw_rows_total",
    "reference_raw_writer rows per run by layout and outcome (inserted, present). Never per row.",
)

_PRESENT_SQL = """
SELECT manifest_line, file_sha256 FROM reference_raw WHERE manifest_path = $1
"""
_INSERT_SQL = """
INSERT INTO reference_raw (vendor, endpoint, request_key, page, as_of, url, http_status, body,
                           served_at, manifest_path, manifest_line, file_path, file_sha256)
SELECT $1, e, k, p, a, u, h, b::jsonb, s, mp, ml, fp, fs
  FROM unnest($2::text[], $3::text[], $4::int[], $5::date[], $6::text[], $7::int[], $8::text[],
              $9::timestamptz[], $10::text[], $11::int[], $12::text[], $13::text[])
       AS t(e, k, p, a, u, h, b, s, mp, ml, fp, fs)
ON CONFLICT DO NOTHING
RETURNING 1
"""
_PAGES_SQL = """
SELECT endpoint, request_key, page, file_sha256 FROM reference_raw WHERE manifest_path = $1
"""
_BODY_STATUS_SQL = """
SELECT endpoint, http_status, body->>'status' AS body_status, count(*) AS n
  FROM reference_raw WHERE manifest_path = $1 GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
"""


def _lines(manifest: Path) -> Iterator[tuple[int, str]]:
    """Physical lines with their 1-based numbers. A blank line is a manifest defect, not noise."""
    with manifest.open(encoding="utf-8") as handle:
        for number, text in enumerate(handle, 1):
            if not text.strip():
                raise ValueError(f"{manifest}:{number}: blank manifest line")
            yield number, text


def _build_chunk(captures: list[ReferenceCapture]) -> list[list]:
    """Column arrays for one INSERT; reads and verifies every file (blocking, runs in a thread)."""
    bodies = [read_body(c, repo_root=_REPO_ROOT) for c in captures]
    return [
        [c.endpoint for c in captures],
        [c.request_key for c in captures],
        [c.page for c in captures],
        [c.as_of for c in captures],
        [c.url for c in captures],
        [c.http_status for c in captures],
        bodies,
        [c.served_at for c in captures],
        [c.manifest_path for c in captures],
        [c.manifest_line for c in captures],
        [c.file_path for c in captures],
        [c.file_sha256 for c in captures],
    ]


@dataclass(frozen=True)
class CaptureFiles:
    """One checked capture of a list: only these files of this manifest are loaded."""

    manifest: Path
    files: frozenset[Path]


class ReferenceRawWriter(BaseBatch):
    """Batch service: reference capture manifests -> reference_raw."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(
        self,
        db_dsn: str,
        roots: list[Path],
        apply: bool,
        max_rows: int | None,
        *,
        named: bool = False,
        endpoints: Iterable[str] = (),
        capture: CaptureFiles | None = None,
    ):
        super().__init__(db_dsn)
        self._roots = {root: vendor_of_root(root) for root in roots}
        self._named = named  # roots named by the operator: an empty one refuses the run
        self._apply = apply
        self._max_rows = max_rows
        self._endpoints = frozenset(endpoints)
        self._capture = capture
        self._matched = 0

    async def _unstored(
        self, conn: asyncpg.Connection, manifest: Path, files: frozenset[Path]
    ) -> list[ReferenceCapture]:
        """The newest record of each page of ``files`` that is not stored. A retried capture appends
        a page again, and the table holds one record of a page per manifest: a stored page stays."""
        wanted = {file.relative_to(_REPO_ROOT).as_posix() for file in files}
        pages: dict[tuple[str, str, int], ReferenceCapture] = {}
        for number, text in _lines(manifest):
            line = parse_manifest_line(text, manifest, number, repo_root=_REPO_ROOT)
            if line.file_path in wanted:
                pages[line.endpoint, line.request_key, line.page] = line
        if len(pages) != len(wanted):
            raise RuntimeError(f"{manifest}: {len(pages)} records for {len(wanted)} files")
        stored = {
            (r["endpoint"], r["request_key"], r["page"]): r["file_sha256"]
            for r in await conn.fetch(_PAGES_SQL, manifest.relative_to(_REPO_ROOT).as_posix())
        }
        for key in pages.keys() & stored.keys():
            if stored[key] != pages[key].file_sha256:
                self.logger.error("reference_raw_writer.page_retaken_after_load", page=key)
        return [line for key, line in pages.items() if key not in stored]

    async def _load_capture(self, conn: asyncpg.Connection, vendor: str) -> None:
        assert self._capture is not None
        lines = await self._unstored(conn, self._capture.manifest, self._capture.files)
        if lines:
            columns = await asyncio.to_thread(_build_chunk, lines)
            inserted = await conn.fetch(_INSERT_SQL, vendor, *columns)
            if len(inserted) != len(lines):
                raise RuntimeError(f"{self._capture.manifest}: a page hit a unique conflict")
        self._matched = len(self._capture.files)
        self.logger.info(
            "reference_raw_writer.capture_done",
            manifest=str(self._capture.manifest),
            inserted=len(lines),
            present=self._matched - len(lines),
        )

    async def _load_manifest(
        self, conn: asyncpg.Connection, manifest: Path, vendor: str
    ) -> Counter:
        layout = manifest_layout(manifest)
        manifest_path = manifest.relative_to(_REPO_ROOT).as_posix()
        present = {
            row["manifest_line"]: row["file_sha256"]
            for row in await conn.fetch(_PRESENT_SQL, manifest_path)
        }
        outcome: Counter = Counter()
        pending: list[ReferenceCapture] = []
        by_endpoint: Counter = Counter()

        async def flush() -> None:
            if not pending:
                return
            columns = await asyncio.to_thread(_build_chunk, pending)
            inserted = await conn.fetch(_INSERT_SQL, vendor, *columns)
            if len(inserted) != len(pending):
                raise RuntimeError(
                    f"{manifest_path}: {len(pending) - len(inserted)} lines of a chunk starting "
                    f"at line {pending[0].manifest_line} hit a unique conflict; a manifest holds "
                    "one capture of a request page"
                )
            outcome["inserted"] += len(pending)
            pending.clear()

        seen = matched = 0
        for number, text in _lines(manifest):
            if self._max_rows is not None and seen >= self._max_rows:
                break
            seen += 1
            capture = parse_manifest_line(text, manifest, number, repo_root=_REPO_ROOT)
            if self._endpoints and capture.endpoint not in self._endpoints:
                continue
            matched += 1
            if number in present:
                if present[number] != capture.file_sha256:
                    raise RuntimeError(
                        f"{manifest_path}:{number}: stored sha256 differs from the manifest's"
                    )
                outcome["present"] += 1
                continue
            by_endpoint[(capture.endpoint, capture.http_status)] += 1
            pending.append(capture)
            if len(pending) >= _CHUNK:
                await flush()
        await flush()
        self._matched += matched

        for key, value in outcome.items():
            _ROWS_TOTAL.add(value, {"layout": layout, "outcome": key})
        status_rows = await conn.fetch(_BODY_STATUS_SQL, manifest_path)
        self.logger.info(
            "reference_raw_writer.manifest_done",
            manifest=manifest_path,
            vendor=vendor,
            layout=layout,
            lines=seen,
            inserted=outcome["inserted"],
            present=outcome["present"],
            endpoint_http_status={f"{e}:{s}": n for (e, s), n in sorted(by_endpoint.items())},
            stored_endpoint_http_body_status={
                f"{r['endpoint']}:{r['http_status']}:{r['body_status']}": r["n"]
                for r in status_rows
            },
        )
        return outcome

    async def execute(self, pool: asyncpg.Pool) -> None:
        manifests = []
        for root, vendor in self._roots.items():
            found = [self._capture.manifest] if self._capture else discover_manifests(root)
            if not found:
                if self._named:
                    raise FileNotFoundError(f"no reference manifests under {root}")
                # A capture that failed before its first answer leaves a root with no manifest.
                self.logger.warning("reference_raw_writer.root_without_manifest", root=str(root))
            manifests += [(manifest, vendor) for manifest in found]
        if not manifests:
            raise FileNotFoundError(f"no reference manifests under {sorted(map(str, self._roots))}")
        vocabulary = VocabularyService(self._db_dsn, pool=pool)
        await vocabulary.initialize()
        unknown = set(self._roots.values()) - set(vocabulary.active_codes("reference_vendor"))
        if unknown:
            raise ValueError(f"not CVR reference_vendor codes: {sorted(unknown)}")
        started = time.monotonic()
        async with pool.acquire() as conn:
            for manifest, vendor in manifests:
                try:
                    async with conn.transaction():
                        if self._capture:
                            await self._load_capture(conn, vendor)
                        else:
                            await self._load_manifest(conn, manifest, vendor)
                        if not self._apply:
                            raise _Rehearsal
                except _Rehearsal:
                    self.logger.info(
                        "reference_raw_writer.rolled_back", manifest=manifest.name, apply=False
                    )
            if self._endpoints and not self._matched:
                raise ValueError(f"no manifest line has endpoint {sorted(self._endpoints)}")
            size = await conn.fetchval("SELECT pg_total_relation_size('reference_raw'::regclass)")
        self.logger.info(
            "reference_raw_writer.run_done",
            apply=self._apply,
            manifests=len(manifests),
            table_bytes=size,
            elapsed_s=round(time.monotonic() - started, 1),
        )


class _Rehearsal(Exception):
    """Raised inside a manifest's transaction to roll it back on a run without --apply."""


def main() -> None:
    parser = argparse.ArgumentParser(description="Load reference captures into reference_raw")
    parser.add_argument(
        "--reference-root",
        type=Path,
        action="append",
        help="a data/<vendor>/reference root (repeatable); default: every one under data/",
    )
    parser.add_argument("--apply", action="store_true", help="commit; default rolls back")
    parser.add_argument(
        "--endpoint",
        action="append",
        default=[],
        help="load only lines of this manifest endpoint (repeatable); default: all",
    )
    parser.add_argument(
        "--max-rows", type=int, default=None, help="rehearsal only: first N lines per manifest"
    )
    args = parser.parse_args()
    if args.apply and args.max_rows is not None:
        parser.error("--max-rows is a rehearsal limit and cannot be combined with --apply")
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    settings = Settings()
    db_dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    roots = args.reference_root or sorted((_REPO_ROOT / "data").glob("*/reference"))
    writer = ReferenceRawWriter(
        db_dsn,
        [r.resolve() for r in roots],
        args.apply,
        args.max_rows,
        named=bool(args.reference_root),
        endpoints=args.endpoint,
    )
    asyncio.run(writer.run())


if __name__ == "__main__":
    main()
