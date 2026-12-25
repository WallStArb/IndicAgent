"""Splits Massive's reference lists that ``corporate_action`` does not hold. Read only.

Massive flat files are unadjusted, so every split of a fed name needs a row before canonical takes
Massive after the archive end. This lists the gap and records nothing: a row rescales the name's
whole history. A recorded row matches on the factor within ``MATCH_DAYS`` of the execution date
(rows dated for the Alpaca seam carry no ex_date).

    python -m scripts.ops.bars.ops_massive_split_gap --out logs/massive_split_gap.csv
"""

from __future__ import annotations

import argparse
import csv
import json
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
from src.intelligence.bars.massive_splits import (
    VendorSplitRecord,
    map_splits,
    match_recorded,
    row_dates,
)

MATCH_DAYS = 10
FIELDS = ("symbol", "ticker", "execution_date", "factor", "adjustment_type", "active")


def unrecorded(
    splits: Iterable[Mapping],
    spans: Sequence[tuple[str, str, date, date | None]],
    recorded: Mapping[str, Sequence[tuple[date, float]]],
    active: set[str],
    today: date,
    last_sessions: Mapping[str, date] | None = None,
    archive_end: date | None = None,
    since: date | None = None,
) -> tuple[list[dict], list[VendorSplitRecord]]:
    """(gap rows, splits whose ticker no span covers). A future execution date is ignored. Splits
    before ``since`` are matched, so their rows are used up, and not reported."""
    records = [
        VendorSplitRecord(
            s["ticker"],
            date.fromisoformat(s["execution_date"]),
            float(s["split_from"]),
            float(s["split_to"]),
            str(s.get("adjustment_type") or ""),
        )
        for s in splits
    ]
    mapped, unmapped = map_splits(
        [r for r in records if r.execution_date <= today], spans, last_sessions or {}
    )
    cap = archive_end or resolve_archive_end()
    _, missing = match_recorded(
        mapped,
        recorded,
        lambda day: row_dates(day, cap, MATCH_DAYS),
        rel_tol=1e-6,
        same_row_days=MATCH_DAYS,
    )
    if since is not None:
        missing = [m for m in missing if m.record.execution_date >= since]
        unmapped = [r for r in unmapped if r.execution_date >= since]
    gap = []
    for split in missing:
        row = (
            split.symbol,
            split.record.ticker,
            split.record.execution_date,
            split.record.factor,
            split.record.adjustment_type,
            split.symbol in active,
        )
        gap.append(dict(zip(FIELDS, row, strict=True)))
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--since", type=date.fromisoformat, default=None)
    parser.add_argument("--env-file", type=Path, default=md.REPO_ROOT / ".env")
    args = parser.parse_args(argv)
    cfg = rc.RestConfig(_env_file=args.env_file)  # type: ignore[call-arg]
    since = args.since or resolve_archive_end()
    generated_at = datetime.now(UTC)  # before the fetch: the age of the split list, not of the file
    # from a row's reach before the archive end, so an earlier split takes its own row
    splits = fetch_splits(cfg, min(since, resolve_archive_end()) - timedelta(days=MATCH_DAYS))
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        spans = conn.execute(
            "SELECT symbol, ticker, valid_from, valid_to FROM ticker_event "
            "WHERE vendor = 'massive' AND retired_at IS NULL"
        ).fetchall()
        recorded: dict[str, list[tuple[date, float]]] = {}
        for symbol, effective, factor in conn.execute(
            "SELECT symbol, effective_date, factor FROM corporate_action_current "
            "WHERE action_type ILIKE '%%split%%'"
        ):
            recorded.setdefault(symbol, []).append((effective, float(factor)))
        active = {r[0] for r in conn.execute("SELECT symbol FROM instruments WHERE is_active")}
        last_sessions = dict(
            conn.execute(
                "SELECT symbol, last_session FROM listing_end l WHERE NOT EXISTS "
                "(SELECT 1 FROM listing_end s WHERE s.supersedes = l.listing_end_id)"
            )
        )
    gap, unmapped = unrecorded(
        splits, spans, recorded, active, datetime.now(UTC).date(), last_sessions, since=since
    )
    write_gap(args.out, gap, since=since, generated_at=generated_at, unmapped=len(unmapped))
    print(
        f"{len(splits)} splits listed (from {MATCH_DAYS} days before the window); {len(gap)} unrecorded ({sum(r['active'] for r in gap)} on "
        f"active names); {len(unmapped)} on tickers no span covers; {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
