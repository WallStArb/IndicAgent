"""When the nightly may change the identity map by itself (todo 857): pure checks, the limits passed
in. A list is compared with the last one that passed, not the last one on disk, so a second short
list in a row does not pass."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

LISTS = ("tickers_active", "tickers_delisted")


@dataclass(frozen=True)
class ListState:
    name: str  # the capture folder
    fetched: date
    rows: int


def list_refusals(
    found: Mapping[str, ListState],
    baseline: Mapping[str, int],
    today: date,
    *,
    max_age_days: int,
    max_drop_share: float,
) -> list[str]:
    """Why the night's lists may not be used; empty when they may."""
    reasons = []
    for endpoint in LISTS:
        state, before = found.get(endpoint), baseline.get(endpoint)
        if state is None:
            reasons.append(f"{endpoint}: no whole capture")
        elif before is None:
            reasons.append(f"{endpoint}: no accepted list to compare with (seed the state file)")
        elif (today - state.fetched).days > max_age_days:
            reasons.append(
                f"{endpoint}: {state.name} was fetched {state.fetched}, over {max_age_days} day(s) old"
            )
        elif state.rows < before * (1 - max_drop_share):
            reasons.append(
                f"{endpoint}: {state.name} has {state.rows} rows, the last accepted one {before}"
            )
    return reasons


def count_refusal(what: str, n: int, limit: int) -> str | None:
    """Why ``n`` changes of one kind are too many to apply unattended."""
    return None if n <= limit else f"{n} {what} in one night, over the limit of {limit}"
