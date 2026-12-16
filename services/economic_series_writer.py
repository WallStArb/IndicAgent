"""EconomicSeriesWriter: FRED and NY Fed series -> economic_series_observation, append-only.

Oneshot batch (todo 480). Fetches each entry of APR `infra.economic_series.sources` in full (a FRED
series, or a NY Fed rate type that expands to one series per published field) and appends what
is new or changed; it never updates or deletes (the table has a trigger).

Inside the run, one direction: sources fetch (I/O, concurrent up to
`infra.economic_series.fetch_concurrency`, one shared HTTP client) -> `plan_rows` decides what to
append (pure) -> this writer persists, one series at a time in arrival order (the table's only
writer, never concurrent). Sources implement `EconomicSource` and are looked up by name, so a new
source is a module and a registry line, not a branch here. A series
with no coverage row is a first fetch. A FRED series then also fetches its ALFRED release records
(todo 482): each observation is stored with its first published value and available_at = the end
of its release day in America/Chicago, ALFRED's calendar (basis release_record; first_vintage when
the release date is the series' first vintage date, not a true first print), and a value FRED
serves today that differs from the first value is appended as a revision stamped with the fetch
time. A source with
no release records (NY Fed, Yahoo) keeps the estimate: the end of the business day
`infra.economic_series.assumed_lag_business_days` after the observation date (basis assumed_lag;
exchange holidays are not modeled, so it can fall a day early). A series whose `kind` is
reference_period (a value about a period, published weeks later) refuses that estimate: a rule
basis on such a series would be weeks early. Every later run stamps what it finds new or revised
with the fetch time (basis fetch). A stored day FRED no longer serves (the ICE BofA spreads are limited to a trailing
window) is kept and counted.

Usage:
    python services/economic_series_writer.py                      # every series in APR
    python services/economic_series_writer.py --series DGS10 SOFR   # APR entry ids
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta

import asyncpg
import httpx

from services.batch_support.config import cfg as _cfg
from services.batch_support.db import load_apr_dict_async
from src.config.settings import Settings
from src.core.agent.base_batch import BaseBatch
from src.observability.metrics import counter
from src.observability.otel import OTelInitError, init_otel_providers
from src.providers.economic_source import EconomicSource, Series, SourceError
from src.providers.fred import RELEASE_TZ, FredSource
from src.providers.nyfed import NyFedSource
from src.providers.yahoo import YahooSource

_JOB = "economic-series-writer"
# Per-run outcome counts, labeled {outcome} only: never per series (the detail stays in the log).
_OUTCOME_TOTAL = counter(
    "economic_series_outcome_total",
    "economic_series_writer per-run outcome counts: observations inserted, revisions appended, "
    "stored days FRED no longer serves, failed series, audit days off. Never labeled by series.",
)
BASIS_ASSUMED_LAG = "assumed_lag"
BASIS_FETCH = "fetch"
BASIS_RELEASE_RECORD = "release_record"
BASIS_FIRST_VINTAGE = "first_vintage"
# Bases that estimate a publication time from a rule instead of reading it (declared_rule is the
# NY Fed's declared time, not built yet). plan_rows refuses them on a reference_period series.
RULE_BASES = frozenset({BASIS_ASSUMED_LAG, "declared_rule"})
# The CVR namespace economic_series_kind (migration 683) holds the same codes; a test pins them.
KINDS = frozenset({"daily_level", "reference_period", "schedule"})
_APR_KEY = "infra.economic_series.sources"


@dataclasses.dataclass(frozen=True)
class NewRow:
    observation_date: date
    value: float
    available_at: datetime
    basis: str
    is_revision: bool


@dataclasses.dataclass(frozen=True)
class Plan:
    rows: list[NewRow]
    n_vanished: int  # stored days inside the fetched span that FRED did not serve


@dataclasses.dataclass(frozen=True)
class AuditResult:
    name: str
    n_common: int  # days both sides have
    n_off: int  # common days outside the tolerance
    worst: float  # largest absolute difference on a common day
    n_one_sided: int  # days only one side has


def audit_identity(
    whole: dict[date, float],
    left: dict[date, float],
    right: dict[date, float],
    tolerance: float,
    name: str,
) -> AuditResult:
    """Check whole = left - right (T10Y2Y = DGS10 - DGS2) on the days all three exist. Reported,
    never repaired: the stored rows are what the publisher released."""
    legs = left.keys() & right.keys()
    common = sorted(whole.keys() & legs)
    gaps = [abs(whole[d] - (left[d] - right[d])) for d in common]
    return AuditResult(
        name,
        len(common),
        sum(1 for g in gaps if g > tolerance),
        max(gaps, default=0.0),
        len(whole.keys() ^ legs),
    )


# Standing identity audits: (name, whole, left, right).
_IDENTITIES = (("T10Y2Y_eq_DGS10_minus_DGS2", "T10Y2Y", "DGS10", "DGS2"),)


class _SeriesFailure(Exception):
    """One series could not be written (a database error is handled the same way); the run
    continues and fails at the end."""


def parse_series_config(entries: object, sources: Mapping[str, EconomicSource]) -> list[dict]:
    """The APR source list (the decoded json value), validated against the registered sources,
    `source` defaulted to fred. Raises ValueError on a malformed entry: a typo must stop the run,
    not silently drop a series."""
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{_APR_KEY} must be a non-empty JSON list")
    seen: set[tuple[str, str]] = set()
    out = []
    for entry in entries:
        entry = {"source": "fred", **entry}
        series_id = entry.get("series_id")
        if entry["source"] not in sources:
            raise ValueError(f"{entry}: source must be one of {sorted(sources)}")
        if not series_id or (entry["source"], series_id) in seen:
            raise ValueError(f"missing or duplicate series_id in {entry}")
        seen.add((entry["source"], series_id))
        sources[entry["source"]].validate(series_id)
        if entry.get("kind") not in KINDS:
            raise ValueError(f"{series_id}: kind must be one of {sorted(KINDS)}")
        if not entry.get("consumer"):
            raise ValueError(f"{series_id}: every series names a consumer")
        out.append(entry)
    return out


def available_after(day: date, lag_business_days: int) -> datetime:
    """The end (next 00:00 UTC) of the business day `lag_business_days` after `day`: a daily
    series is published during that day, so no read before its end can have seen the value.
    Weekends are skipped; exchange holidays are not modeled."""
    published = day
    remaining = lag_business_days
    while remaining > 0:
        published += timedelta(days=1)
        if published.weekday() < 5:
            remaining -= 1
    end = published + timedelta(days=1)
    return datetime(end.year, end.month, end.day, tzinfo=UTC)


def release_available_at(released: date) -> datetime:
    """The end of the day a value was first published, in America/Chicago (ALFRED's calendar),
    as UTC: nothing read before it can have seen the value. Midnight local always exists (zone
    transitions happen at 02:00), so the offset is 5 or 6 hours by season."""
    end = released + timedelta(days=1)
    return datetime(end.year, end.month, end.day, tzinfo=RELEASE_TZ).astimezone(UTC)


def _plan_release_records(
    fetched: list[tuple[date, float]],
    releases: dict[date, tuple[float, date]],
    now: datetime,
    first_vintage: date | None,
) -> list[NewRow]:
    """First fetch with release records: every observation at its first published value and
    release time; a value served today that differs is a revision stamped with the fetch time (the
    revision's own release date is not recorded here, so now is an upper bound). An observation
    released on first_vintage (V0) takes basis first_vintage: ALFRED holds no earlier record, so
    its true first print may be earlier and available_at errs late, never early."""
    current = dict(fetched)
    missing = sorted(day for day in current if day not in releases)
    if missing:
        raise ValueError(
            f"{len(missing)} observations without a release record, first {missing[0]}"
        )
    rows: list[NewRow] = []
    for day in sorted(releases):
        value, released = releases[day]
        if released < day:  # never read a value before its observation day
            raise ValueError(f"release {released} before observation {day}")
        at = min(release_available_at(released), now)
        basis = BASIS_FIRST_VINTAGE if released == first_vintage else BASIS_RELEASE_RECORD
        rows.append(NewRow(day, value, at, basis, False))
        # at == now means released today: a differing value appends on the next run instead
        # (the key is series, day and available_at, so a same-instant revision would collide).
        if day in current and current[day] != value and at < now:
            rows.append(NewRow(day, current[day], now, BASIS_FETCH, True))
    return rows


def plan_rows(
    fetched: list[tuple[date, float]],
    stored: dict[date, float],
    first_fetch: bool,
    now: datetime,
    lag_days: int,
    releases: dict[date, tuple[float, date]] | None = None,
    kind: str = "daily_level",
    first_vintage: date | None = None,
) -> Plan:
    """Rows to append for one series: days not yet stored, and stored days whose value changed.

    first_fetch: no coverage row exists. With release records every row is read from them;
    without, its available_at is an estimate (the end of the publication business day, never later
    than now), which a reference_period series refuses (ValueError, any row whose basis is in
    RULE_BASES). Afterwards a new or revised day is stamped with now.
    """
    rows: list[NewRow] = []
    if first_fetch and releases is not None:
        rows = _plan_release_records(fetched, releases, now, first_vintage)
    else:
        for day, value in fetched:
            if day not in stored:
                if first_fetch:
                    at = min(available_after(day, lag_days), now)
                    rows.append(NewRow(day, value, at, BASIS_ASSUMED_LAG, False))
                else:
                    rows.append(NewRow(day, value, now, BASIS_FETCH, False))
            elif stored[day] != value:
                rows.append(NewRow(day, value, now, BASIS_FETCH, True))
    if kind == "reference_period" and any(r.basis in RULE_BASES for r in rows):
        raise ValueError("a reference_period series needs release records, not an assumed lag")
    served = {day for day, _ in fetched}
    lo, hi = fetched[0][0], fetched[-1][0]
    vanished = sum(1 for day in stored if lo <= day <= hi and day not in served)
    return Plan(rows, vanished)


class EconomicSeriesWriter(BaseBatch):
    """Batch service: registered sources -> economic_series_observation and its coverage."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, settings: Settings, only: list[str]) -> None:
        super().__init__(db_dsn)
        self._settings = settings
        self._only = only

    def _sources(
        self, max_attempts: int, window_days: int, release_tolerance_days: int
    ) -> dict[str, EconomicSource]:
        """The source registry: adding a source is one line here and its module."""
        registered: list[EconomicSource] = [
            FredSource(
                self._settings.fred_api_key, max_attempts, window_days, release_tolerance_days
            ),
            NyFedSource(max_attempts),
            YahooSource(max_attempts),
        ]
        return {source.name: source for source in registered}

    async def execute(self, pool: asyncpg.Pool) -> None:
        async with pool.acquire() as conn:
            apr = await load_apr_dict_async(conn, ["infra.economic_series.%"])
        sources = self._sources(
            int(_cfg(apr, "infra.economic_series.http_max_attempts", 3)),
            int(_cfg(apr, "infra.economic_series.alfred_window_days", 2000)),
            int(_cfg(apr, "infra.economic_series.release_before_observation_tolerance_days", 3)),
        )
        entries = parse_series_config(_cfg(apr, _APR_KEY, []), sources)
        if self._only:
            unknown = set(self._only) - {e["series_id"] for e in entries}
            if unknown:
                raise RuntimeError(f"economic_series_writer: not in {_APR_KEY}: {unknown}")
            entries = [e for e in entries if e["series_id"] in self._only]
        async with pool.acquire() as conn:
            covered = {
                r["series_id"]
                for r in await conn.fetch(
                    "SELECT series_id FROM economic_series_observation_coverage"
                )
            }
        lag_days = int(_cfg(apr, "infra.economic_series.assumed_lag_business_days", 1))
        timeout_sec = float(_cfg(apr, "infra.economic_series.http_timeout_sec", 60))
        gate = asyncio.Semaphore(int(_cfg(apr, "infra.economic_series.fetch_concurrency", 4)))

        totals = {"inserted": 0, "revised": 0, "vanished": 0}
        failed: list[str] = []
        n_series = 0
        async with httpx.AsyncClient(timeout=timeout_sec) as client:

            async def fetch(entry: dict) -> tuple[dict, dict[str, Series], str | None]:
                async with gate:
                    try:
                        source = sources[entry["source"]]
                        # A series with no coverage row is a first fetch: ask for release records.
                        first = entry["series_id"] not in covered
                        return entry, await source.fetch(entry["series_id"], client, first), None
                    except SourceError as error:
                        return entry, {}, str(error)
                    except Exception as error:
                        # A payload shape no parser expected (a null where a value belongs) fails
                        # this entry, loudly, without aborting the entries still in flight.
                        return entry, {}, f"unexpected {type(error).__name__}: {error}"[:200]

            # Fetches overlap; writes do not: each completed fetch is written before the next is
            # taken, so the table has one writer and one transaction at a time.
            for completed in asyncio.as_completed([fetch(e) for e in entries]):
                entry, fetched, error = await completed
                if error is not None:
                    failed.append(f"{entry['source']}/{entry['series_id']}: {error}")
                    continue
                for series_id, series in fetched.items():
                    try:
                        n_new, n_revised, n_vanished = await self._write_series(
                            pool, entry["source"], series_id, series, lag_days, entry["kind"]
                        )
                    except (_SeriesFailure, ValueError, asyncpg.PostgresError) as write_error:
                        failed.append(f"{entry['source']}/{series_id}: {write_error}")
                        continue
                    totals["inserted"] += n_new
                    totals["revised"] += n_revised
                    totals["vanished"] += n_vanished
                    n_series += 1
                    self.logger.info(
                        "economic_series_writer.series",
                        source=entry["source"],
                        series_id=series_id,
                        inserted=n_new,
                        revised=n_revised,
                        vanished=n_vanished,
                        clamped=series.clamped_days,
                        kind=entry["kind"],
                    )
        audits = await self._run_audits(
            pool, float(_cfg(apr, "infra.economic_series.audit_tolerance", 0.011))
        )
        self.logger.info(
            "economic_series_writer.done",
            series=n_series,
            **totals,
            failed=len(failed),
            audits_off=audits,
        )
        for outcome, n in {**totals, "failed": len(failed), "audit_off": audits}.items():
            _OUTCOME_TOTAL.add(n, {"outcome": outcome})
        if failed:
            raise RuntimeError(f"economic_series_writer: {len(failed)} failures: {failed}")

    async def _run_audits(self, pool: asyncpg.Pool, tolerance: float) -> int:
        """Run the standing identity audits on the stored current values; log each result and
        return the days off in total. A missing leg skips that audit (logged), never fails the run.
        """
        n_off = 0
        async with pool.acquire() as conn:
            for name, whole, left, right in _IDENTITIES:
                series = {}
                for series_id in (whole, left, right):
                    rows = await conn.fetch(
                        "SELECT observation_date, value FROM economic_series_observation_current "
                        "WHERE series_id = $1",
                        series_id,
                    )
                    series[series_id] = {r["observation_date"]: r["value"] for r in rows}
                if not all(series.values()):
                    self.logger.warning("economic_series_writer.audit_skipped", audit=name)
                    continue
                result = audit_identity(series[whole], series[left], series[right], tolerance, name)
                n_off += result.n_off
                self.logger.info(
                    "economic_series_writer.audit",
                    audit=result.name,
                    n_common=result.n_common,
                    n_off=result.n_off,
                    worst=result.worst,
                    n_one_sided=result.n_one_sided,
                )
        return n_off

    async def _write_series(
        self,
        pool: asyncpg.Pool,
        source: str,
        series_id: str,
        series: Series,
        lag_days: int,
        kind: str,
    ) -> tuple[int, int, int]:
        """Append one series' new and revised days in one transaction; returns (new, revised,
        vanished)."""
        fetched = series.rows
        now = datetime.now(UTC)
        async with pool.acquire() as conn, conn.transaction():
            stored = {
                r["observation_date"]: r["value"]
                for r in await conn.fetch(
                    "SELECT observation_date, value FROM economic_series_observation_current "
                    "WHERE series_id = $1",
                    series_id,
                )
            }
            coverage = await conn.fetchrow(
                "SELECT unit, kind FROM economic_series_observation_coverage WHERE series_id = $1",
                series_id,
            )
            if coverage is not None and coverage["unit"] != series.unit:
                raise _SeriesFailure(
                    f"{series_id}: unit changed from {coverage['unit']} to {series.unit}"
                )
            if coverage is not None and coverage["kind"] != kind:
                raise _SeriesFailure(f"{series_id}: kind changed from {coverage['kind']} to {kind}")
            plan = plan_rows(
                fetched,
                stored,
                coverage is None,
                now,
                lag_days,
                series.releases,
                kind,
                series.first_vintage,
            )
            if plan.n_vanished:
                self.logger.warning(
                    "economic_series_writer.vanished_days", series_id=series_id, n=plan.n_vanished
                )
            await conn.executemany(
                "INSERT INTO economic_series_observation "
                "(source, series_id, observation_date, value, available_at, availability_basis, "
                "compute_version) VALUES ($1, $2, $3, $4, $5, $6, $7)",
                [
                    (
                        source,
                        series_id,
                        r.observation_date,
                        r.value,
                        r.available_at,
                        r.basis,
                        self.compute_version,
                    )
                    for r in plan.rows
                ],
            )
            await conn.execute(
                "INSERT INTO economic_series_observation_coverage "
                "(series_id, unit, covered_from, covered_to, checked_at, kind) "
                "VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT (series_id) DO UPDATE SET "
                "covered_from = LEAST(economic_series_observation_coverage.covered_from, "
                "EXCLUDED.covered_from), "
                "covered_to = GREATEST(economic_series_observation_coverage.covered_to, "
                "EXCLUDED.covered_to), "
                "checked_at = EXCLUDED.checked_at",
                series_id,
                series.unit,
                fetched[0][0],
                fetched[-1][0],
                now,
                kind,
            )
        n_revised = sum(1 for r in plan.rows if r.is_revision)
        return len(plan.rows) - n_revised, n_revised, plan.n_vanished


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch FRED and NY Fed economic series")
    parser.add_argument("--series", nargs="*", default=[], help="limit to these series ids")
    args = parser.parse_args()
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    settings = Settings()
    db_dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    asyncio.run(EconomicSeriesWriter(db_dsn, settings, args.series).run())


if __name__ == "__main__":
    main()
