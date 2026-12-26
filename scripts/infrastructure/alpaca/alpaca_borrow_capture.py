"""Daily borrow-flag snapshot from Alpaca (todo 860). Files only, no database.

The broker serves only today's flags, so a day not captured is lost. One GET of ``/v2/assets``
(active US equities) is stored as served, gzip-compressed, in
``data/alpaca/assets/assets-<UTC>.json.gz`` and described by one line of ``manifest.jsonl`` beside
it (URL with its host, counts, sha256). The paper host answers these keys; the live host refuses
them. Flags only: no fee and no available quantity.

An answer that is not a list of assets, has no shortable name, or holds under ``MIN_SHARE`` of the
previous snapshot's names is refused; the unit then fails and alerts. A short list is kept as
``rejected-<UTC>.json.gz`` for a ruling.

Usage:
    .venv/bin/python -m scripts.infrastructure.alpaca.alpaca_borrow_capture
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import structlog

from src.config.settings import get_settings
from src.core.service_utils import format_iso_ts, setup_service_logging
from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics
from src.observability.otel import OTelInitError, init_otel_providers

REPO_ROOT = Path(__file__).resolve().parents[3]
JOB = "alpaca-borrow-capture"
URL = "https://paper-api.alpaca.markets/v2/assets?status=active&asset_class=us_equity"
OUT = REPO_ROOT / "data" / "alpaca" / "assets"
# the list drifts by a few names a day, so a tenth gone is a truncated answer, not delistings
MIN_SHARE = 0.9

log = structlog.get_logger("alpaca_borrow_capture")


class CaptureRefused(Exception):
    """The answer is not a snapshot worth keeping."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: urllib would forward the key headers to the new host."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def http_fetch(url: str) -> bytes:
    settings = get_settings()
    request = urllib.request.Request(
        url,
        headers={
            "APCA-API-KEY-ID": settings.alpaca_key_id,
            "APCA-API-SECRET-KEY": settings.alpaca_secret_key,
        },
    )
    with urllib.request.build_opener(_NoRedirect).open(request, timeout=120) as response:
        return response.read()


def _assets(body: bytes) -> list[dict]:
    try:
        assets = json.loads(body)
    except ValueError as error:
        raise CaptureRefused(f"not JSON: {error}") from error
    if not isinstance(assets, list) or not assets:
        raise CaptureRefused("not a non-empty list of assets")
    return assets


def _previous_count(out: Path) -> int:
    snapshots = sorted(out.glob("assets-*.json.gz"))  # the UTC stamp sorts by time
    return len(_assets(gzip.decompress(snapshots[-1].read_bytes()))) if snapshots else 0


def _write(path: Path, body: bytes) -> None:
    part = path.with_suffix(".part")
    with part.open("wb") as handle:
        handle.write(gzip.compress(body))
        handle.flush()
        os.fsync(handle.fileno())
    part.replace(path)


def capture(out: Path, now: datetime, fetch: Callable[[str], bytes]) -> Path:
    body = fetch(URL)
    assets = _assets(body)
    shortable = sum(1 for a in assets if a.get("shortable") is True)
    if not shortable:
        raise CaptureRefused(f"{len(assets)} assets and none shortable")
    previous = _previous_count(out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{now:%Y%m%dT%H%M%SZ}.json.gz"
    if len(assets) < MIN_SHARE * previous:
        # kept for a ruling, outside the snapshot name: the day cannot be fetched again
        _write(out / f"rejected-{stamp}", body)
        raise CaptureRefused(
            f"{len(assets)} assets against {previous} in the last snapshot; body in rejected-{stamp}"
        )
    path = out / f"assets-{stamp}"
    _write(path, body)
    record = {
        "file": path.name,
        "url": URL,
        "fetched_at": format_iso_ts(now),
        "assets": len(assets),
        "shortable": shortable,
        "easy_to_borrow": sum(1 for a in assets if a.get("easy_to_borrow") is True),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    with (out / "manifest.jsonl").open("a") as handle:
        handle.write(json.dumps(record) + "\n")
    log.info("alpaca_borrow_capture.written", **record)
    return path


def main() -> int:
    setup_service_logging(str(REPO_ROOT / "logs" / "alpaca_borrow_capture.log"))
    try:
        init_otel_providers(f"indicagent-{JOB}")
    except OTelInitError as error:
        # capture must not die with its collector; the miss shows as an absent completion
        log.warning("alpaca_borrow_capture.no_metrics", error=str(error))
    status = "failure"
    try:
        capture(OUT, datetime.now(UTC), http_fetch)
        status = "success"
    except (CaptureRefused, OSError) as error:  # HTTPError and timeouts are OSError
        log.error("alpaca_borrow_capture.failed", error=str(error))
    finally:
        JOB_COMPLETED_TOTAL.add(1, {"job": JOB, "status": status})
        flush_and_shutdown_metrics()
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
