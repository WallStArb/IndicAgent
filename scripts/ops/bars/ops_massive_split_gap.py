"""Splits Massive's reference lists that ``corporate_action`` does not hold. Read only.

Massive flat files are unadjusted, so every split of a fed name needs a row before canonical takes
Massive after the archive end. This lists the gap and records nothing: a row rescales the name's
whole history. A recorded row is the listed split only with the same factor and an effective date on
the last session before the execution date, and it answers one listed split (R5, todo 650). The same
factor within ``MATCH_DAYS`` but dated otherwise is listed as misdated (rows dated for the Alpaca seam
are), with the recorded date. A row left over once every listed split has its own, still within
``MATCH_DAYS`` and of the same factor, is listed as duplicate: both rows divide the same prices. Only
rows that divide an unadjusted Massive series count (``is_market_split``), never a route correction.

    python -m scripts.ops.bars.ops_massive_split_gap --out logs/massive_split_gap.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import urllib.request
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_reference_capture as rc
from src.config.settings import get_settings
from src.intelligence.bars.archive_end import resolve_archive_end
from src.intelligence.bars.corporate_actions import is_market_split
from src.intelligence.bars.massive_splits import split_holder
from src.intelligence.bars.sessions import nyse_sessions

MATCH_DAYS = 10
UNRECORDED, MISDATED, DUPLICATE = "unrecorded_split", "misdated_split", "duplicate_split"
FIELDS = (
    "symbol",
    "ticker",
    "execution_date",
    "factor",
    "adjustment_type",
    "active",
    "status",
    "recorded_date",
)


def last_session_before(day: date) -> date:
    """The date a split executing on ``day`` is recorded under: the last session at the old scale."""
    return max(nyse_sessions(day - timedelta(days=MATCH_DAYS), day - timedelta(days=1)))


def match_rows(
    mapped: Sequence[tuple],
    recorded: Mapping[str, Sequence[tuple[date, float]]],
) -> list[tuple]:
    """The one rule for which row holds which split. ``mapped`` is (item, symbol, execution date,
    factor) in execution order, ``recorded`` market split rows only. Returns (item, symbol, day,
    factor, status, recorded date or "") for every split no row dates on the last session before
    it executes, and for every row of the same factor left over near one."""
    used: set[tuple[str, int]] = set()  # (symbol, index into recorded[symbol])
    pending: list[tuple] = []  # listed splits no row dates exactly
    out: list[tuple] = []

    def unused_near(symbol: str, day: date, factor: float) -> list[tuple[int, date]]:
        return [
            (i, effective)
            for i, (effective, have) in enumerate(recorded.get(symbol, []))
            if (symbol, i) not in used
            and abs((day - effective).days) <= MATCH_DAYS
            and math.isclose(factor, have, rel_tol=1e-6)
        ]

    for item, symbol, day, factor in mapped:
        dated = next(
            (
                i
                for i, effective in unused_near(symbol, day, factor)
                if effective == last_session_before(day)
            ),
            None,
        )
        if dated is None:
            pending.append((item, symbol, day, factor))
        else:
            used.add((symbol, dated))
    for item, symbol, day, factor in pending:
        status, stored = UNRECORDED, ""
        if near := unused_near(symbol, day, factor):
            i, stored = min(near, key=lambda pair: abs((day - pair[1]).days))
            used.add((symbol, i))
            status = MISDATED
        out.append((item, symbol, day, factor, status, stored))
    # only after every listed split has taken its row: a second split's own row is not a leftover
    for item, symbol, day, factor in mapped:
        for i, stored in unused_near(symbol, day, factor):
            used.add((symbol, i))
            out.append((item, symbol, day, factor, DUPLICATE, stored))
    return out


def unrecorded(
    splits: Iterable[Mapping],
    spans: Sequence[tuple[str, str, date, date | None]],
    recorded: Mapping[str, Sequence[tuple[date, float]]],
    active: set[str],
    today: date,
) -> tuple[list[dict], list[Mapping]]:
    """(gap rows, splits whose ticker no span covers). A future execution date is ignored.
    ``recorded`` holds market split rows only."""
    by_ticker: dict[str, list[tuple[str, date, date | None]]] = {}
    for symbol, ticker, first, end in spans:
        by_ticker.setdefault(ticker, []).append((symbol, first, end))
    starts = {(symbol, first) for symbol, _, first, _ in spans}
    gap, unmapped = [], []
    seen: set[tuple] = set()  # the vendor may list one split twice
    taken: set[tuple] = set()  # or under both tickers of a rename
    ordered = sorted(splits, key=lambda row: row["execution_date"])
    mapped: list[tuple] = []

    def add(split: Mapping, symbol: str, day: date, factor: float, status: str, stored) -> None:
        row = (
            symbol,
            split["ticker"],
            day,
            factor,
            split.get("adjustment_type"),
            symbol in active,
            status,
            stored,
        )
        gap.append(dict(zip(FIELDS, row, strict=True)))

    for split in ordered:
        day = date.fromisoformat(split["execution_date"])
        factor = split["split_to"] / split["split_from"]
        key = (split["ticker"], day, round(factor, 6))  # 20:21 and 1:1.05 are one split
        if day > today or key in seen:
            continue
        seen.add(key)
        symbol = split_holder(by_ticker, starts, split["ticker"], day)
        if symbol is None:
            unmapped.append(split)
            continue
        if (symbol, *key[1:]) in taken:
            continue
        taken.add((symbol, *key[1:]))
        mapped.append((split, symbol, day, factor))
    for split, symbol, day, factor, status, stored in match_rows(mapped, recorded):
        add(split, symbol, day, factor, status, stored)
    return gap, unmapped


def write_gap(
    path: Path, rows: Sequence[Mapping], *, since: date, generated_at: datetime, unmapped: int
) -> None:
    """The gap CSV under one `# {json}` line saying what it covers and how old its split list is."""
    meta = {
        "since": since.isoformat(),
        "generated_at": generated_at.isoformat(),
        "unmapped": unmapped,
        "rows": len(rows),
    }
    with path.open("w", newline="") as handle:
        handle.write(f"# {json.dumps(meta)}\n")
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def read_gap(path: Path) -> tuple[date, datetime, int, list[dict]]:
    """(since, generated_at, unmapped, rows) of a `write_gap` file; anything else raises."""
    with path.open(newline="") as handle:
        first = handle.readline()
        try:
            meta = json.loads(first.removeprefix("# "))
            since = date.fromisoformat(meta["since"])
            generated_at = datetime.fromisoformat(meta["generated_at"])
            unmapped = int(meta["unmapped"])
            n_rows = int(meta["rows"])
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{path} is not an ops_massive_split_gap file: {first!r}") from error
        reader = csv.DictReader(handle)
        if list(reader.fieldnames or ()) != list(FIELDS):
            raise ValueError(f"{path} is not an ops_massive_split_gap file: {reader.fieldnames}")
        rows = list(reader)
    if len(rows) != n_rows:  # a write cut short would drop holds
        raise ValueError(f"{path} holds {len(rows)} rows, its first line says {n_rows}")
    return since, generated_at, unmapped, rows


def fetch_splits(cfg: rc.RestConfig, since: date) -> list[dict]:
    url: str | None = (
        f"{cfg.base_url.rstrip('/')}/stocks/v1/splits?execution_date.gte={since}&limit=5000"
    )
    rows: list[dict] = []
    while url:
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {cfg.api_key}"})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
        rows += json.loads(body)["results"]
        url = rc.next_url_of(body, cfg.base_url)
    return rows


def market_split_rows(conn: psycopg.Connection) -> dict[str, list[tuple[date, float]]]:
    """{symbol: [(effective date, factor)]} of the current split rows that divide Massive."""
    out: dict[str, list[tuple[date, float]]] = {}
    for symbol, effective, factor, inferred_by, rows_file in conn.execute(
        "SELECT symbol, effective_date, factor, inferred_by, detail ? 'rows_file' "
        "FROM corporate_action_current WHERE action_type ILIKE '%%split%%'"
    ):
        if is_market_split(inferred_by, operator_rows_file=bool(rows_file)):
            out.setdefault(symbol, []).append((effective, float(factor)))
    return out


def duplicate_rows(recorded: Mapping[str, Sequence[tuple[date, float]]]) -> dict[str, str]:
    """{symbol: why} for the names with two market rows of one factor within ``MATCH_DAYS``: needs
    no splits list, so it covers the whole history."""
    out = {}
    for symbol, rows in recorded.items():
        ordered = sorted(rows, key=lambda row: row[1:] + row[:1])  # by factor, then date
        for (first, have), (second, other) in zip(ordered, ordered[1:], strict=False):
            if math.isclose(have, other, rel_tol=1e-6) and (second - first).days <= MATCH_DAYS:
                out[symbol] = f"two split rows of factor {have:g}: {first} and {second}"
    return out


def gap_against_database(
    conn: psycopg.Connection, splits: Iterable[Mapping], today: date
) -> tuple[list[dict], list[Mapping]]:
    """``unrecorded`` with the live spans, recorded splits and active names."""
    spans = conn.execute(
        "SELECT symbol, ticker, valid_from, valid_to FROM ticker_event "
        "WHERE vendor = 'massive' AND retired_at IS NULL"
    ).fetchall()
    active = {r[0] for r in conn.execute("SELECT symbol FROM instruments WHERE is_active")}
    return unrecorded(splits, spans, market_split_rows(conn), active, today)


def captured_splits(reference_root: Path, since: date) -> list[dict]:
    """The splits executing from ``since`` on, from the newest whole capture of the list."""
    capture = rc.newest_list_capture(reference_root, "splits")
    return [
        row
        for page in capture.pages
        for row in json.loads(rc.read_page(page)).get("results", [])
        if row["execution_date"] >= since.isoformat()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--since", type=date.fromisoformat, default=None)
    parser.add_argument("--env-file", type=Path, default=md.REPO_ROOT / ".env")
    args = parser.parse_args(argv)
    cfg = rc.RestConfig(_env_file=args.env_file)  # type: ignore[call-arg]
    since = args.since or resolve_archive_end()
    generated_at = datetime.now(UTC)  # before the fetch: the age of the split list, not of the file
    splits = fetch_splits(cfg, since)
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        gap, unmapped = gap_against_database(conn, splits, datetime.now(UTC).date())
    write_gap(args.out, gap, since=since, generated_at=generated_at, unmapped=len(unmapped))
    print(
        f"{len(splits)} splits listed; {len(gap)} unrecorded, misdated or duplicate "
        f"({sum(r['status'] == MISDATED for r in gap)} misdated, "
        f"{sum(r['status'] == DUPLICATE for r in gap)} duplicate, "
        f"{sum(r['active'] for r in gap)} on active names); {len(unmapped)} on tickers no span covers; {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
