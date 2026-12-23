"""Reader for the short interest members (todo 736, family 1; prereg draft, unfiled).

Reads every version of `short_interest` (never `short_interest_current`, which hides revisions)
whose `available_at` is at or before `up_to`, for a list of symbols, and shapes the rows into the
per-name arrays `families.short_interest.short_interest_panel` takes. The symbol is resolved on
read through the Massive ticker spans, the span holding the settlement date, so a row with no
span (NULL symbol) is never scored.

Days to cover is computed here as `short_interest / avg_daily_volume`, unfloored and uncapped,
NULL (read as NaN) where the volume is missing or zero: the served `days_to_cover` is floored at
1.00 (prereg 3, lead ruling 2026-12-23). Reads in chunks of symbols: `ANY(names)` arrays go
superlinear. Nothing here reads a return; the cap `up_to` keeps a read from seeing a version
published after the vintage end.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime

import numpy as np

from src.intelligence.research.families.short_interest import short_interest_panel

CHUNK = 200
# Prereg 3 (pinned, never swept): a figure whose settlement date is more than this many days
# before the session is NaN.
MAX_AGE_DAYS = 45

_SQL = """
SELECT te.symbol, s.settlement_date, s.available_at,
       s.short_interest::double precision / NULLIF(s.avg_daily_volume, 0) AS days_to_cover
  FROM short_interest s
  JOIN ticker_event_current te
    ON te.vendor = 'massive' AND te.ticker = s.ticker
   AND te.valid_from <= s.settlement_date
   AND (te.valid_to IS NULL OR s.settlement_date < te.valid_to)
 WHERE te.symbol = ANY($1::text[]) AND s.available_at <= $2
 ORDER BY te.symbol, s.settlement_date, s.available_at, s.capture_id
"""

Versions = tuple[np.ndarray, np.ndarray, np.ndarray]


def _empty() -> Versions:
    return (
        np.array([], dtype="datetime64[D]"),
        np.array([], dtype="datetime64[s]"),
        np.array([], dtype=float),
    )


def versions_from_rows(rows: Sequence[tuple], symbols: Sequence[str]) -> list[Versions]:
    """Per symbol, (settlement, available_at, days_to_cover) arrays from rows of
    (symbol, settlement_date, available_at, days_to_cover or None); a symbol with no row gets empty
    arrays and None reads as NaN. available_at is stored in UTC and carried as naive UTC datetime64[s].
    """
    grouped: dict[str, list[tuple]] = defaultdict(list)
    for symbol, settlement, available_at, value in rows:
        grouped[symbol].append((settlement, available_at, value))
    out: list[Versions] = []
    for symbol in symbols:
        g = grouped.get(symbol)
        if not g:
            out.append(_empty())
            continue
        out.append(
            (
                np.array([r[0] for r in g], dtype="datetime64[D]"),
                np.array([r[1].astimezone(UTC).replace(tzinfo=None) for r in g]).astype(
                    "datetime64[s]"
                ),
                np.array([r[2] for r in g], dtype=float),
            )
        )
    return out


async def read_versions(conn, symbols: Sequence[str], up_to: datetime) -> list[Versions]:
    """`conn` is a pool or connection (anything with an async `fetch`); `up_to` is tz-aware.
    Returns one Versions tuple per symbol, in the order given."""
    if up_to.tzinfo is None:
        raise ValueError("up_to must be timezone-aware (UTC)")
    rows: list[tuple] = []
    for lo in range(0, len(symbols), CHUNK):
        rows += [tuple(r) for r in await conn.fetch(_SQL, list(symbols[lo : lo + CHUNK]), up_to)]
    return versions_from_rows(rows, symbols)


def panel_arrays(
    decision_at: np.ndarray, symbols: Sequence[str], versions: dict[str, Versions]
) -> tuple[np.ndarray, np.ndarray]:
    """The panel's two arrays [S, m]: level and change per session decision time, one column per
    symbol (a symbol with no versions is all NaN)."""
    ordered = [versions.get(s, _empty()) for s in symbols]
    return short_interest_panel(decision_at, ordered, max_age_days=MAX_AGE_DAYS)
