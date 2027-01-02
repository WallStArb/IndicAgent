"""Hold and release a name's 5m split hold by hand (bar_hold, reason split_doubt).

--hold SYM ... --cause TEXT   hold names the split list does not (the four already on two scales)
--release SYM --why TEXT      release one name: refused without a recorded split row for the
                              hold's date, or while the list still shows one unrecorded
                              (--no-row REASON for a wrong listing, kept in the release);
                              refused while a canonical-window Alpaca session is on the old scale (re-ask it first, and commit), then the whole 5m
                              series is re-selected and the hold goes only if that commits
Without --apply both only report. The 15m and 1h follow from the grid's next --changed-only run.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import asyncpg
import psycopg

from scripts.ops.bars import ops_massive_split_gap as split_gap
from services.bar_derivation import read_split_list
from services.bar_hold import REASON_SPLIT_DOUBT, record_hold, release_split_hold
from services.bar_selection import select_and_write
from services.ohlcv_ingress_contract import read_raw_params
from src.config.settings import get_settings
from src.intelligence.bars.archive_end import resolve_archive_end

_RECORDED_BY = "ops_split_hold"
_SPLIT_ROWS_SQL = (
    "SELECT effective_date, detail FROM corporate_action_current "
    "WHERE symbol = %s AND action_type ILIKE '%%split%%' AND effective_date >= %s"
)
# Sessions the policy reads from Alpaca whose latest answer predates the split: still on the old scale.
_OLD_SCALE_SQL = (
    "SELECT count(DISTINCT (\"timestamp\" AT TIME ZONE 'UTC')::date) FROM ohlcv_raw "
    "WHERE symbol = %s AND vendor = 'alpaca' AND timeframe = '5m' "
    "AND (\"timestamp\" AT TIME ZONE 'UTC')::date BETWEEN %s AND %s "
    "AND (served_at AT TIME ZONE 'UTC')::date <= %s"
)
_SERIES_START_SQL = (
    "SELECT min(\"timestamp\") FROM ohlcv_raw WHERE symbol = %s AND timeframe = '5m'"
)


def _routed_through(rows: Sequence[tuple[date, Any]]) -> date | None:
    """The last session a row rescales Alpaca's answers through at selection."""
    return max(
        (
            day
            for day, detail in rows
            if any(
                r.get("vendor") == "alpaca" for r in (detail or {}).get("unadjusted_routes") or []
            )
        ),
        default=None,
    )


def split_dates_to_check(rows: Sequence[tuple[date, Any]]) -> list[date]:
    """The split dates past what the rows themselves rescale in Alpaca's answers."""
    routed = _routed_through(rows)
    return sorted({day for day, _ in rows if routed is None or day > routed})


_HOLD_DATES_SQL = (
    "SELECT first_affected_date FROM bar_hold_current "
    "WHERE symbol = %s AND timeframe = '5m' AND reason = %s"
)


def require_split_row(conn: Any, symbol: str, since: date) -> None:
    """Without the row the re-selection keeps two scales. The row must answer the date the hold
    names (seam-dated rows sit up to MATCH_DAYS off; a hand hold names none: any row since the
    archive end), and the split list must show none of the name's splits still unrecorded."""
    with conn.cursor() as cur:
        cur.execute(_HOLD_DATES_SQL, (symbol, REASON_SPLIT_DOUBT))
        dates = [row[0] for row in cur.fetchall()]
    rows = [day for day, _ in split_gap.market_split_rows(conn).get(symbol, [])]
    for named in dates:
        if not any(
            day >= since if named is None else abs((day - named).days) <= split_gap.MATCH_DAYS
            for day in rows
        ):
            raise ValueError(
                f"{symbol}: no recorded split row for {named or f'any date since {since}'}: "
                "record it first, or --no-row REASON if the listing was wrong"
            )
    # a hand run may come before today's capture: yesterday's list is accepted
    listed, _ = read_split_list(conn, since, max_age_days=1)
    if any(r["symbol"] == symbol and r["status"] == split_gap.UNRECORDED for r in listed):
        raise ValueError(
            f"{symbol}: the split list still shows a split with no row: record it first, or "
            "--no-row REASON if the listing was wrong"
        )


def read_old_scale_sessions(cur: Any, symbol: str, since: date) -> int:
    """Sessions still on the old scale: answered before the split and rescaled by no row. Served
    time is all that says so; a vendor that restated early is counted too, and asking it again
    is harmless."""
    cur.execute(_SPLIT_ROWS_SQL, (symbol, since))
    rows = cur.fetchall()
    routed = _routed_through(rows)
    first = since if routed is None else max(since, routed + timedelta(days=1))
    worst = 0
    for day in split_dates_to_check(rows):
        cur.execute(_OLD_SCALE_SQL, (symbol, first, day, day))
        worst = max(worst, cur.fetchone()[0])
    return worst


def reselect(conn: Any, symbol: str) -> str:
    """Select the name's whole 5m series again: a split row rescales what lies before it."""
    with conn.cursor() as cur:
        params = read_raw_params(cur)
        cur.execute(_SERIES_START_SQL, (symbol,))
        first = cur.fetchone()[0]
    if first is None:
        return "no 5m raw rows"
    now = datetime.now(UTC)
    result = select_and_write(
        conn,
        symbols=[symbol],
        timeframe="5m",
        start=datetime.combine(first.date(), time.min, tzinfo=UTC),
        end=now,
        policy_rows=None,
        kind_order=params.kind_order,
        batch_rows=params.write.batch_rows,
        horizon=now,
    )
    if result.held:
        raise ValueError(f"{symbol}: selection still holds the series (another hold)")
    return (
        f"{result.new} new, {result.changed} changed, {result.dropped} removed, "
        f"{result.held_sessions} sessions held as unvouched"
    )


def release(conn: Any, symbol: str, *, why: str, since: date, no_row: str | None = None) -> str:
    """One transaction: check the row and the scale, release, re-select. Any failure keeps the
    hold."""
    with conn.transaction():
        if no_row is None:
            require_split_row(conn, symbol, since)
        with conn.cursor() as cur:
            if old := read_old_scale_sessions(cur, symbol, since):
                raise ValueError(
                    f"{symbol}: {old} Alpaca 5m sessions since {since} are on the old scale: "
                    "re-ask them and commit first"
                )
            if not release_split_hold(cur, symbol, why, _RECORDED_BY, no_row=no_row):
                raise LookupError(f"{symbol}: no open 5m split hold")
        return reselect(conn, symbol)


async def _hold(dsn: str, symbols: Sequence[str], cause: str, apply: bool) -> None:
    conn = await asyncpg.connect(dsn)
    try:
        for symbol in symbols:
            if not apply:
                print(f"{symbol}: would hold 5m ({cause})")
                continue
            hold_id = await record_hold(
                conn,
                symbol=symbol,
                timeframe="5m",
                reason=REASON_SPLIT_DOUBT,
                detail={"cause": cause},
                recorded_by=_RECORDED_BY,
            )
            print(f"{symbol}: {hold_id or 'already held'}")
    finally:
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--hold", nargs="+", metavar="SYM")
    action.add_argument("--release", metavar="SYM")
    parser.add_argument("--cause")
    parser.add_argument("--why")
    parser.add_argument("--no-row", metavar="REASON", help="release with no split row, and why")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    if args.hold:
        if not args.cause:
            parser.error("--hold needs --cause")
        asyncio.run(_hold(dsn, args.hold, args.cause, args.apply))
        return 0
    if not args.why:
        parser.error("--release needs --why")
    since = resolve_archive_end()
    with psycopg.connect(dsn) as conn:
        if not args.apply:
            if args.no_row is None:
                require_split_row(conn, args.release, since)
            with conn.cursor() as cur:
                old = read_old_scale_sessions(cur, args.release, since)
            print(f"{args.release}: {old} Alpaca 5m sessions on the old scale; nothing written")
            return 0
        print(
            f"{args.release}: released; {release(conn, args.release, why=args.why, since=since, no_row=args.no_row)}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
