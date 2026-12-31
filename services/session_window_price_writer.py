"""Sole writer of session_window_price (todo 442, migration 713).

One price a name and session: the mean of the 5-minute closes away from the open and the close
(src/intelligence/bars/window_price.py). The bars are ohlcv_raw put through the same selection and
split adjustment as canonical 5m (services/bar_selection.py); canonical 5m itself is not read. Each
name is one transaction that replaces its rows in [--start, --end). A build pins one split horizon;
passing it again skips the names already built at it. A name whose 5-minute and daily bars are not
on one split basis writes nothing, is reported, and fails the run at the end. Identity-doubted
names are left as they are.

    python -m services.session_window_price_writer --start 2003-09-01 --end 2026-01-01 [--apply]
    python -m services.session_window_price_writer --verify   # stored daily close against canonical

Without --apply every name's transaction is rolled back. --report appends one JSON line a name.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import asyncpg
import psycopg

from services.bar_selection import (
    canonical_winners,
    is_identity_doubted,
    read_selection,
    session_window,
)
from services.ohlcv_ingress_contract import read_raw_params
from src.config.apr_read import read_apr, read_apr_value
from src.config.settings import get_settings
from src.core.agent.base_batch import BaseBatch
from src.intelligence.bars.selection import session_date
from src.intelligence.bars.window_price import BasisMismatch, DailyBar, window_prices

_TIMEFRAME = "5m"
_LOCK_KEY = 6540442  # advisory lock: one build at a time (the table's one writer)
_APR_PREFIX = "infra.bars.window_price."
_SPLIT_SIZED_KEY = "infra.bars.split_gap.min_ratio"

_SYMBOLS_SQL = "SELECT symbol FROM instruments ORDER BY symbol"
_BUILT_SQL = (
    "SELECT DISTINCT symbol FROM session_window_price "
    "WHERE split_horizon = %s AND build_start = %s AND build_end = %s"
)
_DAILY_SQL = (
    'SELECT "timestamp", low, high, close FROM market_data_ohlcv_tradeable '
    'WHERE symbol = %s AND timeframe = \'1d\' AND "timestamp" >= %s AND "timestamp" < %s'
)
_DELETE_SQL = (
    "DELETE FROM session_window_price WHERE symbol = %s AND session_date >= %s "
    "AND session_date < %s"
)
_INSERT_SQL = (
    "INSERT INTO session_window_price (symbol, session_date, avg_close, n_bars, n_window_bars, "
    "daily_close, vendor, kind, split_horizon, build_start, build_end) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
)
_VERIFY_SQL = (
    "SELECT w.symbol, count(*) FROM session_window_price w "
    "LEFT JOIN market_data_ohlcv_tradeable d ON d.symbol = w.symbol AND d.timeframe = '1d' "
    "AND d.\"timestamp\" = (w.session_date::timestamp AT TIME ZONE 'UTC') "
    "WHERE d.close IS DISTINCT FROM w.daily_close GROUP BY w.symbol ORDER BY w.symbol"
)


@dataclass(frozen=True)
class WindowParams:
    open_offset_minutes: int
    close_offset_minutes: int
    tolerance_bp: float
    close_tolerance_bp: float
    close_run_sessions: int
    close_min_gap: float
    split_sized_ratio: float


@dataclass
class SymbolReport:
    symbol: str
    years: dict[int, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    identity_held: bool = False
    error: str | None = None

    def to_json(self) -> str:
        # not asdict(): it rebuilds each Counter from its pairs and json.dumps refuses the result
        return json.dumps(
            {
                "symbol": self.symbol,
                "years": {year: dict(counts) for year, counts in self.years.items()},
                "identity_held": self.identity_held,
                "error": self.error,
            }
        )


def to_build(symbols: Sequence[str], built: set[str], *, named: bool) -> list[str]:
    """A resume skips what this horizon and range already built; a named symbol is rebuilt."""
    return list(symbols) if named else [s for s in symbols if s not in built]


def read_params(cur: Any) -> WindowParams:
    values = read_apr(cur, patterns=[_APR_PREFIX + "%"])
    return WindowParams(
        open_offset_minutes=values[_APR_PREFIX + "open_offset_minutes"],
        close_offset_minutes=values[_APR_PREFIX + "close_offset_minutes"],
        tolerance_bp=values[_APR_PREFIX + "range_tolerance_bp"],
        close_tolerance_bp=values[_APR_PREFIX + "close_tolerance_bp"],
        close_run_sessions=values[_APR_PREFIX + "close_run_sessions"],
        close_min_gap=values[_APR_PREFIX + "close_min_gap"],
        split_sized_ratio=read_apr_value(cur, _SPLIT_SIZED_KEY),
    )


def read_daily_bars(cur: Any, symbol: str, start: date, end: date) -> dict[date, DailyBar]:
    """The canonical 1d bars of [start, end); a 1d stamp is its session date at 00:00 UTC."""
    cur.execute(
        _DAILY_SQL,
        (
            symbol,
            datetime(*start.timetuple()[:3], tzinfo=UTC),
            datetime(*end.timetuple()[:3], tzinfo=UTC),
        ),
    )
    return {ts.astimezone(UTC).date(): DailyBar(*bar) for ts, *bar in cur.fetchall()}


def build_symbol(
    cur: Any,
    symbol: str,
    start: date,
    end: date,
    params: WindowParams,
    kind_order: Mapping[str, int],
    horizon: datetime,
) -> SymbolReport:
    """Replace one name's rows of [start, end); a held or off-basis name is left with none, so no
    earlier build's rows pass as current. The caller holds the transaction."""
    report = SymbolReport(symbol)
    if is_identity_doubted(cur, symbol):
        report.identity_held = True
        cur.execute(_DELETE_SQL, (symbol, start, end))
        return report
    first, last = session_window(
        datetime(*start.timetuple()[:3], 12, tzinfo=UTC),
        datetime(*end.timetuple()[:3], tzinfo=UTC),
    )
    outcome, held_days = read_selection(
        cur, symbol, _TIMEFRAME, first, last, None, kind_order, horizon
    )
    winners = [w for w in outcome.winners if session_date(w.timestamp) not in held_days]
    winners = canonical_winners(cur, symbol, _TIMEFRAME, winners, horizon)
    daily = read_daily_bars(cur, symbol, start, end)
    try:
        out = window_prices(
            (w for w in winners if start <= session_date(w.timestamp) < end),
            daily,
            **asdict(params),
        )
    except BasisMismatch as error:
        report.error = str(error)
        cur.execute(_DELETE_SQL, (symbol, start, end))
        return report
    priced = {row.session_date for row in out.rows}
    for day in daily:
        counts = report.years[day.year]
        counts["daily_sessions"] += 1
        if day in priced:
            counts["written"] += 1
        else:
            counts["no_price"] += 1
        if day in held_days:
            counts["unvouched_held"] += 1
    for name, days in (
        ("outside_range", out.outside_range),
        ("no_daily_bar", out.no_daily_bar),
        ("off_close", out.off_close),
    ):
        for day in days:
            report.years[day.year][name] += 1
    cur.execute(_DELETE_SQL, (symbol, start, end))
    cur.executemany(
        _INSERT_SQL,
        [
            (
                r.symbol,
                r.session_date,
                r.avg_close,
                r.n_bars,
                r.n_window_bars,
                r.daily_close,
                r.vendor,
                r.kind,
                horizon,
                start,
                end,
            )
            for r in out.rows
        ],
    )
    return report


class SessionWindowPriceWriter(BaseBatch):
    job_name = "session-window-price-writer"
    compute_version = "window-price-v1"

    def __init__(
        self,
        db_dsn: str,
        *,
        start: date,
        end: date,
        horizon: datetime,
        symbols: Sequence[str] | None = None,
        apply: bool = False,
        report_path: Path | None = None,
    ) -> None:
        super().__init__(db_dsn)
        self._start, self._end, self._horizon = start, end, horizon
        self._symbols = symbols
        self._apply = apply
        self._report_path = report_path

    async def execute(self, pool: asyncpg.Pool) -> None:
        await asyncio.to_thread(self._build)

    def _build(self) -> None:
        failed: list[str] = []
        with psycopg.connect(self._db_dsn, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (_LOCK_KEY,))
            if not cur.fetchone()[0]:
                self.completion_status = "lock_held"
                return
            params = read_params(cur)
            kind_order = read_raw_params(cur).kind_order
            symbols = self._symbols
            named = symbols is not None
            if symbols is None:
                cur.execute(_SYMBOLS_SQL)
                symbols = [row[0] for row in cur.fetchall()]
            cur.execute(_BUILT_SQL, (self._horizon, self._start, self._end))
            built = {row[0] for row in cur.fetchall()}
            self.logger.info(
                "session_window_price.start",
                horizon=self._horizon.isoformat(),
                names=len(symbols),
                already_built=len(built),
                apply=self._apply,
            )
            for symbol in to_build(symbols, built, named=named):
                with conn.transaction(force_rollback=not self._apply):
                    report = build_symbol(
                        cur,
                        symbol,
                        self._start,
                        self._end,
                        params,
                        kind_order,
                        self._horizon,
                    )
                if report.error:
                    failed.append(symbol)
                    self.logger.error("session_window_price.off_basis", error=report.error)
                if self._report_path:
                    with self._report_path.open("a") as out:
                        out.write(report.to_json() + "\n")
        if failed:
            raise RuntimeError(f"{len(failed)} names off one split basis, none written: {failed}")


def verify(dsn: str) -> int:
    """Names whose stored daily close no longer matches canonical 1d; rebuild them."""
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(_VERIFY_SQL)
        stale = cur.fetchall()
    for symbol, rows in stale:
        print(f"stale {symbol}: {rows} rows")
    print(f"{len(stale)} names stale")
    return 1 if stale else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--horizon", type=datetime.fromisoformat, help="resume a pinned build")
    parser.add_argument("--symbols", help="comma separated; default every instrument")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    dsn = get_settings().database_url
    if args.verify:
        raise SystemExit(verify(dsn))
    if args.start is None or args.end is None:
        parser.error("--start and --end are required")
    if args.horizon is not None and args.horizon.tzinfo is None:
        parser.error("--horizon needs a UTC offset")
    asyncio.run(
        SessionWindowPriceWriter(
            dsn,
            start=args.start,
            end=args.end,
            horizon=args.horizon or datetime.now(UTC),
            symbols=args.symbols.split(",") if args.symbols else None,
            apply=args.apply,
            report_path=args.report,
        ).run()
    )


if __name__ == "__main__":
    main()
