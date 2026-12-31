"""What a frozen book signals and what it holds (plan 188-03). Sealed: no message here carries a
held name, a weight, a price or a profit.

A signal row is one session's target weights. It is entered at the next session's open and held
for five sessions, so on any session the held book is five buy-and-hold tranches, from the signal
rows of the five sessions before it, always divided by five (ruling 2 of 188-CONTEXT). The
confirmation reads signal rows only; the held book is for the loss limit.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import cached_property, lru_cache
from types import MappingProxyType
from typing import TypeGuard

import numpy as np

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.input_digest import table_digest

# The holding period and the number of tranches are one number, fixed by the frozen book kind.
_TRANCHES = 5


@lru_cache(maxsize=16)
def _sessions_around(year: int) -> tuple[tuple[date, datetime], ...]:
    """(session, open) of a year with a month either side, read from the calendar once."""
    sessions = nyse_sessions(date(year - 1, 12, 1), date(year + 1, 1, 31))
    return tuple((day, sessions[day][0]) for day in sorted(sessions))


@dataclass(frozen=True)
class SignalRowRecord:
    """One session's signal. `weights` holds nonzero weights by segment name; empty is a flat
    session, which differs from a session with no row. `db_symbols` gives each segment's symbol in
    the price tables (`X~1` after a coverage hole is still X there), never parsed from the name.
    `covered` is False when the inputs were too thin, and `inputs_captured_at` is None only on such
    a row, when the night captured nothing."""

    session: date
    weights: Mapping[str, float] = field(repr=False)
    db_symbols: Mapping[str, str] = field(repr=False)
    inputs_captured_at: datetime | None
    covered: bool

    def __post_init__(self) -> None:
        if self.inputs_captured_at is None:
            if self.covered or self.weights:
                raise ValueError(f"row {self.session}: no capture time on a covered or held row")
        elif self.inputs_captured_at.tzinfo is None:
            raise ValueError(f"row {self.session}: the capture time has no time zone")
        if self.db_symbols.keys() != self.weights.keys():
            raise ValueError(f"row {self.session}: not one database symbol per weight")
        bad = sum(not math.isfinite(w) or w == 0.0 for w in self.weights.values())
        if bad:
            raise ValueError(f"row {self.session}: {bad} weight(s) zero or not finite")
        object.__setattr__(self, "weights", MappingProxyType(dict(self.weights)))
        object.__setattr__(self, "db_symbols", MappingProxyType(dict(self.db_symbols)))

    @cached_property  # one calendar read per row, not one per tranche and day
    def late(self) -> bool:
        """The inputs arrived at or after the entry open, so no account could have traded them.
        The time of the computation does not matter. A night with no capture is not covered, and
        is counted there instead."""
        if self.inputs_captured_at is None:
            return False
        entry_open = next(o for day, o in _sessions_around(self.session.year) if day > self.session)
        return self.inputs_captured_at >= entry_open

    @property
    def held(self) -> bool:
        return self.covered and not self.late


def held_weights(
    day: date,
    forward_start: date,
    last_scored_session: date,
    rows: Mapping[date, SignalRowRecord],
    opens: Mapping[str, Mapping[date, float]],
    not_entered: Collection[tuple[str, date]] = frozenset(),
) -> dict[str, float]:
    """The book's weights at the open of `day` by database symbol, each tranche drifted by its
    prices since entry.

    `opens` are opens by database symbol on one price scale (splits applied by the caller, who also
    carries a missing price and books a delisting; a total loss is a price of 0). A flat, late or
    uncovered row is a zero tranche and still counts in the divisor. A session of the span without
    a row refuses: it never ran, which is not flat. `not_entered` lists the (database symbol, entry
    session) pairs that could not be bought; that name is absent from that tranche. Before the forward start and after the last
    scored signal there is no tranche, so the book ramps up and runs off."""
    window = [session for session, _ in _sessions_around(day.year) if session <= day]
    if not window or window[-1] != day or day < forward_start:
        raise ValueError(f"{day} is not a session of the span from {forward_start}")
    held: dict[str, float] = {}
    for signal, entry in zip(window[-_TRANCHES - 1 : -1], window[-_TRANCHES:], strict=True):
        if not forward_start <= signal <= last_scored_session:
            continue
        row = rows.get(signal)
        if row is None or row.session != signal:
            raise ValueError(f"no signal row for session {signal}")
        if not row.held:
            continue
        for segment, weight in row.weights.items():
            symbol = row.db_symbols[segment]
            if (symbol, entry) in not_entered:
                continue
            prices = opens.get(symbol, {})
            at_entry, now = prices.get(entry), prices.get(day)
            if not _usable(at_entry) or not at_entry or not _usable(now):
                raise ValueError(f"a held name has no usable open on {entry} or {day}")
            held[symbol] = held.get(symbol, 0.0) + weight * (now / at_entry) / _TRANCHES
    return held


def _usable(price: float | None) -> TypeGuard[float]:
    return price is not None and math.isfinite(price) and price >= 0


def run_digest(rows: Sequence[SignalRowRecord]) -> str:
    """One digest over every row a run wrote: sessions, coverage, capture times, names and weights.
    It is the only digest of positions that may be published: a digest of a single row would show
    which sessions are flat."""
    if not rows:
        raise ValueError("a run without rows has no digest")
    # A capture time is stored as UTC without its zone; the record refused a naive one.
    captured = [
        (
            "NaT"
            if r.inputs_captured_at is None
            else r.inputs_captured_at.astimezone(UTC).isoformat()[:-6]
        )
        for r in rows
    ]
    headers = table_digest(
        [(r.session.isoformat(),) for r in rows],
        {
            "covered": np.array([r.covered for r in rows]),
            "captured_at": np.array(captured, dtype="datetime64[us]"),
        },
        {"covered": "bool", "captured_at": "time"},
    )
    held = [(r, segment) for r in rows for segment in r.weights]
    weights = table_digest(
        [(r.session.isoformat(), segment) for r, segment in held],
        {
            "db_symbol": np.array([r.db_symbols[s] for r, s in held], dtype=object),
            "weight": np.array([r.weights[s] for r, s in held], dtype=np.float64),
        },
        {"db_symbol": "text", "weight": "float"},
    )
    parts = np.array([headers, weights], dtype=object)
    return table_digest([("headers",), ("weights",)], {"digest": parts}, {"digest": "text"})


def revision_problem(
    stored: SignalRowRecord, again: SignalRowRecord, max_total_difference: float
) -> str | None:
    """Why a recomputed row is a revision of the stored one, or None. What is discrete must match
    exactly; the weights may differ by `max_total_difference` in total, since the volatility
    estimate centres on the whole panel (188-04). The stored row is kept either way."""
    if stored.session != again.session:
        raise ValueError(f"rows of two sessions: {stored.session} and {again.session}")
    changed = [
        name for name in ("covered", "late") if getattr(stored, name) != getattr(again, name)
    ]
    if stored.db_symbols != again.db_symbols:
        changed.append("names held")
    else:
        total = math.fsum(abs(stored.weights[s] - again.weights[s]) for s in stored.weights)
        if not total <= max_total_difference:
            changed.append("weights")
    return f"session {stored.session} revised: {', '.join(changed)}" if changed else None
