"""Every (ticker, day) traded in the vendor day files is a canonical 1d bar or has a written reason
it is not (todo 843, standing unloaded-days check; owner 2026-12-25). Pure functions, no I/O.

The count starts from the files, not the identity map, so a ticker the map does not know is still
counted. A name is the instrument symbol where a span places the row, else the served ticker. The record
keeps each name's unloaded days, so a day lost and a day filled never cancel out.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from datetime import date

# no live span of the ticker holds the day
NO_SPAN = "no_span"  # the ticker has no span at all (todo 848)
BEFORE_FIRST_SPAN = "before_first_span"  # todo 851
BETWEEN_SPANS = "between_spans"
AFTER_LAST_SPAN = "after_last_span"
# the two reasons after a span carry its end (``reason:date``), so a span closed later is a new key
# a span places the row on a symbol that has no canonical bar that day
MISSTAMPED = "misstamped_row"  # the file's row contradicts its own date; the loader drops it
QUARANTINED = "quarantined"  # a quarantine flag keeps the bar out of the tradeable view
EXCLUDED = "identity_excluded"  # the feed's exclude list: the ticker may be another security
HELD = "held"  # an open 1d bar hold covers the day
POLICY = "source_policy"  # the symbol's own 1d policy row serves another vendor
UNEXPLAINED = "unexplained"  # none of the above: always a failure
# reasons that are events, not standing states: every new day of them is a rise
ONE_OFF = frozenset({MISSTAMPED, QUARANTINED, UNEXPLAINED})

# [start, end) with the end open when None, and the instrument symbol of the span
Spans = Mapping[str, list[tuple[date, date | None, str]]]
# symbol -> [start, end) periods
Periods = Mapping[str, list[tuple[date, date | None]]]


def _within(periods: Iterable[tuple[date, date | None]], day: date) -> bool:
    return any(start <= day and (end is None or day < end) for start, end in periods)


def classify(
    day: date,
    ticker: str,
    *,
    spans: Spans,
    loaded: set[str],
    held: Periods,
    policy: Periods,
    quarantined: AbstractSet[str] = frozenset(),
    excluded: AbstractSet[str] = frozenset(),
    misstamped: bool = False,
) -> tuple[str, str] | None:
    """``(name, reason)`` for a traded ticker-day with no canonical bar, None when it has one.
    ``loaded`` and ``quarantined`` hold the symbols with such a 1d bar on ``day``."""
    rows = spans.get(ticker)
    if not rows:
        return ticker, NO_SPAN
    covering = [s for start, end, s in rows if _within(((start, end),), day)]
    if not covering:
        if day < min(start for start, _, _ in rows):
            return ticker, BEFORE_FIRST_SPAN
        ended = max(end for _, end, _ in rows if end is not None and end <= day)
        later = any(day < start for start, _, _ in rows)
        return ticker, f"{BETWEEN_SPANS if later else AFTER_LAST_SPAN}:{ended}"
    if any(symbol in loaded for symbol in covering):
        return None
    symbol = covering[0]
    if misstamped:
        return symbol, MISSTAMPED
    if symbol in quarantined:
        return symbol, QUARANTINED
    if symbol in excluded:
        return symbol, EXCLUDED
    if _within(held.get(symbol, ()), day):
        return symbol, HELD
    if _within(policy.get(symbol, ()), day):
        return symbol, POLICY
    return symbol, UNEXPLAINED


class Tally:
    """Each name and reason's unloaded days, as day ordinals."""

    def __init__(self) -> None:
        self.gaps: dict[tuple[str, str], array] = {}

    def add(self, day: date, key: tuple[str, str]) -> None:
        days = self.gaps.get(key)
        if days is None:
            days = self.gaps[key] = array("i")
        days.append(day.toordinal())


def rises(
    gaps: Mapping[tuple[str, str], Iterable[int]],
    baseline: Mapping[tuple[str, str], Iterable[int]],
    through: date,
) -> list[tuple[str, str, int, int]]:
    """``(name, reason, new days, first new day ordinal)`` for every rise. A day the baseline
    recorded for the name under any reason is not new. On days the baseline covered, any other day
    is a rise. After ``through`` a standing reason the baseline recorded for the name may go on; a
    ``ONE_OFF`` reason or a new name and reason is a rise."""
    last = through.toordinal()
    known: dict[str, set[int]] = {}
    for (name, _), days in baseline.items():
        known.setdefault(name, set()).update(days)
    out = []
    for (name, reason), days in sorted(gaps.items()):
        goes_on = (name, reason) in baseline and reason not in ONE_OFF
        recorded = known.get(name, set())
        new = [d for d in days if d not in recorded and (d <= last or not goes_on)]
        if new:
            out.append((name, reason, len(new), min(new)))
    return out
