"""Massive nightly leaf: keep the flat-file archive and its raw load current, no manual step.

One night is: list the vendor, download the day files the manifest lacks, then load the months
those files touched into ohlcv_raw (vendor massive), 1d then 5m, through the existing loader. The
vendor posts a day's file the next calendar day, so the timer fires around 12:00 UTC.

The window is derived, never remembered, so a missed night heals itself:

- fetch: every vendor key absent from the manifest, whatever its date, one day at a time. A day
  with no key (weekend, holiday, a file not yet posted) is not an error.
  A failed download leaves the manifest where it was, so the same window is asked again.
- identity: before a load, ``ops_identity_refresh`` ends the spans of delisted and renamed names and
  places the new ones, so tonight's load already covers a name's first day. A refusal there stops the night before
  the load (status ``identity_refresh``). A name placed after a month was loaded, with no bar there,
  is written to ``late_names_<UTC date>.json``, and every night exits 1 with ``manual_load`` until it has bars.
  Listed tickers with days no span covers are written to ``unplaced_names_<UTC date>.json``; a night that finds
  one the last report lacks loads as usual and exits 1 once with ``unplaced_names``.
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

1d loads every name the identity map places, 5m the ``tier_5m`` names. The names
``ops_massive_identity_check`` flags at that load still load raw and are held from compute. Each load that exits 0 records the names whose
identity was unresolved that night (``ohlcv_feed_load``), and the month-end guard refuses on them. The load uses the newest installed identity map (the loader's default); this leaf never picks a
map. Disk headroom: ``--min-free-gb`` for the download, the loader's own APR floor for the load.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import asyncpg
import psycopg
import structlog

from scripts.infrastructure.massive import massive_download as md
from scripts.ops.bars import ops_identity_refresh
from scripts.ops.bars import ops_massive_identity_check as identity
from scripts.ops.bars import ops_massive_load as loader
from services import feed_load
from services.ticker_entity_map_writer import InstallRefused, require_massive_quiet
from src.config.settings import get_settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.archive_end import resolve_archive_end
from src.observability.metrics import (
    JOB_COMPLETED_TOTAL,
    JOB_DURATION_SECONDS,
    flush_and_shutdown_metrics,
)
from src.observability.otel import OTelInitError, init_otel_providers

# Matches the systemd unit suffix (indicagent-massive-nightly), the job label every oneshot emits.
_JOB = "massive-nightly"
_TIMEFRAME_DATASET = {"1d": "day_aggs_v1", "5m": "minute_aggs_v1"}
_LOAD_ORDER = ("1d", "5m")  # daily first: 1d is the canonical series, 5m the liquidity tier
_LOG_FILE = "logs/ops_massive_nightly.log"

log = structlog.get_logger("ops_massive_nightly")


@dataclass(frozen=True)
class Window:
    """Inclusive file-day range to fetch."""

    first: date
    last: date


Month = tuple[int, int]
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
    refresh_identity: Callable[[], ops_identity_refresh.Refreshed]  # raises InstallRefused
    late_names: Callable[[], list[dict]]  # names placed after a month was loaded, no bar there
    last_unplaced: Callable[[], list[dict]]  # the rows of the newest unplaced_names report
    held_in_use: Callable[[], list[str]]  # active or tier_5m names held from compute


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


def _names_wait(steps: Steps, out: Callable[[str], None]) -> bool:
    """Whether a name waits for a hand load; reports each."""
    if rows := steps.late_names():
        report = steps.write_report("late_names", rows)
        log.error("night.names_placed_late", n=len(rows), report=str(report))
        out(f"late names: {len(rows)} to load by hand; report {report}")
    return bool(rows)


def _new_unplaced(
    steps: Steps, unplaced: Sequence[tuple[str, str]], out: Callable[[str], None]
) -> bool:
    """Report the tickers with days no span covers; whether one is not in the last report. Its reason
    may change from one night to the next, which is not news."""
    rows = [{"ticker": ticker, "why": why} for ticker, why in unplaced]
    last = steps.last_unplaced()
    known = {row["ticker"] for row in last}
    new = [row for row in rows if row["ticker"] not in known]
    if rows != last:
        report = steps.write_report("unplaced_names", rows)
        out(f"days no span covers: {len(rows)} listed tickers, {len(new)} new; report {report}")
    if new:
        log.error("night.names_unplaced", new=new)
    return bool(new)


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
    "identity_refresh",
    "unplaced_names",
    "excluded_names",
    "partial",
)


class Night(NamedTuple):
    """The night's exit code and its metric status (success, drift, manual_load, stale_captures,
    identity_refresh, unplaced_names, excluded_names, partial)."""

    code: int
    status: str


def run_night(steps: Steps, *, apply: bool, out: Callable[[str], None] = print) -> Night:
    """One night; code 0 when current or done (status drift when the vendor changed a key already
    archived), 1 on any refusal or partial result."""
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
    newest = {tf: max((max(d) for d in completed[tf].values()), default=None) for tf in _LOAD_ORDER}
    out(f"fetch: {len(todo)} files; newest recorded day {newest}; months to load {pending}")
    if not apply:
        if any(pending.values()) and (stale := steps.stale_captures()):
            out(f"the load would be refused: {stale}")
        if late := _late(steps, completed, ()):
            out(f"late days: {len(late)} in the manifest are not loaded (manual_load)")
        out("dry run: nothing downloaded or loaded (--apply to run)")
        return Night(0, status)

    fetched: set[str] = set()
    try:
        if not todo and not any(pending.values()):
            if _names_wait(steps, out) or _late(steps, completed, fetched):
                return Night(1, "manual_load")
            out("nothing new: the archive and raw are current")
            log.info("night.current")
            return Night(0, status)
        if _refused_not_quiet(steps, out, "start"):
            return Night(1, "partial")
        # One day at a time: a day's request range holds only absent keys, so a drifted key between
        # two fetched days is never swept into a refetch.
        for e in sorted(todo, key=lambda e: (e.dataset, e.date)):
            day = date.fromisoformat(e.date)
            code = steps.download(e.dataset, Window(day, day))
            bad = steps.unverified([e])
            if code != 0 or bad:
                log.error("night.download_incomplete", key=e.key, exit=code, unverified=bad)
                out(f"FAILED: {e.key} download exit {code}, unverified {len(bad)}; no load")
                return Night(1, "partial")
            fetched.add(e.key)
        pending = _pending(steps, completed)
        if any(pending.values()) and (stale := steps.stale_captures()):
            log.error("night.refused_stale_captures", reason=stale)
            out(f"REFUSING (before load): {stale}")
            return Night(1, "stale_captures")
        # The download can take hours; a map install may have started since the first check.
        if any(pending.values()) and _refused_not_quiet(steps, out, "before load"):
            return Night(1, "partial")
        unplaced: Sequence[tuple[str, str]] | None = None
        if any(pending.values()):
            try:
                refreshed = steps.refresh_identity()
            except InstallRefused as error:
                log.error("night.refused_identity_refresh", error=str(error))
                out(f"REFUSING (identity): {error}")
                return Night(1, "identity_refresh")
            out(
                f"identity: {refreshed.ended} ended, {refreshed.renamed} renamed, "
                f"{refreshed.placed} placed, {refreshed.review} for review"
            )
            unplaced = refreshed.unplaced
        failed = False
        for tf in _LOAD_ORDER:
            for year, month in pending[tf]:
                code = steps.load(tf, year, month)
                log.info("night.load", timeframe=tf, year=year, month=month, exit=code)
                if code != 0:
                    failed = True
                    out(f"FAILED: {tf} {year}-{month:02d} load exit {code}; later {tf} months wait")
                    break  # no later month may load before one that did not
        if failed:
            return Night(1, "partial")
        names_wait = _names_wait(steps, out)
        # Before manual_load: this one is said once, that one again every night.
        if unplaced is not None and _new_unplaced(steps, unplaced, out):
            return Night(1, "unplaced_names")
        if names_wait or _late(steps, completed, fetched):
            return Night(1, "manual_load")
        if held := steps.held_in_use():
            out(
                f"EXCLUDED: {len(held)} active or tier names held from compute (identity doubt): {held}"
            )
            return Night(1, "excluded_names")
        return Night(0, status)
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

    def last_unplaced() -> list[dict]:
        reports = sorted(manifest_dir.glob("unplaced_names_*.json"))
        return json.loads(reports[-1].read_text()) if reports else []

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
        refresh_identity=lambda: ops_identity_refresh.refresh(args.data_root),
        late_names=lambda: ops_identity_refresh.late_names(args.data_root),
        last_unplaced=last_unplaced,
        held_in_use=held_in_use,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write; default is a dry run")
    parser.add_argument("--data-root", type=Path, default=md.REPO_ROOT / "data" / "massive")
    parser.add_argument("--manifest-dir", type=Path, default=None)
    parser.add_argument("--env-file", type=Path, default=md.REPO_ROOT / ".env")
    parser.add_argument("--concurrency", type=int, default=md.DEFAULT_CONCURRENCY)
    parser.add_argument("--min-free-gb", type=int, default=md.DEFAULT_MIN_FREE_GB)
    args = parser.parse_args(argv)
    args.manifest_dir = args.manifest_dir or args.data_root / "manifest"

    setup_service_logging(_LOG_FILE)
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError as error:
        # A night must not die with its collector; the miss shows as an absent completion.
        print(f"otel init failed, running without metrics: {error}", file=sys.stderr)
    started, status, code = time.monotonic(), "failure", 1
    try:
        code, status = run_night(build_steps(args), apply=args.apply)
        if status in REFUSAL_STATUSES:
            log.error("night.refused", status=status)
    except Exception:
        log.exception("night.crashed")
        raise
    finally:
        if args.apply:  # a dry run did no work: its "success" must not clear MassiveNightlyRefused
            attrs = {"job": _JOB, "status": status}
            JOB_COMPLETED_TOTAL.add(1, attrs)
            JOB_DURATION_SECONDS.record(time.monotonic() - started, attrs)
        flush_and_shutdown_metrics()
    return code


if __name__ == "__main__":
    sys.exit(main())
