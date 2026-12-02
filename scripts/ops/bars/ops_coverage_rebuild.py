"""Commit the ohlcv_coverage rebuild through the ledger writer's own path.

The ledger (`ohlcv_coverage`) goes stale when raw rows change outside the fetcher's delta path
(Part F deleted the IBKR raw rows and left the ibkr ledger rows at their 2026-11-10 counts). The
reconciliation audit's coverage_cache check rebuilds inside a transaction it always rolls back,
so it only reports the drift; this script is the one place the rebuild is committed.

It takes the exclusive ledger lock (todo 640), so every ledger writer (the nightlies, the
derivations, the audit, `ops_massive_load`) waits for it and it waits for them; no writer needs to
be stopped first. It runs `rebuild_from_stored_state` under SET LOCAL ROLE bar_derivation_writer
in one transaction and commits only with `--apply`; without it the transaction rolls back and the
drift is reported.

Exit codes: 0 done (dry run: the drift was reported).
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project_root))

import psycopg  # noqa: E402
import structlog  # noqa: E402

from services.ohlcv_coverage_writer import (  # noqa: E402
    rebuild_from_stored_state,
    take_ledger_lock,
)
from src.config.apr_read import read_apr_value  # noqa: E402
from src.config.settings import get_settings  # noqa: E402
from src.core.service_utils import setup_service_logging  # noqa: E402

_LOG_FILE = "logs/ops_coverage_rebuild.log"
_WRITER_ROLE_SQL = "SET LOCAL ROLE bar_derivation_writer"
LOCK_TIMEOUT_KEY = "infra.bar_integrity.coverage_cache_lock_timeout_s"
LOCK_TIMEOUT_DEFAULT_S = 900
_ROWS_SQL = """
SELECT symbol, timeframe, provider, earliest_timestamp, latest_timestamp, row_count,
       last_fetch_status
FROM ohlcv_coverage
"""

log = structlog.get_logger("ops_coverage_rebuild")


def rebuild_ledger(
    dsn: str,
    *,
    apply: bool,
    lock_timeout_s: int,
    connect: Any = psycopg.connect,
    rebuild: Any = rebuild_from_stored_state,
) -> dict[str, int]:
    """Ledger rows per provider that the rebuild changes (committed only when `apply`)."""
    conn = connect(dsn)
    try:
        with conn.cursor() as cur:
            take_ledger_lock(
                cur, exclusive=True, timeout_s=lock_timeout_s
            )  # before the read, so no delta slips between
            cur.execute(_ROWS_SQL)
            before = {(r[0], r[1], r[2]): tuple(r[3:]) for r in cur.fetchall()}
            cur.execute(_WRITER_ROLE_SQL)
            rebuild(cur)
            cur.execute(_ROWS_SQL)
            after = {(r[0], r[1], r[2]): tuple(r[3:]) for r in cur.fetchall()}
        changed: dict[str, int] = defaultdict(int)
        for key in before.keys() | after.keys():
            if before.get(key) != after.get(key):
                changed[key[2]] += 1
        if apply:
            conn.commit()
        else:
            conn.rollback()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return dict(changed)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--apply", action="store_true", help="commit the rebuild (default: roll back and report)"
    )
    args = parser.parse_args(argv)
    setup_service_logging(_LOG_FILE)
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        timeout_s = int(read_apr_value(cur, LOCK_TIMEOUT_KEY, LOCK_TIMEOUT_DEFAULT_S))
    changed = rebuild_ledger(dsn, apply=args.apply, lock_timeout_s=timeout_s)
    log.info("coverage_rebuild.done", applied=args.apply, changed_by_provider=changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
