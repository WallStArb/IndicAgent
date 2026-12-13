"""
Normalized provider wire models and the batch history protocol.

The batch history surface (HistoryProvider, HistoryRequest, FetchBudget,
NoDataVerdict, HistoryPage) is the vendor-leaf contract for windowed history
fetching per docs/plans/2026-10-09-provider-history-plane-unification-design.md:
caller-driven window-scoped pagination (never a long-lived cursor token), the
leaf's native rate-limit model behind a common budget interface, and a
normalized no-data verdict carrying per-vendor evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel


class OHLCVBar(BaseModel):
    """Normalized OHLCV bar from any provider."""

    symbol: str
    timeframe: str  # "1m", "5m", "15m", "1h"
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    source: str


#
# Batch history surface (phase 190, provider history plane unification).
# Design: docs/plans/2026-10-09-provider-history-plane-unification-design.md.
# A vendor leaf (src/providers/<vendor>.py) satisfies HistoryProvider; the batch
# fetcher dispatches through this protocol, never a concrete leaf.
#


@dataclass(frozen=True)
class HistoryRequest:
    """One window-scoped batch history request, conventions declared (phase 190).

    `start` and `end` are UTC datetimes bounding the half-open span (start, end].
    `adjustment` is the declared price convention, e.g. "none" or "split"; each
    leaf honors the subset its vendor can serve windowed and raises loudly on the
    rest (silent unadjusted-instead-of-adjusted answers are forbidden).
    `rth_only` is the declared session convention the leaf maps to its native knob
    (IBKR useRTH, Alpaca RTH-window aggregates).
    """

    symbol: str
    timeframe: str  # "1m", "5m", "15m", "1h", "1d"
    start: datetime
    end: datetime
    adjustment: str = "none"
    rth_only: bool = True


@dataclass(frozen=True)
class FetchBudget:
    """The planner's budget passed to a leaf with every request (phase 190).

    `deadline` bounds wall-clock time and `max_requests` bounds the vendor
    requests a leaf may issue; the leaf maps both onto its native pacing model
    (IBKR's sliding window, a REST vendor's leaky bucket). Frozen: a budget is a
    per-call input, not shared mutable state.
    """

    deadline: datetime
    max_requests: int


@dataclass(frozen=True)
class NoDataVerdict:
    """Normalized definitive no-data answer with per-vendor evidence (phase 190).

    Evidence fields do not collapse into each other: `n_confirming_chunks` carries IBKR's
    chunk-by-chunk confirmation count, `authoritative_empty` carries a REST vendor's single
    authoritative empty response; both may be set. The planner weights evidence per vendor and never infers one vendor's emptiness from
    another vendor's answer.
    """

    provider: str
    symbol: str
    timeframe: str
    empty_from: datetime
    empty_through: datetime
    reached_request_start: bool
    n_confirming_chunks: int = 0
    authoritative_empty: bool = False


@dataclass(frozen=True)
class HistoryPage:
    """One page of a caller-driven windowed history fetch (phase 190).

    `bars` are the page's normalized observations. `next_window_start` is the
    caller-driven in-span resume point: the caller issues the next request with
    `end` set to it; it is a plain datetime, never a long-lived cursor token
    (resumability comes from coverage, not tokens). `verdict` is set when the
    leaf received a definitive no-data answer for (part of) the window.
    """

    bars: tuple[OHLCVBar, ...]
    next_window_start: datetime | None
    verdict: NoDataVerdict | None = None


@runtime_checkable
class HistoryProvider(Protocol):
    """Batch history surface a vendor leaf implements (phase 190).

    The batch fetcher dispatches through
    this protocol, never a concrete leaf (CI-enforced by
    tests/unit/test_provider_leaf_boundary.py).
    """

    async def fetch_ohlcv(self, request: HistoryRequest, budget: FetchBudget) -> HistoryPage:
        """Fetch one caller-driven window of (request.start, request.end].

        Returns the page's bars plus the resume point for the next call
        (None when the span is exhausted) and a NoDataVerdict on a definitive
        vendor no-data answer. Honors the declared adjustment/rth_only
        conventions and bounds its native pacing by the budget.
        """
        ...


# A venue's routing code mapped to the name IBKR reports as a contract's primaryExchange
# (ISLAND is Nasdaq's routing code). One definition for the provider's venue walk and for
# the D1-derived empty-history confirmation, which both need to know which route is the
# current primary.
VENUE_ROUTE_ALIASES: dict[str, str] = {"ISLAND": "NASDAQ"}


@dataclass(frozen=True)
class EmptyHistory:
    """A fetch's backward walk ended in IBKR's definitive "no data" answers.

    `verified_from`..`empty_through` is the span IBKR answered "no data" for, chunk by
    chunk (Error 162 "no data" attributed by reqId; timeouts and throttling
    cancellations never count). `n_confirming_chunks` is how many consecutive chunks
    answered. `reached_request_start` is False when the walk stopped early on the
    confirmation threshold, i.e. the range older than `verified_from` was never asked;
    the walk already treats it as empty (it stops there every time), and callers must
    record which part was verified and which was inferred.
    """

    verified_from: datetime
    empty_through: datetime
    n_confirming_chunks: int
    reached_request_start: bool


@dataclass(frozen=True)
class RequestRecord:
    """One provider historical-data request and how it was answered (phase 185 D-05).

    The capture half of D1: the provider reports every request it makes (SMART walk
    chunks, venue-routed requests, back-from-now requests) through on_request, and
    every bar any route answers through on_observation, without touching a database.
    Fields mirror one ohlcv_request row except caller and source, which are sink-level
    facts the campaign supplies. Route is "SMART" or the venue exchange code the
    request was routed to; ib_req_id is IBKR's reqId when the answer carried one.

    A paginated leaf (Alpaca) answers one asked window in pages (migration 581, todo 596):
    every page carries the window's `ask_id`, its `page_index` (0 first; page 0's
    window_start is the asked start) and `terminal` (the vendor said no page follows). An
    unpaginated request leaves all three None and is not an ask.
    """

    request_id: str
    fetch_run_id: str
    symbol: str
    timeframe: str
    route: str
    what_to_show: str
    primary_exchange: str | None
    window_start: datetime | None
    window_end: datetime
    ib_req_id: int | None
    outcome: Literal["bars", "no_data", "timeout", "failed"]
    error_code: int | None
    error_text: str | None
    n_bars: int
    client_id: int | None
    requested_at: datetime
    answered_at: datetime
    ask_id: str | None = None
    page_index: int | None = None
    terminal: bool | None = None
