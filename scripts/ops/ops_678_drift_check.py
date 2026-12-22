"""Read-only drift check before applying migration 678 (todo 770).

The migration's 3,141 rows are literal values captured 2026-12-13. This joins them to the data now:
each name's last tradeable 1d bar must equal the row's last_session, the instrument must still be
inactive, and no listing_end row may exist yet. Exit 0 when nothing differs, 1 on any difference
(the differing names are printed), 2 when the migration file cannot be parsed. Reads only; each
statement is capped at 20 s and covers a small batch of names.

    .venv/bin/python -m scripts.ops.ops_678_drift_check
"""

from __future__ import annotations

import asyncio
import re
import sys
from datetime import date
from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "production/migrations/678_listing_end_vendor_confirmed_delisted.sql"
)
EXPECTED_ROWS = 3141
BATCH = 100
_ROW = re.compile(r"^\s*\('([^']+)', '(\d{4}-\d{2}-\d{2})', '[^']*', '")


def parse_rows(text: str) -> dict[str, date]:
    """symbol -> last_session of the migration's literal proven rows."""
    rows: dict[str, date] = {}
    for line in text.splitlines():
        match = _ROW.match(line)
        if match:
            rows[match.group(1)] = date.fromisoformat(match.group(2))
    return rows


async def _differences(dsn: str, rows: dict[str, date]) -> dict[str, list[str]]:
    import asyncpg

    out: dict[str, list[str]] = {
        "last_bar_moved": [],
        "active_now": [],
        "has_listing_end": [],
        "no_bar": [],
    }
    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute("SET statement_timeout = '20s'")
        symbols = sorted(rows)
        for i in range(0, len(symbols), BATCH):
            batch = symbols[i : i + BATCH]
            bars = {
                r["symbol"]: r["last_bar"]
                for r in await conn.fetch(
                    """SELECT symbol, max(("timestamp" AT TIME ZONE 'UTC')::date) AS last_bar
                       FROM market_data_ohlcv_tradeable
                       WHERE timeframe = '1d' AND symbol = ANY($1) GROUP BY symbol""",
                    batch,
                )
            }
            active = {
                r["symbol"]
                for r in await conn.fetch(
                    "SELECT symbol FROM instruments WHERE symbol = ANY($1) AND is_active", batch
                )
            }
            ended = {
                r["symbol"]
                for r in await conn.fetch(
                    "SELECT symbol FROM listing_end WHERE symbol = ANY($1)", batch
                )
            }
            for s in batch:
                if s not in bars:
                    out["no_bar"].append(s)
                elif bars[s] != rows[s]:
                    out["last_bar_moved"].append(f"{s} {rows[s]} -> {bars[s]}")
                if s in active:
                    out["active_now"].append(s)
                if s in ended:
                    out["has_listing_end"].append(s)
    finally:
        await conn.close()
    return out


def main() -> int:
    rows = parse_rows(MIGRATION.read_text())
    if len(rows) != EXPECTED_ROWS:
        print(f"parsed {len(rows)} rows, expected {EXPECTED_ROWS}")
        return 2
    from src.config.settings import Settings

    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    diffs = asyncio.run(_differences(dsn, rows))
    print(f"rows {len(rows)}")
    for key, names in diffs.items():
        print(f"{key} {len(names)}")
        for name in names:
            print(f"  {name}")
    return 1 if any(diffs.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
