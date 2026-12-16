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
import structlog

from src.core.http_json import HttpJsonError, get_json
from src.providers.economic_source import Series, SourceError

logger = structlog.get_logger(__name__)

SOURCE = "fred"
_OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"
_SERIES_URL = "https://api.stlouisfed.org/fred/series"
_VINTAGE_DATES_URL = "https://api.stlouisfed.org/fred/series/vintagedates"
# ALFRED dates its release records on the St. Louis (Central time) calendar.
RELEASE_TZ = ZoneInfo("America/Chicago")
# ALFRED answers a request for at most 2,000 release dates (it calls them vintage dates; `vintage`
# means a research data span here), so a long history is fetched in windows of calendar days.
# output_type 4 is "initial release only": each observation once, with the value and the date it
# was first published (realtime_start). Measured 2026-12-16 (THREEFYTP10, DGS10, BAMLC0A0CM), it
# leaves out three kinds of observation, which the other output types fill:
#   - every observation in the first vintage V0's snapshot: the observations endpoint does not
#     count V0 as a vintage date at all (a [V0, V0] request is refused), but output_type 1 with
#     realtime_start = realtime_end = V0 returns the snapshot;
#   - history backfilled in a later vintage (THREEFYTP10 1990-01..07, added 2019-10-15);
#   - a day first published as "." and filled later (DGS10 2020-08-19, BAMLC0A0CM 2025-02-13).
# The last two are read from output_type 3 (new and revised values only, one column per vintage).
_INITIAL_RELEASE_ONLY = "4"
_AS_OF_REALTIME = "1"
_NEW_AND_REVISED = "3"
# FRED marks a day with no observation as "."; that is missing, never zero (no_fill).
_MISSING = "."


def clamp_release(
    day: date, released: date, tolerance_days: int, clamped: set[date] | None
) -> date:
    """The release date to store. A release on or after its observation day is unchanged. ALFRED
    sometimes stamps a value's vintage one day before the observation it holds (a vendor date
    shift: NASDAQCOM 2014-11-07 first appears under vintage 2014-11-06). A release earlier by at
    most `tolerance_days` is clamped to the observation day, so available_at is the end of that day
    (errs late, never early) and the day is added to `clamped`; a larger gap fails the series."""
    if released >= day:
        return released
    if (day - released).days > tolerance_days:
        raise ValueError(f"release {released} before observation {day}")
    if clamped is not None:
        clamped.add(day)
    return day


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


def parse_release_records(
    payload: dict, tolerance_days: int = 0, clamped: set[date] | None = None
) -> list[tuple[date, float, date]]:
    """(observation date, first value, first release date) from one output_type=4 response.

    A release before its observation fails the series (it would let a value be read before it
    existed) unless it is within `tolerance_days` (see clamp_release; clamped days are added to
    `clamped`). Missing days (".") are dropped, never zero.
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
        released = clamp_release(
            day, date.fromisoformat(obs["realtime_start"]), tolerance_days, clamped
        )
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


def parse_vintage_snapshot(payload: dict, first_vintage: date) -> dict[date, float]:
    """(observation date -> value) from an output_type 1 response as of V0 alone: the values
    ALFRED's first snapshot held. A row whose realtime_start is not V0 fails (not that snapshot)."""
    if "observations" not in payload:
        raise ValueError(f"no observations in response: {str(payload)[:120]}")
    snapshot: dict[date, float] = {}
    for obs in payload["observations"]:
        if date.fromisoformat(obs["realtime_start"]) != first_vintage:
            raise ValueError(f"snapshot row {obs['date']} not as of {first_vintage}")
        if obs["value"] == _MISSING:
            continue
        value = float(obs["value"])
        if not math.isfinite(value):
            raise ValueError(f"non-finite value on {obs['date']}")
        snapshot[date.fromisoformat(obs["date"])] = value
    return snapshot


def parse_first_values(
    payload: dict,
    series_id: str,
    days: set[date],
    tolerance_days: int = 0,
    clamped: set[date] | None = None,
) -> list[tuple[date, float, date]]:
    """(observation date, first value, release date) for `days` from one output_type 3 response:
    one column `<series_id>_YYYYMMDD` per vintage in which the row is new or revised; the earliest
    column that is not "." is the first published value. Same refusals and clamp as
    parse_release_records."""
    if "observations" not in payload:
        raise ValueError(f"no observations in response: {str(payload)[:120]}")
    prefix = f"{series_id}_"
    rows: list[tuple[date, float, date]] = []
    for obs in payload["observations"]:
        day = date.fromisoformat(obs["date"])
        if day not in days:
            continue
        cells = []
        for key, raw in obs.items():
            if key == "date":
                continue
            if not key.startswith(prefix):
                raise ValueError(f"unexpected column {key}")
            cells.append((datetime.strptime(key[len(prefix) :], "%Y%m%d").date(), raw))
        for released, raw in sorted(cells):
            if raw == _MISSING:
                continue
            value = float(raw)
            if not math.isfinite(value):
                raise ValueError(f"non-finite value on {day}")
            rows.append((day, value, clamp_release(day, released, tolerance_days, clamped)))
            break
    return rows


def missing_runs(served: list[date], missing: set[date]) -> list[tuple[date, date]]:
    """(first, last) of each run of `missing` days that are consecutive in the served order: one
    narrow output_type 3 request per run and window, never one span over the whole history."""
    runs: list[tuple[date, date]] = []
    run: list[date] = []
    for day in sorted(served):
        if day in missing:
            run.append(day)
        elif run:
            runs.append((run[0], run[-1]))
            run = []
    if run:
        runs.append((run[0], run[-1]))
    return runs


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

    def __init__(
        self, api_key: str, max_attempts: int, window_days: int, release_tolerance_days: int
    ) -> None:
        self._api_key = api_key
        self._max_attempts = max_attempts
        self._window_days = window_days
        self._release_tolerance_days = release_tolerance_days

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
            vintage_payload = await get_json(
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
        except HttpJsonError as error:
            # A FRED-only series (SP500) answers 400 here: it has no ALFRED history, so a first
            # fetch cannot get release records. Such a series keeps its coverage row and its
            # assumed_lag rows and is never reloaded; one without them fails loudly.
            raise SourceError(
                f"{entry_id} has no ALFRED vintage dates on a first fetch (a FRED-only series "
                f"cannot get release records; exclude it from the reload): {error}"[:300]
            ) from None
        clamped: set[date] = set()
        try:
            first_vintage = parse_first_vintage(vintage_payload)
            # Windows start at V0. Output_type 4 leaves out V0's snapshot, later backfills and
            # days first published as "." (see _INITIAL_RELEASE_ONLY); _fetch_releases fills them,
            # and a served day still without a record fails the series in the writer.
            releases = await self._fetch_releases(
                base, first_vintage, [day for day, _ in rows], client, clamped
            )
        except (HttpJsonError, ValueError, KeyError) as error:
            raise SourceError(f"release records: {type(error).__name__}: {error}"[:200]) from None
        if clamped:
            logger.warning("fred.release_clamped", series_id=entry_id, count=len(clamped))
        return {entry_id: Series(unit, rows, releases, first_vintage, len(clamped))}

    async def _get(self, client: httpx.AsyncClient, params: dict[str, str]) -> dict:
        payload: dict = await get_json(
            client,
            _OBSERVATIONS_URL,
            params,
            secret=self._api_key,
            max_attempts=self._max_attempts,
        )
        return payload

    async def _fetch_releases(
        self,
        base: dict[str, str],
        first_vintage: date,
        served: list[date],
        client: httpx.AsyncClient,
        clamped: set[date],
    ) -> dict[date, tuple[float, date]]:
        """First value and release date per observation, requests made one after another (a
        series is a handful; the writer's concurrency is across series).

        1. output_type 4 per window from V0: the initial release of each day ALFRED reports.
        2. Served days without one, if any: V0's snapshot (one request) gives released = V0
           (basis first_vintage: the true first print may be earlier, so it errs late).
        3. Days still without one (a later backfill, a first print of "."): output_type 3 per run
           of such days and window, the earliest vintage holding a value.
        A release dated before its observation by at most the tolerance is clamped to the
        observation day; the clamped days are added to `clamped`.
        """
        windows = release_windows(first_vintage, release_today(), self._window_days)
        everything = {**base, "sort_order": "asc", "observation_start": "1776-07-04"}
        batches = []
        for lo, hi in windows:
            params = {
                **everything,
                "output_type": _INITIAL_RELEASE_ONLY,
                "realtime_start": lo.isoformat(),
                "realtime_end": hi.isoformat(),
            }
            batches.append(
                parse_release_records(
                    await self._get(client, params), self._release_tolerance_days, clamped
                )
            )
        releases = merge_release_records(batches)
        missing = {day for day in served if day not in releases}
        if not missing:
            return releases
        v0 = first_vintage.isoformat()
        snapshot = parse_vintage_snapshot(
            await self._get(
                client,
                {
                    **everything,
                    "output_type": _AS_OF_REALTIME,
                    "realtime_start": v0,
                    "realtime_end": v0,
                },
            ),
            first_vintage,
        )
        for day in missing & snapshot.keys():
            releases[day] = (snapshot[day], first_vintage)
        rest = missing - snapshot.keys()
        late: list[list[tuple[date, float, date]]] = []
        for run_lo, run_hi in missing_runs(served, rest):
            for lo, hi in windows:
                params = {
                    **base,
                    "sort_order": "asc",
                    "observation_start": run_lo.isoformat(),
                    "observation_end": run_hi.isoformat(),
                    "output_type": _NEW_AND_REVISED,
                    "realtime_start": lo.isoformat(),
                    "realtime_end": hi.isoformat(),
                }
                late.append(
                    parse_first_values(
                        await self._get(client, params),
                        base["series_id"],
                        rest,
                        self._release_tolerance_days,
                        clamped,
                    )
                )
        releases.update(merge_release_records(late))
        return releases
