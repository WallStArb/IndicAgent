"""Massive per-year loader for 5m and 1d, newest year first (todo 600, design section 8 step 5).

Dry run is the default and the only mode run so far: it reads the day files of the year, maps
file tickers to instruments through the evidenced ticker_event spans, and prints what step 5's
gate checks (docs/plans/2026-11-10-massive-admission-db-design.md):

- spans loaded and spans edge-failed, by reason (a span whose ticker string is not served at its
  first and last archive session is not loaded and keeps the incumbent);
- row balance per year: traded minutes in, bars out, unmapped tickers excluded and counted;
- expected unselected slots: the Massive-only on-grid slots, i.e. mapped bars whose
  (instrument, slot) no incumbent vendor holds in ohlcv_raw. While Massive is unranked the load
  defers selection and reports RAW-ONLY; the unselected count is measured by
  ops_selection_gate --compare --start/--end before and after the year, whose difference must
  equal this number (admission design, step 5 amendment 2026-11-11).

`--apply` writes one calendar month at a time through the bulk raw path (``load_batch``; bulk
raw load path design, docs/plans/2026-11-11-bulk-raw-load-path-design.md): one RawBatch a month,
one load row per symbol series-chunk with its lineage (file key, ETag, sha256 and LastModified
of each file, the ticker_events used, untraded rows, the volume definition epochs), packed into
transactions of whole series-chunks. Each year starts with a disk headroom check and ends with a
recompression of ohlcv_raw's partial chunks. Rerunning the same command is the resume.

With `--apply` a year whose load leaves unselected slots (other than the expected Massive-only slots on or after the policy seam) or basis-change flags exits 3 and starts no later
year (`year_gate_failure`); the load is resumable. Unselected slots recur on a rerun until the policy is
fixed; a basis flag counts only restatements found in that run, so the review gate for it is
ops_selection_gate, not this exit code.

The loader fails loudly, before reading a file, when an active instrument has neither a span nor
a gap-list row.

``--all-tickers`` (stage 2 universe, docs/plans/2026-11-13-stage2-universe-preregistration.md,
gate 3; 1d only; runs after step 7): the load covers every instrument the identity map places,
dead names included (they enter as instrument rows through the onboarding SOP's stage 2
exception, never hand-written). The completeness check then covers every instrument, active or
not: a dead name with neither a span nor a gap row refuses the run. Each year's line also counts
the spans of instruments outside the active set (the names the mode adds). The per-year gate and
the dry-run default are unchanged.

``--exclude-file PATH`` (same format) drops the listed instruments from the load and the
completeness check: names whose open span may now hold another security.

``--symbols-file PATH`` (one symbol a line; blank lines and '#' comments skipped) restricts the
load and the completeness check to the listed instruments: only their spans map file tickers.
Every instrument with a Massive span is mapped otherwise, so a 5m ``--apply`` requires the file
and every listed symbol must hold a ``tier_5m`` row in ``universe_membership`` (5m is the
liquidity tier, its own gate; design note 2026-12-03, the tier load of the names with no 5m).

``--raw-only`` writes ``ohlcv_raw`` and selects nothing, for names whose raw is read through
the selection rules but whose canonical is not wanted yet (the session window price, todo 442;
owner 2026-12-26, load all names). Any name the map places may be listed. A raw-only 1d load leaves canonical 1d behind raw until the compared
selection runs, so the two belong to one day: the nightly daily derivation would otherwise select the new rows
unannounced.

``--identity-file PATH`` (today's ``identity_check.json``) makes the load count: on exit 0 one
``ohlcv_feed_load`` row records the month's day files and the names whose identity was unresolved.
A load that could not be recorded truthfully is refused before it starts (`_feed_load_plan`): it must
be one month, whole in scope (1d ``--all-tickers``; 5m every tier name not excluded by hand).
A flagged name loads raw like any other (owner 2026-12-26: flags gate compute only): it is first
held on 1d and 5m (``bar_hold`` reason identity_doubt), so selection and derivation leave it out,
and it is recorded unresolved. Without the file nothing is recorded, and the month is asked again.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
import shutil
import sys
import time
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, fields
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import asyncpg
import numpy as np
import psycopg
import pyarrow.csv as pacsv
import structlog

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_reference_capture as rc
from scripts.ops.bars import ops_massive_identity_check as identity
from scripts.ops.bars import ops_massive_split_gap as split_gap
from services import feed_load
from services.bar_hold import hold_identity_doubts
from services.bar_load import (
    CHUNK_ROWS,
    LoadResult,
    load_batch,
    load_status,
    ns_to_us,
    resolve_kind,
    whole_volume,
)
from services.bar_selection import select_and_write
from services.ohlcv_ingress_contract import read_raw_params
from services.ohlcv_raw_writer import RawBatch, build_raw_batch, datetime_to_us
from src.config.config_service import ConfigService
from src.config.settings import get_settings
from src.core.service_utils import format_iso_ts, setup_service_logging
from src.intelligence.bars.archive_end import resolve_archive_end
from src.intelligence.bars.massive_flat import (
    FlatBars,
    file_trading_date,
    served_misstamped_rows,
    split_misstamped_day_rows,
)
from src.intelligence.bars.massive_symbol_map import (
    SpanVerdict,
    TickerSpan,
    judge_span,
    tickers_on,
    unaccounted_instruments,
)
from src.intelligence.bars.selection import NEVER_SELECTED_KINDS, SESSION_TZ
from src.intelligence.bars.vendor_ingress import (
    MASSIVE_FILES_ROOT,
    manifest_record,
    massive_answered_at,
    vendor_ingress,
)

log = structlog.get_logger("ops_massive_load")
_INCUMBENT_VENDORS = ("ibkr", "alpaca")
_MAP_ROOT = Path("data/ticker_entity_map")
_REFERENCE_ROOT = md.REPO_ROOT / "data" / "massive" / "reference"
_LOG_DIR = Path("logs")
# Mis-stamped rows one 1d day file may drop before the load fails. A dropped row reads as "did not
# trade" once the day is recorded, so more than the one known file's 29 (2019-08-12) is a bad file.
MAX_MISSTAMPED_ROWS_PER_FILE = 50


@dataclass
class DayReport:
    """What one day file contributes: the balance of rows in against bars out."""

    day: date
    file_tickers: int = 0
    mapped_tickers: int = 0
    unmapped_tickers: int = 0
    traded_minutes_in: int = 0  # in-session traded minutes of every ticker (5m only)
    traded_minutes_mapped: int = 0
    bars_out: int = 0  # bars of mapped tickers
    bars_unmapped: int = 0  # bars of tickers with no loadable span that day, excluded and counted
    untraded_rows: int = 0
    overnight_rows: int = 0  # 5m only: minute rows before 04:00 New York, in no bar
    misstamped_rows: int = 0  # 1d rows stamped at another session than their file's, excluded
    massive_only: int = 0  # mapped bars no incumbent vendor holds: the expected unselected
    unmapped_sample: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DaySlots:
    """The incumbent raw rows of one session as parallel arrays: the instrument symbol and the
    slot key (UTC microseconds for 5m; 0 for 1d, whose slot is the session itself)."""

    symbols: np.ndarray  # object (str)
    keys: np.ndarray  # int64

    @staticmethod
    def empty() -> DaySlots:
        return DaySlots(np.empty(0, dtype=object), np.empty(0, dtype=np.int64))


def slot_keys(timeframe: str, t_ns: np.ndarray) -> np.ndarray:
    """The slot key of each bar stamp: UTC microseconds for 5m, 0 for 1d (one slot a session)."""
    if timeframe == "5m":
        return ns_to_us(t_ns)
    return np.zeros(len(t_ns), dtype=np.int64)


def pairs_in(
    codes: np.ndarray, keys: np.ndarray, held_codes: np.ndarray, held_keys: np.ndarray
) -> np.ndarray:
    """Whether each (code, key) pair is among the held pairs; a code of -1 never is. Keys are
    offset to the smallest so a code and a key pack into one int64 exactly."""
    out = np.zeros(len(codes), dtype=bool)
    if not len(codes) or not len(held_keys):
        return out
    base = min(int(keys.min()), int(held_keys.min()))
    span = max(int(keys.max()), int(held_keys.max())) - base + 1
    if (int(held_codes.max()) + 1) * span >= 2**62:
        raise ValueError("slot keys span too wide to pack with the symbol codes")
    known = codes >= 0
    packed = codes[known] * span + (keys[known] - base)
    out[known] = np.isin(packed, held_codes * span + (held_keys - base))
    return out


def account_day(
    day: date,
    bars: FlatBars,
    mapping: dict[str, TickerSpan],
    incumbent: DaySlots,
    timeframe: str,
    doubted: Collection[str] = frozenset(),
) -> DayReport:
    """The row balance of one day file against the ticker map and the incumbent slots, over
    arrays: `incumbent` holds the (symbol, slot key) of every incumbent raw row of the session
    (`slot_keys`); a mapped bar whose instrument has no incumbent row at its slot is Massive-only
    (an expected unselected slot), unless the name is in ``doubted``: selection skips a series
    held for identity doubt, so its slots are never counted unselected."""
    tickers = [str(t) for t in bars.tickers]
    in_map = np.array([t in mapping for t in tickers], dtype=bool)
    mapped_mask = in_map[bars.ticker_index]  # per-ticker lookup, then a gather: no per-row strings
    present = np.zeros(len(tickers), dtype=bool)
    present[bars.ticker_index] = True
    report = DayReport(day, file_tickers=len(tickers))
    report.mapped_tickers = int((present & in_map).sum())
    report.unmapped_tickers = len(tickers) - report.mapped_tickers
    report.bars_out = int(mapped_mask.sum())
    report.bars_unmapped = int((~mapped_mask).sum())
    report.untraded_rows = bars.n_untraded_rows
    report.overnight_rows = bars.n_overnight_rows
    if bars.traded_minutes is not None:
        report.traded_minutes_in = int(bars.traded_minutes.sum())
        report.traded_minutes_mapped = int(bars.traded_minutes[in_map].sum())
    unmapped = sorted(t for t, p, m in zip(tickers, present, in_map, strict=True) if p and not m)
    report.unmapped_sample = unmapped[:5]
    held = incumbent.symbols.tolist()
    names = {s: i for i, s in enumerate(sorted(set(held)))}
    ticker_code = np.array(
        [names.get(mapping[t].symbol, -1) if t in mapping else -1 for t in tickers], dtype=np.int64
    )
    held_mask = pairs_in(
        ticker_code[bars.ticker_index[mapped_mask]],
        slot_keys(timeframe, bars.t_ns[mapped_mask]),
        np.array([names[s] for s in held], dtype=np.int64),
        incumbent.keys,
    )
    skipped = np.array([t in mapping and mapping[t].symbol in doubted for t in tickers], dtype=bool)
    report.massive_only = int((~held_mask & ~skipped[bars.ticker_index[mapped_mask]]).sum())
    return report


def read_gap_symbols(path: Path) -> set[str]:
    """Every symbol on the identity worker's gap list (instrument or span scope)."""
    with path.open(newline="") as handle:
        return {row["symbol"] for row in csv.DictReader(handle)}


def latest_gap_list(root: Path = _MAP_ROOT) -> Path:
    candidates = sorted(root.glob("*/gap_list.csv"))
    if not candidates:
        raise FileNotFoundError(f"no gap_list.csv under {root}")
    return candidates[-1]


def read_spans(cur: Any) -> list[TickerSpan]:
    cur.execute(
        "SELECT ticker_event_id::text, symbol, ticker, valid_from, valid_to FROM ticker_event "
        "WHERE vendor = 'massive' AND retired_at IS NULL ORDER BY symbol, valid_from"
    )
    return [TickerSpan(*row) for row in cur.fetchall()]


def read_active_symbols(cur: Any) -> list[str]:
    cur.execute("SELECT symbol FROM instruments WHERE is_active")
    return [row[0] for row in cur.fetchall()]


def read_doubted(cur: Any, timeframe: str) -> set[str]:
    """The names selection writes nothing for: identity doubt on any timeframe, and for 5m a
    split hold."""
    cur.execute(
        "SELECT DISTINCT symbol FROM bar_hold_current WHERE reason = %s "
        "OR (reason = %s AND timeframe = '5m' AND %s = '5m')",
        ("identity_doubt", "split_doubt", timeframe),
    )
    return {row[0] for row in cur.fetchall()}


def read_all_symbols(cur: Any) -> list[str]:
    """Every instrument but a pit install's rows with no live span: only a rolled-back install
    leaves those, and they have no span and no gap row."""
    cur.execute(
        "SELECT symbol FROM instruments i WHERE universe_cohort IS DISTINCT FROM 'stage2_pit' "
        "OR EXISTS (SELECT 1 FROM ticker_event e WHERE e.symbol = i.symbol AND e.retired_at IS NULL)"
    )
    return [row[0] for row in cur.fetchall()]


def read_symbols_file(path: Path) -> list[str]:
    """The symbols of a --symbols-file, sorted and unique; an empty file is refused."""
    lines = (re.sub(r"#.*", "", line).strip() for line in path.read_text().splitlines())
    symbols = sorted({line for line in lines if line})
    if not symbols:
        raise ValueError(f"{path}: no symbol")
    return symbols


def read_exclude_file(path: Path) -> set[str]:
    """The symbols of an --exclude-file; none is a legitimate answer, a missing file is not."""
    lines = (re.sub(r"#.*", "", line).strip() for line in path.read_text().splitlines())
    return {line for line in lines if line}


def outside_tier(cur: Any, symbols: Sequence[str]) -> list[str]:
    """The listed symbols with no tier_5m row in universe_membership (the 5m tier gate)."""
    cur.execute(
        "SELECT DISTINCT symbol FROM universe_membership WHERE tier_5m AND symbol = ANY(%s)",
        (list(symbols),),
    )
    tier = {row[0] for row in cur.fetchall()}
    return [s for s in symbols if s not in tier]


def unplaced(spans: Sequence[TickerSpan], symbols: Sequence[str]) -> list[str]:
    """The listed symbols with no Massive span (the gate of a --raw-only 5m load)."""
    placed = {span.symbol for span in spans}
    return [s for s in symbols if s not in placed]


def checked_symbols(all_tickers: bool, active: Sequence[str], every: Sequence[str]) -> list[str]:
    """The instruments the completeness check covers: the active ones, or with --all-tickers
    every instrument (a dead name the map neither placed nor refused is a silent hole too)."""
    return sorted(set(every) if all_tickers else set(active))


def volume_epoch_id(cur: Any, day: date) -> str | None:
    """The definition_epoch in force for Massive volume on `day` (the latest effective_from on or
    before it); None before the first epoch."""
    cur.execute(
        "SELECT definition_epoch_id::text FROM definition_epoch WHERE vendor = 'massive' "
        "AND column_name = 'volume' AND retired_at IS NULL AND effective_from <= %s "
        "ORDER BY effective_from DESC LIMIT 1",
        (day,),
    )
    row = cur.fetchone()
    return None if row is None else row[0]


class SessionTickers(Collection[str]):
    """The ticker strings one session served, as a bitset over the index's ticker ids."""

    def __init__(self, ids: Mapping[str, int], bits: np.ndarray) -> None:
        self._ids, self._bits = ids, bits

    def __contains__(self, ticker: object) -> bool:
        i = self._ids.get(ticker) if isinstance(ticker, str) else None
        return (
            i is not None
            and i < 8 * len(self._bits)
            and bool(self._bits[i >> 3] >> (7 - (i & 7)) & 1)
        )

    def __iter__(self) -> Iterator[str]:
        return (t for t in self._ids if t in self)

    def __len__(self) -> int:
        return int(np.unpackbits(self._bits).sum())


class ArchiveIndex:
    """The archive's sessions and the ticker strings each served, from the day files (one column
    read per file, cached as one bitset a session over a shared ticker id map). A frozenset of
    fresh strings a session held about 1.07 MB each, 6.2 GB for 5,829 sessions (tracemalloc
    2026-11-11), the loader's 6.95 GB RSS; the bitset holds the same answers in a few MB."""

    def __init__(self, root: Path = MASSIVE_FILES_ROOT) -> None:
        self._files = {
            file_trading_date(p): p for p in sorted((root / "day_aggs_v1").rglob("*.csv.gz"))
        }
        self.sessions = sorted(self._files)
        self._ids: dict[str, int] = {}
        self._bits: dict[date, SessionTickers] = {}

    def present_on(self, day: date) -> SessionTickers:
        if day not in self._bits:
            table = pacsv.read_csv(
                self._files[day], convert_options=pacsv.ConvertOptions(include_columns=["ticker"])
            )
            ids = [self._ids.setdefault(t, len(self._ids)) for t in table["ticker"].to_pylist()]
            mask = np.zeros(len(self._ids), dtype=bool)
            mask[ids] = True
            self._bits[day] = SessionTickers(self._ids, np.packbits(mask))
        return self._bits[day]


_DAY_US = 86_400 * 1_000_000
_EPOCH_DATE = date(1970, 1, 1)


# sip_raw holds a slot only from its series' kind cutover on (selection.never_selected_kinds);
# a database migration 687 has not reached has no cutover table and so no such slot.
_NO_CUTOVER_TABLE_CLAUSE = "AND kind <> 'sip_raw' "
_CUTOVER_CLAUSE = (
    "AND (kind <> 'sip_raw' OR EXISTS (SELECT 1 FROM bar_kind_cutover b "
    "WHERE b.symbol = ohlcv_raw.symbol AND b.timeframe = ohlcv_raw.timeframe "
    "AND b.from_session <= (ohlcv_raw.\"timestamp\" AT TIME ZONE 'America/New_York')::date "
    "AND NOT EXISTS (SELECT 1 FROM bar_kind_cutover n WHERE n.supersedes = b.cutover_id))) "
)


def _sip_raw_clause(cur: Any) -> str:
    cur.execute("SELECT to_regclass('bar_kind_cutover') IS NOT NULL")
    probe = cur.fetchall()
    return _CUTOVER_CLAUSE if probe and probe[0][0] is True else _NO_CUTOVER_TABLE_CLAUSE


def incumbent_slots(cur: Any, timeframe: str, first: date, last: date) -> dict[date, DaySlots]:
    """The incumbent raw rows of the sessions first..last (inclusive) by session date, as
    (symbol, slot key) arrays (`slot_keys`): a 5m row's UTC microseconds under its UTC date, a 1d
    row's session date (IBKR stamps 1d at 00:00 UTC, Alpaca at midnight New York). One query per
    range. Never-selected kinds (iex_rth) hold no slot: a slot only they hold is excluded before
    the load and unselected once a Massive row lands, so it is Massive-only, as the gate's
    windowed --compare counts it."""
    sip_raw_clause = _sip_raw_clause(cur)
    if timeframe == "5m":
        cur.execute(
            'SELECT symbol, (extract(epoch FROM "timestamp") * 1000000)::bigint FROM ohlcv_raw '
            "WHERE timeframe = '5m' AND vendor = ANY(%s) AND kind <> ALL(%s) "
            + sip_raw_clause
            + 'AND "timestamp" >= %s AND "timestamp" < %s',
            (
                list(_INCUMBENT_VENDORS),
                sorted(NEVER_SELECTED_KINDS),
                datetime.combine(first, datetime.min.time(), UTC),
                datetime.combine(last + timedelta(days=1), datetime.min.time(), UTC),
            ),
        )
        rows = cur.fetchall()
        symbols = np.array([r[0] for r in rows], dtype=object)
        keys = np.array([r[1] for r in rows], dtype=np.int64)
        sessions = keys // _DAY_US
    else:
        cur.execute(
            "SELECT symbol, CASE WHEN vendor = 'alpaca' THEN (\"timestamp\" AT TIME ZONE "
            "'America/New_York')::date ELSE (\"timestamp\" AT TIME ZONE 'UTC')::date END "
            "FROM ohlcv_raw WHERE timeframe = '1d' AND vendor = ANY(%s) AND kind <> ALL(%s) "
            + sip_raw_clause
            + 'AND "timestamp" >= %s::date - 1 AND "timestamp" < %s::date + 2',
            (list(_INCUMBENT_VENDORS), sorted(NEVER_SELECTED_KINDS), first, last),
        )
        rows = [r for r in cur.fetchall() if first <= r[1] <= last]
        symbols = np.array([r[0] for r in rows], dtype=object)
        keys = np.zeros(len(rows), dtype=np.int64)
        sessions = np.array([(r[1] - _EPOCH_DATE).days for r in rows], dtype=np.int64)
    out: dict[date, DaySlots] = {}
    for day in np.unique(sessions).tolist():
        rows_of = sessions == day
        out[_EPOCH_DATE + timedelta(days=day)] = DaySlots(symbols[rows_of], keys[rows_of])
    return out


class IncumbentSlots:
    """Incumbent slots by session, fetched one calendar month at a time (the per-day query was the
    dry run's cost: 853 s a year)."""

    def __init__(self, conn: Any, timeframe: str) -> None:
        self._conn, self._timeframe = conn, timeframe
        self._month: tuple[int, int] | None = None
        self._slots: dict[date, DaySlots] = {}

    def of(self, day: date) -> DaySlots:
        if self._month != (day.year, day.month):
            first = day.replace(day=1)
            last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            with self._conn.cursor() as cur:
                self._slots = incumbent_slots(cur, self._timeframe, first, last)
            self._month = (day.year, day.month)
        return self._slots.get(day, DaySlots.empty())


def year_files(
    timeframe: str, year: int, root: Path = MASSIVE_FILES_ROOT, month: int | None = None
) -> list[Path]:
    dataset = "minute_aggs_v1" if timeframe == "5m" else "day_aggs_v1"
    folder = root / dataset / f"{year}" / ("" if month is None else f"{month:02d}")
    return sorted(folder.rglob("*.csv.gz"), reverse=True)  # newest first


def verdict_table(verdicts: list[SpanVerdict]) -> dict[str, int]:
    counts = Counter(
        "loaded" if v.reason is None else f"trimmed:{v.reason}" if v.loadable else v.reason
        for v in verdicts
    )
    return dict(sorted(counts.items()))


_SEAM_SQL = (
    "SELECT valid_from FROM bar_source_policy_current WHERE timeframe = %s AND symbol IS NULL "
    "AND valid_to IS NULL AND primary_source <> 'massive'"
)


def read_seam(cur: Any, timeframe: str) -> date:
    """The date from which the timeframe's default policy no longer ranks Massive first (the
    open default row whose primary source is another vendor: 2026-11-16, Alpaca, for 5m and 1d).
    A Massive bar on or after it lands in raw and is never a canonical winner, by policy. Exactly
    one such row, else a loud refusal: the gate must not guess where the seam is."""
    cur.execute(_SEAM_SQL, (timeframe,))
    rows = cur.fetchall()
    if len(rows) != 1:
        raise RuntimeError(
            f"bar_source_policy_current holds {len(rows)} open default {timeframe} rows with a "
            "non-Massive primary source, not exactly one: the post-seam unselected slots cannot be judged"
        )
    seam = rows[0][0]
    return seam.date() if isinstance(seam, datetime) else seam


def post_seam_massive_only(reports: Sequence[DayReport], seam: date) -> int:
    """The expected unselected slots of the days on or after the seam: mapped Massive bars no
    incumbent vendor holds, which the policy cannot select."""
    return sum(report.massive_only for report in reports if report.day >= seam)


def year_gate_failure(loaded: LoadResult, post_seam_expected: int = 0) -> str | None:
    """Why an applied year fails its gate, else None: a landed slot with no canonical winner
    (`UNSELECTED`) or a series flagged with a basis-change restatement (`PARTIAL`) is the
    status word `load_status` reports, and a status word is not an exit code. A deferred
    selection (vendor unranked) is RAW-ONLY, measured by ops_selection_gate --compare, not a
    failure here.

    `post_seam_expected` is the Massive-only slots of the days on or after the policy seam
    (`post_seam_massive_only`): those are unselected by policy, so a year passes only when its
    unselected count equals exactly that. Any unselected slot before the seam, or a post-seam
    count that differs, fails (default 0: every unselected Massive-held slot fails)."""
    reasons = []
    if loaded.n_unselected != post_seam_expected:
        reasons.append(
            f"{loaded.n_unselected} landed slots have no canonical winner "
            f"({post_seam_expected} expected: Massive-only slots on or after the policy seam)"
            if post_seam_expected
            else f"{loaded.n_unselected} landed slots have no canonical winner"
        )
    if loaded.n_basis_flagged:
        reasons.append(f"{loaded.n_basis_flagged} series carry a basis-change restatement flag")
    return "; ".join(reasons) or None


def misstamp_refusal(misstamped: Sequence[Mapping[str, object]]) -> str | None:
    """Why the load must not count: a day file that dropped more rows than the known noise."""
    over = {
        name: n
        for name, n in Counter(str(row["file"]) for row in misstamped).items()
        if n > MAX_MISSTAMPED_ROWS_PER_FILE
    }
    if not over:
        return None
    return f"mis-stamped rows over {MAX_MISSTAMPED_ROWS_PER_FILE} in {over}"


def _connect() -> Any:
    return psycopg.connect(get_settings().database_url, autocommit=True)


def read_tier() -> set[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT DISTINCT symbol FROM universe_membership WHERE tier_5m")
        return {row[0] for row in rows}


def _hold_doubted(flagged: Mapping[str, str]) -> None:
    """Hold every flagged name on 1d and 5m, so raw rows already loaded under it are not derived."""

    async def hold() -> tuple[list[str], list[str]]:
        conn = await asyncpg.connect(get_settings().database_url)
        try:
            return await hold_identity_doubts(conn, flagged, "ops_massive_load")
        finally:
            await conn.close()

    new, cleared = asyncio.run(hold())
    print(f"held for identity doubt: {len(new)} new {new[:20]}")
    if cleared:
        print(f"still held, no longer flagged: {cleared}; release by hand after the ruling")


def _feed_load_plan(args: argparse.Namespace, check: identity.IdentityCheck) -> dict[str, Any]:
    """What a completed load may record; ValueError when it would not be a whole load of a month."""
    if len(args.years) != 1 or args.month is None:
        raise ValueError("a recorded load is one month: give one --years and --month")
    exclude_file = getattr(args, "exclude_file", None)
    excluded = read_exclude_file(exclude_file) if exclude_file else set()
    if args.timeframe == "1d" and not args.all_tickers:
        raise ValueError("a recorded 1d load needs --all-tickers")
    if args.timeframe == "5m":
        symbols_file = getattr(args, "symbols_file", None)
        listed = set(read_symbols_file(symbols_file)) if symbols_file else set()
        if left := sorted(read_tier() - listed - excluded):
            raise ValueError(f"{len(left)} tier names not listed: {left[:20]}")
    # Read before the load: a file that lands while it runs is not claimed.
    files = year_files(args.timeframe, args.years[0], month=args.month)
    if not files:
        raise ValueError(f"no day file for {args.years[0]}-{args.month:02d}")
    file_days = sorted(file_trading_date(path) for path in files)
    if file_days[-1] > check.newest_day:
        raise ValueError(
            f"day file {file_days[-1]} is newer than the identity check ({check.newest_day}): "
            "run the identity check again"
        )
    with _connect() as conn:
        if not feed_load.table_exists(conn):
            raise ValueError("ohlcv_feed_load is missing: apply migration 702 first")
    return {
        "timeframe": args.timeframe,
        "month": date(args.years[0], args.month, 1),
        "file_days": file_days,
        # later wins: a split not recorded at its date (R5, todo 650) outranks an identity reason
        "unresolved": dict.fromkeys(excluded, "excluded from the load")
        | {s: feed_load.IDENTITY_REASON_MARK + why for s, why in check.unresolved.items()}
        | _split_doubts(),
    }


def _split_doubts() -> dict[str, str]:
    """{symbol: reason} for the names with a listed split after the archive end that is not recorded
    at its date, from today's splits capture."""
    since = resolve_archive_end()
    try:
        splits = split_gap.captured_splits(_REFERENCE_ROOT, since)
    except rc.CaptureError as error:
        raise ValueError(str(error)) from error
    with _connect() as conn:
        rows, _ = split_gap.gap_against_database(conn, splits, datetime.now(UTC).date())
    return {r["symbol"]: f"{r['status']} {r['execution_date']}" for r in rows}


_RANKED_FROM_SQL = (
    "SELECT EXISTS (SELECT 1 FROM bar_source_policy_current WHERE timeframe = '5m' "
    "AND (primary_source = %(vendor)s OR fallback_source = %(vendor)s) "
    "AND (valid_to IS NULL OR valid_to > %(day)s))"
)


def _select_loaded_month(plan: Mapping[str, Any], symbols_file: Path) -> None:
    """The 5m selection of a month about to be recorded: the selection inside the load leaves every
    Massive session no record vouches for yet (services/bar_selection.py). It runs before the
    record, so a failure here leaves the month unrecorded and asked again."""
    month, archive_end = plan["month"], resolve_archive_end()
    if plan["file_days"][-1] < archive_end:
        return
    following = (month + timedelta(days=32)).replace(day=1)
    start, end = (datetime(d.year, d.month, 1, tzinfo=SESSION_TZ) for d in (month, following))
    loaded = feed_load.FeedLoad(frozenset(plan["file_days"]), plan["unresolved"])
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(_RANKED_FROM_SQL, {"vendor": feed_load.VENDOR, "day": archive_end})
            if not cur.fetchone()[0]:
                return
            params = read_raw_params(cur)
        horizon = datetime.now(UTC)
        written = held = 0
        for symbol in read_symbols_file(symbols_file):
            with conn.transaction():
                result = select_and_write(
                    conn,
                    symbols=[symbol],
                    timeframe="5m",
                    start=start,
                    end=end,
                    policy_rows=None,
                    kind_order=params.kind_order,
                    batch_rows=params.write.batch_rows,
                    horizon=horizon,
                    pending_loads={(month.year, month.month): loaded},
                )
            written += result.new + result.changed
            held += result.held_sessions
    print(f"5m {month:%Y-%m} selected: {written} canonical rows written, {held} sessions held")


def run(args: argparse.Namespace) -> int:
    """The load, and its record when an identity result came with it (module docstring)."""
    identity_file = getattr(args, "identity_file", None)
    if identity_file is None or not args.apply:
        return _load_years(args)
    try:
        check = identity.read_check(identity_file, datetime.now(UTC))
        plan = _feed_load_plan(args, check)
    except ValueError as error:
        print(f"FAIL: {error}")
        return 2
    _hold_doubted(check.flagged)
    args.last_day = check.newest_day  # a file landing from here on was never checked
    status = _load_years(args)
    if status == 0:
        if args.timeframe == "5m":
            _select_loaded_month(plan, args.symbols_file)
        with _connect() as conn:
            feed_load.record_feed_load(conn, **plan)
        print(
            f"recorded: {args.timeframe} {plan['month']:%Y-%m}, {len(plan['file_days'])} days, "
            f"{len(plan['unresolved'])} unresolved names"
        )
    return status


def _load_years(args: argparse.Namespace) -> int:
    symbols_file = getattr(args, "symbols_file", None)
    raw_only = getattr(args, "raw_only", False)  # the nightly's Namespace has no such flag
    if args.timeframe == "5m" and args.apply and symbols_file is None:
        # every instrument with a Massive span is mapped: a bare 5m write loads 5m for all of them
        # (the nightly leaf calls run() too, so the refusal lives here, not in the parser)
        print("FAIL: a 5m --apply needs --symbols-file (the 5m tier names to load)")
        return 2
    # structlog to logs/, never stdout: selection and flag lines are per series
    setup_service_logging(str(_LOG_DIR / "ops_massive_load.log"))
    ingress = vendor_ingress("massive", args.timeframe)
    gap_path = args.gap_list or latest_gap_list()
    gap_symbols = read_gap_symbols(gap_path)
    listed = read_symbols_file(symbols_file) if symbols_file else None
    floor_apr = asyncio.run(_read_floor_apr()) if args.apply else (_FLOOR_DEFAULT, _GRACE_DEFAULT)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            spans = read_spans(cur)
            active = read_active_symbols(cur)
            every = read_all_symbols(cur) if args.all_tickers else []
            doubted = read_doubted(cur, args.timeframe)
            outside, what = [], "tier_5m row"
            if listed and raw_only:
                outside, what = unplaced(spans, listed), "Massive span"
            elif listed and args.timeframe == "5m":
                outside = outside_tier(cur, listed)
        if outside:
            print(f"FAIL: {len(outside)} listed symbols have no {what}: {outside[:20]}")
            return 2
        if listed is not None:
            keep = set(listed)
            spans = [span for span in spans if span.symbol in keep]
            print(f"symbols file: {len(listed)} symbols, {len(spans)} spans", flush=True)
        checked = listed or checked_symbols(args.all_tickers, active, every)
        if exclude_file := getattr(args, "exclude_file", None):
            excluded = read_exclude_file(exclude_file)
            spans = [span for span in spans if span.symbol not in excluded]
            checked = [symbol for symbol in checked if symbol not in excluded]
            print(f"exclude file: {len(excluded)} symbols not loaded", flush=True)
        missing = unaccounted_instruments(checked, spans, gap_symbols)
        if missing:
            scope = (
                "listed instruments"
                if listed
                else "instruments" if args.all_tickers else "active instruments"
            )
            print(f"FAIL: {len(missing)} {scope} have no span and no gap row: {missing[:20]}")
            return 2
        active_set = set(active)
        if args.all_tickers and not any(span.symbol not in active_set for span in spans):
            print(
                "FAIL: --all-tickers adds nothing: no instrument outside the active set has a "
                "Massive span (dead-name instruments and their map rows come first)"
            )
            return 2
        index = ArchiveIndex()
        reports: dict[int, list[DayReport]] = {}
        verdicts: dict[int, list[SpanVerdict]] = {}
        status = 0
        misstamped: list[dict[str, object]] = []
        for year in args.years:
            refusal = disk_headroom_refusal() if args.apply else None
            if refusal:
                # stop before the year; the report of the years already loaded is still written
                print(f"FAIL: {year} not started, disk headroom: {refusal}", flush=True)
                status = 2
                break
            window = (date(year, 1, 1), date(year, 12, 31))
            year_verdicts = [
                judge_span(s, index.sessions, index.present_on, window)
                for s in spans
                if s.valid_to is None or s.valid_to > window[0]
                if s.valid_from <= window[1]
            ]
            loadable = [v.trimmed for v in year_verdicts if v.trimmed is not None]
            print(f"{year} spans: {verdict_table(year_verdicts)}", flush=True)
            if args.all_tickers:
                added = sum(1 for span in loadable if span.symbol not in active_set)
                print(
                    f"{year} all-tickers: {added} loadable spans outside the active set", flush=True
                )
            verdicts[year] = year_verdicts
            t0 = time.monotonic()
            slots = IncumbentSlots(conn, args.timeframe)
            batch, loaded = MonthBatch(), LoadResult()
            reports[year] = []
            last_day = getattr(args, "last_day", None)
            files = [
                path
                for path in year_files(args.timeframe, year, month=args.month)
                if last_day is None or file_trading_date(path) <= last_day
            ]
            floor_failure = None
            for path in files:
                day = file_trading_date(path)
                bars, excluded = _read_session(args.timeframe, path, day)
                if excluded:
                    log.warning(
                        "massive_load.misstamped_rows_excluded", file=path.name, n=len(excluded)
                    )
                    misstamped.extend({"file": path.name, **row} for row in excluded)
                mapping = tickers_on(loadable, day)
                reports[year].append(
                    account_day(day, bars, mapping, slots.of(day), args.timeframe, doubted=doubted)
                )
                reports[year][-1].misstamped_rows = len(excluded)
                if args.apply:
                    if batch.month != (day.year, day.month):
                        batch, loaded = _flush(conn, ingress, batch, loaded, select=not raw_only)
                        batch.month = (day.year, day.month)
                    with conn.cursor() as cur:
                        batch.add(day, path, bars, mapping, volume_epoch_id(cur, day))
                if args.apply and len(reports[year]) % PROGRESS_EVERY_FILES == 0:
                    seconds = time.monotonic() - t0
                    rate, projected = throughput(reports[year], seconds, len(files))
                    finish = (
                        "unknown"
                        if projected is None
                        else format_iso_ts(
                            datetime.now(UTC) + timedelta(seconds=projected - seconds)
                        )
                    )
                    print(
                        f"{year} progress: {len(reports[year])}/{len(files)} files, {rate:.0f} bars/s, projected finish {finish}",
                        flush=True,
                    )
                    floor_failure = floor_breach(rate, seconds, *floor_apr)
                    if floor_failure:
                        break
            if floor_failure:
                print(
                    f"FAIL: {year} throughput: {floor_failure}; later years not started", flush=True
                )
                status = 4
                break
            if args.apply:
                batch, loaded = _flush(conn, ingress, batch, loaded, select=not raw_only)
                word = load_status(
                    apply=True,
                    unselected=loaded.n_unselected,
                    basis_flagged=loaded.n_basis_flagged,
                    selection_deferred=loaded.n_selection_deferred,
                )
                print(f"{year} {args.timeframe} load: {word} {loaded}", flush=True)
                recompress_raw(conn)
                post_seam = 0
                if loaded.n_unselected:
                    try:
                        with conn.cursor() as cur:
                            seam = read_seam(cur, args.timeframe)
                        post_seam = post_seam_massive_only(reports[year], seam)
                        print(
                            f"{year} unselected {loaded.n_unselected}: {post_seam} expected "
                            f"Massive-only slots on or after the seam {seam}",
                            flush=True,
                        )
                    except RuntimeError as refusal:
                        print(f"FAIL: {year} gate: {refusal}", flush=True)
                        status = 3
                        break
                failure = year_gate_failure(loaded, post_seam)
                if failure:
                    # the rows are in raw (last-wins, resumable); the next year must not stack on
                    # a year whose canonical winners or basis flags are unresolved (todo 609 G5)
                    _print_year(args.timeframe, year, reports[year], time.monotonic() - t0)
                    print(f"FAIL: {year} gate: {failure}; later years not started", flush=True)
                    status = 3
                    break
            _print_year(args.timeframe, year, reports[year], time.monotonic() - t0)
        _write_report(args, reports, verdicts, misstamped)
        if refusal := misstamp_refusal(misstamped):
            print(f"FAIL: {refusal}; the month is not recorded", flush=True)
            status = status or 3
    finally:
        conn.close()
    return status


_RAW_COMPRESSION_JOB_SQL = (
    "SELECT job_id FROM timescaledb_information.jobs "
    "WHERE hypertable_name = 'ohlcv_raw' AND proc_name = 'policy_compression'"
)
# The filesystem holding the database volume and the share of it that must stay free (the same
# APR keys the compressed write session checks, todo 426).
_DISK_PATH_KEY = "infra.compressed_hypertable_write_session.disk_path"
_MIN_FREE_KEY = "infra.compressed_hypertable_write_session.min_free_after_fraction"
_DISK_PATH_DEFAULT, _MIN_FREE_DEFAULT = (
    "/",
    0.10,
)  # the migration seeds, as batch_support.write_session reads them


def recompress_raw(conn: Any) -> None:
    """Run ohlcv_raw's compression policy job now, so the chunks a loaded year left partial are
    recompressed before the next year: the uncompressed heap stays bounded at about one year of
    Massive rows (bulk raw load path design, section 8)."""
    with conn.cursor() as cur:
        cur.execute(_RAW_COMPRESSION_JOB_SQL)
        jobs = [row[0] for row in cur.fetchall()]
        if len(jobs) != 1:
            raise RuntimeError(f"expected one ohlcv_raw compression job, found {jobs}")
        t0 = time.monotonic()
        cur.execute("CALL run_job(%s)", (jobs[0],))
    print(f"recompressed ohlcv_raw (job {jobs[0]}) in {time.monotonic() - t0:.0f}s", flush=True)


def disk_refusal(free: int, total: int, min_free_fraction: float) -> str | None:
    """Why a year must not start: less than `min_free_fraction` of the filesystem is free."""
    if free >= min_free_fraction * total:
        return None
    return (
        f"{free / 1e9:.0f} GB free of {total / 1e9:.0f} GB, under the {min_free_fraction:.0%} "
        f"that must stay free ({_MIN_FREE_KEY})"
    )


async def _read_disk_apr() -> tuple[str, float]:
    config = ConfigService(get_settings().database_url)
    await config.initialize()
    try:
        path = str(await config.get(_DISK_PATH_KEY, default=_DISK_PATH_DEFAULT))
        floor = float(await config.get(_MIN_FREE_KEY, default=_MIN_FREE_DEFAULT))
    finally:
        await config.close()
    return path, floor


def disk_headroom_refusal() -> str | None:
    """Why a year must not start (the filesystem is below its free-space floor), else None."""
    path, floor = asyncio.run(_read_disk_apr())
    usage = shutil.disk_usage(path)
    refusal = disk_refusal(usage.free, usage.total, floor)
    if refusal is None:
        print(f"disk headroom: {usage.free / 1e9:.0f} GB free on {path}", flush=True)
    return refusal


def _read_session(
    timeframe: str, path: Path, day: date
) -> tuple[FlatBars, list[dict[str, object]]]:
    """One day's bars and the rows the file stamps at another session (1d only, never loaded),
    the latter exactly as served."""
    bars = _read(timeframe, path)
    if timeframe == "5m":
        return bars, []
    bars, excluded = split_misstamped_day_rows(bars, day)
    return bars, served_misstamped_rows(path, day) if excluded else []


def _read(timeframe: str, path: Path) -> FlatBars:
    from src.intelligence.bars.massive_flat import read_day_file, read_minute_file

    return read_minute_file(path) if timeframe == "5m" else read_day_file(path)


class MonthBatch:
    """One calendar month of day files as columnar arrays, written as ONE RawBatch through the
    bulk path (`load_batch`): one load row per symbol series-chunk, packed into transactions of
    whole series-chunks. Every row keeps its own file's serve time (LastModified); each symbol's
    lineage lists every file (date, ETag, sha256, LastModified), its ticker events and volume
    definition epochs."""

    def __init__(self) -> None:
        self.month: tuple[int, int] | None = None
        # per day file: symbol, t_ns, open, high, low, close, volume, served (UTC microseconds)
        self.parts: list[tuple[np.ndarray, ...]] = []
        self.files: dict[str, list[list[str]]] = {}
        self.spans: dict[str, dict[str, str]] = {}  # symbol -> ticker_event_id -> ticker
        self.epochs: dict[str, set[str | None]] = {}
        self.untraded = 0

    def add(self, day: date, path: Path, bars: FlatBars, mapping, epoch: str | None) -> None:
        record = manifest_record(path)
        served_us = datetime_to_us(massive_answered_at(path, ""))
        self.untraded += bars.n_untraded_rows
        entry = [day.isoformat(), record["etag"], record["sha256"], record["last_modified"]]
        tickers = [str(t) for t in bars.tickers]
        symbol_of = np.array([mapping[t].symbol if t in mapping else "" for t in tickers], object)
        in_map = np.array([t in mapping for t in tickers], dtype=bool)
        rows = np.flatnonzero(in_map[bars.ticker_index])
        index = bars.ticker_index[rows]
        self.parts.append(
            (
                symbol_of[index],
                bars.t_ns[rows],
                bars.open[rows],
                bars.high[rows],
                bars.low[rows],
                bars.close[rows],
                bars.volume[rows],
                np.full(len(rows), served_us, dtype=np.int64),
            )
        )
        for ticker in (tickers[i] for i in np.unique(index).tolist()):
            span = mapping[ticker]
            self.files.setdefault(span.symbol, []).append(entry)
            self.spans.setdefault(span.symbol, {})[span.ticker_event_id] = ticker
            self.epochs.setdefault(span.symbol, set()).add(epoch)

    def raw_batch(self, ingress, params) -> RawBatch:
        parts, self.parts = self.parts, []  # the per-day arrays go once concatenated
        symbols, t_ns, o, h, low, c, v, served = (np.concatenate(col) for col in zip(*parts))
        del parts
        return build_raw_batch(
            timeframe=ingress.timeframe,
            vendor=ingress.source,
            kind=resolve_kind(ingress.source, ingress.kind),
            symbols=symbols,
            ts_us=ns_to_us(t_ns),
            open=o,
            high=h,
            low=low,
            close=c,
            volume=whole_volume(v),
            served_us=served,
            vendor_codes=params.vendor_codes,
            kind_codes=params.kind_codes,
            future_tolerance_s=params.write.future_tolerance_s,
            # a series-chunk must fit one packed transaction (APR copy_batch_rows)
            chunk_rows=min(CHUNK_ROWS, params.write.batch_rows),
        )

    def lineage(self) -> dict[str, dict[str, Any]]:
        return {
            symbol: {
                "files": files,  # [date, etag, sha256, last_modified]
                "ticker_events": self.spans[symbol],
                "definition_epoch_ids": sorted(map(str, self.epochs[symbol])),
                "n_untraded_rows_all_files": self.untraded,
            }
            for symbol, files in self.files.items()
        }

    def flush(self, conn, ingress, params, *, select: bool = True) -> LoadResult:
        """Raw-only capture (Massive is not a fetcher source: no request rows, no coverage)."""
        return load_batch(
            conn,
            self.raw_batch(ingress, params),
            caller=f"massive-{ingress.timeframe}-load",
            params=params,
            lineage_by_symbol=self.lineage(),
            select=select,
        )


def _flush(
    conn, ingress, batch: MonthBatch, loaded: LoadResult, *, select: bool = True
) -> tuple[MonthBatch, LoadResult]:
    """Write the collected month; returns an empty batch and the running total."""
    if not any(len(part[0]) for part in batch.parts):  # no mapped bar this month
        return MonthBatch(), loaded
    with conn.cursor() as cur:
        params = read_raw_params(cur)
    return MonthBatch(), _sum(loaded, batch.flush(conn, ingress, params, select=select))


def _sum(total: LoadResult, result: LoadResult) -> LoadResult:
    return LoadResult(
        **{f.name: getattr(total, f.name) + getattr(result, f.name) for f in fields(LoadResult)}
    )


def _print_year(timeframe: str, year: int, days: list[DayReport], seconds: float) -> None:
    total = lambda f: sum(getattr(d, f) for d in days)  # noqa: E731
    print(
        f"{year} {timeframe}: {len(days)} files in {seconds:.0f}s | "
        f"traded minutes in {total('traded_minutes_in')} (mapped {total('traded_minutes_mapped')}) | "
        f"bars out {total('bars_out')} | unmapped bars excluded {total('bars_unmapped')} "
        f"(max {max((d.unmapped_tickers for d in days), default=0)} tickers/day) | "
        f"untraded rows {total('untraded_rows')} | "
        f"overnight minute rows excluded {sum(d.overnight_rows for d in days)} | "
        f"mis-stamped rows excluded {total('misstamped_rows')} | "
        f"expected unselected (Massive-only slots) {total('massive_only')}",
        flush=True,
    )


# Throughput floor (retro 2026-12-05): the canonical 5m write once ran at about 270 bars/s on a per-bar DELETE and was found
# hours after launch. A year with no progress line for hours looks healthy, so the loader prints a rate and a projected
# finish every few files and stops a year whose rate stays under the floor. The measured 2025 year ran 6,541 bars/s
# (36,006,292 bars in 5,505 s); the default floor is a sixth of that. APR keys, read at start (seeding them by a
# migration is owed; ConfigService.get returns these defaults until then).
_FLOOR_KEY = "infra.massive_load.min_bars_per_s"
_GRACE_KEY = "infra.massive_load.floor_grace_s"
_FLOOR_DEFAULT, _GRACE_DEFAULT = 1000.0, 900.0
PROGRESS_EVERY_FILES = 25


def throughput(
    days: Sequence[DayReport], seconds: float, files_total: int
) -> tuple[float, float | None]:
    """(bars out per second so far, projected seconds for the whole year by file count). The projection is None
    before any bar is out, so a year that has produced nothing never reports a finish."""
    bars = sum(d.bars_out for d in days)
    if not days or seconds <= 0 or bars <= 0:
        return 0.0, None
    return bars / seconds, seconds * files_total / len(days)


def floor_breach(rate: float, seconds: float, floor: float, grace_s: float) -> str | None:
    """A refusal when the year has run past the grace period at under the floor rate, else None."""
    if seconds >= grace_s and rate < floor:
        return f"{rate:.0f} bars/s after {seconds:.0f}s is under the floor {floor:.0f} bars/s"
    return None


async def _read_floor_apr() -> tuple[float, float]:
    config = ConfigService(get_settings().database_url)
    await config.initialize()
    try:
        floor = float(await config.get(_FLOOR_KEY, default=_FLOOR_DEFAULT))
        grace = float(await config.get(_GRACE_KEY, default=_GRACE_DEFAULT))
    finally:
        await config.close()
    return floor, grace


def _trimmed_entry(v: SpanVerdict, window: tuple[date, date]) -> dict[str, Any]:
    """One span that failed an edge: what was loaded and the gap days inside the year (the
    incumbent keeps them)."""
    iso = lambda d: None if d is None else d.isoformat()  # noqa: E731
    trimmed = v.trimmed
    return {
        "symbol": v.span.symbol,
        "ticker": v.span.ticker,
        "reason": v.reason,
        "valid_from": iso(v.span.valid_from),
        "valid_to": iso(v.span.valid_to),
        "loaded_from": trimmed and iso(trimmed.valid_from),
        "loaded_to": trimmed and iso(trimmed.valid_to),
        "gap_days": [d.isoformat() for d in v.trimmed_days if window[0] <= d <= window[1]],
    }


def _write_report(
    args,
    reports: dict[int, list[DayReport]],
    verdicts: dict[int, list[SpanVerdict]],
    misstamped: Sequence[Mapping[str, object]] = (),
) -> None:
    out = (
        args.out
        or _LOG_DIR / f"massive_load_dryrun_{args.timeframe}_{'-'.join(map(str, args.years))}.json"
    )
    payload = {
        "timeframe": args.timeframe,
        "years": args.years,
        "apply": args.apply,
        "symbols_file": (
            str(symbols_file) if (symbols_file := getattr(args, "symbols_file", None)) else None
        ),
        "spans": {str(y): verdict_table(v) for y, v in verdicts.items()},
        "trimmed_spans": {
            str(y): [_trimmed_entry(v, (date(y, 1, 1), date(y, 12, 31))) for v in vs if v.reason]
            for y, vs in verdicts.items()
        },
        "span_presence": {
            str(y): [
                {
                    "symbol": v.span.symbol,
                    "ticker": v.span.ticker,
                    "sessions": v.n_window_sessions,
                    "present": v.n_window_present,
                }
                for v in vs
                if v.loadable
            ]
            for y, vs in verdicts.items()
        },
        "days": {
            str(year): [d.__dict__ | {"day": d.day.isoformat()} for d in days]
            for year, days in reports.items()
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1, default=str))
    print(f"report: {out}")
    if misstamped:
        # the excluded rows verbatim, the one record of what the rule removed (reload restores)
        evidence = out.with_name(f"{out.stem}_misstamped_rows.csv")
        with evidence.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(misstamped[0]))
            writer.writeheader()
            writer.writerows(misstamped)
        print(f"mis-stamped rows excluded: {len(misstamped)}, evidence: {evidence}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeframe", required=True, choices=["5m", "1d"])
    parser.add_argument("--years", required=True, nargs="+", type=int, help="newest first")
    parser.add_argument("--gap-list", type=Path, default=None, help="default: newest identity map")
    parser.add_argument("--month", type=int, default=None, choices=range(1, 13), help="one month")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--apply", action="store_true", help="write; default is a dry run")
    parser.add_argument(
        "--all-tickers",
        action="store_true",
        help="1d only: every instrument the map places, dead names included (stage 2 universe)",
    )
    parser.add_argument(
        "--symbols-file",
        type=Path,
        default=None,
        help="load only these instruments (one symbol a line); required for a 5m --apply",
    )
    parser.add_argument(
        "--exclude-file",
        type=Path,
        default=None,
        help="never load these instruments (identity doubt: ops_massive_identity_check)",
    )
    parser.add_argument(
        "--identity-file",
        type=Path,
        default=None,
        help="today's identity_check.json: record the month as loaded when this load exits 0",
    )
    parser.add_argument(
        "--raw-only",
        action="store_true",
        help="write ohlcv_raw and leave canonical alone; any name the map places may be listed",
    )
    args = parser.parse_args(argv)
    if args.raw_only and (not args.symbols_file or args.identity_file):
        parser.error("--raw-only needs --symbols-file, and records no month (--identity-file)")
    if args.years != sorted(args.years, reverse=True):
        parser.error("--years must be newest first")
    if args.all_tickers and args.timeframe != "1d":
        parser.error("--all-tickers loads 1d only (5m is the liquidity tier, its own gate)")
    if args.all_tickers and args.symbols_file:
        parser.error("--all-tickers and --symbols-file are exclusive")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
