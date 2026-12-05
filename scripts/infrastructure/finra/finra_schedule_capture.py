"""Capture FINRA's short interest reporting schedule pages: the publication calendar's raw record.

FINRA publishes each year's schedule (settlement date, due date, publication date) on one page and
replaces it as the years pass, so history survives only in the Internet Archive. This tool stores
every page it can reach, byte for byte as served, in ``data/finra/short_interest_schedule/``:

- each monthly Wayback capture of the pages FINRA has used for the schedule (``SCHEDULE_URLS``,
  from the CDX index, status 200, one per month);
- the live page, under the fetch time.

Each file is named by its capture id, a 14-digit UTC timestamp (the Wayback timestamp, or the
fetch time of the live page), and is recorded in ``manifest.jsonl`` (capture id, URL fetched,
original URL, bytes, sha256, fetch time). Append only: a capture id already recorded whose file
still matches its sha256 is skipped; one that no longer matches raises. Nothing is parsed here;
src/intelligence/short_interest.py reads the files, and services/short_interest_writer.py loads
the calendar.

    .venv/bin/python -m scripts.infrastructure.finra.finra_schedule_capture

The User-Agent names a generic client, no personal details. Requests are spaced by
``infra.finra_capture.request_interval_s``; a refused request is retried with exponential backoff
up to ``infra.finra_capture.max_attempts`` times (APR).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import structlog

from src.config.config_service import ConfigService
from src.config.settings import Settings
from src.core.service_utils import format_iso_ts, setup_service_logging

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT = REPO_ROOT / "data" / "finra" / "short_interest_schedule"
MANIFEST = "manifest.jsonl"
# Every URL FINRA has served the schedule from (identity, not tunable): to 2019 under
# /industry, 2019 under /filing-reporting/short-interest, from 2020 under regulatory-filing-systems.
SCHEDULE_URLS = (
    "www.finra.org/industry/short-interest/short-interest-reporting-due-dates",
    "www.finra.org/filing-reporting/short-interest/short-interest-reporting-due-dates",
    "www.finra.org/filing-reporting/regulatory-filing-systems/short-interest",
)
LIVE_URL = "https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest"
CDX = "https://web.archive.org/cdx/search/cdx?url={url}&fl=timestamp,original&filter=statuscode:200&collapse=timestamp:6"
WAYBACK = "https://web.archive.org/web/{timestamp}id_/{original}"
USER_AGENT = "research-data-client/1.0"

log = structlog.get_logger("finra_schedule_capture")


def _get(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (https only)
        return response.read()


def _get_retrying(url: str, timeout: float, interval: float, attempts: int) -> bytes:
    """`_get` with exponential backoff: the archive refuses bursts for a while."""
    for attempt in range(attempts):
        try:
            return _get(url, timeout)
        except OSError as error:  # URLError and HTTPError
            if attempt == attempts - 1:
                raise
            wait = interval * 2 ** (attempt + 2)
            log.warning(
                "finra_schedule.retry", url=url, attempt=attempt + 1, wait_s=wait, error=str(error)
            )
            time.sleep(wait)
    raise AssertionError("unreachable")


def _recorded(root: Path) -> dict[str, dict]:
    path = root / MANIFEST
    if not path.exists():
        return {}
    return {
        (record := json.loads(line))["capture_id"]: record
        for line in path.read_text().splitlines()
        if line
    }


def _store(root: Path, capture_id: str, url: str, original: str, body: bytes) -> None:
    target = root / f"{capture_id}.html"
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(body)
    with tmp.open("rb") as fh:
        os.fsync(fh.fileno())
    tmp.replace(target)
    record = {
        "capture_id": capture_id,
        "url": url,
        "original_url": original,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "fetched_at": format_iso_ts(datetime.now(UTC)),
    }
    with (root / MANIFEST).open("a") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    log.info("finra_schedule.stored", capture_id=capture_id, bytes=len(body))


def capture(
    root: Path, interval_s: float, timeout_s: float, attempts: int, live: bool = True
) -> int:
    """Fetch every capture not yet recorded; returns the number stored."""
    root.mkdir(parents=True, exist_ok=True)
    recorded = _recorded(root)
    for capture_id, record in recorded.items():
        body = (root / f"{capture_id}.html").read_bytes()
        if hashlib.sha256(body).hexdigest() != record["sha256"]:
            raise RuntimeError(f"{capture_id}.html no longer matches its manifest sha256")
    wanted: list[tuple[str, str, str]] = []
    for url in SCHEDULE_URLS:
        index = _get_retrying(CDX.format(url=url), timeout_s, interval_s, attempts).decode()
        time.sleep(interval_s)
        for line in index.splitlines():
            timestamp, original = line.split(" ", 1)
            wanted.append(
                (timestamp, WAYBACK.format(timestamp=timestamp, original=original), original)
            )
    if live:
        now = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        wanted.append((now, LIVE_URL, LIVE_URL))
    stored = 0
    failed: list[str] = []
    for capture_id, url, original in sorted(wanted):
        if capture_id in recorded:
            continue
        try:
            body = _get_retrying(url, timeout_s, interval_s, attempts)
        except OSError as error:  # out of attempts: recorded as failed; a rerun resumes
            log.warning("finra_schedule.fetch_failed", capture_id=capture_id, error=str(error))
            failed.append(capture_id)
            continue
        time.sleep(interval_s)
        _store(root, capture_id, url, original, body)
        recorded[capture_id] = {}
        stored += 1
    log.info("finra_schedule.done", stored=stored, recorded=len(recorded), failed=len(failed))
    if failed:
        raise RuntimeError(f"{len(failed)} page(s) not fetched, first {failed[:5]}; rerun resumes")
    return stored


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture FINRA short interest schedule pages")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--no-live", action="store_true", help="skip the live page")
    args = parser.parse_args()
    setup_service_logging(str(REPO_ROOT / "logs" / "finra_schedule_capture.log"))
    interval, timeout, attempts = asyncio.run(_pacing())
    capture(args.root, interval, timeout, attempts, live=not args.no_live)


async def _pacing() -> tuple[float, float, int]:
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    config = ConfigService(dsn)
    await config.initialize()
    try:
        interval = float(await config.get("infra.finra_capture.request_interval_s", 4.0))
        timeout = float(await config.get("infra.finra_capture.request_timeout_s", 60.0))
        attempts = int(await config.get("infra.finra_capture.max_attempts", 6))
    finally:
        await config.close()
    return interval, timeout, attempts


if __name__ == "__main__":
    main()
