"""Acceptance check for the whole-table statement capture (todo 843).

Every row of the per-ticker reference capture must appear in the whole table, or be explained as a
restatement, so a truncated pagination cannot look like success. A row is identified by
``(cik, period_end, timeframe, fiscal_year, fiscal_quarter)``, unique in the 2026-12-24 capture;
``filing_date`` is left out because a restatement can move it. Buckets, per statement:

  identical   the same row, byte for byte as JSON values
  restated    the identity is in the whole table with different values (counted by field), or the
              vendor moved its fiscal label: the same (cik, period_end, timeframe) is in the whole
              table under an identity the per-ticker capture does not hold
  missing     the identity, or one of its distinct versions, is not in the whole table: FAILS
              (counted by company, because the vendor has been seen to answer a whole company
              with no rows: 200, empty)
  only_whole  identities the per-ticker capture does not hold (the gap 843 asks to count)

The check also fails when either side is absent or empty, or when any unit of either side is not a
whole page chain. The report is written beside the final manifest. Read only, no network.

Usage:
    .venv/bin/python -m scripts.infrastructure.massive.massive_statement_acceptance \\
        --captured-at 20261226 --per-ticker-captured-at 20261224
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from scripts.infrastructure.massive.massive_final_capture import MANIFEST_DIR, STATEMENTS_ALL
from scripts.infrastructure.massive.massive_reference_capture import (
    REPO_ROOT,
    Manifest,
    chain_defect,
    read_page,
    unit_records,
)

# whole-table endpoint to the per-ticker endpoint of the reference capture
PER_TICKER = {name: name.removesuffix("_all") for name, _ in STATEMENTS_ALL}
LISTED = 200  # missing identities named in the report; the count is always complete

Identity = tuple[object, ...]


def identity(row: dict) -> Identity:
    company = row.get("cik") or tuple(sorted(row.get("tickers") or []))
    return (
        company,
        row.get("period_end"),
        row.get("timeframe"),
        row.get("fiscal_year"),
        row.get("fiscal_quarter"),
    )


def digest(row: dict) -> bytes:
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).digest()


def capture_rows(root: Path, manifest: Manifest, endpoint: str) -> Iterator[dict]:
    """Every row of every unit of one endpoint, following each unit's chain; raises on a unit that
    is not whole (a stale or missing page would shrink the comparison silently)."""
    units = {k: v for k, v in unit_records(manifest).items() if k[0] == endpoint}
    if not units:
        raise ValueError(f"{endpoint}: no unit in {manifest.path}")
    for (_, key), records in units.items():
        if why := chain_defect(root, records):
            raise ValueError(f"{endpoint}/{key}: {why}")
        for page in sorted(records):
            record = records[page]
            if record["status"] == 200:
                yield from json.loads(read_page(root / record["path"])).get("results") or []


@dataclass
class Result:
    per_ticker_rows: int = 0
    whole_rows: int = 0
    identical: int = 0
    restated: int = 0
    missing: int = 0
    only_whole: int = 0
    restated_fields: Counter = field(default_factory=Counter)
    missing_identities: list[str] = field(default_factory=list)
    missing_by_company: Counter = field(default_factory=Counter)

    @property
    def ok(self) -> bool:
        return self.per_ticker_rows > 0 and self.whole_rows > 0 and self.missing == 0


def versions(rows: Iterator[dict]) -> tuple[int, dict[Identity, dict[bytes, dict]]]:
    """Row count, and per identity its distinct rows (a company with two tickers repeats a row)."""
    found: dict[Identity, dict[bytes, dict]] = {}
    count = 0
    for row in rows:
        count += 1
        found.setdefault(identity(row), {})[digest(row)] = row
    return count, found


def compare(per_ticker: Iterator[dict], whole: Iterator[dict]) -> Result:
    result = Result()
    result.whole_rows, table = versions(whole)
    result.per_ticker_rows, asked = versions(per_ticker)
    # whole-table identities the per-ticker capture lacks, by everything but the fiscal label
    unasked: dict[Identity, list[Identity]] = {}
    for key in table.keys() - asked.keys():
        unasked.setdefault(key[:3], []).append(key)
    for key, rows in asked.items():
        here = table.get(key, {})
        lost = [rows[d] for d in rows.keys() - here.keys()]
        new = [here[d] for d in here.keys() - rows.keys()]
        result.identical += len(rows) - len(lost)
        if lost and not here and unasked.get(key[:3]):
            new = list(table[unasked[key[:3]].pop()].values())
        paired = min(len(lost), len(new))
        result.restated += paired
        for old, fresh in zip(lost, new, strict=False):
            result.restated_fields.update(
                f for f in old.keys() | fresh.keys() if old.get(f) != fresh.get(f)
            )
        if len(lost) > paired:
            result.missing += len(lost) - paired
            result.missing_by_company[str(key[0])] += len(lost) - paired
            if len(result.missing_identities) < LISTED:
                result.missing_identities.append(repr(key))
    result.only_whole = len(table.keys() - asked.keys())
    return result


def run(args: argparse.Namespace) -> int:
    root = args.data_root / "reference"
    whole_path = root / MANIFEST_DIR / f"{args.captured_at}.jsonl"
    asked_path = root / "manifest" / f"{args.per_ticker_captured_at}.jsonl"
    for path in (whole_path, asked_path):
        if not path.is_file():
            print(f"FAILED: no manifest {path}", file=sys.stderr)
            return 1
    whole, asked = Manifest(whole_path), Manifest(asked_path)
    report: dict[str, dict] = {}
    ok = True
    for name, reference_name in PER_TICKER.items():
        try:
            result = compare(
                capture_rows(root, asked, reference_name), capture_rows(root, whole, name)
            )
        except (ValueError, OSError) as error:
            print(f"{name}: FAILED {error}")
            report[name] = {"error": str(error)}
            ok = False
            continue
        ok = ok and result.ok
        report[name] = {**vars(result), "ok": result.ok}
        print(
            f"{name}: {'ok' if result.ok else 'FAILED'}, per-ticker rows {result.per_ticker_rows}, "
            f"whole rows {result.whole_rows}, identical {result.identical}, "
            f"restated {result.restated}, missing {result.missing}, only whole {result.only_whole}"
        )
        if result.missing:
            print(
                f"  missing from {len(result.missing_by_company)} companies: "
                f"{result.missing_by_company.most_common(8)}"
            )
        if result.restated:
            print(f"  restated fields: {result.restated_fields.most_common(8)}")
    name = f"{args.captured_at}.statement_acceptance.{args.per_ticker_captured_at}.json"
    out = root / MANIFEST_DIR / name
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(f"report {out}")
    return 0 if ok else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=REPO_ROOT / "data" / "massive")
    parser.add_argument("--captured-at", required=True, help="the whole-table capture")
    parser.add_argument("--per-ticker-captured-at", required=True, help="the reference capture")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    return run(parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
