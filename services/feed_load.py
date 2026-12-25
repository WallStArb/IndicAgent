"""The record of a whole vendor load of one month (migration 702, todo 650).

A row says a load of the month's whole scope exited 0, which day files it read and which names had
no resolved identity at that load. ``ohlcv_raw`` cannot say this: a load that stopped part way
leaves rows, and a renamed or excluded name leaves none, which reads as "did not trade". One writer,
``record_feed_load``, called by the loader; the month-end guard of
``services/universe_membership_writer.py`` reads ``ohlcv_feed_load_current``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from psycopg.types.json import Jsonb

VENDOR = "massive"


def table_exists(conn: Any) -> bool:
    """Whether migration 702 is applied: asked before a load, not after its hours of work."""
    return conn.execute("SELECT to_regclass('ohlcv_feed_load') IS NOT NULL").fetchone()[0]


def record_feed_load(
    conn: Any,
    *,
    timeframe: str,
    month: date,
    file_days: Sequence[date],
    unresolved: Mapping[str, str],
) -> None:
    conn.execute(
        "INSERT INTO ohlcv_feed_load (vendor, timeframe, month, file_days, unresolved) "
        "VALUES (%s, %s, %s, %s, %s)",
        (VENDOR, timeframe, month, list(file_days), Jsonb(dict(unresolved))),
    )
