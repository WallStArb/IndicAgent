"""The development / held-out split of docs/plans/2026-12-24-dividend-data-fix.md."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

DEVELOPMENT = "even"
HELD_OUT = "odd"


def half_of(symbol: str) -> str:
    """Last hex digit of md5(symbol): even is development, odd is held out."""
    return (
        DEVELOPMENT if int(hashlib.md5(symbol.encode()).hexdigest()[-1], 16) % 2 == 0 else HELD_OUT
    )


def require_development(symbols: Iterable[str]) -> None:
    """Raise on any held-out name: the guard at every scoring output."""
    bad = sum(1 for s in symbols if half_of(s) != DEVELOPMENT)
    if bad:
        raise RuntimeError(f"{bad} held-out names reached a scorer")
