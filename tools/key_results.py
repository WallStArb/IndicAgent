#!/usr/bin/env python3
"""Print each key result of .planning/OBJECTIVES.md from its named source, dated (todo 853).

Read only: SELECTs, git, the harness log and, for K2.3, ops_unloaded_days over the day files
(about 7 minutes; --skip-unloaded leaves it out). A key result with no source prints
"not measured" and the record it needs; no number here is kept by hand. A source that fails
prints its error and the run exits 1. Run at the weekly triage, from the main checkout.

    .venv/bin/python tools/key_results.py [--skip-unloaded]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

OBJECTIVES = REPO_ROOT / ".planning" / "OBJECTIVES.md"
TIMEFRAMES = ("1d", "1h", "15m", "5m")

# key results with no source, and the record each needs (todo 853)
NEEDS_RECORD = {
    "K1.3": "a record per idea with its log date, hold days and counted result date",
    "K1.4": "a dated uncharged-screen verdict in the hypothesis queue, one row each",
    "K2.1": "a recorded data gate verdict per clock (1d, 1h, 15m, 5m)",
    "K2.4": "a verify record per capture family on each host (todo 843)",
    "K4.1": "a ledger record of each forward-span confirmation",
}


def key_result_ids(text: str) -> list[str]:
    return re.findall(r"^\| (K\d+\.\d+) \|", text, re.MULTILINE)


def _query(sql: str) -> list[tuple[Any, ...]]:
    import psycopg

    from src.config.settings import Settings

    with psycopg.connect(
        Settings().database_url, options="-c default_transaction_read_only=on"
    ) as conn:
        return conn.execute(sql).fetchall()


def timeframes_counted() -> str:
    paths = [
        r[0]
        for r in _query(
            "SELECT DISTINCT spec_path FROM research_run "
            "WHERE kind = 'evidence' AND mode = 'real' AND status = 'completed'"
        )
    ]
    done = [tf for tf in TIMEFRAMES if any(Path(p).name.startswith(f"{tf}_") for p in paths)]
    return (
        f"{len(done)} of {len(TIMEFRAMES)} ({', '.join(done) or 'none'}) with completed real sweeps"
    )


def books_read() -> str:
    [(n,)] = _query(
        "SELECT count(DISTINCT run_group) FROM research_run "
        "WHERE kind = 'book_test' AND mode = 'real' AND status = 'completed'"
    )
    return f"{n} book runs completed"


def sessions_behind() -> str:
    from src.intelligence.bars.sessions import nyse_sessions

    [(latest,)] = _query(
        "SELECT (timestamp AT TIME ZONE 'UTC')::date FROM market_data_ohlcv_tradeable "
        "WHERE timeframe = '1d' ORDER BY timestamp DESC LIMIT 1"
    )
    # today's session is not due until it closes
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    due = nyse_sessions(latest + timedelta(days=1), yesterday) if latest < yesterday else []
    return f"{len(due)} (latest canonical 1d {latest})"


def unexplained_sessions(run: Callable[..., Any] = subprocess.run) -> str:
    proc = run(
        [sys.executable, "-m", "scripts.ops.bars.ops_unloaded_days"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    # exit 1 is a finding (unexplained rows), 2 means it could not judge
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"ops_unloaded_days exit {proc.returncode}: {proc.stderr[-300:]}")
    found = re.search(r"^\s*unexplained: (\d+) sessions", proc.stdout, re.MULTILINE)
    if found is None and "unloaded days" not in proc.stdout:
        raise RuntimeError(f"ops_unloaded_days printed no tally: {proc.stdout[-300:]}")
    return f"{found[1] if found else 0} unexplained sessions (all names and years)"


@cache
def harness_summary() -> Mapping[str, Any]:
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "harness_signals.py"), "--summary", "7"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def interventions() -> str:
    return f"{harness_summary()['notes'].get('owner_intervention', 0)} noted in 7 days"


def idle_hours() -> str:
    hours = harness_summary()["activity"]["hours_two_or_more_idle_per_day"]
    return "not measured: no snapshot coverage" if hours is None else f"{hours} hours a day"


def fix_share() -> str:
    outcome = harness_summary()["outcome"]
    share = outcome["fixes_sha_per_commit"]
    if share is None:
        return "not measured: no landing in 7 days"
    return f"{share:.1%} ({outcome['fixes_sha_commits']} of {outcome['landings']} commits)"


def sources(skip_unloaded: bool) -> dict[str, tuple[Callable[[], str], str]]:
    """{key result id: (measure, source)} for the ones with a source."""
    return {
        "K1.1": (timeframes_counted, "research_run"),
        "K1.2": (books_read, "research_run"),
        "K2.2": (sessions_behind, "market_data_ohlcv_tradeable"),
        "K2.3": (
            (lambda: "not measured: skipped") if skip_unloaded else unexplained_sessions,
            "ops_unloaded_days",
        ),
        "K3.1": (interventions, "harness_signals"),
        "K3.2": (idle_hours, "harness_signals"),
        "K3.3": (fix_share, "harness_signals"),
    }


def report(
    ids: list[str], measures: Mapping[str, tuple[Callable[[], str], str]], today: date
) -> tuple[list[str], int]:
    """(lines, exit code): every id of OBJECTIVES.md gets a line."""
    lines, code = [f"key results, {today.isoformat()}"], 0
    for kr in ids:
        if kr in measures:
            measure, source = measures[kr]
            try:
                value = f"{measure()} [{source}]"
            except Exception as error:  # one failed source must not hide the rest
                value, code = f"FAILED: {error} [{source}]", 1
        elif kr in NEEDS_RECORD:
            value = f"not measured: needs {NEEDS_RECORD[kr]}"
        else:
            value, code = "FAILED: no source declared in tools/key_results.py", 1
        lines.append(f"{kr}  {value}")
    return lines, code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--skip-unloaded", action="store_true", help="leave K2.3 out")
    args = parser.parse_args(argv)
    lines, code = report(
        key_result_ids(OBJECTIVES.read_text()),
        sources(args.skip_unloaded),
        datetime.now(UTC).date(),
    )
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
