"""Split-adjusted basis for Massive winners: raw (unadjusted) in, canonical (adjusted) out.

Design: docs/plans/2026-11-10-massive-admission-db-design.md section 5. Raw stores Massive bars as
served; canonical holds split-adjusted prices, so selection rescales a Massive winner by the
recorded splits and gives it the canonical kind `sip_flat_adj`. Pure Ring 1: arrays and
dataclasses in, the same out, no database. Which split rows are passed (the `recorded_at` horizon,
the announcement-time rule) is the caller's contract (`splits_known_at`); this module applies the
arithmetic.

The arithmetic is the daily rule's (d2-v5 `split_scale`, and the lineage view it must stay
bit-exact with): a split's `effective_date` is the last session on the old scale, so every bar
dated on or before it is divided by `factor`; several splits multiply left to right in
effective-date order and the bar is divided once by the product. Volume is a share count and is
multiplied by the same scale, rounded half up (`floor(x + 0.5)`) so it stays an integer. The
session date of a stamp is its America/New_York calendar date.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import lru_cache

from src.intelligence.bars.corporate_actions import is_market_split, rescale_volume
from src.intelligence.bars.selection import SESSION_TZ, Candidate, session_date
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.vendor_kind import (
    KIND_ALPACA_CANONICAL,
    KIND_ALPACA_RAW,
    KIND_ALPACA_RTH,
    KIND_MASSIVE_1D,
    KIND_MASSIVE_5M,
    KIND_MASSIVE_CANONICAL,
    VENDOR_ALPACA,
    VENDOR_MASSIVE,
)

#: Raw (vendor, kind) pairs served unadjusted -> the canonical kind selection rescales them into.
_UNADJUSTED_RAW_KINDS = {
    (VENDOR_MASSIVE, KIND_MASSIVE_5M): KIND_MASSIVE_CANONICAL,
    (VENDOR_MASSIVE, KIND_MASSIVE_1D): KIND_MASSIVE_CANONICAL,
    (VENDOR_ALPACA, KIND_ALPACA_RAW): KIND_ALPACA_CANONICAL,
}

#: The series whose stored basis depends on when it was served: the ex_date rule's only subject.
_SERVE_DATED_SERIES = (VENDOR_ALPACA, KIND_ALPACA_RTH)
#: The ex_date rule is 5m selection only; the 1d leg keeps its route and staling path.
_EX_DATE_TIMEFRAME = "5m"


@dataclass(frozen=True)
class SplitFactor:
    """One recorded split: the last session on the old scale, and the factor old prices divide by
    (10.0 for a 10:1 forward split, 0.1 for a 1:10 reverse split)."""

    effective_date: date
    factor: float


@dataclass(frozen=True)
class SplitRow:
    """A corporate_action_current split row as read: the factor, when it was recorded, and
    whether it records the market's split (corporate_actions.is_market_split): an incumbent
    route correction (a todo 592 operator row) never rescales an unadjusted Massive series.
    `routes` are the raw (vendor, kind) series the row names unadjusted
    (detail.unadjusted_routes): those series, and only those, are divided by the factor whatever
    market_fact says."""

    effective_date: date
    factor: float
    recorded_at: datetime
    market_fact: bool
    routes: frozenset[tuple[str, str]] = frozenset()
    ex_date: date | None = None  # first new-scale session; NULL until witnessed


def split_row(
    effective_date: date,
    factor: float,
    recorded_at: datetime,
    inferred_by: str,
    rows_file: bool,
    unadjusted_routes: object,
    ex_date: date | None = None,
) -> SplitRow:
    """One corporate_action_current split row as selection and the late-split monitor read it: the
    one definition of which rows rescale what (corporate_actions.is_market_split, which raises on
    an inferred_by it does not know, and the routes the row names)."""
    return SplitRow(
        effective_date,
        factor,
        recorded_at,
        is_market_split(inferred_by, operator_rows_file=rows_file),
        split_row_routes(unadjusted_routes),
        ex_date,
    )


def split_row_routes(unadjusted_routes: object) -> frozenset[tuple[str, str]]:
    """The (vendor, kind) pairs of a row's detail.unadjusted_routes (a list of {vendor, kind}, or
    its JSON text); empty when the row names none. A malformed list raises."""
    if unadjusted_routes is None:
        return frozenset()
    routes = (
        json.loads(unadjusted_routes) if isinstance(unadjusted_routes, str) else unadjusted_routes
    )
    if not isinstance(routes, list):
        raise ValueError(f"unadjusted_routes is not a list: {routes!r}")
    try:
        return frozenset((route["vendor"], route["kind"]) for route in routes)
    except (KeyError, TypeError):
        raise ValueError(f"malformed unadjusted_routes: {routes!r}") from None


def splits_known_at(rows: Iterable[SplitRow], horizon: datetime) -> list[SplitFactor]:
    """The splits a selection run pinned at `horizon` may apply. A row counts when it was
    recorded by the horizon (the corporate_action table is append-only, so the same horizon
    always selects the same rows) and its effective_date is not after the horizon's New York
    date: a split not yet executed at the horizon must not rescale history, because the real
    prices at the horizon are still pre-split. Only market splits count: raw Massive is served
    unadjusted, so the factor is the market's split, and a row correcting one incumbent's
    mis-scaled route (PATK x0.4 fixes IBKR) would rescale a series that never carried the error.
    No declaration date exists in the data, so a rebuild is an as-of-horizon snapshot (design
    section 5, limitation)."""
    return [
        SplitFactor(row.effective_date, row.factor)
        for row in _known_at(rows, horizon)
        if row.market_fact
    ]


def _known_at(rows: Iterable[SplitRow], horizon: datetime) -> list[SplitRow]:
    if horizon.tzinfo is None:
        raise ValueError("horizon must be timezone-aware")
    last_executed = horizon.astimezone(SESSION_TZ).date()
    return [
        row for row in rows if row.recorded_at <= horizon and row.effective_date <= last_executed
    ]


def routed_splits_known_at(
    rows: Iterable[SplitRow], horizon: datetime
) -> dict[tuple[str, str], list[SplitFactor]]:
    """The splits known at `horizon` (the horizon rule of splits_known_at) that a raw series other
    than unadjusted Massive carries unadjusted, by (vendor, kind): a row names the series in
    detail.unadjusted_routes, whatever kind of row it is. An Alpaca series the vendor did not
    restate after a share exchange (CLBK 2026-07-20) is divided by the row's factor exactly as the
    daily rule divides its 1d route; a series no row names keeps its scale."""
    out: dict[tuple[str, str], list[SplitFactor]] = {}
    for row in _known_at(rows, horizon):
        for route in row.routes:
            out.setdefault(route, []).append(SplitFactor(row.effective_date, row.factor))
    return out


class SplitEventConflict(ValueError):
    """One split event is recorded both as an ex_dated market row and as a live sip_rth route."""


def ex_dated_splits_known_at(
    rows: Iterable[SplitRow],
    horizon: datetime,
    timeframe: str,
    route_window_sessions: int | None = None,
) -> list[SplitRow]:
    """The market splits known at `horizon` that carry an ex_date, which divide a sip_rth winner
    served before that date. Empty off 5m.

    A market row gets an ex_date only together with the supersession of the sip_rth route row of
    its event, so a live route row of that event raises: applying both would divide the series
    twice. A route row is of the event when its factor is equal and its effective_date is within
    `route_window_sessions` NYSE sessions before the ex_date (APR; None, the key absent, puts no
    bound on the distance). Any other route row is a different event and is left alone."""
    if timeframe != _EX_DATE_TIMEFRAME:
        return []
    known = _known_at(rows, horizon)
    out = [row for row in known if row.market_fact and row.ex_date is not None]
    routes = [row for row in known if _SERVE_DATED_SERIES in row.routes]
    for row in out:
        for route in routes:
            if same_split_event(route, row, route_window_sessions):
                raise SplitEventConflict(
                    f"split effective {row.effective_date} has ex_date {row.ex_date} and the row "
                    f"effective {route.effective_date} still routes alpaca/sip_rth: supersede the "
                    "route row in the transaction that records the ex_date"
                )
    return out


def same_split_event(route: SplitRow, market: SplitRow, window_sessions: int | None) -> bool:
    ex_date = market.ex_date
    assert ex_date is not None  # callers pass ex_dated rows only
    if route.factor != market.factor or route.effective_date >= ex_date:
        return False
    if window_sessions is None:
        return True
    sessions = nyse_sessions(route.effective_date, ex_date - timedelta(days=1))
    return len(sessions) <= window_sessions


def refuse_unserved_rows(rows: Iterable[Candidate], effective_date: date, ex_date: date) -> None:
    """The check a writer runs before it records `ex_date` on the split effective
    `effective_date`: every sip_rth 5m row the split would cover must carry served_at, or
    selection could not tell its basis afterwards. Raises with the count."""
    unserved = sum(
        1
        for c in rows
        if (c.vendor, c.kind) == _SERVE_DATED_SERIES
        and c.timeframe == _EX_DATE_TIMEFRAME
        and c.served_at is None
        and session_date(c.timestamp) <= effective_date
    )
    if unserved:
        raise ValueError(
            f"ex_date {ex_date} refused: {unserved} sip_rth 5m row(s) on or before "  # basis unknown
            f"{effective_date} have no served_at"
        )


@lru_cache(maxsize=4096)
def _sessions_from(day: date) -> tuple[tuple[datetime, datetime], ...]:
    sessions = nyse_sessions(day, day + timedelta(days=14))
    return tuple(bounds for _day, bounds in sorted(sessions.items()))


def serve_session(served_at: datetime) -> date:
    """The session a serve time belongs to for the ex_date rule: the NYSE session it falls in, or
    between sessions the next one to open (the first session closing after it). Not the New York
    calendar date: an evening serve belongs to the next session. A serve during the session before
    an ex_date is pre-split."""
    for open_ts, close_ts in _sessions_from(session_date(served_at)):
        if close_ts > served_at:
            return session_date(open_ts)
    raise ValueError(f"no NYSE session closes within 14 days after {served_at}")


@lru_cache(maxsize=1024)
def _flip_window(ex_date: date) -> tuple[datetime, datetime]:
    """(close of the session before `ex_date`, open of `ex_date`): when Alpaca starts serving the
    split applied is somewhere in here, unmeasured."""
    sessions = nyse_sessions(ex_date - timedelta(days=14), ex_date)
    days = sorted(sessions)
    if len(days) < 2 or days[-1] != ex_date:
        raise ValueError(f"ex_date {ex_date} is not an NYSE session")
    return sessions[days[-2]][1], sessions[ex_date][0]


def _unapplied_by_vendor(c: Candidate, ex_dated: Sequence[SplitRow]) -> list[SplitFactor]:
    """The ex_dated splits covering the bar's session that the vendor had not applied when it
    served the bar. Raises when that cannot be told: no served_at, or a serve inside a split's
    flip window."""
    day = session_date(c.timestamp)
    covering = [row for row in ex_dated if day <= row.effective_date]
    if not covering:
        return []
    for row in covering:
        assert row.ex_date is not None  # ex_dated_splits_known_at returns ex_dated rows only
        refuse_unserved_rows([c], row.effective_date, row.ex_date)
    assert c.served_at is not None  # refused above
    out: list[SplitFactor] = []
    for row in covering:
        assert row.ex_date is not None  # ex_dated_splits_known_at returns ex_dated rows only
        close_before, ex_open = _flip_window(row.ex_date)
        if close_before <= c.served_at < ex_open:
            raise ValueError(
                f"{c.symbol} {c.timeframe} {c.timestamp}: sip_rth row served {c.served_at}, between "
                f"the close before ex_date {row.ex_date} and its open, so whether the vendor had "
                "applied the split is unknown"
            )
        if serve_session(c.served_at) < row.ex_date:
            out.append(SplitFactor(row.effective_date, row.factor))
    return out


def needs_canonicalization(winners: Iterable[Candidate]) -> bool:
    """True when any winner is an unadjusted Massive row (so the splits must be read)."""
    return any((c.vendor, c.kind) in _UNADJUSTED_RAW_KINDS for c in winners)


def scales_for_sessions(days: Iterable[date], splits: Sequence[SplitFactor]) -> dict[date, float]:
    """The cumulative factor dividing the prices of each session date (1.0 when no split covers it).
    Splits multiply onto 1.0 in effective-date order, the order the lineage view uses."""
    ordered = sorted(splits, key=lambda split: split.effective_date)
    scales: dict[date, float] = {}
    for day in set(days):
        scale = 1.0
        for split in ordered:
            if day <= split.effective_date:
                scale *= split.factor
        scales[day] = scale
    return scales


def _rescaled(c: Candidate, scale: float, kind: str) -> Candidate:
    return replace(
        c,
        kind=kind,
        open=c.open / scale,
        high=c.high / scale,
        low=c.low / scale,
        close=c.close / scale,
        volume=rescale_volume(c.volume, scale),
    )


def canonicalize_winners(
    winners: Iterable[Candidate],
    splits_by_symbol: Mapping[str, Sequence[SplitFactor]],
    routed_by_symbol: Mapping[str, Mapping[tuple[str, str], Sequence[SplitFactor]]] | None = None,
    ex_dated_by_symbol: Mapping[str, Sequence[SplitRow]] | None = None,
) -> list[Candidate]:
    """Selection winners on the split-adjusted basis. Every unadjusted Massive row is rescaled by
    the market splits and given the canonical kind. Every other winner whose (vendor, kind) a
    split row names unadjusted (`routed_by_symbol`, routed_splits_known_at) is divided by that
    row's factor with the same arithmetic and keeps its kind; every remaining winner is returned
    as is. A sip_rth winner is also divided, in the same single division, by the ex_dated splits
    (`ex_dated_by_symbol`, ex_dated_splits_known_at) Alpaca had not applied when it served the row.
    A symbol missing from `splits_by_symbol` has no recorded split (scale 1.0), which still
    changes a Massive row's kind."""
    held = list(winners)
    routed = routed_by_symbol or {}

    def route_of(c: Candidate) -> Sequence[SplitFactor]:
        return routed.get(c.symbol, {}).get((c.vendor, c.kind), ())

    days_by_symbol: dict[str, set[date]] = {}
    routed_days: dict[tuple[str, str, str], set[date]] = {}
    for c in held:
        if (c.vendor, c.kind) in _UNADJUSTED_RAW_KINDS:
            days_by_symbol.setdefault(c.symbol, set()).add(session_date(c.timestamp))
        elif route_of(c):
            key = (c.symbol, c.vendor, c.kind)
            routed_days.setdefault(key, set()).add(session_date(c.timestamp))
    scales = {
        symbol: scales_for_sessions(days, splits_by_symbol.get(symbol, ()))
        for symbol, days in days_by_symbol.items()
    }
    routed_scales = {
        key: scales_for_sessions(days, routed[key[0]][(key[1], key[2])])
        for key, days in routed_days.items()
    }
    out: list[Candidate] = []
    for c in held:
        day = session_date(c.timestamp)
        if (c.vendor, c.kind) in _UNADJUSTED_RAW_KINDS:
            out.append(
                _rescaled(c, scales[c.symbol][day], _UNADJUSTED_RAW_KINDS[(c.vendor, c.kind)])
            )
        elif (c.vendor, c.kind) == _SERVE_DATED_SERIES and (
            unapplied := _unapplied_by_vendor(c, (ex_dated_by_symbol or {}).get(c.symbol, ()))
        ):
            splits = [*route_of(c), *unapplied]
            out.append(_rescaled(c, scales_for_sessions([day], splits)[day], c.kind))
        elif route_of(c):
            out.append(_rescaled(c, routed_scales[(c.symbol, c.vendor, c.kind)][day], c.kind))
        else:
            out.append(c)
    return out
