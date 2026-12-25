"""The record of a whole vendor load of one month (migration 702, todo 650).

A row says a load of the month's whole scope exited 0, which day files it read and which names had
no resolved identity at that load. ``ohlcv_raw`` cannot say this: a load that stopped part way
leaves rows, and a renamed or excluded name leaves none, which reads as "did not trade". One writer,
``record_feed_load``, called by the loader. Three readers of ``ohlcv_feed_load_current``: the Massive
nightly asks again for every month without one (``completed_days``), and the month-end guard of
``services/universe_membership_writer.py`` takes a day file as an answer only on a recorded day, and
the 1d derivation reads Massive after the archive end only on such a day (``unrecorded_days``).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Any, NamedTuple

from psycopg.types.json import Jsonb

from src.intelligence.bars.daily_rule import PolicyRow, resolve_policy
from src.intelligence.bars.derivation import Observation

VENDOR = "massive"
# Starts the reason of a name a load left unresolved for its identity alone. A hand exclusion or a
# split not recorded at its date carries no mark: nothing may hold or excuse it.
IDENTITY_REASON_MARK = "identity: "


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


class FeedLoad(NamedTuple):
    """What the newest whole load of one month vouches for."""

    file_days: frozenset[date]
    unresolved: Mapping[str, str]  # {symbol: why}


async def read_loads(conn: Any, timeframe: str) -> dict[tuple[int, int], FeedLoad]:
    """{(year, month): its newest recorded load}, over asyncpg; none on a database migration 702
    has not reached, so nothing after the archive end is vouched for there."""
    if not await conn.fetchval("SELECT to_regclass('ohlcv_feed_load') IS NOT NULL"):
        return {}
    rows = await conn.fetch(
        "SELECT month, file_days, unresolved FROM ohlcv_feed_load_current "
        "WHERE vendor = $1 AND timeframe = $2",
        VENDOR,
        timeframe,
    )
    return {
        (r["month"].year, r["month"].month): FeedLoad(
            frozenset(r["file_days"]), _reasons(r["unresolved"])
        )
        for r in rows
    }


def _reasons(unresolved: Any) -> Mapping[str, str]:
    """The jsonb column: a dict on a connection with the codec, else its text."""
    return json.loads(unresolved) if isinstance(unresolved, str) else unresolved


def unrecorded_days(
    observations: Iterable[Observation],
    stored_days: Iterable[date],
    policy_rows: Sequence[PolicyRow],
    symbol: str,
    archive_end: date,
    loads: Mapping[tuple[int, int], FeedLoad],
) -> list[date]:
    """The sessions after the archive end that the policy gives to Massive but no recorded load
    vouches for: the day was in no recorded load, or the load could not resolve the name's identity
    (R1, todo 650). Every session with any answer or stored bar is asked, not only those with a
    Massive row: deriving one Massive did not answer removes its stored bar. A raw row is no
    evidence either: an unrecorded load leaves rows too."""
    days = {
        day
        for day in {o.bar_date for o in observations} | set(stored_days)
        if day >= archive_end and resolve_policy(policy_rows, symbol, day).primary_source == VENDOR
    }
    out = []
    for day in sorted(days):
        load = loads.get((day.year, day.month))
        if load is None or day not in load.file_days or symbol in load.unresolved:
            out.append(day)
    return out


def left_unresolved(
    days: Iterable[date], symbol: str, loads: Mapping[tuple[int, int], FeedLoad]
) -> bool:
    """Whether every one of ``days`` is in a recorded load that left the name's identity
    unresolved: the one unvouched state a hold records. A day in no recorded load, a hand
    exclusion or a split not recorded is not that."""
    for day in days:
        load = loads.get((day.year, day.month))
        if load is None or day not in load.file_days:
            return False
        if not load.unresolved.get(symbol, "").startswith(IDENTITY_REASON_MARK):
            return False
    return True
