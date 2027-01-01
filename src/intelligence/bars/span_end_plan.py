"""Which open ticker spans have ended (todo 857). Pure: listings and last trades in, a plan out.

Nothing ended a span after the archive end, so a delisted name stayed open, every load recorded it
as unresolved, and the month-end universe build refused once enough had piled up (142 names in
November 2026). A span ends only when three things agree: the ticker left the active listing, the
delisted listing holds the same security with a date just after the last trade, and the ticker has
not traded for some sessions.

A renamed name's span ends too, and one under the new ticker takes over the same day: the active
listing holds the same security under one other ticker, which first trades within a few sessions of the
old one's last, at a price the vendor's splits explain. Everything else is listed for a person.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

DELISTED = "delisted"
RENAMED = "renamed"
# Days after the end in which an issuer's new ticker still counts as the name's successor.
_SUCCESSOR_DAYS = 7
# One trust's CIK covers many unrelated funds, so it names no successor.
_FUND_TYPES = frozenset({"ETF", "ETN", "ETV", "ETS"})

Ids = Mapping[str, set[str]]
Listed = Mapping[str, Any]


@dataclass(frozen=True)
class OpenSpanRecord:
    symbol: str
    ticker: str
    valid_from: date


@dataclass(frozen=True)
class SpanEndRecord:
    """`valid_to` is the first day the ticker is no longer the name's; `new_ticker`, if any, is the
    name's from that day."""

    symbol: str
    ticker: str
    valid_to: date
    reason: str
    new_ticker: str = ""


@dataclass(frozen=True)
class SpanEndResult:
    ends: tuple[SpanEndRecord, ...]
    review: Mapping[str, str]  # {symbol: why no end is proposed}


def _same_security(ids: Ids, listed: Listed) -> bool | None:
    """The most specific identifier both sides hold decides; None when they share no kind."""
    for scheme in ("share_class_figi", "composite_figi"):
        if ids.get(scheme) and listed.get(scheme):
            return listed[scheme] in ids[scheme]
    ciks = {value.split(":")[0].lstrip("0") for value in ids.get("cik_ticker", ())}
    if ciks and listed.get("cik"):
        return str(listed["cik"]).lstrip("0") in ciks
    return None


def _successor(
    ids: Ids,
    record: Listed,
    listing: Mapping[str, Listed],
    first_traded: Mapping[str, date],
    last: date,
    valid_to: date,
) -> str | None:
    """The issuer's ticker of the same type that starts trading as this one ends: a rename or merger
    whose new FIGI hides it. The end is right either way; the continuation is missing."""
    if record.get("type") in _FUND_TYPES:
        return None
    ciks = {value.split(":")[0].lstrip("0") for value in ids.get("cik_ticker", ())}
    if record.get("cik"):
        ciks.add(str(record["cik"]).lstrip("0"))
    until = valid_to + timedelta(days=_SUCCESSOR_DAYS)
    for ticker in sorted(first_traded):
        row = listing.get(ticker)
        if (
            row is not None
            and last < first_traded[ticker] <= until
            and row.get("cik")
            and str(row["cik"]).lstrip("0") in ciks
            and row.get("type") == record.get("type")
        ):
            return ticker
    return None


def plan_span_ends(
    spans: Sequence[OpenSpanRecord],
    ids: Mapping[str, Ids],
    listing: Mapping[str, Listed],
    delisted: Mapping[str, Sequence[Listed]],
    last_listed: Mapping[str, Listed],
    first_traded: Mapping[str, date],
    last_traded: Mapping[str, date],
    sessions: Sequence[date],
    *,
    floor: date,
    wait_sessions: int,
    max_lag_days: int,
    raw_after: Callable[[str, date], bool],
    price_ratio: Callable[[str, str], float],
    max_price_jump: float,
    ruled: Mapping[str, str],
) -> SpanEndResult:
    """`listing` is the newest active capture by ticker, `delisted` every delisted record by ticker,
    `last_listed` its record in the newest active capture that still held it, which names the security
    when the delisted record carries no identifier, `first_traded` and `last_traded` the first and last session each ticker is in the day files, which cover `sessions`
    (ascending). An end must be after `floor`, the last day of the closed candidate list.
    `price_ratio(old, new)` is the new ticker's first close over the old one's last with the vendor's
    splits divided out; `ruled` holds the names a ruling keeps out, with the ruling."""
    now_under: dict[tuple[str, str], set[str]] = {}
    for ticker, row in listing.items():
        for scheme in ("share_class_figi", "composite_figi"):
            if row.get(scheme):
                now_under.setdefault((scheme, row[scheme]), set()).add(ticker)
    holder = {span.ticker: span.symbol for span in spans}
    ends: list[SpanEndRecord] = []
    review: dict[str, str] = {}
    for span in spans:
        if span.ticker in listing:
            continue
        own = ids.get(span.symbol, {})
        renamed = sorted(
            set().union(
                *(
                    now_under.get((scheme, value), set())
                    for scheme in ("share_class_figi", "composite_figi")
                    for value in own.get(scheme, ())
                )
            )
        )
        last = last_traded.get(span.ticker)
        if span.symbol in ruled:
            review[span.symbol] = f"ruled: {ruled[span.symbol]}"
            continue
        if renamed:
            new = renamed[0]
            first = first_traded.get(new)
            why = None
            if len(renamed) > 1:
                why = "more than one ticker"
            elif new in holder:
                why = f"{holder[new]} already holds {new}"
            elif not _same_security(own, listing[new]):
                why = "the share class differs"
            elif last is None or first is None or first <= last:
                why = "the two tickers do not follow each other"
            elif bisect_left(sessions, first) - bisect_left(sessions, last) > wait_sessions:
                why = f"{new} first trades {first}, long after {last}"
            elif first <= floor:
                why = f"on {first}, inside the closed list at {floor}"
            elif raw_after(span.symbol, first):
                why = f"raw bars are stored from {first} on"
            elif not 1 / max_price_jump < (ratio := price_ratio(span.ticker, new)) < max_price_jump:
                why = f"the price moves x{ratio:.2f} after the vendor's splits"
            if why or first is None:
                review[span.symbol] = f"renamed to {', '.join(renamed)}: {why}"
            else:
                ends.append(SpanEndRecord(span.symbol, span.ticker, first, RENAMED, new))
                holder[new] = span.symbol
            continue
        if last is None:
            review[span.symbol] = "no trade in the day files read"
            continue
        if last > sessions[-1 - wait_sessions]:
            review[span.symbol] = f"last traded {last}: waits for {wait_sessions} silent sessions"
            continue
        near = [
            (day, row)
            for row in delisted.get(span.ticker, ())
            if row.get("delisted_utc")
            and last
            <= (day := date.fromisoformat(row["delisted_utc"][:10]))
            <= last + timedelta(days=max_lag_days)
        ]
        if not near:
            review[span.symbol] = f"no delisted record near the last trade, {last}"
            continue
        day, row = max(near, key=lambda pair: pair[0])
        same = _same_security(own, row)
        if same is None and span.ticker in last_listed:
            same = _same_security(own, last_listed[span.ticker])
        valid_to = max(day, last + timedelta(days=1))
        if same is None:
            review[span.symbol] = "no identifier to compare with the listings"
        elif not same:
            review[span.symbol] = "the delisted record is another security"
        elif valid_to <= floor:
            review[span.symbol] = f"would end {valid_to}, inside the closed list at {floor}"
        elif raw_after(span.symbol, valid_to):
            review[span.symbol] = f"raw bars are stored from {valid_to} on"
        else:
            record = {**row, **last_listed.get(span.ticker, {})}
            successor = _successor(own, record, listing, first_traded, last, valid_to)
            reason = f"successor:{successor}" if successor else DELISTED
            ends.append(SpanEndRecord(span.symbol, span.ticker, valid_to, reason))
    return SpanEndResult(tuple(ends), review)
