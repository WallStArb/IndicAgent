"""UniverseMembershipWriter: the one writer of `universe_membership` and its build ledger.

Stage 2 universe (todo 609, preregistration 2026-11-13). Oneshot batch. Reads the canonical 1d
bars (`market_data_ohlcv_tradeable`, restricted to days a live `ticker_event` span places on the
symbol, so a reused ticker is two securities and an unplaced span is never a member) and the
resolved security type of each placed symbol (`security_type`, one per security, written by
`services/security_type_writer.py`; amendment 2026-11-21, todo 648), checks that the captured Massive
point-in-time ticker snapshots (`reference_raw_current`, endpoint `pit_snapshots`, one per NYSE
month-end) are complete, applies the pure rule of
`src.intelligence.universe_membership` per security, and appends the member rows and one ledger
row per month-end in a single transaction.

Inputs are pinned by `--through DAY`: every NYSE month-end up to and including DAY that is not
yet in the ledger is built, in order, from bars strictly before DAY + 1. A resumed build seeds
its hysteresis state from the last built month and refuses to extend a ledger whose rule ids are
off the schedule (`rule_id_for`). A month-end after L = 2026-11-09 has no list of its own (the
closed list, rule id `stage2-closed-list`, amendment 2026-11-18): its snapshot check reads the list
at L, and a name `security_type` does not hold (one no list through L typed) is never a member.
Such a month is refused until every eligible candidate has its answer on every session since the
previous month-end on which its span is live: a canonical 1d bar, or no raw bar of a selected
series together with a complete ask of the policy vendor covering the day or that
vendor's day file in a recorded whole load (it did not trade), or an open 1d hold (logged). A day file
does not answer for a name whose identity was unresolved when its month was loaded
(`ohlcv_feed_load.unresolved`), and a hold for identity doubt refuses the month whatever bars the name
has. A session never answered, or with a raw
bar not yet derived, would drop the name or move its liquidity window without evidence
(`capture_gap_problem`, todo 650, preregistration amendment 2026-11-29). The run fails loudly, writing nothing, on: a month-end whose snapshot capture is not
complete (both lists, contiguous pages, last page without next_url, status OK); no inactive name
among the placed symbols (a survivor-only build); an empty month once any built month had
members. The price test uses the as-traded close: canonical closes are un-adjusted by every
current market split of the symbol (`corporate_action_current` rows `is_market_split` accepts, no
time filter: the set `daily_rule.split_scale` divided by, via
`bar_derivation._SELECT_DAILY_SPLITS_SQL`, mirrored by the migration 588 lineage view) with
effective_date on or after the month-end. The build refuses when canonical is not current with
the splits: any corporate_action row (superseding and void rows included) recorded after the
symbol's latest 1d `bar_content_digest.computed_at`, or actions and no 1d digest.
Every run writes `data/universe_membership/<through>/vanished_without_final_bar.csv`
(members whose bars stop well before their placed span). A run without `--apply` does everything
and rolls the transaction back.

    .venv/bin/python -m services.universe_membership_writer --through 2026-10-30 \\
        # rehearsal
    (same command with --apply to write)

Not to be run on real data before the step 7 data gate passes and the stage 2 load (preregistration
gate 3) is done. `security_type` must be built first (`services.security_type_writer`).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, NamedTuple

import asyncpg
import numpy as np

from services.bar_hold import (
    REASON_IDENTITY_DOUBT,
    REASON_SPLIT_DOUBT,
    REASON_UNRESOLVED_LOAD,
)
from services.batch_support.db import load_apr_dict_async
from src.config.settings import Settings
from src.core.agent.base_batch import BaseBatch
from src.intelligence.bars.corporate_actions import is_market_split
from src.intelligence.bars.daily_rule import RAW_DAILY_SERIES
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.split_rescale import SplitFactor
from src.intelligence.security_type import TYPE_RULE_ID
from src.intelligence.universe_membership import (
    ARCHIVE_START,
    LAST_LIST_DATE,
    RULE,
    RULE_ID,
    MembershipRecord,
    SecurityHistoryRecord,
    closed_list_candidates_problem,
    ledger_rule_problem,
    memberships_for_security,
    month_end_sessions,
    rule_id_for,
    type_list_date,
)
from src.observability.otel import OTelInitError, init_otel_providers

_JOB = "universe-membership-writer"
_LOCK_KEY = 5970001  # advisory lock: one run at a time (the table's one writer)
_SYMBOL_CHUNK = 500  # symbols per bar read; membership of one symbol never depends on another
_OUT_ROOT = Path(__file__).resolve().parents[1] / "data" / "universe_membership"
# A last bar this many calendar days before the end of the symbol's last placed span (or before
# `--through` for an open span) is a name that vanished without its final bars (weekends and
# holidays stay under it).
_VANISH_GRACE_DAYS = 7

_PLACED_SYMBOLS_SQL = """
SELECT DISTINCT symbol FROM ticker_event WHERE vendor = 'massive' AND retired_at IS NULL
ORDER BY symbol
"""
_LEDGER_SQL = "SELECT as_of, rule_id, n_members FROM universe_membership_build ORDER BY as_of"
_INACTIVE_PLACED_SQL = "SELECT count(*) FROM instruments WHERE symbol = ANY($1) AND NOT is_active"
_SPAN_END_SQL = """
SELECT symbol, bool_or(valid_to IS NULL) AS open_span, max(valid_to) AS span_end
  FROM ticker_event
 WHERE vendor = 'massive' AND retired_at IS NULL AND symbol = ANY($1)
 GROUP BY symbol
"""
# Exactly the split set the canonical 1d close was divided by: every current corporate_action row
# of the symbol (bar_derivation._SELECT_DAILY_SPLITS_SQL), no recorded_at horizon, kept when
# is_market_split accepts it (daily_rule.split_scale; migration 588 lineage view).
_SPLITS_SQL = """
SELECT symbol, effective_date, factor, inferred_by, detail ? 'rows_file' AS rows_file
  FROM corporate_action_current
 WHERE symbol = ANY($1)
 ORDER BY symbol, effective_date
"""
# Canonical is not current with the splits when any corporate_action row of the symbol (the base
# table: superseding and void rows count) was recorded after the symbol's latest 1d digest, or
# the symbol has actions and no 1d digest at all.
_STALE_SPLITS_SQL = """
SELECT ca.symbol, max(ca.recorded_at) AS latest_action, d.computed_at AS latest_digest
  FROM corporate_action ca
  LEFT JOIN (
        SELECT symbol, max(computed_at) AS computed_at
          FROM bar_content_digest WHERE timeframe = '1d' AND symbol = ANY($1)
         GROUP BY symbol
       ) d ON d.symbol = ca.symbol
 WHERE ca.symbol = ANY($1)
 GROUP BY ca.symbol, d.computed_at
HAVING d.computed_at IS NULL OR max(ca.recorded_at) > d.computed_at
 ORDER BY ca.symbol
"""
# The ask routes whose answers feed a raw series the daily rule selects (RAW_DAILY_SERIES): an
# Alpaca SIP ask writes `sip_rth`; an IEX ask writes `iex_rth`, which is never selected, so its
# empty answer is no evidence that a name did not trade.
_DAILY_ASK_ROUTES: tuple[tuple[str, str], ...] = (("alpaca", "SIP"),)
# The vendors that answer whole-market day files with no per-name ask (Massive's flat files): a
# day in the record of a whole load (`ohlcv_feed_load_current`, written on exit 0 only) is a loaded
# file, so a name absent from it did not trade. Raw rows alone say nothing: a load that stopped part
# way leaves them too. A policy vendor in neither list reads as unasked.
_DAILY_FILE_VENDORS: tuple[str, ...] = ("massive",)
# A month-end t after L has no list of its own, so nothing else says its bars have arrived, and the
# rule reads a candidate's bar on t and its last 60 bars by count: a session without its canonical
# bar either drops the name or moves its liquidity window, silently (todo 650: canonical 1d after
# the 2026-11-16 seam held only the active names). For every guarded candidate (an eligible type)
# and every session $2 of the month (after the previous month-end and after L; each earlier month
# was guarded when it was built) on which its span is live and canonical 1d holds no bar, this
# counts the sessions without an answer (unasked: the vendor the 1d policy names that day neither
# holds a raw bar of a selected series nor answered a complete ask, without partial bars, whose
# window covers the day; a file vendor answers by a day of its recorded load) and the sessions with a selected
# raw bar but no canonical bar (underived), and says whether an open 1d hold keeps the derivation
# off the name (a recorded decision, not a gap). A name the month's newest recorded load left
# unresolved (renamed, gone or in doubt: ohlcv_feed_load_current) is counted apart: its day file is
# no answer, and no hold excuses it. A candidate with an answered ask and no raw bar did
# not trade that day. Only names with a gap come back. canon reads market_data_ohlcv, not the
# tradeable view: a zero-volume or quarantined bar is derived, and the rule treats it as absent,
# as before L. Set joins: about 11,000 names by 20 sessions, and no source table is indexed by
# symbol over a day. A day is its UTC date, as in _BARS_SQL (Alpaca and Massive stamp midnight New
# York, the same UTC date).
# $1 symbols, $2 session days, $3 first day 00:00 UTC, $4 the day after the last 00:00 UTC,
# $5/$6 the daily rule's (vendor, kind) series zipped, $7/$8 _DAILY_ASK_ROUTES zipped,
# $9 _DAILY_FILE_VENDORS, $10 REASON_IDENTITY_DOUBT (that hold excuses nothing: _DOUBTED_SQL),
# $11 REASON_UNRESOLVED_LOAD (excuses only raw bars on days a recorded load left the name unresolved
# for its identity, never an unrecorded day or an unrecorded split), $12 REASON_SPLIT_DOUBT
# (excuses only raw bars on days a recorded load holds, from the hold's first affected day).
_CAPTURE_GAP_SQL = """
WITH g AS (SELECT DISTINCT unnest($1::text[]) AS symbol),
d AS (SELECT unnest($2::date[]) AS day),
series AS (SELECT * FROM unnest($5::text[], $6::text[]) AS s (vendor, kind)),
routes AS (SELECT * FROM unnest($7::text[], $8::text[]) AS r (vendor, route)),
canon AS (
    SELECT DISTINCT symbol, ("timestamp" AT TIME ZONE 'UTC')::date AS day
      FROM market_data_ohlcv
     WHERE timeframe = '1d' AND "timestamp" >= $3 AND "timestamp" < $4
),
live AS (
    SELECT DISTINCT g.symbol, d.day
      FROM g
      JOIN ticker_event te
        ON te.vendor = 'massive' AND te.symbol = g.symbol AND te.retired_at IS NULL
      JOIN d ON te.valid_from <= d.day AND (te.valid_to IS NULL OR d.day < te.valid_to)
),
gap AS (
    SELECT live.symbol, live.day, pol.vendor
      FROM live
      LEFT JOIN canon c ON c.symbol = live.symbol AND c.day = live.day
      LEFT JOIN LATERAL (
            SELECT p.primary_source AS vendor FROM bar_source_policy_current p
             WHERE p.timeframe = '1d' AND (p.symbol = live.symbol OR p.symbol IS NULL)
               AND p.valid_from <= live.day AND (p.valid_to IS NULL OR live.day < p.valid_to)
             ORDER BY p.symbol NULLS LAST LIMIT 1
           ) pol ON true
     WHERE c.symbol IS NULL
),
raw AS (
    SELECT DISTINCT r.symbol, r.vendor, (r."timestamp" AT TIME ZONE 'UTC')::date AS day
      FROM ohlcv_raw r
      JOIN series s ON s.vendor = r.vendor AND s.kind = r.kind
     WHERE r.timeframe = '1d' AND r."timestamp" >= $3 AND r."timestamp" < $4
),
file_day AS (
    SELECT f.vendor, d.day, f.unresolved
      FROM ohlcv_feed_load_current f
      JOIN d ON d.day = ANY(f.file_days)
     WHERE f.timeframe = '1d' AND f.vendor = ANY($9::text[])
),
asked AS (
    SELECT DISTINCT a.symbol, a.source AS vendor, d.day
      FROM ohlcv_ask_current a
      JOIN routes r ON r.vendor = a.source AND r.route = a.route
      JOIN d ON a.ask_start <= (d.day::timestamp AT TIME ZONE 'UTC')
            AND a.ask_end >= ((d.day + 1)::timestamp AT TIME ZONE 'UTC')
     WHERE a.timeframe = '1d' AND a.complete AND NOT a.has_partial
       AND a.ask_end >= $3 AND a.ask_start < $4
),
hold AS (
    SELECT symbol,
           bool_or(reason = $11) AS unresolved_hold,
           min(first_affected_date) FILTER (WHERE reason = $12) AS split_from,
           bool_or(reason = $12) AS split_hold,
           bool_or(reason NOT IN ($10, $11, $12)) AS other_hold
      FROM bar_hold_current
     WHERE timeframe = '1d'
     GROUP BY symbol
),
judged AS (
    SELECT gap.symbol,
           raw.symbol IS NOT NULL AS raw_bar,
           asked.symbol IS NOT NULL OR file_day.day IS NOT NULL AS answered,
           asked.symbol IS NULL AND coalesce(file_day.unresolved ? gap.symbol, false) AS unresolved,
           raw.symbol IS NOT NULL
               AND coalesce(starts_with(file_day.unresolved ->> gap.symbol, 'identity: '), false)
               AND coalesce(hold.unresolved_hold, false) AS unresolved_cover,
           raw.symbol IS NOT NULL AND file_day.day IS NOT NULL
               AND coalesce(gap.day >= hold.split_from, false) AS split_cover
      FROM gap
      LEFT JOIN hold ON hold.symbol = gap.symbol
      LEFT JOIN raw ON raw.symbol = gap.symbol AND raw.vendor = gap.vendor AND raw.day = gap.day
      LEFT JOIN asked
        ON asked.symbol = gap.symbol AND asked.vendor = gap.vendor AND asked.day = gap.day
      LEFT JOIN file_day ON file_day.vendor = gap.vendor AND file_day.day = gap.day
),
named AS (
    SELECT symbol,
           count(*) FILTER (WHERE NOT raw_bar AND NOT answered AND NOT unresolved) AS unasked_days,
           count(*) FILTER (WHERE raw_bar) AS underived_days,
           count(*) FILTER (WHERE NOT raw_bar AND unresolved) AS unresolved_days,
           bool_or(raw_bar AND NOT unresolved_cover AND NOT split_cover) AS uncovered,
           bool_or(unresolved_cover) AS unresolved_cover,
           bool_or(split_cover) AS split_cover
      FROM judged
     GROUP BY symbol
    HAVING bool_or(raw_bar OR unresolved OR NOT answered)
)
SELECT symbol, unasked_days, underived_days,
       coalesce(other_hold, false)
           OR (NOT uncovered AND coalesce(unresolved_hold OR split_hold, false)) AS held,
       unresolved_days,
       unresolved_cover AND NOT uncovered AND NOT coalesce(other_hold, false) AS excused_unresolved,
       split_cover AND NOT uncovered AND NOT coalesce(other_hold, false) AS excused_split
  FROM named
  LEFT JOIN hold USING (symbol)
 ORDER BY symbol
"""
# Candidates whose ticker may be another security's. Asked apart from the gaps: a name whose bars were
# all derived before the doubt has no gap, and those bars are the ones in doubt.
_DOUBTED_SQL = """
SELECT DISTINCT symbol FROM bar_hold_current
 WHERE timeframe = '1d' AND symbol = ANY($1) AND reason = $2
 ORDER BY symbol
"""
_MEMBERS_AT_SQL = "SELECT symbol, tier_5m FROM universe_membership WHERE as_of = $1"
# Every page of the month-end's two snapshot lists (`<date>@active` and `<date>@inactive`).
_SNAPSHOT_PAGES_SQL = """
SELECT request_key, page, http_status, body->>'status' AS status, body->>'next_url' AS next_url
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'pit_snapshots' AND as_of = $1
 ORDER BY request_key, page
"""
# The type of each security, resolved once from every list it appears on (todo 648). A symbol the
# table does not hold is untyped, never guessed.
_SECURITY_TYPES_SQL = "SELECT symbol, security_type FROM security_type WHERE rule_id = $1"
# The symbols the list at L places (a row of the list whose ticker a live span puts on that symbol on
# L), whatever the row's type: the closed list's candidates (amendment 2026-11-18, item 1).
PLACED_AT_L_SQL = """
SELECT DISTINCT te.symbol
  FROM reference_raw_current r
 CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.body->'results') = 'array' THEN r.body->'results' ELSE '[]'::jsonb END
      ) AS x
  JOIN ticker_event te
    ON te.vendor = 'massive' AND te.ticker = x->>'ticker' AND te.retired_at IS NULL
   AND te.valid_from <= r.as_of AND (te.valid_to IS NULL OR r.as_of < te.valid_to)
 WHERE r.vendor = 'massive' AND r.endpoint = 'pit_snapshots' AND r.as_of = $1
   AND r.http_status = 200
"""
_BARS_SQL = """
SELECT b.symbol, (b."timestamp" AT TIME ZONE 'UTC')::date AS day, b.close, b.volume
  FROM market_data_ohlcv_tradeable b
 WHERE b.timeframe = '1d' AND b.symbol = ANY($1) AND b."timestamp" < $2
   AND EXISTS (
        SELECT 1 FROM ticker_event te
         WHERE te.vendor = 'massive' AND te.symbol = b.symbol AND te.retired_at IS NULL
           AND te.valid_from <= (b."timestamp" AT TIME ZONE 'UTC')::date
           AND (te.valid_to IS NULL
                OR (b."timestamp" AT TIME ZONE 'UTC')::date < te.valid_to))
 ORDER BY b.symbol, b."timestamp"
"""


def month_ends_through(through: date) -> list[date]:
    """Every NYSE month-end from the archive start up to and including `through`."""
    month_end = (through.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    sessions = nyse_sessions(ARCHIVE_START, month_end)
    return [day for day in month_end_sessions(sessions) if day <= through]


_GAP_SAMPLE = 10  # names a refusal lists per class; the counts carry the rest


class CaptureGap(NamedTuple):
    """One guarded candidate's sessions without a canonical bar, by class (_CAPTURE_GAP_SQL)."""

    symbol: str
    unasked_days: int
    underived_days: int
    held: bool
    unresolved_days: int = 0
    excused_unresolved: bool = False
    excused_split: bool = False


MAX_EXCUSED_KEY = "threshold.universe_membership.max_excused_unresolved"
MAX_SPLIT_EXCUSED_KEY = "threshold.universe_membership.max_excused_split_doubt"
# (limit key, CaptureGap field, warning event, what the names were excused for, what to do past it)
_EXCUSALS = (
    (
        MAX_EXCUSED_KEY,
        lambda g: g.excused_unresolved,
        "unresolved_excused",
        "an unresolved load",
        "rule their identities and load the month again",
    ),
    (
        MAX_SPLIT_EXCUSED_KEY,
        lambda g: g.excused_split,
        "split_doubt_excused",
        "a split doubt",
        "record their splits and derive them",
    ),
)


def excused_problem(
    as_of: date, excused: Sequence[str], limit: int, key: str, cause: str, remedy: str
) -> str | None:
    """Why month-end `as_of` excuses too many names to be built, or None. An excused name enters on
    bars up to its last vouched day, so past a few names the month is a stale universe."""
    if len(excused) <= limit:
        return None
    return (
        f"month-end {as_of}: {len(excused)} candidate(s) excused for {cause}, over "
        f"{key}={limit}, e.g. {', '.join(excused[:_GAP_SAMPLE])}: {remedy}"
    )


def capture_gap_problem(as_of: date, gaps: Sequence[Sequence[Any]]) -> str | None:
    """Why month-end `as_of` (after L) cannot be built yet, or None when every guarded candidate has
    its answer on every guarded session. `gaps` holds the CaptureGap fields of the candidates with
    a gap (_CAPTURE_GAP_SQL). A held name is kept off canonical by a
    recorded hold, so its raw bars are no gap; an unasked or underived session would drop the name
    or move its liquidity window without evidence."""
    found = [CaptureGap(*row) for row in gaps]
    unasked = [gap.symbol for gap in found if gap.unasked_days]
    underived = [gap.symbol for gap in found if gap.underived_days and not gap.held]
    unresolved = [gap.symbol for gap in found if gap.unresolved_days]
    if not unasked and not underived and not unresolved:
        return None
    parts = []
    if unresolved:
        parts.append(
            f"{len(unresolved)} candidate(s) had no resolved identity when their month was loaded "
            f"(rule each, then load the month again), e.g. {', '.join(unresolved[:_GAP_SAMPLE])}"
        )
    if unasked:
        parts.append(
            f"{len(unasked)} candidate(s) have a session with no answer (no canonical bar, no raw "
            f"bar, no complete ask or recorded load of the policy vendor), e.g. {', '.join(unasked[:_GAP_SAMPLE])}"
        )
    if underived:
        parts.append(
            f"{len(underived)} candidate(s) have a session with a raw 1d bar and no canonical bar "
            f"(run the daily derivation), e.g. {', '.join(underived[:_GAP_SAMPLE])}"
        )
    return (
        f"month-end {as_of} is not captured for every closed-list candidate: "
        + "; ".join(parts)
        + ". A session without its bar drops the name or moves its liquidity window for good"
    )


def snapshot_problem(as_of: date, pages: Sequence[Mapping[str, Any]]) -> str | None:
    """Why the month-end's snapshot capture is not a complete answer, or None when it is.

    Both lists (`<date>@active` and `<date>@inactive`) must be present; each list's pages must
    be exactly 1..n, every page HTTP 200 with body status OK, every page but the last pointing to
    a next page, and the last page's next_url empty. A truncated or one-sided capture would turn
    missing names into non-members silently."""
    by_key: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for page in pages:
        by_key[page["request_key"]].append(page)
    for suffix in ("active", "inactive"):
        key = f"{as_of.isoformat()}@{suffix}"
        got = sorted(by_key.get(key, []), key=lambda p: p["page"])
        if not got:
            return f"{key} is not captured"
        if [p["page"] for p in got] != list(range(1, len(got) + 1)):
            return f"{key} pages {[p['page'] for p in got]} are not 1..{len(got)}"
        for p in got:
            if p["http_status"] != 200 or p["status"] != "OK":
                return f"{key} page {p['page']} is http {p['http_status']} status {p['status']!r}"
        if any(not p["next_url"] for p in got[:-1]):
            return f"{key} has a page before the last with no next_url"
        if got[-1]["next_url"]:
            return f"{key} last page {got[-1]['page']} still has a next_url (truncated capture)"
    return None


def _number(value: Any) -> float:
    """A bar value as float; NULL is NaN (not a member, never filled)."""
    return math.nan if value is None else float(value)


def histories_from_records(
    records: Sequence[Any], splits: Mapping[str, Sequence[SplitFactor]] | None = None
) -> dict[str, SecurityHistoryRecord]:
    """Group (symbol, day, close, volume) records, ordered by symbol and day, into histories.
    A NULL close or volume becomes NaN; `splits` are the symbol's market splits."""
    grouped: dict[str, list[tuple[date, float, float]]] = defaultdict(list)
    for symbol, day, close, volume in records:
        grouped[symbol].append((day, _number(close), _number(volume)))
    out: dict[str, SecurityHistoryRecord] = {}
    for symbol, bars in grouped.items():
        out[symbol] = SecurityHistoryRecord(
            symbol=symbol,
            days=np.array([b[0] for b in bars], dtype="datetime64[D]"),
            close=np.array([b[1] for b in bars], dtype=np.float64),
            volume=np.array([b[2] for b in bars], dtype=np.float64),
            splits=tuple((splits or {}).get(symbol, ())),
        )
    return out


class UniverseMembershipWriter(BaseBatch):
    """Appends the month-ends not yet in the ledger, under the preregistered rule."""

    job_name = _JOB
    compute_version = RULE_ID

    def __init__(
        self,
        db_dsn: str,
        through: date,
        apply: bool = False,
        out_dir: Path | None = None,
    ) -> None:
        super().__init__(db_dsn)
        self._through = through
        self._apply = apply
        self._out_dir = out_dir or _OUT_ROOT / through.isoformat()

    async def execute(self, pool: asyncpg.Pool) -> None:
        async with pool.acquire() as conn:
            tx = conn.transaction()
            await tx.start()
            try:
                if not await conn.fetchval("SELECT pg_try_advisory_xact_lock($1)", _LOCK_KEY):
                    self.completion_status = "lock_held"
                    await tx.rollback()
                    return
                written = await self._build_and_write(conn)
            except BaseException:
                await tx.rollback()
                raise
            if self._apply and written:
                await tx.commit()
            else:
                await tx.rollback()
            if not written:
                self.completion_status = "up_to_date"

    async def _build_and_write(self, conn: asyncpg.Connection) -> bool:
        ledger = await conn.fetch(_LEDGER_SQL)
        problem = ledger_rule_problem((r["as_of"], r["rule_id"]) for r in ledger)
        if problem:
            raise RuntimeError(problem)
        built = [r["as_of"] for r in ledger]
        had_members = any(r["n_members"] > 0 for r in ledger)
        month_ends = month_ends_through(self._through)
        if built and built[-1] not in month_ends:
            raise RuntimeError(
                f"last built month {built[-1]} is not a month-end through {self._through}"
            )
        todo = [m for m in month_ends if not built or m > built[-1]]
        if not todo:
            self.logger.info("universe_membership.up_to_date", through=str(self._through))
            return False

        after_l = [m for m in todo if m > LAST_LIST_DATE]
        types = await self._types(conn, todo)
        if after_l:  # a closed-list month reads the candidate set at L: it must be the pinned one
            problem = closed_list_candidates_problem(types[after_l[0]])
            if problem:
                raise RuntimeError(f"{problem}; nothing written")
        previous = built[-1] if built else None
        for month_end in todo:
            if month_end in after_l:
                await self._check_capture(conn, types[month_end], previous, month_end)
            previous = month_end
        seed = {
            r["symbol"]: r["tier_5m"]
            for r in (await conn.fetch(_MEMBERS_AT_SQL, built[-1]) if built else [])
        }
        symbols = [r["symbol"] for r in await conn.fetch(_PLACED_SYMBOLS_SQL)]
        if not await conn.fetchval(_INACTIVE_PLACED_SQL, symbols):
            raise RuntimeError(
                "no placed symbol is inactive: a survivor-only build is the survivorship this "
                "universe exists to remove (stage 2 gates 3 and 4 are not done); nothing written"
            )
        stop = datetime.combine(self._through + timedelta(days=1), time.min, tzinfo=UTC)

        rows: list[MembershipRecord] = []
        vanished: list[tuple[str, date, date, str]] = []
        stale: list[str] = []
        for lo in range(0, len(symbols), _SYMBOL_CHUNK):
            chunk = symbols[lo : lo + _SYMBOL_CHUNK]
            stale += [
                f"{r['symbol']} (split recorded {r['latest_action']}, 1d digest {r['latest_digest']})"
                for r in await conn.fetch(_STALE_SPLITS_SQL, chunk)
            ]
            splits = await self._splits(conn, chunk)
            histories = histories_from_records(await conn.fetch(_BARS_SQL, chunk, stop), splits)
            ends = {r["symbol"]: r for r in await conn.fetch(_SPAN_END_SQL, chunk)}
            for symbol, history in histories.items():
                member_rows = memberships_for_security(
                    history,
                    todo,
                    {m: types[m].get(symbol) for m in todo},
                    was_member=symbol in seed,
                    was_tier=seed.get(symbol, False),
                    rule=RULE,
                )
                rows += member_rows
                if member_rows:
                    gone = self._vanished(history, member_rows[-1].as_of, ends.get(symbol))
                    if gone:
                        vanished.append(gone)
        self._write_report(vanished)
        if stale:
            raise RuntimeError(
                f"canonical 1d is not current with the splits for {len(stale)} symbol(s); "
                f"re-derive them first: {'; '.join(stale[:20])}"
                f"{' ...' if len(stale) > 20 else ''}; nothing written"
            )

        counts = Counter(row.as_of for row in rows)
        # Early month-ends have under 60 sessions of history and are legitimately empty; once a
        # month has members, an empty month (or no member at all in the run) is a failed build.
        first = next((m for m in todo if counts[m]), None)
        empty = [
            m for m in todo if counts[m] == 0 and (had_members or (first is not None and m > first))
        ]
        if (first is None and not had_members) or empty:
            raise RuntimeError(
                f"no member at month-end(s) {[str(m) for m in (empty or todo)]}; nothing written"
            )
        await conn.executemany(
            "INSERT INTO universe_membership_build (as_of, rule_id, n_members) VALUES ($1, $2, $3)",
            [(m, rule_id_for(m), counts[m]) for m in todo],
        )
        await conn.copy_records_to_table(
            "universe_membership",
            columns=[
                "as_of",
                "symbol",
                "security_type",
                "median_dollar_volume",
                "close",
                "sessions",
                "entered",
                "tier_5m",
            ],
            records=[
                (
                    r.as_of,
                    r.symbol,
                    r.security_type,
                    r.median_dollar_volume,
                    r.close,
                    r.sessions,
                    r.entered,
                    r.tier_5m,
                )
                for r in rows
            ],
        )
        tier_counts = Counter(row.as_of for row in rows if row.tier_5m)
        by_year: Counter[int] = Counter()
        tier_by_year: Counter[int] = Counter()
        for m in todo:
            by_year[m.year] = max(by_year[m.year], counts[m])
            tier_by_year[m.year] = max(tier_by_year[m.year], tier_counts[m])
        self.logger.info(
            "universe_membership.built",
            months=len(todo),
            rows=len(rows),
            first=str(todo[0]),
            last=str(todo[-1]),
            apply=self._apply,
            max_members_by_year=dict(sorted(by_year.items())),
            max_tier_5m_by_year=dict(sorted(tier_by_year.items())),
            vanished_without_final_bar=len(vanished),
        )
        return True

    @staticmethod
    async def _splits(
        conn: asyncpg.Connection, symbols: Sequence[str]
    ) -> dict[str, list[SplitFactor]]:
        """Each symbol's market splits, the set canonical 1d was divided by (daily_rule.split_scale
        over bar_derivation._SELECT_DAILY_SPLITS_SQL; the migration 588 lineage view)."""
        out: dict[str, list[SplitFactor]] = defaultdict(list)
        for r in await conn.fetch(_SPLITS_SQL, list(symbols)):
            if is_market_split(r["inferred_by"], operator_rows_file=r["rows_file"]):
                out[r["symbol"]].append(SplitFactor(r["effective_date"], r["factor"]))
        return dict(out)

    def _vanished(
        self, history: SecurityHistoryRecord, last_member: date, span: Mapping[str, Any] | None
    ) -> tuple[str, date, date, str] | None:
        """(symbol, last member month-end, last bar, expected end) for a member whose bars stop
        well before its placed span does (before `--through` for an open span); else None."""
        if span is None:
            return None
        last_bar = history.days[-1].astype("datetime64[D]").item()
        expected = (
            self._through
            if span["open_span"] or span["span_end"] is None
            else span["span_end"] - timedelta(days=1)
        )
        if (expected - last_bar).days > _VANISH_GRACE_DAYS:
            return (history.symbol, last_member, last_bar, expected.isoformat())
        return None

    def _write_report(self, vanished: Sequence[tuple[str, date, date, str]]) -> None:
        """Names that were members and vanished without a final bar (preregistration failure
        mode), written on every run, rehearsal included."""
        self._out_dir.mkdir(parents=True, exist_ok=True)
        with (self._out_dir / "vanished_without_final_bar.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["symbol", "last_member_as_of", "last_bar", "expected_end"])
            writer.writerows(sorted(vanished))

    async def _check_capture(
        self,
        conn: asyncpg.Connection,
        types: Mapping[str, str],
        previous: date | None,
        month_end: date,
    ) -> None:
        """Refuse a month-end after L whose sessions since the previous month-end (and L) leave a
        guarded candidate without its answer (_CAPTURE_GAP_SQL, capture_gap_problem)."""
        # From the previous month-end on, so the first month after L also guards (its month-end, L]:
        # those sessions are inside its 60-bar window too.
        after = previous or LAST_LIST_DATE
        days = list(nyse_sessions(after + timedelta(days=1), month_end))
        guarded = sorted(s for s, kind in types.items() if kind in RULE.eligible_types)
        first = datetime.combine(days[0], time.min, tzinfo=UTC)
        stop = datetime.combine(days[-1] + timedelta(days=1), time.min, tzinfo=UTC)
        series_vendors, series_kinds = zip(*RAW_DAILY_SERIES, strict=True)
        ask_vendors, ask_routes = zip(*_DAILY_ASK_ROUTES, strict=True)
        gaps = await conn.fetch(
            _CAPTURE_GAP_SQL,
            guarded,
            days,
            first,
            stop,
            list(series_vendors),
            list(series_kinds),
            list(ask_vendors),
            list(ask_routes),
            list(_DAILY_FILE_VENDORS),
            REASON_IDENTITY_DOUBT,
            REASON_UNRESOLVED_LOAD,
            REASON_SPLIT_DOUBT,
        )
        doubted = [
            r["symbol"] for r in await conn.fetch(_DOUBTED_SQL, guarded, REASON_IDENTITY_DOUBT)
        ]
        held = [
            gap.symbol for gap in (CaptureGap(*r) for r in gaps) if gap.underived_days and gap.held
        ]
        if held:  # disclosed, not refused: a hold is a recorded decision to keep canonical off
            self.logger.info("universe_membership.held_candidates", as_of=str(month_end), held=held)
        for key, is_excused, event, cause, remedy in _EXCUSALS:
            excused = [g.symbol for g in (CaptureGap(*r) for r in gaps) if is_excused(g)]
            if not excused:
                continue
            # never silent: these names enter the build on bars up to their last vouched day
            self.logger.warning(
                f"universe_membership.{event}",
                as_of=str(month_end),
                count=len(excused),
                names=excused,
            )
            apr = await load_apr_dict_async(conn, [key])
            if key not in apr:
                raise RuntimeError(f"{key} missing from config_state")
            if problem := excused_problem(month_end, excused, int(apr[key]), key, cause, remedy):
                raise RuntimeError(f"{problem}; nothing written")
        if doubted:
            raise RuntimeError(
                f"month-end {month_end}: {len(doubted)} candidate(s) are held for identity doubt, "
                f"e.g. {', '.join(doubted[:_GAP_SAMPLE])}: rule each, release its hold and load the "
                "month again; nothing written"
            )
        if problem := capture_gap_problem(month_end, gaps):
            raise RuntimeError(f"{problem}; nothing written")

    @staticmethod
    async def _types(
        conn: asyncpg.Connection, month_ends: Sequence[date]
    ) -> dict[date, dict[str, str]]:
        """Type by symbol for each month-end, after checking that each list deciding a month-end
        (its own, or the list at L after L) was captured completely. Up to L the map is the whole
        `security_type` table (a name need not be on that month's list); after L it is the closed
        list's candidates, the typed securities the list at L places. An incomplete list or an empty
        table raises."""
        for list_date in sorted({type_list_date(as_of) for as_of in month_ends}):
            problem = snapshot_problem(list_date, await conn.fetch(_SNAPSHOT_PAGES_SQL, list_date))
            if problem:
                raise RuntimeError(f"pit_snapshots for list {list_date}: {problem}")
        found = await security_types(conn)
        closed = (
            await candidates_at_l(conn, found)
            if any(m > LAST_LIST_DATE for m in month_ends)
            else {}
        )
        return {as_of: (closed if as_of > LAST_LIST_DATE else found) for as_of in month_ends}


async def security_types(conn: asyncpg.Connection) -> dict[str, str]:
    """The resolved type of every typed security under the current type rule; empty is an error,
    because every placed name would read as untyped and the build would be near empty."""
    found = {
        row["symbol"]: row["security_type"]
        for row in await conn.fetch(_SECURITY_TYPES_SQL, TYPE_RULE_ID)
    }
    if not found:
        raise RuntimeError(
            f"security_type holds no row for rule {TYPE_RULE_ID}: run services.security_type_writer "
            "--apply first"
        )
    return found


async def candidates_at_l(
    conn: asyncpg.Connection, found: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The closed list's candidates (symbol -> type): the typed securities the list at L places."""
    found = await security_types(conn) if found is None else found
    placed = {row["symbol"] for row in await conn.fetch(PLACED_AT_L_SQL, LAST_LIST_DATE)}
    return {symbol: kind for symbol, kind in found.items() if symbol in placed}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build universe_membership month-ends")
    parser.add_argument("--through", required=True, help="last month-end to build (YYYY-MM-DD)")
    parser.add_argument(
        "--apply", action="store_true", help="write (default: rolled-back rehearsal)"
    )
    args = parser.parse_args()
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    db_dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    asyncio.run(
        UniverseMembershipWriter(
            db_dsn,
            date.fromisoformat(args.through),
            args.apply,
        ).run()
    )


if __name__ == "__main__":
    main()
