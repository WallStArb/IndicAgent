"""BarHold: the one definition of a held name (phase 185 plan 51, todo 515; migration 461).

A name is held for a timeframe while ``bar_hold_current`` has a row for it: its canonical bars
stay as they are until a decision releases it. Five reasons:

- ``unclassified_rescale``: a vendor rescale of the name's history whose factor is no recognised
  split ratio (src/intelligence/bars/corporate_actions.recognised_split_ratio), for example CTVA's
  39/7 after the Vylor spin-off. Such a rescale is never written to corporate_action; applying the
  vendor's rewrite would record a spin-off as a split.
- ``slot_coverage_gap`` (migration 552, todo 565 part a): a 5m name whose worst-year slot_coverage
  share sits below the threshold because Alpaca SIP has no bar for a slot in which no trade
  printed, so the verdict measures the name's thin trading, not a data gap. The failing share,
  its threshold and the verdict's evaluated_at are the detail; no factor.
- ``identity_doubt`` (migration 703, todo 650): a name whose open Massive ticker may now belong
  to another security (scripts/ops/bars/ops_massive_identity_check.py), so raw rows already loaded
  under it may be that security's. Held on 1d and 5m: the daily stage derives nothing for the name and
  the grid stage derives no 15m or 1h (the raw to canonical 5m selection reads no hold yet, todo
  650). The month-end guard refuses on the 1d hold, where any other reason
  excuses an underived bar. The check's reason is the detail; no factor.

- ``unresolved_load`` (migration 706, todo 650; 1d only): a recorded Massive load left the name's
  identity unresolved, so the daily stage does not derive its sessions after the archive end. The
  daily stage records it and releases it once a later load vouches for the sessions; the month-end
  guard excuses only the days such a load covers, and counts the names. No factor.
- ``split_doubt`` (migration 711, todo 650): on 1d, the splits list and the recorded split rows
  disagree about a name with sessions after the archive end, so the daily stage derives nothing for
  it. The daily stage records it and releases it once the doubt is gone; the month-end guard treats
  it as any other hold and lists the name. No factor. On 5m (the split-holds stage): a listed split
  has no row, so selection writes no intraday canonical for the name and the grid derives nothing;
  released only by hand (scripts/ops/bars/ops_split_hold.py).

One writer: ``record_hold`` and ``release_hold`` here, under bar_derivation_writer. Callers are
the fetcher's in-process overlap judge, scripts/ops/bars/ops_split_detect.py (both through
its act_on_detections and its by-hand flags) and the Massive loader (``hold_identity_doubts``). ``bar_hold`` is append-only (UPDATE, DELETE and
TRUNCATE raise); a release is a new row whose ``releases`` names the hold.

Readers of ``held``: the daily stage (services/bar_derivation.py skips a held name, scoped or
not, so no rewrite is applied), the overlap judge (``record_hold`` is idempotent per symbol and
factor, so the same rescale is not held twice) and D7 (services/bar_reconciliation_audit.py
reports every hold and names it beside a failing freshness_1d).
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from uuid import uuid4

REASON_UNCLASSIFIED_RESCALE = "unclassified_rescale"
REASON_SLOT_COVERAGE_GAP = "slot_coverage_gap"
REASON_IDENTITY_DOUBT = "identity_doubt"
REASON_UNRESOLVED_LOAD = "unresolved_load"
REASON_SPLIT_DOUBT = "split_doubt"
_REASON_RELEASE = "release"
_HOLD_REASONS = frozenset(
    {
        REASON_UNCLASSIFIED_RESCALE,
        REASON_SLOT_COVERAGE_GAP,
        REASON_IDENTITY_DOUBT,
        REASON_UNRESOLVED_LOAD,
        REASON_SPLIT_DOUBT,
    }
)
_WRITER_ROLE_SQL = "SET LOCAL ROLE bar_derivation_writer"

_COLUMNS = (
    "hold_id::text AS hold_id, symbol, timeframe, reason, factor, first_affected_date, "
    "last_affected_date, action_id::text AS action_id, detail, recorded_by, recorded_at"
)

_SELECT_HELD_SQL = f"""
SELECT {_COLUMNS}
FROM bar_hold_current
WHERE timeframe = $1
ORDER BY symbol, recorded_at
"""

_SELECT_OPEN_FACTORS_SQL = """
SELECT factor FROM bar_hold_current
WHERE symbol = $1 AND timeframe = $2 AND reason = $3
"""

_SELECT_OPEN_SPLIT_SQL = """
SELECT hold_id::text FROM bar_hold_current
WHERE symbol = %s AND timeframe = '5m' AND reason = %s
"""

_SELECT_OPEN_HOLD_SQL = f"""
SELECT {_COLUMNS}
FROM bar_hold_current
WHERE hold_id = $1::uuid
"""

# The first day no longer the name's, from the spans ticker_entity_map_writer --end-span ended after
# the hold was recorded; NULL when none.
_SPAN_ENDED_SQL = """
SELECT min(valid_to) FROM ticker_event_current
 WHERE symbol = $1 AND vendor = 'massive' AND valid_to IS NOT NULL
   AND evidence ? 'span_close' AND recorded_at > $2
"""

# Raw rows from that day that the policy in force would select once the hold is off: the row
# naming the symbol, else the timeframe default, on its primary or fallback vendor. Every vendor
# counts, each being asked by ticker, so Alpaca's rows may be the other security's too. A row is
# the name's own only when a current span of the name covers its date and it was served after that
# span was recorded (a later ticker of the name, loaded or asked under it).
_SELECTABLE_RAW_SQL = """
SELECT count(*)::int AS bars, min(r.day) AS first, max(r.day) AS last,
       string_agg(DISTINCT r.vendor, ', ' ORDER BY r.vendor) AS vendors
  FROM (SELECT ("timestamp" AT TIME ZONE 'UTC')::date AS day, vendor, served_at FROM ohlcv_raw
         WHERE symbol = $1 AND timeframe = $2
           AND "timestamp" >= ($3::date::timestamp AT TIME ZONE 'UTC')) r
  JOIN LATERAL (
           SELECT primary_source, fallback_source FROM bar_source_policy_current p
            WHERE p.timeframe = $2 AND (p.symbol = $1 OR p.symbol IS NULL)
              AND p.valid_from <= r.day AND (p.valid_to IS NULL OR r.day < p.valid_to)
            ORDER BY p.symbol NULLS LAST
            LIMIT 1) policy ON r.vendor IN (policy.primary_source, policy.fallback_source)
 WHERE NOT EXISTS (
           SELECT 1 FROM ticker_event_current s
            WHERE s.symbol = $1 AND s.vendor = 'massive'
              AND s.valid_from <= r.day AND (s.valid_to IS NULL OR r.day < s.valid_to)
              AND r.served_at > s.recorded_at)
"""

_INSERT_SQL = """
INSERT INTO bar_hold
    (hold_id, symbol, timeframe, reason, factor, first_affected_date, last_affected_date,
     action_id, detail, recorded_by, releases)
VALUES ($1::uuid, $2, $3, $4, $5, $6, $7, $8::uuid, $9::text::jsonb, $10, $11::uuid)
"""
_INSERT_PYFORMAT_SQL = re.sub(r"\$\d+", "%s", _INSERT_SQL)  # parameters in the same order

# Each route's current raw TRADES value against the canonical bar of the same date, over the
# affected dates ($2 NULL: from the first canonical bar). The rescale a vendor applied reads as
# canonical/latest; first and last date are where it differs from 1 by more than $4. Canonical
# is the tradeable view (compute and measurement never read the raw table).
_VENDOR_RATIOS_SQL = """
WITH canon AS (
    SELECT ("timestamp" AT TIME ZONE 'UTC')::date AS bar_date, close
    FROM market_data_ohlcv_tradeable
    WHERE symbol = $1 AND timeframe = '1d'
      AND ($2::date IS NULL OR "timestamp" >= ($2::date)::timestamp AT TIME ZONE 'UTC')
      AND "timestamp" < ($3::date + 1)::timestamp AT TIME ZONE 'UTC'
), latest AS (
    -- The current raw value per date (last-wins by serve time, D-191-N; plan 191-10). SMART is
    -- IBKR smart_trades a SMART request served (a legacy import row is no route evidence).
    SELECT q.route, (r."timestamp" AT TIME ZONE 'UTC')::date AS bar_date, r.close
    FROM ohlcv_raw r
    JOIN ohlcv_request q ON q.request_id = r.request_id
    WHERE r.symbol = $1 AND r.timeframe = '1d'
      AND r.vendor = 'ibkr' AND r.kind = 'smart_trades'
      AND q.route = 'SMART' AND q.what_to_show = 'TRADES'
      AND q.caller NOT LIKE 'test-%'
      AND ($2::date IS NULL OR r."timestamp" >= ($2::date)::timestamp AT TIME ZONE 'UTC')
      AND r."timestamp" < ($3::date + 1)::timestamp AT TIME ZONE 'UTC'
)
SELECT l.route,
       count(*) AS n_dates,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY c.close / l.close) AS median_ratio,
       min(l.bar_date) FILTER (WHERE abs(c.close / l.close - 1) > $4) AS first_date,
       max(l.bar_date) FILTER (WHERE abs(c.close / l.close - 1) > $4) AS last_date
FROM latest l
JOIN canon c ON c.bar_date = l.bar_date
WHERE l.close > 0
GROUP BY l.route
ORDER BY l.route
"""


@dataclass(frozen=True)
class Hold:
    """One open hold (a bar_hold_current row)."""

    hold_id: str
    symbol: str
    timeframe: str
    reason: str
    factor: float | None
    first_affected_date: date | None
    last_affected_date: date | None
    action_id: str | None
    detail: dict[str, Any] = field(compare=False)
    recorded_by: str
    recorded_at: datetime

    @classmethod
    def from_record(cls, row: Any) -> Hold:
        detail = row["detail"]
        if isinstance(detail, str):  # a bare connection without the jsonb codec
            detail = json.loads(detail)
        return cls(
            hold_id=str(row["hold_id"]),
            symbol=row["symbol"],
            timeframe=row["timeframe"],
            reason=row["reason"],
            factor=None if row["factor"] is None else float(row["factor"]),
            first_affected_date=row["first_affected_date"],
            last_affected_date=row["last_affected_date"],
            action_id=row["action_id"],
            detail=dict(detail or {}),
            recorded_by=row["recorded_by"],
            recorded_at=row["recorded_at"],
        )

    def cause(self) -> str:
        """One line for logs and reports: reason, factor, affected span, since when."""
        parts = [self.reason]
        if self.factor is not None:
            parts.append(f"factor {self.factor:.4f}")
        if self.first_affected_date and self.last_affected_date:
            parts.append(f"over {self.first_affected_date}..{self.last_affected_date}")
        return f"{' '.join(parts)}, held since {self.recorded_at.date()}"


async def held(conn: Any, timeframe: str) -> dict[str, tuple[Hold, ...]]:
    """Every held name of `timeframe` with its open holds, oldest first."""
    out: dict[str, list[Hold]] = {}
    for row in await conn.fetch(_SELECT_HELD_SQL, timeframe):
        hold = Hold.from_record(row)
        out.setdefault(hold.symbol, []).append(hold)
    return {symbol: tuple(holds) for symbol, holds in out.items()}


async def record_hold(
    conn: Any,
    *,
    symbol: str,
    timeframe: str,
    reason: str,
    detail: dict[str, Any],
    recorded_by: str,
    factor: float | None = None,
    first_affected_date: date | None = None,
    last_affected_date: date | None = None,
    rel_tol: float = 0.0,
    action_id: str | None = None,
) -> str | None:
    """Hold `symbol` for `reason`; the new hold_id, or None when an open hold of the same
    symbol, timeframe and reason already exists (an exact match for a reason without a factor,
    a rescale within `rel_tol` otherwise: the same rescale seen again is not a new event).
    One transaction under bar_derivation_writer (a savepoint when the caller already holds
    one). `unclassified_rescale` needs a positive factor and its affected span (migration
    461's ck_bar_hold_rescale); `slot_coverage_gap` carries its evidence in `detail`."""
    if reason not in _HOLD_REASONS:
        raise ValueError(f"unknown hold reason {reason!r}")
    if factor is not None and not factor > 0:
        raise ValueError(f"{symbol}: a hold factor must be positive, got {factor!r}")
    if reason == REASON_UNCLASSIFIED_RESCALE and (
        factor is None
        or first_affected_date is None
        or last_affected_date is None
        or first_affected_date > last_affected_date
    ):
        raise ValueError(
            f"{symbol}: an {REASON_UNCLASSIFIED_RESCALE} hold needs a positive factor and a "
            "first/last affected span"
        )
    async with conn.transaction():
        await conn.execute(_WRITER_ROLE_SQL)
        existing = await conn.fetch(_SELECT_OPEN_FACTORS_SQL, symbol, timeframe, reason)
        if factor is None:
            if existing:
                return None
        elif any(
            r["factor"] is not None and abs(float(r["factor"]) / factor - 1.0) <= rel_tol
            for r in existing
        ):
            return None
        hold_id = str(uuid4())
        await conn.execute(
            _INSERT_SQL,
            hold_id,
            symbol,
            timeframe,
            reason,
            None if factor is None else float(factor),
            first_affected_date,
            last_affected_date,
            action_id,
            json.dumps(detail, sort_keys=True, default=str),
            recorded_by,
            None,
        )
    return hold_id


async def hold_identity_doubts(
    conn: Any, doubts: Mapping[str, str], recorded_by: str
) -> tuple[list[str], list[str]]:
    """Hold each doubted name ({symbol: doubt}) on 1d and 5m; returns the names newly held and the
    names still held that are doubted no more. Those are never released here: a release is a
    ruling."""
    new: set[str] = set()
    held_for_doubt: set[str] = set()
    for timeframe in ("1d", "5m"):
        for symbol, doubt in sorted(doubts.items()):
            if await record_hold(
                conn,
                symbol=symbol,
                timeframe=timeframe,
                reason=REASON_IDENTITY_DOUBT,
                detail={"doubt": doubt},
                recorded_by=recorded_by,
            ):
                new.add(symbol)
        held_for_doubt |= identity_doubted(await held(conn, timeframe))
    return sorted(new), sorted(held_for_doubt - set(doubts))


def held_for(holds: Mapping[str, list[Hold]], reason: str) -> set[str]:
    """The names of ``held`` with an open hold for ``reason``."""
    return {
        symbol
        for symbol, open_holds in holds.items()
        if any(hold.reason == reason for hold in open_holds)
    }


def identity_doubted(holds: Mapping[str, list[Hold]]) -> set[str]:
    """The names of ``held`` that are held for identity doubt."""
    return held_for(holds, REASON_IDENTITY_DOUBT)


def release_split_hold(
    cur: Any, symbol: str, why: str, recorded_by: str, no_row: str | None = None
) -> int:
    """Release the name's open 5m split holds inside the caller's psycopg transaction, so the
    release stands only if the re-selection that follows it commits. Returns how many."""
    if not why.strip():
        raise ValueError("a release needs a reason")
    detail = {"why": why} | ({"released_without_split_row": no_row} if no_row else {})
    cur.execute(_SELECT_OPEN_SPLIT_SQL, (symbol, REASON_SPLIT_DOUBT))
    held = [row[0] for row in cur.fetchall()]
    cur.execute(_WRITER_ROLE_SQL)
    for hold_id in held:
        row = (str(uuid4()), symbol, "5m", _REASON_RELEASE, None, None, None, None)
        cur.execute(
            _INSERT_PYFORMAT_SQL,
            (*row, json.dumps(detail), recorded_by, hold_id),
        )
    cur.execute("RESET ROLE")  # the selection that follows writes canonical as the caller
    return len(held)


async def _identity_ruling(conn: Any, symbol: str, timeframe: str, held_since: datetime) -> str:
    """What ruled an identity doubt (R6, todo 650): a span of the name ended since the hold, or a
    reviewed row in identity_cleared.csv with which today's check no longer doubts the name (an old
    row for other identifiers or an earlier gap rules nothing). A release's text is no ruling.
    An ended span leaves the other security's raw rows stored, so it rules only once the policy
    in force selects none of them for `timeframe`."""
    from scripts.ops.bars import ops_massive_identity_check as identity

    if ended := await conn.fetchval(_SPAN_ENDED_SQL, symbol, held_since):
        left = await conn.fetchrow(_SELECTABLE_RAW_SQL, symbol, timeframe, ended)
        if left["bars"]:
            raise ValueError(
                f"{symbol}: {left['bars']} {timeframe} raw bars ({left['vendors']}) "
                f"{left['first']}..{left['last']} after the ended span are still selectable: add "
                "a source policy row for the symbol over them whose primary and fallback hold no "
                "bars there (ops_source_policy.py --add), then release"
            )
        return "span_ended"
    if symbol in identity.read_cleared(identity.CLEARED_PATH):
        spans, _, listing, cleared, doubts = await asyncio.to_thread(
            identity.current_doubts, identity.DATA_ROOT
        )
        if symbol not in doubts and identity.review_stands(symbol, spans, listing, cleared):
            return "identity_cleared"
    raise ValueError(
        f"{symbol}: no ruling to release an {REASON_IDENTITY_DOUBT} hold: add a row to "
        f"{identity.CLEARED_PATH.name} that clears today's doubt, or end the span "
        "(ticker_entity_map_writer --end-span) first"
    )


async def release_hold(conn: Any, *, hold_id: str, why: str, recorded_by: str) -> str:
    """Release an open hold with a release row; returns the release row's id. An identity hold
    also needs a ruling (_identity_ruling)."""
    if not why.strip():
        raise ValueError("a release needs a reason")
    async with conn.transaction():
        row = await conn.fetchrow(_SELECT_OPEN_HOLD_SQL, hold_id)
        if row is None:
            raise LookupError(f"no open hold {hold_id}")
        detail = {"why": why}
        if row["reason"] == REASON_IDENTITY_DOUBT:
            detail["ruling"] = await _identity_ruling(
                conn, row["symbol"], row["timeframe"], row["recorded_at"]
            )
        release_id = str(uuid4())
        # after the ruling: the writer role cannot read the span history
        await conn.execute(_WRITER_ROLE_SQL)
        await conn.execute(
            _INSERT_SQL,
            release_id,
            row["symbol"],
            row["timeframe"],
            _REASON_RELEASE,
            None,
            None,
            None,
            None,
            json.dumps(detail, sort_keys=True),
            recorded_by,
            hold_id,
        )
    return release_id


async def vendor_rescale_ratios(
    conn: Any, symbol: str, first: date | None, last: date, *, rel_tol: float
) -> dict[str, dict[str, Any]]:
    """Per route (SMART): median canonical/latest close over the affected dates, the number of
    dates, and the first and last date the ratio differs from 1 by more than `rel_tol`.
    CTVA 2026-10-08: SMART 5.571 (IBKR's restatement)."""
    out: dict[str, dict[str, Any]] = {}
    for row in await conn.fetch(_VENDOR_RATIOS_SQL, symbol, first, last, rel_tol):
        out[row["route"]] = {
            "median_ratio": None if row["median_ratio"] is None else float(row["median_ratio"]),
            "n_dates": int(row["n_dates"]),
            "first_date": None if row["first_date"] is None else row["first_date"].isoformat(),
            "last_date": None if row["last_date"] is None else row["last_date"].isoformat(),
        }
    return out
