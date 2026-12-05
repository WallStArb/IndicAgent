"""Helpers shared by the golden capture scripts and the regime coverage sweep."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def git_head() -> str:
    """The repository's current commit sha."""
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def get_retrying(call, interval_s: float, attempts: int, log):
    """`call()` with exponential backoff on OSError (URLError and HTTPError): archives and
    regulators refuse bursts for a while. Waits four intervals, then eight, and so on; the last
    failure is raised."""
    import time

    for attempt in range(attempts):
        try:
            return call()
        except OSError as error:
            if attempt == attempts - 1:
                raise
            wait = interval_s * 2 ** (attempt + 2)
            log.warning("capture.retry", attempt=attempt + 1, wait_s=wait, error=str(error))
            time.sleep(wait)
    raise AssertionError("unreachable")
