"""How much of the universe has the forward book's inputs on one session (plan 188-07).

A feature batch over thin bars writes the names it can and reports success: its 1d rows for
2026-11-16 to 11-30 cover about 1,490 names a session against about 6,820 before. A scheduled
build and the nightly capture (188-02) ask this first.

Each input (the bars, the feature rows, or one feature column's non-missing values) has its own
expected names and its own floor. The expected names are the members that could have the row,
judged by the caller from data before the session: a name still in its warm-up has bars and no
features. A floor on the expected share of members refuses a set that collapsed, which
would otherwise read as full coverage of very few names.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from src.intelligence.research.membership import covered_through


@dataclass(frozen=True)
class InputCoverageResult:
    """Per input: the members expected to have a row on the session, and those that do."""

    session: date
    n_members: int
    n_expected: Mapping[str, int]
    n_present: Mapping[str, int]


def input_coverage(
    session: date,
    as_of: date,
    members: Collection[str],
    expected: Mapping[str, Collection[str]],
    rows: Mapping[str, Iterable[tuple[str, date]]],
) -> InputCoverageResult:
    """Coverage of the members built at month-end `as_of` on `session`.

    `rows` holds each input's (symbol, row date) pairs. A row date is the UTC date of the stored
    bar time (daily bars are stamped midnight UTC; a New York conversion reads the day before),
    and only rows dated on the session count: alignment would carry a stale row forward."""
    if not as_of < session <= covered_through(as_of):
        raise ValueError(f"membership of {as_of} does not cover session {session}")
    if not rows or rows.keys() != expected.keys():
        raise ValueError(f"inputs differ: rows {sorted(rows)}, expected {sorted(expected)}")
    universe = frozenset(members)
    n_expected: dict[str, int] = {}
    n_present: dict[str, int] = {}
    for name, pairs in rows.items():
        due = frozenset(expected[name])
        if not due or not due <= universe:
            raise ValueError(f"input {name}: expected names are empty or not all members")
        present = set()
        for symbol, day in pairs:
            if isinstance(day, datetime):  # a datetime never equals a date: it would read as stale
                raise ValueError(f"input {name}: row date of {symbol} is a datetime, not a date")
            if day == session:
                present.add(symbol)
        n_expected[name] = len(due)
        n_present[name] = len(due & present)
    return InputCoverageResult(session, len(universe), n_expected, n_present)


def coverage_problem(
    coverage: InputCoverageResult,
    floors: Mapping[str, float],
    expected_floors: Mapping[str, float],
) -> str | None:
    """Why the session is too thin to build or score, or None. Per input, `floors` is the least
    share of expected names present, `expected_floors` the least share of members expected."""
    inputs = coverage.n_present.keys()
    if floors.keys() != inputs or expected_floors.keys() != inputs:
        raise ValueError(f"inputs {sorted(inputs)} need one floor of each kind")
    thin = []
    for name in sorted(inputs):
        floor, expected_floor = floors[name], expected_floors[name]
        if not (0.0 < floor <= 1.0 and 0.0 < expected_floor <= 1.0):  # NaN fails this too
            raise ValueError(f"input {name}: floors must be in (0, 1]: {floor}, {expected_floor}")
        have, due = coverage.n_present[name], coverage.n_expected[name]
        if due / coverage.n_members < expected_floor:
            thin.append(f"{name} expected for only {due} members, under {expected_floor}")
        if have / due < floor:
            thin.append(f"{name} {have} of {due} expected, under {floor}")
    if not thin:
        return None
    return f"session {coverage.session} ({coverage.n_members} members): " + "; ".join(thin)
