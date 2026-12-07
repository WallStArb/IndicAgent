"""A two-cell battery module for the e17_null_battery driver tests: deterministic in the seed."""

from __future__ import annotations

import dataclasses

DIAGNOSTIC_CELLS = frozenset({"diag"})


@dataclasses.dataclass(frozen=True)
class Cell:
    name: str
    sessions: int = 10


def scenarios() -> tuple[Cell, ...]:
    return (Cell("alpha"), Cell("diag"))


def simulate(sc: Cell, seed: int) -> dict[str, tuple[float, float]]:
    p = ((seed * 2654435761) % 1000) / 1000.0
    return {"book_x": (p - 0.5, p)}
