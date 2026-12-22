"""Read-only: item 2.02 events and 8-K filings per calendar quarter in one held capture.

Reads `data/massive/reference/filings_8k_text/<capture>/*.json.gz` only (no database, no network,
no write), parses each page with `src.intelligence.earnings_event`, and prints per quarter: the 8-K
records read, the item 2.02 events, and the distinct ciks with an event. It is the file-side half of
the coverage rule in the earnings premium preregistration draft (section 6); the denominator, the
universe name-quarters, needs the database and is a separate read.

    .venv/bin/python -m scripts.research.earnings_event_files_by_quarter data/massive/reference/filings_8k_text/20261219
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from src.intelligence.earnings_event import earnings_events, records_from_page_bytes


def quarter_of(iso_date: str) -> str:
    year, month = int(iso_date[:4]), int(iso_date[5:7])
    return f"{year}Q{(month - 1) // 3 + 1}"


def by_quarter(directory: Path) -> dict[str, dict]:
    """Per quarter of `filing_date`: 8-K records, item 2.02 events and distinct ciks with one."""
    records_n: dict[str, int] = defaultdict(int)
    events_n: dict[str, int] = defaultdict(int)
    ciks: dict[str, set[str]] = defaultdict(set)
    seen: set[tuple[str, str]] = set()
    for path in sorted(directory.glob("*.json.gz")):
        records = records_from_page_bytes(path.read_bytes())
        for record in records:
            if record.get("form_type") == "8-K" and record.get("filing_date"):
                records_n[quarter_of(str(record["filing_date"]))] += 1
        for event in earnings_events(records):
            key = (event.accession_number, event.cik)
            if key in seen:
                continue
            seen.add(key)
            quarter = quarter_of(event.filing_date.isoformat())
            events_n[quarter] += 1
            ciks[quarter].add(event.cik)
    return {
        q: {"records_8k": records_n[q], "events_202": events_n[q], "ciks_with_event": len(ciks[q])}
        for q in sorted(set(records_n) | set(events_n))
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture", type=Path)
    args = parser.parse_args(argv)
    if not args.capture.is_dir():
        print(f"not a directory: {args.capture}", file=sys.stderr)
        return 2
    print(
        json.dumps({"capture": args.capture.name, "quarters": by_quarter(args.capture)}, indent=1)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
