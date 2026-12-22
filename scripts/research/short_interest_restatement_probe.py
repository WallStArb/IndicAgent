"""Read-only probe: are Massive short interest values restated between two captures?

Compares the records of two capture directories (`<ticker>@<listing>__p0001.json.gz` files, as
`services/short_interest_writer.py` reads them) key by key, the key being (ticker, settlement
date). It reports counts only: keys in both, keys in one capture only, shared keys whose values
differ (per field) and the size of the differences. No database, no network, no write.

    .venv/bin/python -m scripts.research.short_interest_restatement_probe \
        data/massive/reference/short_interest/20261110 data/massive/reference/short_interest/20261219
"""

from __future__ import annotations

import argparse
import gzip
import json
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from src.intelligence.short_interest import parse_massive_page

FIELDS = ("short_interest", "avg_daily_volume", "days_to_cover")
Key = tuple[str, date]
Values = tuple[int, int, float]


def load_capture(directory: Path) -> tuple[dict[Key, Values], dict[str, int]]:
    """Every record of a capture, and its own counts. A ticker listed under two files serves the
    same key twice (an active and a delisted file): equal values collapse, differing values are
    counted in `conflicting_duplicates` and the later file (by name) wins, as a count, not a rule.
    """
    records: dict[Key, Values] = {}
    counts = {"files": 0, "records": 0, "duplicate_keys": 0, "conflicting_duplicates": 0}
    for path in sorted(directory.glob("*.json.gz")):
        file_key = path.name.removesuffix("__p0001.json.gz").replace("%40", "@")
        with gzip.open(path, "rb") as handle:
            body = json.load(handle)
        counts["files"] += 1
        for rec in parse_massive_page(body, file_key):
            counts["records"] += 1
            if rec.key in records:
                counts["duplicate_keys"] += 1
                if records[rec.key] != rec.values:
                    counts["conflicting_duplicates"] += 1
            records[rec.key] = rec.values
    return records, counts


def _percentiles(values: Sequence[float]) -> dict[str, float | None]:
    if not values:
        return {"median": None, "p90": None, "max": None}
    ordered = sorted(values)
    return {
        "median": statistics.median(ordered),
        "p90": ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))],
        "max": ordered[-1],
    }


def compare(early: dict[Key, Values], late: dict[Key, Values]) -> dict:
    """Counts of the two captures' key sets and of the value differences on the shared keys.
    `only_late_after_early_end` counts late-only keys with a settlement date after the early
    capture's last one (new data, expected); `only_late_inside` are late-only keys inside the span
    the early capture covers; `only_early` are keys the later capture no longer serves; the `_of_absent_tickers` and
    `_of_new_tickers` counts say how many of those keys belong to a ticker the other capture lacks
    entirely (a whole file added or dropped), the rest being a ticker with a changed history."""
    shared = early.keys() & late.keys()
    early_end = max((k[1] for k in early), default=date.min)
    only_late = late.keys() - early.keys()
    only_early = early.keys() - late.keys()
    early_tickers = {k[0] for k in early}
    late_tickers = {k[0] for k in late}
    differing: dict[str, list[Key]] = {f: [] for f in FIELDS}
    rel: dict[str, list[float]] = {f: [] for f in FIELDS}
    changed = 0
    for key in shared:
        a, b = early[key], late[key]
        if a == b:
            continue
        changed += 1
        for index, field in enumerate(FIELDS):
            if a[index] != b[index]:
                differing[field].append(key)
                rel[field].append(abs(b[index] - a[index]) / a[index] if a[index] else float("inf"))
    years = Counter(k[1].year for fields in differing.values() for k in fields)
    return {
        "early_keys": len(early),
        "late_keys": len(late),
        "shared_keys": len(shared),
        "only_early": len(only_early),
        "only_early_of_absent_tickers": sum(1 for k in only_early if k[0] not in late_tickers),
        "only_late": len(only_late),
        "only_late_after_early_end": sum(1 for k in only_late if k[1] > early_end),
        "only_late_inside": sum(1 for k in only_late if k[1] <= early_end),
        "only_late_inside_of_new_tickers": sum(
            1 for k in only_late if k[1] <= early_end and k[0] not in early_tickers
        ),
        "early_last_settlement": early_end.isoformat(),
        "shared_keys_changed": changed,
        "changed_by_field": {f: len(differing[f]) for f in FIELDS},
        "relative_difference": {f: _percentiles(rel[f]) for f in FIELDS},
        "changed_by_settlement_year": dict(sorted(years.items())),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("early", type=Path)
    parser.add_argument("late", type=Path)
    args = parser.parse_args(argv)
    for directory in (args.early, args.late):
        if not directory.is_dir():
            print(f"not a directory: {directory}", file=sys.stderr)
            return 2
    early, early_counts = load_capture(args.early)
    late, late_counts = load_capture(args.late)
    print(
        json.dumps(
            {
                "early": {"capture": args.early.name, **early_counts},
                "late": {"capture": args.late.name, **late_counts},
                **compare(early, late),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
