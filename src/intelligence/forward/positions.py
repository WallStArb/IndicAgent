"""What a frozen book signals and what it holds (plan 188-03). Sealed: no message here carries a
weight, a price or a profit.

A signal row is one session's target weights. It is entered at the next session's open and held
for five sessions, so on any session the held book is five buy-and-hold tranches, from the signal
rows of the five sessions before it, always divided by five (ruling 2 of 188-CONTEXT). The
confirmation reads signal rows only; the held book is for the loss limit.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from types import MappingProxyType

import numpy as np

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.input_digest import table_digest

# The holding period and the number of tranches are one number, fixed by the frozen book kind.
_TRANCHES = 5
# No five or six consecutive sessions span more calendar days than this.
_WINDOW = timedelta(days=21)


@dataclass(frozen=True)
class SignalRowRecord:
    """One session's signal. `weights` holds nonzero weights only; empty is a flat session, which
    differs from a session with no row. `covered` is False when the inputs were too thin."""

    session: date
    weights: Mapping[str, float]
    inputs_captured_at: datetime
    covered: bool

    def __post_init__(self) -> None:
        if self.inputs_captured_at.tzinfo is None:
            raise ValueError(f"row {self.session}: the capture time has no time zone")
        bad = sorted(s for s, w in self.weights.items() if not math.isfinite(w) or w == 0.0)
        if bad:
            raise ValueError(f"row {self.session}: zero or non-finite weight for {bad[:5]}")
        object.__setattr__(self, "weights", MappingProxyType(dict(self.weights)))

    @property
    def late(self) -> bool:
        """The inputs arrived at or after the entry open, so no account could have traded them.
        The time of the computation does not matter."""
        after = nyse_sessions(self.session + timedelta(days=1), self.session + _WINDOW)
        entry_open, _ = after[min(after)]
        return self.inputs_captured_at >= entry_open

    @property
    def held(self) -> bool:
        return self.covered and not self.late


def held_weights(
    day: date,
    forward_start: date,
    rows: Mapping[date, SignalRowRecord],
    opens: Mapping[str, Mapping[date, float]],
) -> dict[str, float]:
    """The book's weights at the open of `day`, each tranche drifted by its prices since entry.

    `opens` are opens on one price scale (splits applied by the caller, who also carries a missing
    price or books a delisting). A flat, late or uncovered row is a zero tranche and still counts in
    the divisor. A session of the span without a row refuses: it never ran, which is not flat."""
    window = sorted(nyse_sessions(day - _WINDOW, day))
    if not window or window[-1] != day or day < forward_start:
        raise ValueError(f"{day} is not a session of the span from {forward_start}")
    held: dict[str, float] = {}
    for signal, entry in zip(window[-_TRANCHES - 1 : -1], window[-_TRANCHES:], strict=True):
        if signal < forward_start:
            continue  # the ramp: no tranche yet, and no rescaling
        row = rows.get(signal)
        if row is None or row.session != signal:
            raise ValueError(f"no signal row for session {signal}")
        if not row.held:
            continue
        for symbol, weight in row.weights.items():
            growth = _open(opens, symbol, day) / _open(opens, symbol, entry)
            held[symbol] = held.get(symbol, 0.0) + weight * growth / _TRANCHES
    return held


def _open(opens: Mapping[str, Mapping[date, float]], symbol: str, day: date) -> float:
    price = opens.get(symbol, {}).get(day)
    if price is None or not (math.isfinite(price) and price > 0):
        raise ValueError(f"no usable open for {symbol} on {day}")
    return price


def weights_digest(weights: Mapping[str, float]) -> str:
    """The digest of one row's weights: the public fact that names a row without showing it."""
    symbols = sorted(weights)
    values = np.array([weights[symbol] for symbol in symbols], dtype=np.float64)
    return table_digest([(s,) for s in symbols], {"weight": values}, {"weight": "float"})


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
    if stored.weights.keys() != again.weights.keys():
        changed.append("names held")
    else:
        total = math.fsum(abs(stored.weights[s] - again.weights[s]) for s in stored.weights)
        if not total <= max_total_difference:
            changed.append("weights")
    return f"session {stored.session} revised: {', '.join(changed)}" if changed else None
