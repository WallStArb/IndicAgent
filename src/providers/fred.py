"""FRED (St. Louis Fed) as an `EconomicSource`. All FRED request shapes live here.

Used for economic series (credit spreads, Treasury yields, real yields; todo 480), never prices.
The API key travels as a query parameter; `get_json` redacts it from every error.
"""

from __future__ import annotations

import asyncio
import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from src.core.http_json import HttpJsonError, get_json
from src.providers.economic_source import Series, SourceError

SOURCE = "fred"
_OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"
_SERIES_URL = "https://api.stlouisfed.org/fred/series"
_VINTAGE_DATES_URL = "https://api.stlouisfed.org/fred/series/vintagedates"
# ALFRED dates its release records on the St. Louis (Central time) calendar.
RELEASE_TZ = ZoneInfo("America/Chicago")
# ALFRED answers a request for at most 2,000 release dates (it calls them vintage dates; `vintage`
# means a research data span here), so a long history is fetched in windows of calendar days.
# output_type 4 is "initial release only": each observation once, with the value and the date it
# was first published (realtime_start).
_INITIAL_RELEASE_ONLY = "4"
# FRED marks a day with no observation as "."; that is missing, never zero (no_fill).
_MISSING = "."


def parse_observations(payload: dict) -> list[tuple[date, float]]:
    """(observation date, value) rows in date order, missing days dropped.

    Raises ValueError on a payload without observations or a non-finite value: a malformed
    response must fail the series, not store a partial history.
    """
    if "observations" not in payload:
        raise ValueError(f"no observations in response: {str(payload)[:120]}")
    rows: list[tuple[date, float]] = []
    for obs in payload["observations"]:
        raw = obs["value"]
        if raw == _MISSING:
            continue
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError(f"non-finite value on {obs['date']}")
        rows.append((date.fromisoformat(obs["date"]), value))
    rows.sort(key=lambda r: r[0])
    if len({d for d, _ in rows}) != len(rows):
        raise ValueError("duplicate observation dates")
    return rows


def parse_release_records(payload: dict) -> list[tuple[date, float, date]]:
    """(observation date, first value, first release date) from one output_type=4 response.

    A release before its observation is impossible and fails the series: it would let a value be
    read before it existed. Missing days (".") are dropped, never zero.
    """
    if "observations" not in payload:
        raise ValueError(f"no observations in response: {str(payload)[:120]}")
    rows: list[tuple[date, float, date]] = []
    for obs in payload["observations"]:
        if obs["value"] == _MISSING:
            continue
        value = float(obs["value"])
        if not math.isfinite(value):
            raise ValueError(f"non-finite value on {obs['date']}")
        day = date.fromisoformat(obs["date"])
        released = date.fromisoformat(obs["realtime_start"])
        if released < day:
            raise ValueError(f"release {released} before observation {day}")
        rows.append((day, value, released))
    return rows


def merge_release_records(
    batches: list[list[tuple[date, float, date]]],
) -> dict[date, tuple[float, date]]:
    """One (first value, first release date) per observation date across the windows: the earliest
    release wins. Two different values on the same release date fail (an ambiguous record)."""
    merged: dict[date, tuple[float, date]] = {}
    for batch in batches:
        for day, value, released in batch:
            seen = merged.get(day)
            if seen is None or released < seen[1]:
                merged[day] = (value, released)
            elif released == seen[1] and value != seen[0]:
                raise ValueError(f"two first values for {day} released {released}")
    return merged


def release_windows(start: date, end: date, window_days: int) -> list[tuple[date, date]]:
    """Consecutive, non-overlapping (realtime_start, realtime_end) windows of `window_days`
    calendar days covering [start, end]; one calendar day holds at most one release date, so a
    window of at most 2,000 days stays under ALFRED's release-date cap."""
    if window_days < 1:
        raise ValueError("window_days must be at least 1")
    windows = []
    lo = start
    while lo <= end:
        hi = min(lo + timedelta(days=window_days - 1), end)
        windows.append((lo, hi))
        lo = hi + timedelta(days=1)
    return windows


def parse_first_vintage(payload: dict) -> date:
    """The earliest vintage date (V0) from a vintagedates response sorted ascending. An
    observation whose release date is V0 was in ALFRED's first snapshot: its true first print may
    be earlier and is unknown."""
    dates = payload.get("vintage_dates")
    if not dates:
        raise ValueError(f"no vintage dates in response: {str(payload)[:120]}")
    return date.fromisoformat(dates[0])


def release_today() -> date:
    """Today's date on the ALFRED (Central time) calendar: a window must not end after it."""
    return datetime.now(RELEASE_TZ).date()


def normalize_unit(declared: str) -> str:
    """FRED's declared unit ("Percent", "Index 2015=100") as a code: lower case, underscores."""
    return declared.strip().lower().replace(" ", "_")


class FredSource:
    """`EconomicSource` for FRED: one entry is one series id."""

    name = SOURCE

    def __init__(self, api_key: str, max_attempts: int, window_days: int) -> None:
        self._api_key = api_key
        self._max_attempts = max_attempts
        self._window_days = window_days

    def validate(self, entry_id: str) -> None:
        if not entry_id:
            raise ValueError("empty FRED series id")

    async def fetch(
        self, entry_id: str, client: httpx.AsyncClient, release_records: bool = False
    ) -> dict[str, Series]:
        if not self._api_key:
            raise SourceError("FRED_API_KEY is not set")
        base = {"series_id": entry_id, "api_key": self._api_key, "file_type": "json"}
        observations = {
            **base,
            "sort_order": "asc",
            "observation_start": "1776-07-04",  # FRED's own earliest date: everything
        }
        try:
            # Two independent requests: run them together.
            payload, meta = await asyncio.gather(
                get_json(
                    client,
                    _OBSERVATIONS_URL,
                    observations,
                    secret=self._api_key,
                    max_attempts=self._max_attempts,
                ),
                get_json(
                    client, _SERIES_URL, base, secret=self._api_key, max_attempts=self._max_attempts
                ),
            )
            rows = parse_observations(payload)
            unit = normalize_unit(meta["seriess"][0]["units"])
        except (HttpJsonError, ValueError, KeyError, IndexError) as error:
            raise SourceError(f"{type(error).__name__}: {error}"[:200]) from None
        if not rows:
            raise SourceError("no observations returned")
        if not release_records:
            return {entry_id: Series(unit, rows)}
        try:
            first_vintage = parse_first_vintage(
                await get_json(
                    client,
                    _VINTAGE_DATES_URL,
                    {
                        **base,
                        "realtime_start": "1776-07-04",
                        "realtime_end": "9999-12-31",
                        "sort_order": "asc",
                        "limit": "1",
                    },
                    secret=self._api_key,
                    max_attempts=self._max_attempts,
                )
            )
            # Windows start at V0, not at the first served day. The merge gives the same result
            # whether or not ALFRED clips realtime_start: the first window holds V0 and the
            # earliest release wins, so days before V0 are stamped released = V0 (first_vintage).
            releases = await self._fetch_releases(base, first_vintage, client)
        except (HttpJsonError, ValueError, KeyError) as error:
            raise SourceError(f"release records: {type(error).__name__}: {error}"[:200]) from None
        return {entry_id: Series(unit, rows, releases, first_vintage)}

    async def _fetch_releases(
        self, base: dict[str, str], first_vintage: date, client: httpx.AsyncClient
    ) -> dict[date, tuple[float, date]]:
        """First value and release date per observation, windows fetched one after another (a
        series is a handful of requests; the writer's concurrency is across series)."""
        batches = []
        for lo, hi in release_windows(first_vintage, release_today(), self._window_days):
            params = {
                **base,
                "sort_order": "asc",
                "observation_start": "1776-07-04",
                "output_type": _INITIAL_RELEASE_ONLY,
                "realtime_start": lo.isoformat(),
                "realtime_end": hi.isoformat(),
            }
            payload = await get_json(
                client,
                _OBSERVATIONS_URL,
                params,
                secret=self._api_key,
                max_attempts=self._max_attempts,
            )
            batches.append(parse_release_records(payload))
        return merge_release_records(batches)
