"""Massive nightly leaf: keep the flat-file archive and its raw load current, no manual step.

One night is: list the vendor, download the day files the manifest lacks, then load the months
those files touched into ohlcv_raw (vendor massive), 1d then 5m, through the existing loader. The
vendor posts a day's file the next calendar day, so the timer fires around 12:00 UTC.

The window is derived, never remembered, so a missed night heals itself:

- fetch: every vendor key absent from the manifest, whatever its date, one day at a time. A day
  with no key (weekend, holiday, a file not yet posted) is not an error.
  A failed download leaves the manifest where it was, so the same window is asked again.
- load: per timeframe, every month from the first one after the archive end with an archived day
  that no recorded whole load holds (``months_to_load``). The record is ``ohlcv_feed_load``, written
  by the loader on exit 0 only, so a load that failed or stopped part way is asked again whatever
  rows it left. A month that fails stops that timeframe: no later month loads before it.
- late days: an archived day missing from a closed month's record (a late post), or a day fetched
  tonight from before the first month, is never loaded: a reload of an old month under today's
  identity map is a lead decision. It is logged, written to ``late_keys_<UTC date>.json`` beside
  the manifest, and the night exits 1 with status ``manual_load``, every night until a hand load
  records it, after the recent months have loaded.
- the archive end's own month is loaded by hand; the night names it while it has no record.

Drift is reported, never acted on: every listed key's ETag and size is compared with the manifest
(``md.restat_drift``); a difference is not downloaded or loaded. The report goes to
``etag_drift_<UTC date>.json`` beside the manifest, the run counts as status ``drift`` and exits 0,
because the archive as served is correct; a repost is a lead decision (a manual ``--restat``).

Refusals, all exit 1 with a loud log and nothing advanced: the quiet check fails, at the start and
again before the load (the step 7 interlock the ticker entity map install uses: no Massive loader
or nightly process, no Massive load row in the last 30 minutes); a blank ETag in the listing or
the manifest; a fetched file whose manifest record does not match the listing; the newest
``tickers_active`` or ``splits`` capture stale or incomplete (after the files are fetched, before any
load; ``indicagent-massive-reference-capture`` takes both an hour earlier); any download or load step
fails. Dry run is the default and still lists the vendor (a read); it downloads and writes
nothing, and prints the window.

1d loads every name the identity map places, 5m the ``tier_5m`` names; then every other name with a
span in the month gets its 5m as raw only (no canonical, no month record; todo 857). That raw-only
load runs after the tier loads and cannot stop them. Its months are written to
``raw_only_pending.json`` beside the manifest before any load and leave it only when their raw-only
load exits 0, so a failed or killed one is asked again every night, closed month or not. A 5m file
posted late into a closed month owes that month too. While one is left the night exits 1 (status
``raw_only_pending``); every applied night publishes the gauge ``job_pending_items`` for each month
in the file (its name count, 1 if unknown). If a month keeps failing, load it by hand with
``--raw-only``. An unreadable file is a failure, never an empty list, and is not overwritten; nor
does a failed write stop the other loads. Months that could not be written to the file are logged
and published as ``raw_only unmarked``: add them to the file by hand. The names
``ops_massive_identity_check`` flags at that load still load raw and are held from compute. Each load that exits 0 records the names whose
identity was unresolved that night (``ohlcv_feed_load``), and the month-end guard refuses on them. A month whose last session is loaded while the map update refused is recorded on the old map and
no later night asks for it again. It is written to ``stale_map_months.json`` with the refusal and
the tickers of its day files that had no span, and every night names it, publishes the gauge and
exits 1 until each timeframe loaded that way is recorded again after a night on which the map
updated (a hand load, tier and raw-only). The test is the time of that update, not whether every
listed ticker has a span: some rightly never get one (a test symbol, a held preferred).

The load uses the newest installed identity map (the loader's default); this leaf never picks a
map. Disk headroom: ``--min-free-gb`` for the download, the loader's own APR floor for the load.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import asyncpg
import psycopg
import structlog

from scripts.infrastructure.massive import massive_download as md
from scripts.ops.bars import ops_map_steps as maps
from scripts.ops.bars import ops_massive_identity_check as identity
from scripts.ops.bars import ops_massive_load as loader
from services import feed_load
from services.ticker_entity_map_writer import InstallRefused, require_massive_quiet
from src.config.settings import get_settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.archive_end import resolve_archive_end
from src.intelligence.bars.sessions import nyse_sessions
from src.observability.metrics import (
    JOB_COMPLETED_TOTAL,
    JOB_DURATION_SECONDS,
    JOB_PENDING_ITEMS,
    flush_and_shutdown_metrics,
)
from src.observability.otel import OTelInitError, init_otel_providers

# Matches the systemd unit suffix (indicagent-massive-nightly), the job label every oneshot emits.
_JOB = "massive-nightly"
_TIMEFRAME_DATASET = {"1d": "day_aggs_v1", "5m": "minute_aggs_v1"}
_LOAD_ORDER = ("1d", "5m")  # daily first: 1d is the canonical series, 5m the liquidity tier
_LOG_FILE = "logs/ops_massive_nightly.log"
_PENDING_FILE = "raw_only_pending.json"
_STALE_FILE = "stale_map_months.json"

log = structlog.get_logger("ops_massive_nightly")


@dataclass(frozen=True)
class Window:
    """Inclusive file-day range to fetch."""

    first: date
    last: date


Month = tuple[int, int]
# month -> {"reason", "tickers", "loaded": {timeframe: recorded_at of the load on the old map}}
StaleMonths = dict[Month, dict]
Completed = Mapping[Month, Collection[date]]  # month -> the days its newest whole load read


def month_of(day: date) -> Month:
    return day.year, day.month


def first_nightly_day(archive_end: date) -> date:
    """First day of the first month that starts on or after the archive end."""
    if archive_end.day == 1:
        return archive_end
    return (archive_end.replace(day=1) + timedelta(days=32)).replace(day=1)


def closed_months(completed: Completed) -> set[Month]:
    """The recorded months before the one holding the day after the newest recorded day."""
    if not completed:
        return set()
    open_from = month_of(max(max(days) for days in completed.values()) + timedelta(days=1))
    return {month for month in completed if month < open_from}


def missing_days(archived: Iterable[date], completed: Completed) -> set[date]:
    return {day for day in archived if day not in completed.get(month_of(day), ())}


def months_to_load(archived: Iterable[date], completed: Completed, floor: date) -> list[Month]:
    """The months from ``floor`` on, oldest first, with an archived day no whole load holds; a day
    posted late into a closed month is not one (``late_days``)."""
    months = {month_of(day) for day in missing_days(archived, completed) if day >= floor}
    return sorted(months - closed_months(completed))


def late_days(
    archived: Mapping[date, str], completed: Completed, floor: date, fetched: Collection[str]
) -> list[date]:
    """Archived days the night never loads: missing from a closed month's record, or fetched
    tonight (``fetched`` keys) from before ``floor``."""
    closed = closed_months(completed)
    return sorted(
        day
        for day in missing_days(archived, completed)
        if month_of(day) in closed or (day < floor and archived[day] in fetched)
    )


def closes_month(days: Collection[date]) -> bool:
    """True when no NYSE session of the month follows the newest of ``days``: no later night
    loads that month again."""
    newest = max(days)
    later = nyse_sessions(newest + timedelta(days=1), newest + timedelta(days=10))
    return month_of(min(later)) != month_of(newest)


def absent_from_manifest(
    entries: list[md.KeyEntry], manifest: dict[str, dict]
) -> list[md.KeyEntry]:
    """Every listed key the manifest has no record of, whatever its date: a day that failed
    earlier or was posted late is as missing as a new one. A key already recorded is never
    refetched here, even under a new ETag or size (that is drift, reported)."""
    return [e for e in entries if e.key not in manifest]


@dataclass(frozen=True)
class Steps:
    """The night's effects, injected so the decision logic runs on fakes (no network, no DB)."""

    vendor_entries: Callable[[], list[md.KeyEntry]]
    archived: Callable[[str], dict[date, str]]  # manifest file days of a dataset -> key
    to_download: Callable[[list[md.KeyEntry]], list[md.KeyEntry]]
    drift: Callable[[list[md.KeyEntry]], list[dict]]  # md.restat_drift rows
    write_report: Callable[[str, list[dict]], Path]  # (name, rows) -> etag_drift / late_keys file
    unverified: Callable[[list[md.KeyEntry]], list[str]]  # window keys without a matching record
    has_raw: Callable[[str], bool]  # whether a timeframe holds any Massive raw row
    completed: Callable[[str], Completed]  # the recorded whole loads of a timeframe
    archive_end: date
    stale_captures: Callable[[], str | None]  # why a reference list is too old to load on
    require_quiet: Callable[[], None]  # raises InstallRefused
    download: Callable[[str, Window], int]  # (dataset, days) -> 0 on success
    load: Callable[[str, int, int], int]  # (timeframe, year, month) -> 0 on success
    held_in_use: Callable[[], list[str]]  # active or tier_5m names held from compute
    load_raw: Callable[[int, int], tuple[int, int | None]]  # (year, month) -> exit, names
    read_raw_pending: Callable[[], dict[Month, int | None]]  # month -> names; ValueError
    write_raw_pending: Callable[[dict[Month, int | None]], None]
    update_map: Callable[[], maps.MapResult]  # brake, lists, span ends, new spans
    recorded_at: Callable[[str], Mapping[Month, datetime]]  # when each newest load was recorded
    unspanned: Callable[[int, int], list[str]]  # day-file tickers of a month with no span
    read_stale_months: Callable[[], StaleMonths]  # ValueError if unreadable
    write_stale_months: Callable[[StaleMonths], None]
    now: Callable[[], datetime]


def _pending(
    steps: Steps, completed: Mapping[str, Completed], todo: Sequence[md.KeyEntry] = ()
) -> dict[str, list[Month]]:
    """Per timeframe, the months to load once ``todo`` is in the manifest."""
    floor = first_nightly_day(steps.archive_end)
    return {
        tf: months_to_load(
            {*steps.archived(ds), *(date.fromisoformat(e.date) for e in todo if e.dataset == ds)},
            completed[tf],
            floor,
        )
        for tf, ds in _TIMEFRAME_DATASET.items()
    }


def _late(steps: Steps, completed: Mapping[str, Completed], fetched: Collection[str]) -> list[dict]:
    """The report rows of ``late_days`` over what the manifest holds now."""
    floor, rows = first_nightly_day(steps.archive_end), []
    for tf, ds in _TIMEFRAME_DATASET.items():
        archived = steps.archived(ds)
        for day in late_days(archived, completed[tf], floor, fetched):
            row = {"key": archived[day], "dataset": ds, "day": f"{day}", "month": f"{day:%Y-%m}"}
            rows.append(row)
    return rows


def _by_hand(steps: Steps, completed: Mapping[str, Completed]) -> list[str]:
    """The archive end's own month, per timeframe, while no whole load of it is recorded."""
    first, floor = steps.archive_end.replace(day=1), first_nightly_day(steps.archive_end)
    return [
        f"{tf} {first:%Y-%m}"
        for tf in _LOAD_ORDER
        if month_of(first) not in completed[tf]
        and any(first <= day < floor for day in steps.archived(_TIMEFRAME_DATASET[tf]))
    ]


def _refused_not_quiet(steps: Steps, out: Callable[[str], None], at: str) -> bool:
    try:
        steps.require_quiet()
    except InstallRefused as error:
        log.error("night.refused_not_quiet", at=at, error=str(error))
        out(f"REFUSING ({at}): {error}")
        return True
    return False


# Statuses of a night that exits 1; none is "failure", so OneshotJobFailed is silent on them and
# MassiveNightlyRefused (production/alertmanager-rules.yml) lists them.
REFUSAL_STATUSES = (
    "manual_load",
    "stale_captures",
    "excluded_names",
    "partial",
    "raw_only_pending",
    "map_stale",
)


class Night(NamedTuple):
    """The night's exit code and its metric status (success, drift, manual_load, stale_captures,
    excluded_names, partial, raw_only_pending, map_stale). An owed raw-only month and a stale map
    also show in the gauge, so another status cannot hide them."""

    code: int
    status: str


def _load_owed(
    steps: Steps,
    owed: dict[Month, int | None],
    save: Callable[[], None],
    out: Callable[[str], None],
) -> None:
    """The raw-only load of every month owed, closed ones too; a month leaves ``owed`` (and the
    file) only when its load exits 0. Nothing raised here reaches the rest of the night."""
    for month in sorted(owed):
        year, number = month
        try:
            code, names = steps.load_raw(year, number)
        except Exception:
            log.exception("night.load_raw_crashed", year=year, month=number)
            code, names = 1, owed[month]
        log.info("night.load_raw", year=year, month=number, exit=code, names=names)
        if code == 0:
            del owed[month]
        else:
            owed[month] = names
            log.error("night.raw_only_owed", month=f"{year}-{number:02d}", names=names)
            out(f"FAILED: raw-only 5m {year}-{number:02d} ({names} names) exit {code}; asked again")
        save()


def run_night(
    steps: Steps,
    *,
    apply: bool,
    out: Callable[[str], None] = print,
    unmarked: set[Month] | None = None,
    mapped: list[maps.MapResult] | None = None,
) -> Night:
    """One night; code 0 when current or done (status drift when the vendor changed a key already
    archived), 1 on any refusal or partial result. ``unmarked`` collects the months owed a raw-only
    load that the pending file could not take, ``mapped`` the result of the map steps."""
    try:
        entries = steps.vendor_entries()
        drift = steps.drift(entries)
        todo = steps.to_download(entries)
    except md.MissingServeFieldsError as error:
        log.error("night.missing_etag", error=str(error))
        out(f"REFUSING: {error}")
        return Night(1, "partial")
    status = "drift" if drift else "success"
    if drift:
        log.warning("night.etag_drift", keys=len(drift), first=drift[0]["key"])
        out(f"drift: {len(drift)} listed keys differ from the manifest; none downloaded or loaded")
        if apply:
            out(f"drift report: {steps.write_report("etag_drift", drift)}")
    empty = [tf for tf in _LOAD_ORDER if not steps.has_raw(tf)]
    if empty:
        out(f"REFUSING: no Massive raw rows for {empty}; the first load is a step 7 job")
        return Night(1, "partial")
    completed = {tf: steps.completed(tf) for tf in _LOAD_ORDER}
    if by_hand := _by_hand(steps, completed):
        log.warning("night.month_loaded_by_hand_only", months=by_hand)
        out(f"no recorded load, load it by hand: {', '.join(by_hand)}")
    pending = _pending(steps, completed, todo)
    owed: dict[Month, int | None] = {}
    unreadable = False
    try:
        owed = steps.read_raw_pending()
    except ValueError as error:
        unreadable = True
        log.error("night.raw_pending_unreadable", error=str(error))
        out(f"FAILED: {error}; raw-only loads are not run and the file is left as it is")
    on_stale_map: StaleMonths = {}
    stale_unreadable = False
    try:
        on_stale_map = steps.read_stale_months()
    except ValueError as error:
        stale_unreadable = True
        log.error("night.stale_months_unreadable", error=str(error))
        out(f"FAILED: {error}; the file is left as it is")
    newest = {tf: max((max(d) for d in completed[tf].values()), default=None) for tf in _LOAD_ORDER}
    out(f"fetch: {len(todo)} files; newest recorded day {newest}; months to load {pending}")
    if not apply:
        if any(pending.values()) and (stale := steps.stale_captures()):
            out(f"the load would be refused: {stale}")
        if owed:
            out(f"raw-only months owed: {sorted(owed)}")
        if on_stale_map:
            out(f"months loaded on a stale map: {sorted(on_stale_map)}")
        if late := _late(steps, completed, ()):
            out(f"late days: {len(late)} in the manifest are not loaded (manual_load)")
        out("dry run: nothing downloaded or loaded (--apply to run)")
        return Night(0, status)

    fetched: set[str] = set()
    unmarked = set() if unmarked is None else unmarked
    write_errors: list[str] = []

    def done(night: Night) -> Night:
        """The night's result, never a success while a raw-only month is owed or unknown."""
        if night.code != 0:
            return night
        if owed or unreadable or unmarked or write_errors:
            return Night(1, "raw_only_pending")
        if on_stale_map or stale_unreadable or any(r.refused for r in mapped):
            return Night(1, "map_stale")
        return night

    mapped = [] if mapped is None else mapped

    def update_map() -> None:
        """The map steps, before any load; a refusal or a crash leaves the loads on the old map."""
        try:
            result = steps.update_map()
        except Exception as error:
            log.exception("night.map_crashed")
            result = maps.MapResult(refused=f"{type(error).__name__}: {error}")
        mapped.append(result)
        log.info("night.map", **vars(result))
        out(
            f"map: {result.ends} spans ended, {result.opened} securities opened, "
            f"{result.renames} renames proposed, {result.review} spans for review"
        )
        if not result.refused:
            note_map_updated()
        if result.held:
            out(f"map: held by rule {result.held}")
        if result.refused:
            log.error("night.map_stale", reason=result.refused)
            out(f"FAILED: identity map not updated: {result.refused}")
        if result.opened:
            # A month already recorded is not loaded again: its 5m goes through the raw-only load.
            done_5m, floor = completed["5m"], month_of(steps.archive_end)
            mark(m for m in sorted(done_5m) if m >= floor and m not in closed_months(done_5m))
            out("new securities: load their 1d of recorded months by hand")

    def save() -> None:
        try:
            steps.write_raw_pending(owed)
        except OSError as error:
            write_errors.append(str(error))
            unmarked.update(owed)
            log.error("night.raw_pending_not_written", months=sorted(owed), error=str(error))
            out(f"FAILED: raw-only months {sorted(owed)} not written: {error}")

    def mark(months: Iterable[Month]) -> None:
        new = [m for m in months if m not in owed]
        if not new:
            return
        if unreadable:
            unmarked.update(new)
            log.error("night.raw_months_unmarked", months=sorted(new))
            out(f"FAILED: raw-only months {sorted(new)} cannot be marked; add them by hand")
            return
        owed.update(dict.fromkeys(new))
        save()

    def save_stale() -> None:
        try:
            steps.write_stale_months(on_stale_map)
        except OSError as error:
            write_errors.append(str(error))
            log.error(
                "night.stale_months_not_written", months=sorted(on_stale_map), error=str(error)
            )
            out(f"FAILED: stale-map months {sorted(on_stale_map)} not written: {error}")

    def note_map_updated() -> None:
        waiting = [entry for entry in on_stale_map.values() if "map_ok" not in entry]
        for entry in waiting:
            entry["map_ok"] = steps.now().isoformat()
        if waiting:
            save_stale()

    def clear_reloaded() -> None:
        """A timeframe leaves the list once its month is loaded again on a map that updated
        after the entry: a hand load while the map still refuses misses the same tickers."""
        changed = False
        recorded = {tf: steps.recorded_at(tf) for tf in _LOAD_ORDER} if on_stale_map else {}
        for month, entry in list(on_stale_map.items()):
            for tf in list(entry["loaded"]):
                newer = recorded[tf].get(month)
                if newer and "map_ok" in entry and newer > datetime.fromisoformat(entry["map_ok"]):
                    del entry["loaded"][tf]
                    changed = True
            if not entry["loaded"]:
                del on_stale_map[month]
        if changed:
            save_stale()

    def keep_stale(tf: str, month: Month) -> None:
        """A month no later night loads again, loaded on a map that refused to update."""
        reason = "; ".join(r.refused for r in mapped if r.refused)
        if not reason or stale_unreadable:
            return
        if not closes_month(steps.completed(tf)[month]):
            return
        entry = on_stale_map.get(month)
        if entry is None:
            try:
                tickers = steps.unspanned(*month)
            except Exception:
                log.exception("night.unspanned_failed", month=month)
                tickers = []
            entry = on_stale_map[month] = {"reason": reason, "tickers": tickers, "loaded": {}}
        entry["loaded"][tf] = steps.recorded_at(tf)[month].isoformat()
        entry.pop("map_ok", None)
        save_stale()

    try:
        clear_reloaded()
        for (year, number), entry in sorted(on_stale_map.items()):
            name = f"{year}-{number:02d}"
            log.error("night.month_on_stale_map", month=name, **entry)
            out(
                f"FAILED: {name} {sorted(entry['loaded'])} loaded on a stale map "
                f"({entry['reason']}); {len(entry['tickers'])} tickers had no span: "
                f"{entry['tickers'][:20]}; load it by hand, tier and --raw-only"
            )
        idle = not todo and not any(pending.values()) and not owed
        if idle:
            update_map()  # a night with no new file still ends and opens spans
        if idle and not owed:  # new securities owe raw-only loads: then the night goes on
            if _late(steps, completed, fetched):
                return done(Night(1, "manual_load"))
            if unreadable:
                return done(Night(0, status))
            out("nothing new: the archive and raw are current")
            log.info("night.current")
            return done(Night(0, status))
        if _refused_not_quiet(steps, out, "start"):
            return done(Night(1, "partial"))
        # One day at a time: a day's request range holds only absent keys, so a drifted key between
        # two fetched days is never swept into a refetch.
        for e in sorted(todo, key=lambda e: (e.dataset, e.date)):
            day = date.fromisoformat(e.date)
            code = steps.download(e.dataset, Window(day, day))
            bad = steps.unverified([e])
            if code != 0 or bad:
                log.error("night.download_incomplete", key=e.key, exit=code, unverified=bad)
                out(f"FAILED: {e.key} download exit {code}, unverified {len(bad)}; no load")
                return done(Night(1, "partial"))
            fetched.add(e.key)
            # A 5m file posted late into a closed month: the tier waits for a hand load, the
            # other names would never be asked.
            month = month_of(day)
            if (
                e.dataset == _TIMEFRAME_DATASET["5m"]
                and month in closed_months(completed["5m"])
                and month >= month_of(steps.archive_end)
            ):
                mark([month])
        if not idle:
            update_map()
        pending = _pending(steps, completed)
        loading = any(pending.values()) or bool(owed)
        if loading and (stale := steps.stale_captures()):
            log.error("night.refused_stale_captures", reason=stale)
            out(f"REFUSING (before load): {stale}")
            return done(Night(1, "stale_captures"))
        # The download can take hours; a map install may have started since the first check.
        if loading and _refused_not_quiet(steps, out, "before load"):
            return done(Night(1, "partial"))
        # Marked before any load: a night killed after the tier load records a month must still
        # owe its raw-only load.
        mark(pending["5m"])
        failed = False
        for tf in _LOAD_ORDER:
            for year, month in pending[tf]:
                code = steps.load(tf, year, month)
                log.info("night.load", timeframe=tf, year=year, month=month, exit=code)
                if code != 0:
                    failed = True
                    out(f"FAILED: {tf} {year}-{month:02d} load exit {code}; later {tf} months wait")
                    break  # no later month may load before one that did not
                keep_stale(tf, (year, month))
        if failed:
            return done(Night(1, "partial"))
        _load_owed(steps, owed, save, out)
        if _late(steps, completed, fetched):
            return done(Night(1, "manual_load"))
        if held := steps.held_in_use():
            out(
                f"EXCLUDED: {len(held)} active or tier names held from compute (identity doubt): {held}"
            )
            return done(Night(1, "excluded_names"))
        return done(Night(0, status))
    finally:
        # Every exit reports the days waiting for a hand load, whatever else went wrong.
        if late := _late(steps, completed, fetched):
            for row in late:
                log.error("night.late_day_not_loaded", **row)
            report = steps.write_report("late_keys", late)
            out(f"late days: {len(late)} archived, not loaded; report {report}")


def _archived(manifest_path: Path) -> Callable[[str], dict[date, str]]:
    return lambda dataset: {
        date.fromisoformat(Path(key).name.removesuffix(".csv.gz")): key
        for key in md.load_manifest(manifest_path)
        if f"/{dataset}/" in key
    }


def read_raw_pending(path: Path) -> dict[Month, int | None]:
    """{month: names} owed a raw-only load; no file is none, an unreadable one is a ValueError."""
    try:
        owed = {}
        for key, names in json.loads(path.read_text()).items():
            first = datetime.strptime(key, "%Y-%m")
            if not (names is None or isinstance(names, int)):
                raise ValueError(f"name count {names!r}")
            owed[first.year, first.month] = names
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError) as error:
        raise ValueError(f"{path}: {error}") from error
    return owed


def write_raw_pending(path: Path, owed: Mapping[Month, int | None]) -> None:
    _write_json(path, {f"{y}-{m:02d}": names for (y, m), names in sorted(owed.items())})


def read_stale_months(path: Path) -> StaleMonths:
    """The months loaded on a stale map; no file is none, an unreadable one is a ValueError."""
    try:
        months = {}
        for key, entry in json.loads(path.read_text()).items():
            first = datetime.strptime(key, "%Y-%m")
            for at in entry["loaded"].values():
                datetime.fromisoformat(at)
            if "map_ok" in entry:
                datetime.fromisoformat(entry["map_ok"])
            keys = ("reason", "tickers", "loaded", "map_ok")
            months[first.year, first.month] = {k: entry[k] for k in keys if k in entry}
            if not {"reason", "tickers", "loaded"} <= months[first.year, first.month].keys():
                raise ValueError(f"{key}: incomplete entry")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"{path}: {error}") from error
    return months


def write_stale_months(path: Path, months: StaleMonths) -> None:
    _write_json(path, {f"{y}-{m:02d}": entry for (y, m), entry in sorted(months.items())})


def _write_json(path: Path, body: Mapping) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w") as handle:
        handle.write(json.dumps(body, indent=2) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


_SPAN_TICKERS_SQL = (
    "SELECT ticker FROM ticker_event WHERE vendor = 'massive' AND retired_at IS NULL "
    "AND valid_from < %(following)s AND (valid_to IS NULL OR valid_to > %(first)s)"
)


def unspanned_tickers(files_root: Path, year: int, month: int) -> list[str]:
    """The tickers of the month's day files that no span covers in that month."""
    first = date(year, month, 1)
    following = (first + timedelta(days=32)).replace(day=1)
    days = identity.read_day_closes(files_root, first)
    traded = {t for day, closes in days.items() if day < following for t in closes}
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        rows = conn.execute(_SPAN_TICKERS_SQL, {"first": first, "following": following})
        return sorted(traded - {row[0] for row in rows})


_RAW_ONLY_SQL = (
    "SELECT symbol FROM ticker_event WHERE vendor = 'massive' AND retired_at IS NULL "
    "AND valid_from < %(following)s AND (valid_to IS NULL OR valid_to > %(first)s) "
    "EXCEPT SELECT symbol FROM universe_membership WHERE tier_5m"
)


def write_raw_only_symbols(manifest_dir: Path, year: int, month: int) -> tuple[Path, int]:
    """The raw-only --symbols-file: every name with a span in the month outside the tier, and how
    many."""
    first = date(year, month, 1)
    following = (first + timedelta(days=32)).replace(day=1)
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        rows = conn.execute(_RAW_ONLY_SQL, {"first": first, "following": following})
        symbols = sorted(row[0] for row in rows)
    path = manifest_dir / "raw_only_symbols.txt"
    path.write_text("".join(f"{symbol}\n" for symbol in symbols))
    return path, len(symbols)


_STANDBY_FREE_QUERY = (
    'standby_filesystem_avail_bytes{path="/"} '
    "and on() (time() - standby_probe_timestamp_seconds < 900)"
)


def standby_free_gb(prometheus_url: str) -> float:
    """Free space on ubuntu2's root filesystem as its probe reported it in the last 15 minutes
    (the age StandbyProbeFailing alerts on)."""
    query = urllib.parse.urlencode({"query": _STANDBY_FREE_QUERY})
    with urllib.request.urlopen(f"{prometheus_url}?{query}", timeout=10) as response:
        result = json.load(response)["data"]["result"]
    if not result:
        raise ValueError("no recent standby_filesystem_avail_bytes sample")
    return float(result[0]["value"][1]) / 1e9


def write_tier_symbols(manifest_dir: Path) -> Path:
    """The loader's 5m --symbols-file: every name that holds a tier_5m membership row."""
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        rows = conn.execute("SELECT DISTINCT symbol FROM universe_membership WHERE tier_5m")
        symbols = sorted(row[0] for row in rows)
    path = manifest_dir / "tier_5m_symbols.txt"
    path.write_text("\n".join(symbols) + "\n")
    return path


def build_steps(args: argparse.Namespace) -> Steps:
    """The real effects: vendor listing and download through massive_download, raw reads through
    psycopg, loads through the loader's run."""
    manifest_dir = args.manifest_dir
    manifest_path = manifest_dir / md.MANIFEST_NAME
    cfg = md.S3Config(_env_file=args.env_file)
    datasets = list(md.DATASETS)
    flagged: set[str] = set()  # by any of this night's loads

    def held_in_use() -> list[str]:
        """Active or tier_5m names held from compute: tonight's flags and every open hold, which
        outlasts its flag."""
        with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
            rows = conn.execute(
                "WITH held AS (SELECT unnest(%(names)s::text[]) AS symbol UNION "
                "SELECT symbol FROM bar_hold_current WHERE reason = 'identity_doubt') "
                "SELECT symbol FROM held WHERE symbol IN "
                "(SELECT symbol FROM instruments WHERE is_active "
                "UNION SELECT symbol FROM universe_membership WHERE tier_5m)",
                {"names": sorted(flagged)},
            )
            return sorted(row[0] for row in rows)

    def vendor_entries() -> list[md.KeyEntry]:
        if args.apply:
            with md.manifest_lock(manifest_dir):
                entries = md.ensure_inventory(manifest_dir / md.INVENTORY_NAME, cfg, datasets, True)
        else:
            entries = [e for ds in datasets for e in md.list_prefix(cfg, ds)]  # a read only
        for entry in entries:
            if not entry.etag:
                raise md.MissingServeFieldsError(f"listing entry {entry.key} has no ETag")
        return entries

    def drift(entries: list[md.KeyEntry]) -> list[dict]:
        return md.restat_drift(md.load_manifest(manifest_path), entries)

    def write_report(name: str, rows: list[dict]) -> Path:
        path = manifest_dir / f"{name}_{datetime.now(UTC):%Y-%m-%d}.json"
        path.write_text(json.dumps(rows, indent=2) + "\n")
        return path

    def to_download(entries: list[md.KeyEntry]) -> list[md.KeyEntry]:
        return absent_from_manifest(entries, md.load_manifest(manifest_path))

    def unverified(entries: list[md.KeyEntry]) -> list[str]:
        index = md.load_manifest(manifest_path)
        return [e.key for e in entries if index.get(e.key, {}).get("etag") != e.etag]

    def has_raw(timeframe: str) -> bool:
        with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
            row = conn.execute(
                "SELECT EXISTS (SELECT 1 FROM ohlcv_raw WHERE vendor = %s AND timeframe = %s)",
                (feed_load.VENDOR, timeframe),
            ).fetchone()
        return bool(row and row[0])

    def completed(timeframe: str) -> Completed:
        with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
            return feed_load.completed_days(conn, timeframe)

    def recorded_at(timeframe: str) -> dict[Month, datetime]:
        with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
            rows = conn.execute(
                "SELECT month, recorded_at FROM ohlcv_feed_load_current "
                "WHERE vendor = %s AND timeframe = %s",
                (feed_load.VENDOR, timeframe),
            )
            return {month_of(month): at for month, at in rows}

    def stale_captures() -> str | None:
        try:
            identity.require_fresh_captures(args.data_root)
        except identity.rc.CaptureError as error:
            return str(error)
        return None

    def require_quiet() -> None:
        async def check() -> None:
            conn = await asyncpg.connect(get_settings().database_url)
            try:
                await require_massive_quiet(conn)
            finally:
                await conn.close()

        asyncio.run(check())

    def download(dataset: str, window: Window) -> int:
        dl_args = argparse.Namespace(
            data_root=args.data_root,
            manifest_dir=manifest_dir,
            datasets=[dataset],  # its days are all past its manifest, so none is a repost
            date_from=window.first.isoformat(),
            date_to=window.last.isoformat(),
            inventory_only=False,
            refresh_inventory=False,  # vendor_entries just wrote it
            verify=False,
            verify_etag=False,
            restat=False,
            drift_report=None,
            migrate_manifest=False,
            env_file=args.env_file,
            concurrency=args.concurrency,
            min_free_gb=args.min_free_gb,
        )
        # the leaf flushes once, at its end, after its own completion count
        return md.run(dl_args, cfg, emit_metrics=False)

    def load_raw(year: int, month: int) -> tuple[int, int | None]:
        first = date(year, month, 1)
        _, _, check = identity.write_exclusions(args.data_root, manifest_dir)
        flagged.update(check.flagged)
        symbols_file, names = write_raw_only_symbols(manifest_dir, year, month)
        code = 0
        if names:
            free = standby_free_gb(args.prometheus_url)
            if free < args.min_standby_free_gb:
                print(f"REFUSING: ubuntu2 has {free:.0f} GB free, under {args.min_standby_free_gb}")
                code = 2
            else:
                code = loader.run(
                    argparse.Namespace(
                        timeframe="5m",
                        years=[year],
                        month=month,
                        gap_list=None,
                        out=md.REPO_ROOT / "logs" / f"massive_load_raw_only_{first:%Y-%m}.json",
                        apply=True,
                        all_tickers=False,
                        symbols_file=symbols_file,
                        exclude_file=None,
                        identity_file=None,  # records no month
                        raw_only=True,
                        last_day=check.newest_day,  # no file the identity check did not see
                    )
                )
        return code, names

    def load(timeframe: str, year: int, month: int) -> int:
        # Rechecked at every load: the day files that just arrived may show a reused ticker.
        if date(year, month, 1) < resolve_archive_end():
            # A month holding ranked Massive sessions can move canonical: loaded by hand only.
            print(f"REFUSING: {year}-{month:02d} starts before the archive end; load it by hand")
            return 2
        _, identity_file, check = identity.write_exclusions(args.data_root, manifest_dir)
        flagged.update(check.flagged)
        for symbol, reason in sorted(check.flagged.items()):
            log.warning("night.name_excluded", symbol=symbol, reason=reason)
        log.warning("night.names_unlisted", n=len(check.unlisted), symbols=sorted(check.unlisted))
        symbols_file = None
        if timeframe == "5m":
            symbols_file = write_tier_symbols(manifest_dir)
        return loader.run(
            argparse.Namespace(
                timeframe=timeframe,
                years=[year],
                month=month,
                gap_list=None,  # the newest installed identity map
                out=None,
                apply=True,
                # 1d covers every name the map places, dead names included; 5m is the tier only
                all_tickers=timeframe == "1d",
                symbols_file=symbols_file,
                exclude_file=None,
                identity_file=identity_file,
            )
        )

    return Steps(
        vendor_entries=vendor_entries,
        archived=_archived(manifest_path),
        to_download=to_download,
        drift=drift,
        write_report=write_report,
        unverified=unverified,
        has_raw=has_raw,
        completed=completed,
        archive_end=resolve_archive_end(),
        stale_captures=stale_captures,
        require_quiet=require_quiet,
        download=download,
        load=load,
        held_in_use=held_in_use,
        load_raw=load_raw,
        read_raw_pending=lambda: read_raw_pending(manifest_dir / _PENDING_FILE),
        write_raw_pending=lambda owed: write_raw_pending(manifest_dir / _PENDING_FILE, owed),
        update_map=lambda: maps.update_map(
            data_root=args.data_root,
            map_root=md.REPO_ROOT / "data" / "ticker_entity_map",
            state_path=manifest_dir / maps.STATE_FILE,
            out=md.REPO_ROOT / "logs" / "massive_map" / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}",
            limits=maps.limits_from(args),
            today=datetime.now(UTC).date(),
        ),
        recorded_at=recorded_at,
        now=lambda: datetime.now(UTC),
        unspanned=lambda year, month: unspanned_tickers(args.data_root / "files", year, month),
        read_stale_months=lambda: read_stale_months(manifest_dir / _STALE_FILE),
        write_stale_months=lambda months: write_stale_months(manifest_dir / _STALE_FILE, months),
    )


def _pending_state(steps: Steps) -> dict[Month, int | None] | None:
    """The pending file as it stands; None if unreadable."""
    try:
        return steps.read_raw_pending()
    except ValueError:
        return None


def publish_map(result: maps.MapResult) -> None:
    """The gauge of the map steps: stale (1) and the renames waiting for a person."""
    JOB_PENDING_ITEMS.set(int(bool(result.refused)), {"job": _JOB, "item": "map stale"})
    if not result.refused:  # a stopped run did not count them: keep the last figure
        JOB_PENDING_ITEMS.set(result.renames, {"job": _JOB, "item": "renames proposed"})
        JOB_PENDING_ITEMS.set(result.held_stocks, {"job": _JOB, "item": "held stocks"})
        JOB_PENDING_ITEMS.set(sum(result.held.values()), {"job": _JOB, "item": "held names"})


def publish_owed(
    before: dict[Month, int | None] | None,
    after: dict[Month, int | None] | None,
    unmarked: Collection[Month],
) -> None:
    """The gauge of one applied night: every month in the file (1 if its count is unknown), 0 for
    one that left it tonight, an item for an unreadable file and one for each unmarked month."""
    values = {f"raw_only {y}-{m:02d}": 0 for y, m in before or {}}
    values |= {f"raw_only {y}-{m:02d}": names or 1 for (y, m), names in (after or {}).items()}
    values |= {f"raw_only unmarked {y}-{m:02d}": 1 for y, m in unmarked}
    values["raw_only unreadable"] = int(after is None)
    for item, value in values.items():
        JOB_PENDING_ITEMS.set(value, {"job": _JOB, "item": item})


def _stale_state(steps: Steps) -> StaleMonths | None:
    """The stale-month file as it stands; None if unreadable."""
    try:
        return steps.read_stale_months()
    except ValueError:
        return None


def publish_stale(before: StaleMonths | None, after: StaleMonths | None) -> None:
    """The gauge of one applied night: each listed month (its ticker count, at least 1), 0 for one
    that left the list tonight, and an item for an unreadable file."""
    values = {f"stale_map_month {y}-{m:02d}": 0 for y, m in before or {}}
    values |= {
        f"stale_map_month {y}-{m:02d}": len(entry["tickers"]) or 1
        for (y, m), entry in (after or {}).items()
    }
    values["stale_map_month unreadable"] = int(after is None)
    for item, value in values.items():
        JOB_PENDING_ITEMS.set(value, {"job": _JOB, "item": item})


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write; default is a dry run")
    parser.add_argument("--data-root", type=Path, default=md.REPO_ROOT / "data" / "massive")
    parser.add_argument("--manifest-dir", type=Path, default=None)
    parser.add_argument("--env-file", type=Path, default=md.REPO_ROOT / ".env")
    parser.add_argument("--concurrency", type=int, default=md.DEFAULT_CONCURRENCY)
    parser.add_argument("--min-free-gb", type=int, default=md.DEFAULT_MIN_FREE_GB)
    parser.add_argument("--min-standby-free-gb", type=int, default=60)
    parser.add_argument("--prometheus-url", default="http://localhost:9090/api/v1/query")
    maps.add_limit_arguments(parser)
    args = parser.parse_args(argv)
    args.manifest_dir = args.manifest_dir or args.data_root / "manifest"

    setup_service_logging(_LOG_FILE)
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError as error:
        # A night must not die with its collector; the miss shows as an absent completion.
        print(f"otel init failed, running without metrics: {error}", file=sys.stderr)
    started, status, code = time.monotonic(), "failure", 1
    steps, before, unmarked, mapped = None, None, set(), []
    stale_before = None
    try:
        steps = build_steps(args)
        before = _pending_state(steps) if args.apply else None
        stale_before = _stale_state(steps) if args.apply else None
        code, status = run_night(steps, apply=args.apply, unmarked=unmarked, mapped=mapped)
        if status in REFUSAL_STATUSES:
            log.error("night.refused", status=status)
    except Exception:
        log.exception("night.crashed")
        raise
    finally:
        if args.apply:  # a dry run did no work: its "success" must not clear MassiveNightlyRefused
            if steps is not None:
                publish_owed(before, _pending_state(steps), unmarked)
                publish_stale(stale_before, _stale_state(steps))
            for result in mapped:
                publish_map(result)
            attrs = {"job": _JOB, "status": status}
            JOB_COMPLETED_TOTAL.add(1, attrs)
            JOB_DURATION_SECONDS.record(time.monotonic() - started, attrs)
        flush_and_shutdown_metrics()
    return code


if __name__ == "__main__":
    sys.exit(main())
