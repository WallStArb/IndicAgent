"""One pure definition of a missing bar (plan 185-18 task 1a, todo 462; design:
docs/plans/2026-09-29-intraday-bar-store-redesign.md change 2).

What a stored bar record already answers, shared by every reader (derivation, integrity,
reconciliation). A slot is covered when:

- a stored observation exists for it (the archive for 15m/1h,
  market_data_ohlcv for 5m; the SQL readers pick the table), or
- the whole bar lies inside an answered SMART TRADES request window whose
  outcome is `bars` (corroborated by a stored row in the window, enforced in
  the loaders' SQL, so a lost insert never looks covered) or a definitive
  `no_data` (timeout and failed never cover), or -- 5m only, todo 565/567 --
  the whole bar lies inside the requested range of an applied Alpaca load (a
  SIP aggregate bar exists only where a trade printed, so a no-trade slot in
  a loaded range is the vendor's answer) or inside an answered Alpaca SIP
  5Min request window (same bars-corroborated / no_data rule), or
- its start lies inside a provider-verified ohlcv_empty_history span that is
  fresh and sufficiently confirmed.

Pure by construction: no connection, no clock. Datetimes arrive as data.
"""

from __future__ import annotations

import json
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

# A request answer only covers its window when the provider definitively
# served bars (corroborated by a stored row, in the loaders' SQL) or
# definitively served nothing. timeout and failed never cover.
ANSWERED_OUTCOMES: tuple[str, ...] = ("bars", "no_data")
# The stored-bar route whose answers the coverage rule trusts (D-20: venue
# routes widen this set where venue fallback applies; 1d-only today).
COVERAGE_ROUTE = "SMART"
COVERAGE_WHAT_TO_SHOW = "TRADES"
# An applied vendor load answers every slot of the range it requested (ohlcv_load, requested_end
# inclusive). The canonical 5m vendor is Alpaca SIP, which serves a bar only for a slot in which a
# trade printed: a slot inside a successfully loaded range with no bar is the vendor's answer
# (no trade), not a gap. Only the Alpaca load whose destination is the RTH grid counts: the
# `archive` destination holds the extended-hours rows of the same ranges and says nothing about
# RTH slots. IBKR years keep the request-window rule (a stored row corroborates it); a refused or
# failed load is not an answer.
LOAD_COVERAGE_SOURCES: tuple[str, ...] = ("alpaca",)
LOAD_COVERAGE_OUTCOMES: tuple[str, ...] = ("applied",)
LOAD_COVERAGE_DESTINATIONS: tuple[str, ...] = ("market_data_ohlcv", "raw")
# Raw kinds that answer a different question than the daily TRADES bar and so never cover a 1d
# session, never move a 1d series' currency and never count in its coverage bounds: the
# dividend-adjusted series (it also holds forming bars). One definition for the planner, the
# fetch queue's currency read and the coverage ledger.
DAILY_NOT_COVERAGE_KINDS: tuple[str, ...] = ("smart_adjusted",)
# The Alpaca nightly's request rows are coverage evidence too (todo 567): source alpaca,
# route SIP, what_to_show 5Min, same bars-corroborated-or-no_data rule as the IBKR windows.
# The IEX route never counts: its rows are raw-only and never selected (todo 521). One
# (source, route, what_to_show) constant for the planner and the audit
# (services/bar_reconciliation_audit.py), so both read one definition of answered, a route
# pairs with its own source and what_to_show, and no reader counts a foreign vendor's rows.
ALPACA_COVERAGE_SOURCE = "alpaca"
ALPACA_COVERAGE_ROUTE = "SIP"
ALPACA_COVERAGE_WHAT_TO_SHOW = "5Min"
COVERAGE_EVIDENCE: tuple[tuple[str, str, str], ...] = (
    ("ibkr", COVERAGE_ROUTE, COVERAGE_WHAT_TO_SHOW),
    (ALPACA_COVERAGE_SOURCE, ALPACA_COVERAGE_ROUTE, ALPACA_COVERAGE_WHAT_TO_SHOW),
)

# IBKR serves NYSE 15m/1h on its own RTH grid (a 09:30 partial 1h bar then clock hours --
# 13:30, 14:00, 15:00 UTC in summer, 14:30, 15:00, 16:00 in winter; :00/:15/:30/:45 at 15m), so
# those timeframes' expected slots are session-anchored rather than on-the-hour UTC (plan 12's
# 42-name hole). The 1h grid is verified against stored AAPL stamps on 2026-07-14, 2026-01-14
# and the 2025-11-28 half day.
_RTH_GRID_TFS = frozenset({"15m", "1h"})
_GRID_TF_MINUTES = {"5m": 5, "15m": 15, "1h": 60}


@dataclass(frozen=True)
class AnsweredWindows:
    """Merged provider-answered request windows for one (symbol, timeframe)."""

    starts: tuple[datetime, ...] = ()
    ends: tuple[datetime, ...] = ()
    # Slots an answer served as an incomplete bar (ohlcv_request.partial_bars, migration 479):
    # never covered, whatever window holds them, so the planner asks them again.
    partial: frozenset[datetime] = frozenset()

    def __bool__(self) -> bool:
        return bool(self.starts)

    @classmethod
    def from_rows(
        cls,
        rows: Iterable[tuple[datetime, datetime]],
        partial: Iterable[datetime] = (),
    ) -> AnsweredWindows:
        """Merge overlapping or touching (window_start, window_end) rows."""
        merged: list[tuple[datetime, datetime]] = []
        for start, end in sorted(row for row in rows if row[1] > row[0]):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        return cls(tuple(s for s, _ in merged), tuple(e for _, e in merged), frozenset(partial))

    def covers(self, slot: datetime, interval: timedelta) -> bool:
        """True when the whole bar starting at `slot` lies inside a window."""
        if not self.starts or slot in self.partial:
            return False
        i = bisect_right(self.starts, slot) - 1
        return i >= 0 and slot + interval <= self.ends[i]


def load_range_windows(
    ranges: Iterable[tuple[date, date]],
) -> list[tuple[datetime, datetime]]:
    """Applied-load date ranges as (window_start, window_end) UTC datetimes for AnsweredWindows.

    `requested_end` is inclusive, so a window runs from midnight UTC of the first day to midnight
    UTC after the last. A NYSE session never crosses UTC midnight, so no slot straddles an edge.
    A day without a session holds no expected slot and so is never counted by a window.
    """
    return [
        (
            datetime.combine(first_day, time.min, tzinfo=UTC),
            datetime.combine(last_day + timedelta(days=1), time.min, tzinfo=UTC),
        )
        for first_day, last_day in ranges
        if last_day >= first_day
    ]


def request_ts(value: datetime | str) -> datetime:
    """A request timestamp as aware UTC: naive is UTC by contract (psycopg), str is ISO."""
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value)
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _partial_list(value: Any) -> list[dict[str, Any]]:
    """ohlcv_request.partial_bars as a list (asyncpg returns jsonb decoded; a str is parsed)."""
    if value is None:
        return []
    return json.loads(value) if isinstance(value, str) else list(value)


def live_partials(rows: Sequence[tuple]) -> set[datetime]:
    """Slots some answer served partial and no later answer covering them served whole.

    `rows` are (window_start, window_end, partial_bars, answered_at). One rule for the planner
    (psycopg) and the audit (asyncpg), so a slot once recorded partial is re-asked until an
    answer covering it served it whole, then never again (migration 479 finding 5; third review
    of plan 191-07, low item).
    """
    marked: dict[datetime, datetime | None] = {}
    rows = list(rows)  # two passes below; a generator would exhaust on the first
    for row in rows:
        answered = request_ts(row[3]) if len(row) > 3 and row[3] is not None else None
        for bar in _partial_list(row[2]):
            ts = request_ts(bar["t"])
            prior = marked.get(ts)
            if ts not in marked or (answered is not None and (prior is None or answered > prior)):
                marked[ts] = answered
    live: set[datetime] = set()
    for ts, at in marked.items():
        cleared = at is not None and any(
            len(row) > 3
            and row[3] is not None
            and request_ts(row[3]) > at
            and request_ts(row[0]) <= ts < request_ts(row[1])
            and ts not in {request_ts(b["t"]) for b in _partial_list(row[2])}
            for row in rows
        )
        if not cleared:
            live.add(ts)
    return live


@dataclass(frozen=True)
class ConfirmedSpan:
    """A span every required route answered no_data for, with the answers behind it."""

    start: datetime
    end: datetime
    n_confirming: int


def _merge_windows(
    windows: Sequence[tuple[datetime, datetime]], slack: timedelta
) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1] + slack:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _intersect_windows(
    left: Sequence[tuple[datetime, datetime]], right: Sequence[tuple[datetime, datetime]]
) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    i = j = 0
    while i < len(left) and j < len(right):
        start = max(left[i][0], right[j][0])
        end = min(left[i][1], right[j][1])
        if start <= end:
            out.append((start, end))
        if left[i][1] <= right[j][1]:
            i += 1
        else:
            j += 1
    return out


def confirmed_empty_spans(
    windows_by_route: Mapping[str, Sequence[tuple[datetime, datetime]]],
    required_routes: Sequence[str],
    *,
    slack: timedelta,
) -> list[ConfirmedSpan]:
    """The spans every required route answered no_data for, from one fetch run (D-20).

    `windows_by_route` holds the run's answered-empty request windows per
    route (SMART's may be a `bars` answer whose first bar lies after the span:
    the caller checks no real bar sits inside). Chunks of one route that touch within `slack` form one answered run
    (chunk boundaries sit a day apart); a span is confirmed only where every
    required route's runs overlap. A required route with no no_data window
    (a timeout or failure never is one) confirms nothing. `n_confirming` counts
    the no_data requests across the required routes that overlap the span,
    the same count the provider's walk reports as n_confirming_chunks.
    """
    if not required_routes:
        return []
    per_route: list[list[tuple[datetime, datetime]]] = []
    for route in required_routes:
        windows = windows_by_route.get(route)
        if not windows:
            return []
        per_route.append(_merge_windows(windows, slack))
    spans = per_route[0]
    for other in per_route[1:]:
        spans = _intersect_windows(spans, other)
        if not spans:
            return []
    return [
        ConfirmedSpan(
            start,
            end,
            sum(
                1
                for route in required_routes
                for w_start, w_end in windows_by_route[route]
                if w_start <= end and w_end >= start
            ),
        )
        for start, end in spans
    ]
