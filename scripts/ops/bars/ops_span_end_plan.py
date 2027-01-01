"""Plan the ends of open Massive ticker spans whose name was delisted or renamed (todo 857). Read-only: the
newest ``tickers_active`` and ``tickers_delisted`` captures, the day files and SELECTs in; two CSVs
out. ``ticker_entity_map_writer --end-spans`` applies ``ends.csv``.

    python -m scripts.ops.bars.ops_span_end_plan --data-root data/massive --out DIR

``ends.csv`` names the new ticker of a renamed name. ``review.csv`` lists every other open span that
the active listing does not hold, with the reason.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import psycopg

from scripts.infrastructure.massive import massive_reference_capture as rc
from scripts.ops.bars import ops_massive_identity_check as identity
from src.config.settings import get_settings
from src.intelligence.bars.span_end_plan import (
    DELISTED,
    OpenSpanRecord,
    SpanEndRecord,
    SpanEndResult,
    plan_span_ends,
)
from src.intelligence.universe_membership import LAST_LIST_DATE

# The delisted date is the day after the last trade, or a few sessions later after a halt.
MAX_LAG_DAYS = 10
END_FIELDS = ("symbol", "ticker", "valid_to", "reason", "new_ticker")
# Names a ruling keeps out of the batch.
RULED = {"BKH": "HZN is its own instrument (ledger 2026-11-24h)"}

_SPANS_SQL = (
    "SELECT symbol, ticker, valid_from FROM ticker_event_current "
    "WHERE vendor = 'massive' AND valid_to IS NULL ORDER BY symbol"
)
_IDS_SQL = "SELECT symbol, scheme, value FROM security_identifier_current WHERE valid_to IS NULL"
# Any vendor and timeframe, raw or canonical: --end-spans refuses the whole list for one such bar.
_NEWEST_BAR_SQL = (
    'SELECT symbol, max("timestamp") FROM ('
    'SELECT symbol, "timestamp" FROM ohlcv_raw '
    'WHERE symbol = ANY(%(symbols)s) AND "timestamp" >= %(since)s '
    'UNION ALL SELECT symbol, "timestamp" FROM market_data_ohlcv_tradeable '
    'WHERE symbol = ANY(%(symbols)s) AND "timestamp" >= %(since)s'
    ") bars GROUP BY symbol"
)


def read_delisted(reference_root: Path) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    for page in rc.newest_list_capture(reference_root, "tickers_delisted").pages:
        for row in json.loads(rc.read_page(page))["results"]:
            found.setdefault(row["ticker"], []).append(row)
    return found


def read_last_listed(reference_root: Path, wanted: set[str]) -> dict[str, dict]:
    """Each wanted ticker's record in the newest active capture that holds it."""
    found: dict[str, dict] = {}
    folders = [p for p in (reference_root / "tickers_active").iterdir() if p.is_dir()]
    for folder in sorted(folders, key=lambda p: p.name.replace("-", "")):
        for page in sorted(folder.glob("all__p*.json.gz")):
            rows = json.loads(rc.read_page(page)).get("results") or []
            found.update({row["ticker"]: row for row in rows if row["ticker"] in wanted})
    return found


def read_split_factors(reference_root: Path) -> dict[tuple[str, date], float]:
    """{(ticker, execution date): new price over old price} from the newest splits capture."""
    found: dict[tuple[str, date], float] = {}
    for page in rc.newest_list_capture(reference_root, "splits").pages:
        for row in json.loads(rc.read_page(page))["results"]:
            key = (row["ticker"], date.fromisoformat(row["execution_date"]))
            found[key] = row["split_from"] / row["split_to"]
    return found


def build_plan(data_root: Path) -> SpanEndResult:
    floor = LAST_LIST_DATE
    listing = identity.read_listing(data_root / "reference")
    delisted = read_delisted(data_root / "reference")
    days = identity.read_day_closes(data_root / "files", floor - timedelta(days=30))
    last_traded = {ticker: day for day in sorted(days) for ticker in days[day]}
    first_traded = {ticker: day for day in sorted(days, reverse=True) for ticker in days[day]}
    splits = read_split_factors(data_root / "reference")

    def price_ratio(old: str, new: str) -> float:
        was, now = last_traded[old], first_traded[new]
        # a split is listed under either ticker; one listed under both is the same split
        by_day: dict[date, float] = {}
        for (ticker, day), factor in splits.items():
            if ticker in (old, new) and was < day <= now:
                by_day[day] = factor
        return days[now][new] / days[was][old] / math.prod(by_day.values())

    with psycopg.connect(get_settings().database_url) as conn:
        conn.read_only = True
        spans = [OpenSpanRecord(*row) for row in conn.execute(_SPANS_SQL)]
        ids: dict[str, dict[str, set[str]]] = {}
        for symbol, scheme, value in conn.execute(_IDS_SQL):
            ids.setdefault(symbol, {}).setdefault(scheme, set()).add(value)
        open_unlisted = [s.symbol for s in spans if s.ticker not in listing]
        since = datetime.combine(floor, time.min, tzinfo=UTC)
        newest_bar = {
            symbol: stamp.astimezone(UTC).date()
            for symbol, stamp in conn.execute(
                _NEWEST_BAR_SQL, {"symbols": open_unlisted, "since": since}
            )
        }
    return plan_span_ends(
        spans,
        ids,
        listing,
        delisted,
        read_last_listed(
            data_root / "reference", {s.ticker for s in spans if s.ticker not in listing}
        ),
        first_traded,
        last_traded,
        sorted(days),
        floor=floor,
        wait_sessions=identity.GAP_SESSIONS,
        max_lag_days=MAX_LAG_DAYS,
        price_ratio=price_ratio,
        max_price_jump=identity.PRICE_JUMP,
        ruled=RULED,
        raw_after=lambda symbol, day: newest_bar.get(symbol, date.min) >= day,
    )


def _write_ends(path: Path, ends: Iterable[SpanEndRecord]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(END_FIELDS)
        writer.writerows(
            (e.symbol, e.ticker, e.valid_to.isoformat(), e.reason, e.new_ticker) for e in ends
        )


def write_plan(plan: SpanEndResult, out: Path, *, propose_renames: bool = False) -> str:
    """Write the files and return the sha256 of ``ends.csv``. With ``propose_renames`` the renames
    go to ``renames.csv``, for a person to apply, and ``ends.csv`` holds none."""
    out.mkdir(parents=True, exist_ok=False)
    renames = [e for e in plan.ends if propose_renames and e.new_ticker]
    _write_ends(out / "ends.csv", (e for e in plan.ends if e not in renames))
    if propose_renames:
        _write_ends(out / "renames.csv", renames)
    with (out / "review.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("symbol", "why"))
        writer.writerows(sorted(plan.review.items()))
    return hashlib.sha256((out / "ends.csv").read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=identity.DATA_ROOT)
    parser.add_argument("--out", type=Path, required=True, help="a new directory")
    parser.add_argument("--propose-renames", action="store_true", help="renames to renames.csv")
    args = parser.parse_args()
    plan = build_plan(args.data_root)
    digest = write_plan(plan, args.out, propose_renames=args.propose_renames)
    print(f"{len(plan.ends)} spans to end, sha256 {digest}")
    for end in plan.ends:
        if end.new_ticker:
            print(f"      {end.symbol} is {end.new_ticker} from {end.valid_to}")
        elif end.reason != DELISTED:
            print(
                f"      {end.symbol} ends {end.valid_to}, {end.reason}: check for a missing continuation"
            )
    kinds = Counter(re.sub(r"\d{4}-\d\d-\d\d|to .*", "*", why) for why in plan.review.values())
    for why, n in kinds.most_common():
        print(f"{n:5d} for review: {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
