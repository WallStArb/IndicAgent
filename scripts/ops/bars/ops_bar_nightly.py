"""Nightly bar capture leaf (todo 521 T4): vendor-native, scratch-free, one engine.

For every active instrument, pulls the recent tail straight from the vendor's
HistoryProvider leaf and writes it through the load engine -- no scratch, no
campaign: each page's request row lands with its bars, 5m is offered to ohlcv_raw
(``load_series``; selection decides canonical), and 1d is raw capture only
(``load_frame``, which moves the vendor's 1d ledger bounds by each page's
delta; the engine's writer fence refuses a 1d policy, so the nightly never
authors a daily). The ledger fetch status follows the request rows
(``_NightlySink.flush``).

The vendor is a CLI choice dispatched through the ``history_leaf`` factory and
the HistoryProvider protocol; a new capture vendor is one leaf plus one registry
entry, nothing here changes. For alpaca the tail is asked on the APR feed
(``infra.alpaca.data_feed``, sip since migration 513) and its rows carry that
feed's raw kind; a sip window ends ``infra.alpaca.sip_recent_lag_minutes``
before now because the free plan 403s a window reaching recent SIP data. Dry
run is the default: without --apply this plans
and prints, writing nothing -- but the leaf still runs against the vendor API,
so a dry run costs vendor requests by design: the nightly's real work is the
ask.

Complete bars only (second review of 191-07, finding 5): every page the leaf answers is split by
the vendor-agnostic rule (src/intelligence/bars/complete_bars.py) against the time the window was
asked (a lower bound on the answer) and the window's end. A bar still forming, or a session's
closing bar answered before the settle delay, is not offered to raw; its values go onto that
page's request row (ohlcv_request.partial_bars) and the next night asks it again.

Truthful ledger (todo 596, migration 581): each (symbol, timeframe) window is one ask. Every
answered page commits its request row (ask id, page index, terminal) in the same transaction as
that page's bars, a failed page's row is written after the symbol, and a dry run writes no
ledger row at all. A window the budget stopped before its terminal page is an incomplete ask
and fails the night (`unfinished`).

Frozen-out by the 2026-10-10 pull hold: nothing schedules this until the owner
reopens capture; the script exists so the reopen is a systemctl line, not a
build.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import sys
import time as _time
import uuid
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta

import pandas as pd
import psycopg
import structlog

from services.bar_load import LoadPolicy, LoadResult, load_frame, load_series, load_status
from services.bar_selection import read_cutovers
from services.complete_bar_gate import keep_complete, read_settle
from services.ohlcv_coverage_writer import (
    COVERAGE_OUTCOMES,
    fetch_status_for_outcome,
    record_fetch_outcome,
)
from services.ohlcv_ingress_contract import read_raw_params
from services.ohlcv_request_writer import RequestSink, new_fetch_run_id
from src.config.apr_read import read_apr_value
from src.config.settings import get_active_contracts, get_settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.capture_freshness import coverage_ratio, sessions_behind
from src.intelligence.bars.gap_plan import ANSWERED_OUTCOMES
from src.intelligence.bars.vendor_kind import (
    ALPACA_AS_TRADED_ADJUSTMENT,
    ALPACA_RAW_ADJUSTMENT,
    alpaca_kind_for_feed,
)
from src.observability.metrics import (
    JOB_COMPLETED_TOTAL,
    JOB_DURATION_SECONDS,
    flush_and_shutdown_metrics,
    point_gauge,
)
from src.observability.otel import OTelInitError, init_otel_providers
from src.providers import history_leaf
from src.providers.base import FetchBudget, HistoryRequest

CALLER_SINK = "{vendor}-nightly"
CALLER_5M = "{vendor}-nightly-5m"
CALLER_1D = "{vendor}-nightly-1d-raw"
# Matches the systemd unit suffix (indicagent-alpaca-nightly), the job label every oneshot emits.
_JOB = "alpaca-nightly"
# structlog goes to this file at info (CLAUDE.md logging rule; todo 598); journald keeps only the unit's
# start, stop and the one summary line printed at the end.
_LOG_FILE = "logs/ops_bar_nightly.log"
_logger = structlog.get_logger(__name__)
_SESSIONS_BEHIND = point_gauge(
    "data_capture_sessions_behind",
    "Completed NYSE sessions after the newest raw bar of a vendor and timeframe (0 is current)",
)
_OTHER_VENDOR_RTH = point_gauge(
    "data_capture_unselected_other_vendor_rth_slots",
    "Regular-hours slots of the night's touched spans that only another, unranked vendor holds",
)
_COVERAGE = point_gauge(
    "data_capture_coverage_ratio",
    "Fraction of the active universe whose newest raw bar reaches the last completed NYSE session",
)
# Per-name newest bars are read from this many recent days; a name older than that is not current.
_COVERAGE_LOOKBACK = timedelta(days=14)


def _apr_int(conn, key: str, default: int) -> int:
    """One sync APR read for the leaf's window knobs (config_state is the store)."""
    with conn.cursor() as cur:
        return int(read_apr_value(cur, key, default))


def _apr_str(conn, key: str, default: str) -> str:
    """The string sibling of _apr_int (the capture feed is a name, not a number)."""
    with conn.cursor() as cur:
        return str(read_apr_value(cur, key, default))


def request_end(now: datetime, data_feed: str | None, sip_lag_minutes: int) -> datetime:
    """The window end the nightly asks. Free-plan Alpaca 403s a feed=sip window ending within
    about 15 minutes of now (migration 513), so a sip window ends `sip_lag_minutes` earlier;
    every other feed and vendor ends at now."""
    if data_feed == "sip":
        return now - timedelta(minutes=sip_lag_minutes)
    return now


def _bars_frame(bars) -> pd.DataFrame:
    """Provider bars -> the engine's canonical frame (t, o, h, l, c, v). `t` is always a UTC
    datetime column, so an empty answer (a name the vendor no longer serves) loads zero rows."""
    return pd.DataFrame(
        {
            "t": pd.to_datetime([b.timestamp for b in bars], utc=True),
            "o": [b.open for b in bars],
            "h": [b.high for b in bars],
            "l": [b.low for b in bars],
            "c": [b.close for b in bars],
            "v": [b.volume for b in bars],
        }
    )


_TIMEFRAMES = ("5m", "1d")


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, got {number}")
    return number


def parse_timeframes(value: str | None) -> tuple[str, ...]:
    """The timeframes to ask, in nightly order: both by default; one for a history backfill
    (the 1d-only Alpaca history pull, 2026-10-27)."""
    if value is None:
        return _TIMEFRAMES
    asked = {part.strip() for part in value.split(",") if part.strip()}
    unknown = asked - set(_TIMEFRAMES)
    if unknown or not asked:
        raise ValueError(f"--timeframes takes a subset of {_TIMEFRAMES}, got {value!r}")
    return tuple(tf for tf in _TIMEFRAMES if tf in asked)


# The instant history windows are cut at: 06:00 UTC lies outside every US equity session,
# extended hours included (Alpaca serves 5m from 04:00 to 20:00 ET, at the latest 01:00 UTC),
# so no bar sits on or straddles a cut and no window holds a bar back as unfinished.
_WINDOW_CUT = time(6, 0, tzinfo=UTC)


def history_windows(first: date, end: date) -> list[tuple[datetime, datetime]]:
    """[first, end) as windows cut at each 1 January (06:00 UTC, _WINDOW_CUT): the re-ask asks
    history one calendar year at a time (a window of a few pages, so a stop loses little)."""
    if first >= end:
        raise ValueError(f"--start {first} must precede --end {end}")
    cuts = [first, *(date(year, 1, 1) for year in range(first.year + 1, end.year + 1)), end]
    return [
        (datetime.combine(a, _WINDOW_CUT), datetime.combine(b, _WINDOW_CUT))
        for a, b in zip(cuts, cuts[1:], strict=False)
        if a < b
    ]


# The asked windows of a series' complete asks that held nothing back (migration 581): a window
# one of them holds needs no new ask.
_COMPLETE_ASKS_SQL = """
SELECT ask_start, ask_end FROM ohlcv_ask_current
WHERE symbol = %s AND timeframe = %s AND source = %s AND route = %s
  AND complete AND NOT has_partial
"""


# The vendor ticker of a DB symbol that carries a `~` disambiguator (a reused ticker, todo 790):
# the text before the `~`, held per span by the point-in-time ticker map. A window outside every
# span of the symbol asks nothing, since the vendor would answer with whichever entity holds the
# ticker on that date.
_TICKER_SPANS_SQL = """
SELECT symbol, ticker, valid_from, valid_to FROM ticker_event_current
WHERE vendor = 'massive' AND retired_at IS NULL AND symbol = ANY(%s)
ORDER BY symbol, valid_from
"""

_SPAN_CHUNK = 500
TickerSpan = tuple[str, date, date | None]  # (vendor ticker, valid_from, valid_to EXCLUSIVE)


class NoTickerSpan(LookupError):
    """A `~` symbol with no ticker span: it is never asked under its base ticker."""


def load_ticker_spans(conn, symbols: list[str]) -> dict[str, list[TickerSpan]]:
    """The ticker spans of every symbol among `symbols` that has any (read in chunks of 500)."""
    unique = sorted(set(symbols))
    spans: dict[str, list[TickerSpan]] = {}
    with conn.cursor() as cur:
        for i in range(0, len(unique), _SPAN_CHUNK):
            cur.execute(_TICKER_SPANS_SQL, (unique[i : i + _SPAN_CHUNK],))
            for symbol, ticker, valid_from, valid_to in cur.fetchall():
                spans.setdefault(symbol, []).append((ticker, valid_from, valid_to))
    return spans


def vendor_asks(
    symbol: str,
    spans: list[TickerSpan] | None,
    windows: list[tuple[datetime, datetime]],
) -> list[tuple[str, datetime, datetime]]:
    """The (vendor ticker, start, end) asks of one DB symbol, cut at _WINDOW_CUT like the windows.

    A plain symbol always asks under its own symbol with its own windows; the one change is an
    upper clip at the valid_to of its last span when that span is closed (the name ended, and the
    ticker may belong to another entity since; valid_to is exclusive). A plain symbol with an open
    last span or no spans is unchanged. A `~` symbol asks, per span, each window clipped to
    [valid_from, valid_to) under the span's ticker; an empty intersection asks nothing. No span, or
    a window that intersects a closed span, raises NoTickerSpan: the leaf sends no as-of date, so a
    closed span's ticker would resolve to today's holder."""
    if "~" not in symbol:
        last = max(spans, key=lambda span: span[1]) if spans else None
        if last is None or last[2] is None:
            return [(symbol, start, end) for start, end in windows]
        upper = datetime.combine(last[2], _WINDOW_CUT)
        return [(symbol, start, min(end, upper)) for start, end in windows if start < upper]
    if not spans:
        raise NoTickerSpan(f"{symbol}: no ticker span, not asked under its base ticker")
    asks = []
    for ticker, valid_from, valid_to in spans:
        lower = datetime.combine(valid_from, _WINDOW_CUT)
        upper = None if valid_to is None else datetime.combine(valid_to, _WINDOW_CUT)
        for start, end in windows:
            clipped_start = max(start, lower)
            clipped_end = end if upper is None else min(end, upper)
            if clipped_start < clipped_end:
                if upper is not None:
                    raise NoTickerSpan(
                        f"{symbol}: a window meets the closed span of {ticker} to {valid_to}; "
                        "the leaf sends no as-of date, so it is not asked"
                    )
                asks.append((ticker, clipped_start, clipped_end))
    return sorted(asks, key=lambda ask: ask[1])


def ask_basis(
    cutovers: dict[tuple[str, str], date],
    symbol: str,
    timeframe: str,
    data_feed: str,
    *,
    as_traded: bool = False,
    window: tuple[datetime, datetime] | None = None,
) -> tuple[str, str]:
    """(adjustment asked, raw kind written) of one (symbol, timeframe) ask, from one lookup.

    A series with a cutover record in force (`cutovers`, the reader selection uses) is asked
    as traded and stored as sip_raw; every other series, and one after a revert, is asked split
    and stored as sip_rth. `as_traded` forces the first for a history re-ask. The ask and the
    stored kind both come from this return, so a row is never stored under a kind it was not
    asked for. With a `window`, the record applies from its `from_session` on: a window wholly
    before it is asked split (selection reads sip_rth there), one straddling it is refused."""
    record = cutovers.get((symbol, timeframe))
    in_force = record is not None
    if in_force and window is not None:
        if window[1].date() <= record:
            in_force = False
        elif window[0].date() < record:
            raise SystemExit(
                f"{symbol} {timeframe} window {window[0]:%Y-%m-%d}..{window[1]:%Y-%m-%d} straddles "
                f"the cutover from_session {record}: split the window at that session"
            )
    adjustment = ALPACA_AS_TRADED_ADJUSTMENT if as_traded or in_force else ALPACA_RAW_ADJUSTMENT
    return adjustment, alpaca_kind_for_feed(data_feed, adjustment)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vendor", default="alpaca", help="capture vendor (default alpaca)")
    parser.add_argument("--days", type=int, default=None, help="window; default the APR key")
    parser.add_argument("--symbols", nargs="*", help="subset; default every active instrument")
    parser.add_argument(
        "--timeframes", default=None, help="comma-separated subset of 5m,1d; default both"
    )
    parser.add_argument(
        "--start",
        type=date.fromisoformat,
        default=None,
        help="history re-ask: first UTC date (with --end; asked one calendar year per window)",
    )
    parser.add_argument(
        "--end",
        type=date.fromisoformat,
        default=None,
        help="history re-ask: end UTC date, exclusive",
    )
    parser.add_argument(
        "--skip-complete",
        action="store_true",
        help="skip a window a complete ask already answered (resume a stopped re-ask)",
    )
    parser.add_argument(
        "--as-traded",
        action="store_true",
        help="ask 5m as traded (adjustment none, stored sip_raw) whatever the cutover records "
        "say; a --symbols history re-ask only (needs --start and --end)",
    )
    parser.add_argument(
        "--deadline-minutes",
        type=_positive,
        default=None,
        help="the run's wall-clock budget; default the APR key",
    )
    parser.add_argument(
        "--max-requests",
        type=_positive,
        default=None,
        help="the request cap of each window; default the APR key",
    )
    parser.add_argument("--apply", action="store_true", help="write; default plans and prints")
    parser.add_argument(
        "--list-asks",
        action="store_true",
        help="print each (symbol, vendor ticker, start, end) ask and exit; no vendor call, no write",
    )
    args = parser.parse_args()
    timeframes = parse_timeframes(args.timeframes)
    if (args.start is None) != (args.end is None):
        parser.error("--start and --end go together")
    if args.start is not None and args.days is not None:
        parser.error("--days is the nightly tail; a history re-ask takes --start/--end only")
    if args.start is not None and args.start >= args.end:
        parser.error(f"--start {args.start} must precede --end {args.end}")
    if args.as_traded and not (args.symbols and args.start is not None):
        parser.error("--as-traded is a history re-ask: it needs --symbols and --start")
    if args.as_traded and "1d" in timeframes:
        parser.error("--as-traded is 5m only: 1d follows a 1d cutover record, none exist")
    if args.as_traded and args.skip_complete:
        # the ask ledger does not record the adjustment, so a split answer would read as complete
        parser.error("--as-traded cannot --skip-complete: a complete split ask would be skipped")
    if args.list_asks and args.apply:
        parser.error("--list-asks plans only; it does not take --apply")

    setup_service_logging(_LOG_FILE)
    settings = get_settings()
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError as error:
        # Capture must not die with its collector; the miss shows as an absent completion.
        print(f"otel init failed, running without metrics: {error}", file=sys.stderr)
    started = _time.monotonic()
    freshness: dict[str, int | None] = {}
    coverage: dict[str, float | None] = {}
    conn = None
    try:
        conn = psycopg.connect(settings.database_url, autocommit=True)
        # Alpaca only: the feed the tail is asked on (APR, migrations 511 and 513) and the raw
        # kind that basis is written under; a sip window ends before the recent-SIP horizon.
        data_feed = (
            _apr_str(conn, "infra.alpaca.data_feed", "sip") if args.vendor == "alpaca" else None
        )
        end = request_end(
            datetime.now(UTC),
            data_feed,
            _apr_int(conn, "infra.alpaca.sip_recent_lag_minutes", 20),
        )
        if args.start is not None:
            windows = history_windows(args.start, args.end)
            if windows[-1][1] > end:
                raise SystemExit(f"--end {args.end} reaches past the ask horizon {end}")
        else:
            days = args.days or _apr_int(conn, "infra.alpaca.nightly_window_days", 5)
            windows = [(end - timedelta(days=days), end)]
        with conn.cursor() as cur:
            params = read_raw_params(cur)
            settle = read_settle(cur)
        universe = args.symbols or [
            instrument.symbol for instrument in get_active_contracts(settings, dimension="backfill")
        ]
        if args.list_asks:
            return _print_asks(conn, universe, windows)
        sink = _NightlySink(
            RequestSink(conn, caller=CALLER_SINK.format(vendor=args.vendor), source=args.vendor),
            conn,
            provider=args.vendor,
        )
        policy_5m = LoadPolicy(
            vendor=args.vendor,
            timeframe="5m",
            caller=CALLER_5M.format(vendor=args.vendor),
            kind=alpaca_kind_for_feed(data_feed, ALPACA_RAW_ADJUSTMENT) if data_feed else None,
        )
        leaf_kwargs = {
            "rate_limit_max_requests": _apr_int(conn, "infra.alpaca.rate_limit_max_requests", 190),
            "on_request": sink.on_request,
            "on_page": sink.on_page,
            "fetch_run_id": new_fetch_run_id(),
        }
        if data_feed is not None:
            leaf_kwargs["data_feed"] = data_feed
        leaf = history_leaf(args.vendor, settings, **leaf_kwargs)
        summary = asyncio.run(
            _run(
                leaf,
                conn,
                sink,
                policy_5m,
                params,
                settle,
                universe,
                windows,
                args.apply,
                FetchBudget(
                    deadline=datetime.now(UTC)
                    + timedelta(
                        minutes=(
                            _apr_int(conn, "infra.alpaca.nightly_deadline_minutes", 60)
                            if args.deadline_minutes is None
                            else args.deadline_minutes
                        )
                    ),
                    max_requests=(
                        _apr_int(conn, "infra.alpaca.nightly_max_requests", 4000)
                        if args.max_requests is None
                        else args.max_requests
                    ),
                ),
                timeframes=timeframes,
                skip_complete=args.skip_complete,
                data_feed=data_feed,
                as_traded=args.as_traded,
            )
        )
        if args.apply:
            try:
                freshness = capture_freshness(conn, args.vendor, policy_5m.kind, timeframes)
                if not args.symbols:  # a --symbols subset would overwrite the universe-wide gauge
                    coverage = capture_coverage(
                        conn, args.vendor, policy_5m.kind, timeframes, universe
                    )
            except Exception as error:
                # The capture is done; a failed freshness read leaves the gauge absent and never
                # changes the summary or the exit code.
                print(f"capture freshness unavailable: {error}", file=sys.stderr)
    except Exception:
        if args.apply:
            emit_run_metrics(
                "failure", _time.monotonic() - started, freshness, args.vendor, coverage
            )
        raise
    finally:
        if conn is not None:
            conn.close()

    print(summary_line(summary, apply=args.apply))
    code = exit_code(summary)
    if args.apply:
        # A partial night (exit 1) is re-asked by the next timer fire, so it is not a failure to
        # page: `failure` is a crash. The missed and behind alerts watch the rest.
        emit_run_metrics(
            "partial" if code else "success",
            _time.monotonic() - started,
            freshness,
            args.vendor,
            coverage,
            nightly_other_vendor_rth(summary, args.symbols, args.start, timeframes),
        )
    return code


def capture_freshness(
    conn, vendor: str, kind: str | None, timeframes: tuple[str, ...]
) -> dict[str, int | None]:
    """Sessions the newest raw bar of each timeframe trails the last completed NYSE session.

    The kind filter keeps other feeds out of the count. The newest bar over the whole universe
    reads current while one name is current, so a partial capture is not caught (limitation).
    """
    now = datetime.now(UTC)
    behind: dict[str, int | None] = {}
    with conn.cursor() as cur:
        for timeframe in timeframes:
            cur.execute(
                'SELECT max("timestamp") FROM ohlcv_raw '
                "WHERE vendor = %s AND timeframe = %s AND (%s::text IS NULL OR kind = %s)",
                (vendor, timeframe, kind, kind),
            )
            behind[timeframe] = sessions_behind(cur.fetchone()[0], now)
    return behind


def capture_coverage(
    conn, vendor: str, kind: str | None, timeframes: tuple[str, ...], universe: list[str]
) -> dict[str, float | None]:
    """Per timeframe, the fraction of `universe` whose newest raw bar reaches the last completed
    session (a name never captured counts as not current)."""
    now = datetime.now(UTC)
    ratios: dict[str, float | None] = {}
    with conn.cursor() as cur:
        for timeframe in timeframes:
            cur.execute(
                'SELECT symbol, max("timestamp") FROM ohlcv_raw '
                "WHERE vendor = %s AND timeframe = %s AND (%s::text IS NULL OR kind = %s) "
                'AND "timestamp" >= %s GROUP BY symbol',
                (vendor, timeframe, kind, kind, now - _COVERAGE_LOOKBACK),
            )
            ratios[timeframe] = coverage_ratio(dict(cur.fetchall()), universe, now)
    return ratios


def nightly_other_vendor_rth(
    summary: dict, symbols: list[str] | None, start: date | None, timeframes: tuple[str, ...]
) -> int | None:
    """The count the gauge takes, None for a run that would overwrite the night's value: a
    --symbols subset, a --start history re-ask, or no 5m pages (the only ones that count)."""
    if symbols or start is not None or "5m" not in timeframes:
        return None
    return summary["unselected_other_vendor_rth"]


def emit_run_metrics(
    status: str,
    elapsed_s: float,
    freshness: dict[str, int | None],
    vendor: str,
    coverage: dict[str, float | None] | None = None,
    other_vendor_rth: int | None = None,
) -> None:
    """job_completed_total and job_duration_seconds, plus the freshness gauge per timeframe.

    A timeframe with no raw rows publishes nothing (the missed-run alert is the witness), never 0.
    """
    attrs = {"job": _JOB, "status": status}
    JOB_COMPLETED_TOTAL.add(1, attrs)
    JOB_DURATION_SECONDS.record(elapsed_s, attrs)
    for timeframe, behind in freshness.items():
        if behind is not None:
            _SESSIONS_BEHIND.set(behind, {"vendor": vendor, "timeframe": timeframe})
    for timeframe, ratio in (coverage or {}).items():
        if ratio is not None:
            _COVERAGE.set(ratio, {"vendor": vendor, "timeframe": timeframe})
    if other_vendor_rth is not None:  # None: the run crashed, the count is partial
        _OTHER_VENDOR_RTH.set(other_vendor_rth, {"vendor": vendor})
    flush_and_shutdown_metrics()


class _NightlySink:
    """The nightly's ledger: request rows from the leaf and the bars of each page it answered.

    Each answered page commits its ohlcv_request row together with that page's bars (todo 596:
    the row is then the proof its bars were stored) through the page store (`_PageStore`), the
    handler `on_page` routes to. A page's bars still forming are held back onto its own row
    (partial_bars). A failed or timed-out page has no bars; its row stays buffered and `flush`
    writes it. A dry run writes no ledger row: `flush` then discards the buffer. The ledger
    fetch status follows the request rows that were written: a failed page counts when it is
    reported, an answered page only once it is stored, and each written flush records the
    newest of them per series, the value a coverage rebuild reads from ohlcv_request."""

    def __init__(self, sink: RequestSink, conn, *, provider: str) -> None:
        self._sink = sink
        self._conn = conn
        self._provider = provider
        self._newest: dict[tuple[str, str], tuple[datetime, str]] = {}  # newest status per series
        self.store = None  # the _PageStore answered pages go to; _run sets it
        # (vendor ticker, DB symbol) of the ask in flight; _run sets it per ask, never globally:
        # two DB symbols can share a ticker over different spans.
        self.alias: tuple[str, str] | None = None

    def _as_db_symbol(self, record):
        """The record of a `~` symbol's ask carries the vendor ticker the leaf asked; the ledger,
        the page store and the fetch status key on the DB symbol."""
        if self.alias is None or self.alias[0] == self.alias[1] or record.symbol != self.alias[0]:
            return record  # a plain symbol is its own ticker: the record is untouched
        return dataclasses.replace(record, symbol=self.alias[1])

    def on_request(self, record) -> None:
        record = self._as_db_symbol(record)
        self._sink.on_request(record)
        if record.outcome not in ANSWERED_OUTCOMES:
            self.stored(record)  # a failed page's row is all there is to store

    def on_page(self, record, bars) -> None:
        """Store one answered page. If storing fails, its answered row must never be written
        without its bars: the row is dropped from the buffer and a failed row for the same page
        takes its place (it is written with the symbol's flush), then the error propagates."""
        if self.store is None:
            raise RuntimeError("an answered page arrived with no page store set")
        record = self._as_db_symbol(record)
        try:
            self.store.load(record, bars, self)
        except Exception as error:
            self._sink.take_requests([record.request_id])
            self.on_request(
                type(record)(
                    **{
                        **vars(record),
                        "request_id": str(uuid.uuid4()),
                        "outcome": "failed",
                        "terminal": False,
                        "n_bars": 0,
                        "error_text": f"store failed: {type(error).__name__}: {error}"[:500],
                        "answered_at": datetime.now(UTC),
                    }
                )
            )
            raise

    def stored(self, record) -> None:
        """Count `record` toward its series' newest fetch status."""
        status = fetch_status_for_outcome(record.outcome)
        key = (record.symbol, record.timeframe)
        if status is not None and (
            key not in self._newest or record.answered_at >= self._newest[key][0]
        ):
            self._newest[key] = (record.answered_at, status)

    def note_partial(self, request_id, partial_text: str) -> None:
        self._sink.note_partial(request_id, partial_text)

    def take(self, request_id) -> list[tuple]:
        """The buffered row of one answered page, removed so it commits with the page's bars.
        Exactly one row, or it raises: bars must never commit without their ledger row."""
        rows = self._sink.take_requests([request_id])
        if len(rows) != 1:
            raise RuntimeError(f"request {request_id}: {len(rows)} buffered rows, expected 1")
        return rows

    def flush(self, *, write: bool) -> int:
        if not write:
            self._sink.discard()
            self._newest.clear()
            return 0
        n_requests = self._sink.flush()
        if self._sink.pending() == 0 and self._newest:
            with self._conn.transaction():
                with self._conn.cursor() as cur:
                    cur.execute("SET LOCAL ROLE bar_derivation_writer")
                    for (symbol, timeframe), (answered_at, status) in self._newest.items():
                        record_fetch_outcome(
                            cur, symbol, timeframe, status, answered_at, provider=self._provider
                        )
            committed = Counter((tf, status) for (_, tf), (_, status) in self._newest.items())
            for (timeframe, status), n in committed.items():
                COVERAGE_OUTCOMES.add(
                    n, {"provider": self._provider, "timeframe": timeframe, "status": status}
                )
            self._newest.clear()
        return n_requests


_SUMMARY_KEYS = (
    "pages",
    "skipped",
    "authored",
    "raw_1d",
    "new",
    "changed",
    "unchanged",
    "errors",
    "unfinished",
    "flagged",
    "basis_flagged",
    "superseded",
    "unselected",
    "unselected_other_vendor",
    "unselected_other_vendor_rth",
    "excluded",
    "partial",
)


def summary_line(summary: dict, *, apply: bool) -> str:
    status = load_status(
        apply=apply, unselected=summary["unselected"], basis_flagged=summary["basis_flagged"]
    )
    return (
        f"{status}: {summary['pages']} pages, {summary['skipped']} windows already answered, "
        f"{summary['authored']} 5m rows offered to raw, {summary['raw_1d']} 1d rows offered to "
        f"raw ({summary['new']} new, {summary['changed']} changed, "
        f"{summary['unchanged']} unchanged), {summary['errors']} errors, "
        f"{summary['unfinished']} windows unfinished, "
        f"{summary['flagged']} restatement-flagged series "
        f"({summary['basis_flagged']} basis-change), "
        f"{summary['superseded']} offers superseded by a newer serve, "
        f"{summary['unselected']} unselected slots, "
        f"{summary['unselected_other_vendor']} unselected slots of other vendors "
        f"({summary['unselected_other_vendor_rth']} in regular hours), "
        f"{summary['excluded']} excluded (never-selected "
        f"kinds), {summary['partial']} incomplete bars held back"
    )


def exit_code(summary: dict) -> int:
    """Non-zero for an error, a window the budget left unfinished (its ask is incomplete), an
    unselected slot (rows that landed in raw with no canonical winner are not a clean night) or
    a basis-change restatement flag (the write landed, D-191-N, but the night is partial until
    the flag is reviewed; fourth review of 191-07, finding 2). A share-only flag is reported,
    never a failure."""
    failed = (
        summary["errors"]
        or summary["unfinished"]
        or summary["unselected"]
        or summary["basis_flagged"]
    )
    return 1 if failed else 0


class _PageStore:
    """Stores one answered page: its complete bars offered with the page's own request row in
    one transaction (5m through the policy, 1d raw capture only); a dry run counts what it
    would offer and writes nothing. `asked_at` is when the current window was asked and `end`
    its end (_run sets both per window), what the complete-bar rule splits against."""

    def __init__(self, conn, policy_5m, params, settle, write: bool, summary: dict):
        self.conn = conn
        self.policy_5m = policy_5m
        self.params = params
        self.settle = settle
        self.write = write
        self.summary = summary
        self.asked_at: datetime | None = None
        self.end: datetime | None = None  # the current window's end
        # The 5m raw kind of the ask in flight (_run sets it per ask from ask_basis); None keeps
        # the policy's own kind.
        self.kind_5m: str | None = None

    def load(self, record, bars, sink) -> None:
        summary, policy = self.summary, self.policy_5m
        if self.kind_5m is not None and record.timeframe == "5m":
            policy = dataclasses.replace(policy, kind=self.kind_5m)
        complete, partial, partial_text = keep_complete(
            bars,
            record.timeframe,
            answered_at=self.asked_at,
            request_end=self.end,
            settle=self.settle,
            symbol=record.symbol,
            caller=policy.caller,
        )
        if partial_text is not None:
            sink.note_partial(record.request_id, partial_text)
        request_rows = sink.take(record.request_id)
        frame = _bars_frame(complete)
        if record.timeframe == "5m":
            result = load_series(
                self.conn,
                policy,
                record.symbol,
                frame,
                params=self.params,
                write=self.write,
                answered_at=record.answered_at,
                request_rows=request_rows,
            )
            summary["authored"] += result.n_offered
            summary["unselected"] += result.n_unselected
            summary["unselected_other_vendor"] += result.n_unselected_other_vendor
            summary["unselected_other_vendor_rth"] += result.n_unselected_other_vendor_rth
            summary["excluded"] += result.n_excluded
        elif self.write:
            result = load_frame(
                self.conn,
                record.symbol,
                frame,
                vendor=policy.vendor,
                timeframe="1d",
                caller=CALLER_1D.format(vendor=policy.vendor),
                write=True,
                answered_at=record.answered_at,
                params=self.params,
                kind=self.policy_5m.kind,  # 1d stays split / sip_rth (no 1d cutover record)
                request_rows=request_rows,
            )
            summary["raw_1d"] += result.n_offered
        else:
            result = LoadResult()
        sink.stored(record)
        summary["pages"] += 1
        summary["partial"] += len(partial)
        summary["new"] += result.n_new
        summary["changed"] += result.n_changed
        summary["unchanged"] += result.n_unchanged
        summary["flagged"] += result.n_flagged_series
        summary["basis_flagged"] += result.n_basis_flagged
        summary["superseded"] += result.n_superseded


async def _run(
    leaf,
    conn,
    sink,
    policy_5m,
    params,
    settle,
    universe,
    windows,
    write: bool,
    budget,
    *,
    timeframes: tuple[str, ...] = _TIMEFRAMES,
    skip_complete: bool = False,
    data_feed: str | None = None,
    as_traded: bool = False,
) -> dict:
    """Ask each (symbol, timeframe, window) once. The leaf hands every answered page to the
    sink's page store, which stores it with its ledger row; a window the budget stopped before
    its terminal page is counted unfinished (its ask is incomplete in the ledger), and with
    `skip_complete` a window a complete ask already holds is not asked again (the resume rule
    of a history re-ask: rerun the same command)."""
    if skip_complete and data_feed is not None:
        _refuse_skip_complete_over_records(conn, universe, timeframes)
    spans = load_ticker_spans(
        conn, universe
    )  # before connect: a failed read leaves nothing to close
    await leaf.connect()
    summary = dict.fromkeys(_SUMMARY_KEYS, 0)
    sink.store = _PageStore(conn, policy_5m, params, settle, write, summary)
    try:
        for symbol in universe:
            try:
                asks = vendor_asks(symbol, spans.get(symbol), windows)
            except NoTickerSpan as error:
                summary["errors"] += 1
                _logger.warning("ops_bar_nightly.no_ticker_span", symbol=symbol, error=str(error))
                continue
            if not asks:
                _logger.info("ops_bar_nightly.no_ask_in_span", symbol=symbol)
            for timeframe in timeframes:
                answered = _complete_asks(conn, leaf, symbol, timeframe) if skip_complete else []
                # 1d follows only a 1d cutover record (none exist): split / sip_rth, as before
                cutovers = (
                    _cutovers_in_force(conn, symbol, timeframe, as_traded)
                    if data_feed is not None
                    else {}
                )
                for ticker, start, end in asks:
                    adjustment, kind = ALPACA_RAW_ADJUSTMENT, None
                    if data_feed is not None:
                        adjustment, kind = ask_basis(
                            cutovers,
                            symbol,
                            timeframe,
                            data_feed,
                            as_traded=as_traded and timeframe == "5m",
                            window=(start, end),
                        )
                    sink.store.kind_5m = kind if timeframe == "5m" else None
                    if any(a <= start and end <= b for a, b in answered):
                        summary["skipped"] += 1
                        continue
                    sink.store.asked_at, sink.store.end = datetime.now(UTC), end
                    sink.alias = (ticker, symbol)
                    try:
                        page = await leaf.fetch_ohlcv(
                            HistoryRequest(
                                symbol=ticker,
                                timeframe=timeframe,
                                start=start,
                                end=end,
                                adjustment=adjustment,
                                rth_only=timeframe == "5m",
                            ),
                            budget,
                        )
                    except Exception as error:  # noqa: BLE001 - one window fails, the run continues
                        summary["errors"] += 1
                        _logger.warning(
                            "ops_bar_nightly.window_failed",
                            symbol=symbol,
                            ticker=ticker,
                            timeframe=timeframe,
                            start=f"{start:%Y-%m-%d}",
                            error=f"{type(error).__name__}: {error}",
                        )
                        continue
                    finally:
                        sink.alias = None  # per ask, whether it answered or raised
                    if page.next_window_start is not None:
                        summary["unfinished"] += 1
            sink.flush(write=write)
    finally:
        await leaf.close()
    return summary


def _cutovers_in_force(
    conn, symbol: str, timeframe: str, as_traded: bool
) -> dict[tuple[str, str], date]:
    """The cutover record in force now for a 5m series (selection's reader); nothing for 1d,
    which follows only a 1d record and none exist, and nothing under --as-traded, which forces
    the basis without a lookup."""
    if timeframe != "5m" or as_traded:
        return {}
    with conn.cursor() as cur:
        return read_cutovers(cur, symbol, timeframe, datetime.now(UTC))


def _refuse_skip_complete_over_records(
    conn, universe: list[str], timeframes: tuple[str, ...]
) -> None:
    """Exit nonzero, before any ask, when --skip-complete meets a name with a cutover record in
    force. The resume rule keys on symbol, timeframe, source and route, not on adjustment, so a
    window answered as split would be skipped for a name now asked as traded."""
    held = sorted(
        {
            symbol
            for symbol in universe
            for timeframe in timeframes
            if _cutovers_in_force(conn, symbol, timeframe, False)
        }
    )
    if held:
        raise SystemExit(
            f"--skip-complete refused: {held} hold a cutover record in force; the resume rule "
            "keys on symbol, timeframe, source and route, not on adjustment, so a window "
            "answered as split would be skipped for a name now asked as traded"
        )


def _print_asks(conn, universe: list[str], windows: list[tuple[datetime, datetime]]) -> int:
    """The planned asks, one line each: DB symbol, vendor ticker, start, end. Reads the ticker map
    only; a `~` symbol with no span prints `NO-SPAN` and the exit code is 1."""
    spans = load_ticker_spans(conn, universe)
    failed = 0
    for symbol in universe:
        try:
            asks = vendor_asks(symbol, spans.get(symbol), windows)
        except NoTickerSpan:
            print(f"{symbol}\tNO-SPAN")
            failed += 1
            continue
        if not asks:
            print(f"{symbol}\t-\toutside every span")
        for ticker, start, end in asks:
            print(f"{symbol}\t{ticker}\t{start:%Y-%m-%dT%H:%MZ}\t{end:%Y-%m-%dT%H:%MZ}")
    return 1 if failed else 0


def _complete_asks(conn, leaf, symbol: str, timeframe: str) -> list[tuple[datetime, datetime]]:
    """The asked windows of this series' complete asks (the leaf's vendor and feed), read once
    per series for the resume rule."""
    with conn.cursor() as cur:
        cur.execute(_COMPLETE_ASKS_SQL, (symbol, timeframe, leaf.name, leaf.route))
        return cur.fetchall()


if __name__ == "__main__":
    sys.exit(main())
