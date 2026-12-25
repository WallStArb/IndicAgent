"""The record of a whole vendor load of one month (migration 702, todo 650).

A row says a load of the month's whole scope exited 0, which day files it read and which names had
no resolved identity at that load. ``ohlcv_raw`` cannot say this: a load that stopped part way
leaves rows, and a renamed or excluded name leaves none, which reads as "did not trade". One writer,
``record_feed_load``, called by the loader. Two readers of ``ohlcv_feed_load_current``: the Massive
nightly asks again for every month without one (``completed_days``), and the month-end guard of
``services/universe_membership_writer.py`` takes a day file as an answer only on a recorded day.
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


def completed_days(conn: Any, timeframe: str) -> dict[tuple[int, int], frozenset[date]]:
    """{(year, month): the file days its newest recorded load read}."""
    rows = conn.execute(
        "SELECT month, file_days FROM ohlcv_feed_load_current WHERE vendor = %s AND timeframe = %s",
        (VENDOR, timeframe),
    )
    return {(month.year, month.month): frozenset(days) for month, days in rows}
