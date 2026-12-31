"""The loss limit of a frozen book (plan 188-06, ruling 1 of 188-CONTEXT).

The drawdown from peak of the held book's raw simple return since the forward start, gross of cost,
against the limit stored at the freeze. A breach latches and bars promotion; it never stops the
run. Sealed: the result says whether it was evaluated, whether it breached and how complete the
prices were. No return, drawdown or distance to the limit leaves this module.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.positions import SignalRowRecord, held_weights

Opens = Mapping[str, Mapping[date, float | None]]


@dataclass(frozen=True)
class DelistingRecord:
    """A name that stopped trading; after `last_session` it is worth the frozen delisting return."""

    last_session: date


@dataclass(frozen=True)
class LossLimitResult:
    """`breached` is None when a session had no price at all and no earlier run had breached:
    not evaluated is a different answer from no breach."""

    evaluated: bool
    breached: bool | None
    n_sessions: int
    n_carried: int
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
    188-02. A single missing open carries the last value and is counted."""
    if not loss_limit > 0:  # NaN fails this too
        raise ValueError("the loss limit must be positive")
    sessions = sorted(nyse_sessions(forward_start, through))
    n_late = sum(row.late for day, row in rows.items() if day in set(sessions))
    names = {symbol for row in rows.values() if row.held for symbol in row.db_symbols.values()}
    if any(not any(series.get(day) for series in opens.values()) for day in sessions):
        return LossLimitResult(False, already_breached or None, len(sessions), 0, n_late)
    marks, carried = _marks(names, opens, sessions, delistings, delisting_return)
    total = peak = worst = 0.0
    n_carried = 0
    for today, following in zip(sessions, sessions[1:], strict=False):
        held = held_weights(today, forward_start, last_scored_session, rows, marks)
        for symbol, weight in held.items():
            now, after = marks[symbol][today], marks[symbol].get(following)
            if after is None:
                raise ValueError(f"a held name has no open or earlier value on {following}")
            n_carried += (symbol, following) in carried
            if now > 0:  # a total loss stays at zero
                total += weight * (after / now - 1)
        peak = max(peak, total)
        worst = max(worst, peak - total)
    breached = already_breached or worst >= loss_limit
    return LossLimitResult(True, breached, len(sessions), n_carried, n_late)


def _marks(
    names: set[str],
    opens: Opens,
    sessions: list[date],
    delistings: Mapping[str, DelistingRecord],
    delisting_return: float,
) -> tuple[dict[str, dict[date, float]], set[tuple[str, date]]]:
    """Each name's value per session: its open, else its last value carried (listed in the second
    result), else after its last session the frozen delisting value. Before a first open: absent."""
    marks: dict[str, dict[date, float]] = {}
    carried: set[tuple[str, date]] = set()
    for symbol in names:
        series, gone = opens.get(symbol, {}), delistings.get(symbol)
        value: float | None = None
        ended = False
        marks[symbol] = {}
        for day in sessions:
            if gone is not None and day > gone.last_session:
                if value is not None and not ended:
                    value *= 1 + delisting_return
                ended = True
            elif series.get(day) is not None:
                value = series[day]
            elif value is not None:
                carried.add((symbol, day))
            if value is not None:
                marks[symbol][day] = value
    return marks, carried
