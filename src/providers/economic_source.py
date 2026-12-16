"""The contract every economic series source implements (todo 480).

A source turns one configured entry (a FRED series id, a NY Fed rate type) into one or more series,
each with its declared unit. It fetches and normalizes only: availability, revisions and persistence
belong to the writer. Adding a source is a new module implementing `EconomicSource` and one line in
the writer's registry; nothing branches on source names.
"""

from __future__ import annotations

from datetime import date
from typing import NamedTuple, Protocol

import httpx


class Series(NamedTuple):
    unit: str  # declared by the source, never inferred from a value
    rows: list[tuple[date, float]]  # (observation date, value), date order, missing days absent
    # Release records, only when the source has them and the caller asked: observation date ->
    # (value as first published, date it was first published). None means no record was fetched.
    releases: dict[date, tuple[float, date]] | None = None
    # With releases: the series' first vintage date V0 (ALFRED's first snapshot of it). A release
    # dated V0 is not a true first print; the writer gives it its own basis.
    first_vintage: date | None = None
    # With releases: how many observations had a release date clamped to their observation day
    # (a vintage stamped just before its observation); disclosed in the run log.
    clamped_days: int = 0


class SourceError(Exception):
    """One entry could not be fetched or parsed; the run continues and fails at the end."""


class EconomicSource(Protocol):
    name: str

    def validate(self, entry_id: str) -> None:
        """Raise ValueError if `entry_id` cannot be fetched from this source."""

    async def fetch(
        self, entry_id: str, client: httpx.AsyncClient, release_records: bool = False
    ) -> dict[str, Series]:
        """{series id: Series} as served today; raises SourceError. `release_records` asks a
        source that keeps them (FRED, through ALFRED) to also fetch each observation's first
        value and release date; a source without them ignores it."""
