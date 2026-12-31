"""The loss limit of a frozen book (plan 188-06, ruling 1 of 188-CONTEXT).

The drawdown from peak of the held book's raw simple return since the forward start, gross of cost,
against the limit stored at the freeze. A breach latches and bars promotion; it never stops the
run. Sealed: the result says whether it was evaluated, whether it breached and how complete the
prices were. No return, drawdown or distance to the limit leaves this module.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from itertools import pairwise

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.positions import SignalRowRecord, held_weights

Opens = Mapping[str, Mapping[date, float | None]]


@dataclass(frozen=True)
class DelistingRecord:
    """A name that stopped trading; after `last_session` it is worth the frozen delisting return."""

    last_session: date


@dataclass(frozen=True)
class LossLimitResult:
    """`evaluated` is False when on some session no name the book needed had an open. Then
    `breached` is True if the other sessions show a breach and None if not: not evaluated is a
    different answer from no breach. `n_not_entered` counts names that had no open to enter at,
    `n_unsold` names still open past their exit: until it is 0 the last run is not the last."""

    evaluated: bool
    breached: bool | None
    n_sessions: int
    n_carried: int
    n_not_entered: int
    n_unsold: int
    n_late: int


def loss_limit_check(
    forward_start: date,
    last_scored_session: date,
    loss_limit: float,
    rows: Mapping[date, SignalRowRecord],
    opens: Opens,
    through: date,
    *,
    delistings: Mapping[str, DelistingRecord],
    delisting_return: float,
    already_breached: bool,
) -> LossLimitResult:
    """Check the book from its forward start to the open of `through`.

    `opens` are by database symbol on one price scale: the caller applies splits by the rule of
    188-02. An open that is missing, zero, negative or not finite is no open. A held name without
    one carries its last value, is counted, and is sold at its next open; a name due to enter without
    one is not bought."""
    if not loss_limit > 0:  # NaN fails this too
        raise ValueError("the loss limit must be positive")
    if not -1.0 <= delisting_return <= 0.0:
        raise ValueError("the delisting return must be in [-1, 0]")
    sessions = sorted(nyse_sessions(forward_start, through))
    n_late = sum(rows[day].late for day in sessions if day in rows)
    entering = {
        entry: set(rows[signal].db_symbols.values())
        for signal, entry in pairwise(sessions)
        if signal <= last_scored_session and signal in rows and rows[signal].held
    }
    real = {
        symbol: {
            day: price
            for day, price in opens.get(symbol, {}).items()
            if price is not None and math.isfinite(price) and price > 0
            if symbol not in delistings or day <= delistings[symbol].last_session
        }
        for symbol in set().union(*entering.values())
    }
    not_entered = {
        (symbol, entry)
        for entry, names in entering.items()
        for symbol in names
        if entry not in real[symbol]
    }
    marks = {
        symbol: _marks(series, sessions, delistings.get(symbol), delisting_return)
        for symbol, series in real.items()
    }
    total = peak = worst = 0.0
    n_carried = 0
    evaluated = True
    held: dict[str, float] = {}  # over the interval that ends at `day`
    overdue: set[str] = set()  # past their exit, waiting for an open; one halt is no outage
    previous = forward_start
    for day in sessions:
        for symbol, weight in held.items():
            before = marks[symbol][previous]
            if before > 0:  # a booked total loss stays at zero
                total += weight * (marks[symbol][day] / before - 1)
        peak = max(peak, total)
        worst = max(worst, peak - total)
        needed = {
            symbol
            for symbol in (held.keys() - overdue) | entering.get(day, set())
            if symbol not in delistings or day <= delistings[symbol].last_session
        }
        trading = {s for s in held if s not in delistings or day <= delistings[s].last_session}
        unsold = {symbol: held[symbol] for symbol in trading if day not in real[symbol]}
        n_carried += len(unsold)
        if needed and not any(day in real[symbol] for symbol in needed):
            evaluated = False
        held = held_weights(day, forward_start, last_scored_session, rows, marks, not_entered)
        # No open, no trade: what was held stays held, so an exit waits for the next real open.
        overdue = unsold.keys() - held.keys()
        held |= unsold
        previous = day
    breached = already_breached or worst >= loss_limit
    return LossLimitResult(
        evaluated=evaluated,
        breached=breached if evaluated else breached or None,
        n_sessions=len(sessions),
        n_carried=n_carried,
        n_not_entered=len(not_entered),
        n_unsold=len(overdue),
        n_late=n_late,
    )


def _marks(
    real: Mapping[date, float],
    sessions: list[date],
    gone: DelistingRecord | None,
    delisting_return: float,
) -> dict[date, float]:
    """One name's value per session: its open, else its last value; after its last session, that
    value with the frozen delisting return applied once. Absent before its first open."""
    marks: dict[date, float] = {}
    value: float | None = None
    for day in sessions:
        value = real.get(day, value)
        if value is not None:
            ended = gone is not None and day > gone.last_session
            marks[day] = value * (1 + delisting_return) if ended else value
    return marks
