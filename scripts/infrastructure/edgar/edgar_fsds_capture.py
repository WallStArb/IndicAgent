"""Capture the SEC Financial Statement Data Sets (FSDS) quarterly zips: the raw record (todo 735).

One zip per quarter from 2009 Q2 (``2009q2.zip``) to the newest published, stored byte for byte in
``data/edgar/fsds/`` under capture law 528: nothing the SEC serves is dropped. Each zip holds
``sub`` (one row per filing, with the acceptance timestamp), ``num``, ``tag`` and ``pre``; nothing
is parsed here, and the point-in-time loader is a later build on these files.

``manifest.jsonl`` is append only, one line per stored file: quarter, file name, URL, bytes,
sha256, ETag, Last-Modified, fetch time and ``revision`` (0 for the first copy). A quarter already
recorded whose file still matches its sha256 is skipped (resumable; a file that no longer matches
raises). ``--refresh`` re-fetches the newest ``infra.edgar_capture.refresh_quarters`` quarters; a
copy whose sha256 differs is kept as a new revision file (``2026q3.r1.zip``), never overwriting
the old one, because the SEC restates the data sets. ``--verify`` re-hashes every file against the
manifest and exits 1 on any defect. The quarter after the newest published answers 404, which ends
the run normally.

    .venv/bin/python -m scripts.infrastructure.edgar.edgar_fsds_capture            # capture
    .venv/bin/python -m scripts.infrastructure.edgar.edgar_fsds_capture --refresh
    .venv/bin/python -m scripts.infrastructure.edgar.edgar_fsds_capture --verify

SEC fair access: at most 10 requests a second, and a User-Agent that identifies the requester with
a contact address, or the SEC answers 403. The value is the APR key ``infra.edgar_capture.user_agent``
(seeded empty on purpose): the tool refuses to run until the owner sets it, and never invents one.
Requests are spaced by ``infra.edgar_capture.request_interval_s``.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import structlog

from scripts.infrastructure._capture_common import get_retrying
from src.config.config_service import ConfigService
from src.config.settings import Settings
from src.core.service_utils import format_iso_ts, setup_service_logging

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT = REPO_ROOT / "data" / "edgar" / "fsds"
MANIFEST = "manifest.jsonl"
URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip"
FIRST_QUARTER = (2009, 2)  # the first data set the SEC publishes
_QUARTER = re.compile(r"^\d{4}q[1-4]$")

log = structlog.get_logger("edgar_fsds_capture")


@dataclass(frozen=True)
class Pacing:
    user_agent: str
    interval_s: float
    timeout_s: float
    attempts: int
    refresh_quarters: int


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    etag: str
    last_modified: str


Fetch = Callable[[str], Response]


def quarters(first: tuple[int, int], today: date) -> list[str]:
    """Every quarter from `first` through the quarter containing `today`, oldest first."""
    out = []
    year, q = first
    while (year, q) <= (today.year, (today.month - 1) // 3 + 1):
        out.append(f"{year}q{q}")
        year, q = (year + 1, 1) if q == 4 else (year, q + 1)
    return out


def http_fetch(pacing: Pacing) -> Fetch:
    def fetch(url: str) -> Response:
        request = urllib.request.Request(url, headers={"User-Agent": pacing.user_agent})
        try:
            with urllib.request.urlopen(
                request, timeout=pacing.timeout_s
            ) as response:  # noqa: S310
                return Response(
                    200,
                    response.read(),
                    response.headers.get("ETag", ""),
                    response.headers.get("Last-Modified", ""),
                )
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return Response(404, b"", "", "")
            raise

    return fetch


def _records(root: Path) -> list[dict]:
    path = root / MANIFEST
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def _file_name(quarter: str, revision: int) -> str:
    return f"{quarter}.zip" if revision == 0 else f"{quarter}.r{revision}.zip"


def verify(root: Path) -> int:
    """Re-hash every manifest line's file; returns the defect count."""
    defects = 0
    names = set()
    for record in _records(root):
        names.add(record["file"])
        path = root / record["file"]
        if not path.exists():
            log.error("edgar_fsds.missing", file=record["file"])
            defects += 1
        elif hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            log.error("edgar_fsds.sha256_mismatch", file=record["file"])
            defects += 1
    extra = {p.name for p in root.glob("*.zip")} - names
    for name in sorted(extra):
        log.error("edgar_fsds.unrecorded_file", file=name)
        defects += 1
    return defects


def _store(root: Path, quarter: str, revision: int, url: str, response: Response) -> None:
    name = _file_name(quarter, revision)
    target = root / name
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(response.body)
    with tmp.open("rb") as fh:
        os.fsync(fh.fileno())
    tmp.replace(target)
    record = {
        "quarter": quarter,
        "file": name,
        "revision": revision,
        "url": url,
        "bytes": len(response.body),
        "sha256": hashlib.sha256(response.body).hexdigest(),
        "etag": response.etag,
        "last_modified": response.last_modified,
        "fetched_at": format_iso_ts(datetime.now(UTC)),
    }
    with (root / MANIFEST).open("a") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    log.info("edgar_fsds.stored", file=name, bytes=record["bytes"])


def capture(
    root: Path,
    fetch: Fetch,
    interval_s: float,
    today: date,
    refresh_quarters: int = 0,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Fetch every quarter not yet recorded (and, with `refresh_quarters`, re-check the newest
    ones); returns the number of files stored."""
    root.mkdir(parents=True, exist_ok=True)
    if verify(root):
        raise RuntimeError(f"{root} does not match its manifest; run --verify")
    records = _records(root)
    latest: dict[str, dict] = {}
    for record in records:
        latest[record["quarter"]] = record
    wanted = quarters(FIRST_QUARTER, today)
    refresh = set(wanted[-refresh_quarters:]) if refresh_quarters else set()
    stored = 0
    for quarter in wanted:
        known = latest.get(quarter)
        if known is not None and quarter not in refresh:
            continue
        url = URL.format(quarter=quarter)
        response = fetch(url)
        sleep(interval_s)
        if response.status == 404:
            log.info("edgar_fsds.not_published", quarter=quarter)
            break
        if not _QUARTER.match(quarter) or not response.body[:2] == b"PK":
            raise RuntimeError(f"{quarter}: the answer is not a zip ({len(response.body)} bytes)")
        digest = hashlib.sha256(response.body).hexdigest()
        if known is not None and known["sha256"] == digest:
            continue
        _store(root, quarter, 0 if known is None else known["revision"] + 1, url, response)
        stored += 1
    log.info("edgar_fsds.done", stored=stored, quarters=len(wanted))
    return stored


async def _pacing() -> Pacing:
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    config = ConfigService(dsn)
    await config.initialize()
    try:
        return Pacing(
            user_agent=str(await config.get("infra.edgar_capture.user_agent", "")).strip(),
            interval_s=float(await config.get("infra.edgar_capture.request_interval_s", 2.0)),
            timeout_s=float(await config.get("infra.edgar_capture.request_timeout_s", 300.0)),
            attempts=int(await config.get("infra.edgar_capture.max_attempts", 6)),
            refresh_quarters=int(await config.get("infra.edgar_capture.refresh_quarters", 2)),
        )
    finally:
        await config.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture the SEC FSDS quarterly zips")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--refresh", action="store_true", help="re-check the newest quarters")
    parser.add_argument(
        "--verify", action="store_true", help="re-hash every file; exit 1 on a defect"
    )
    args = parser.parse_args()
    setup_service_logging(str(REPO_ROOT / "logs" / "edgar_fsds_capture.log"))
    if args.verify:
        sys.exit(1 if verify(args.root) else 0)
    pacing = asyncio.run(_pacing())
    if not pacing.user_agent or "@" not in pacing.user_agent:
        sys.exit(
            "infra.edgar_capture.user_agent is not set to a requester name with a contact "
            "address (SEC fair access answers 403 without one); the owner sets it, never defaulted"
        )
    plain = http_fetch(pacing)

    def fetch(url: str) -> Response:
        return get_retrying(lambda: plain(url), pacing.interval_s, pacing.attempts, log)

    capture(
        args.root,
        fetch,
        pacing.interval_s,
        datetime.now(UTC).date(),
        pacing.refresh_quarters if args.refresh else 0,
    )


if __name__ == "__main__":
    main()
