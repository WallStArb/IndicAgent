"""Massive's split list: read a captured copy and map each record to the name that held the ticker.

Pure but for reading the capture's files. The capture is taken by
``scripts/infrastructure/massive/massive_reference_capture.py``; a missing, partial or altered one
raises, so it never reads as "no splits". Massive files spin-offs as ``forward_split`` records, so
a record is a share-count split only when its ratio is one a board declares, or when the vendor
calls it a stock dividend (todo 516).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from src.intelligence.bars.corporate_actions import SplitRatioRule, recognised_split_ratio

# How far the operator's spin-off list date may sit from a vendor's execution date.
SPIN_OFF_MATCH_DAYS = 7

SPLIT = "split"
SPIN_OFF = "spin_off"  # on the operator's list: never a split row
ODD_RATIO = "odd_ratio"  # no declared split ratio: a spin-off or distribution until read


class CaptureError(RuntimeError):
    """The split capture is missing, incomplete or not the bytes its manifest recorded."""


@dataclass(frozen=True)
class VendorSplitRecord:
    ticker: str
    execution_date: date
    split_from: float
    split_to: float
    adjustment_type: str

    @property
    def factor(self) -> float:
        return self.split_to / self.split_from


@dataclass(frozen=True)
class SplitCapture:
    captured_on: date
    manifest: str
    splits: tuple[VendorSplitRecord, ...]


@dataclass(frozen=True)
class MappedSplit:
    symbol: str
    record: VendorSplitRecord


def _record(row: Mapping) -> VendorSplitRecord:
    try:
        record = VendorSplitRecord(
            str(row["ticker"]),
            date.fromisoformat(row["execution_date"]),
            float(row["split_from"]),
            float(row["split_to"]),
            str(row.get("adjustment_type") or ""),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise CaptureError(f"split record not understood: {row!r}") from error
    if not (record.split_from > 0 and record.split_to > 0):
        raise CaptureError(f"split record with a non-positive side: {row!r}")
    return record


def load_split_capture(reference_root: Path) -> SplitCapture:
    """The newest dated manifest that holds split pages, every page read and hash-checked. The
    newest one failing any check raises: an older capture is never substituted."""
    found: list[tuple[datetime, Path, dict[int, dict]]] = []
    for manifest in sorted((reference_root / "manifest").glob("*.jsonl")):
        pages: dict[int, dict] = {}
        lines = manifest.read_text().splitlines()
        for number, line in enumerate(lines, 1):
            try:
                entry = json.loads(line)
            except ValueError as error:
                if number == len(lines):  # a write cut short, as the capture tool reads it
                    continue
                raise CaptureError(f"{manifest.name}: unreadable manifest line") from error
            if entry.get("endpoint") == "splits" and entry.get("key") == "all":
                pages[int(entry["page"])] = entry  # a retried page: the last answer stands
        if pages:
            stamp = max(datetime.fromisoformat(p["fetched_at"]) for p in pages.values())
            found.append((stamp, manifest, pages))
    if not found:
        raise CaptureError(f"no split capture under {reference_root}")
    stamp, manifest, pages = max(found, key=lambda item: item[0])
    if sorted(pages) != list(range(1, len(pages) + 1)):
        raise CaptureError(f"{manifest.name}: split pages {sorted(pages)} are not 1..n")
    splits: list[VendorSplitRecord] = []
    for number in sorted(pages):
        entry = pages[number]
        if entry.get("status") != 200:
            raise CaptureError(f"{manifest.name}: split page {number} status {entry.get('status')}")
        try:
            raw = (reference_root / entry["path"]).read_bytes()
            body = gzip.decompress(raw)
        except (OSError, EOFError) as error:
            raise CaptureError(f"{manifest.name}: split page {number} unreadable") from error
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise CaptureError(f"{manifest.name}: split page {number} does not match its sha256")
        document = json.loads(body)
        if document.get("status") != "OK":
            raise CaptureError(f"{manifest.name}: split page {number} is not OK")
        if (number == len(pages)) == bool(document.get("next_url")):
            raise CaptureError(
                f"{manifest.name}: split page {number} of {len(pages)} is not the end"
            )
        splits.extend(_record(r) for r in document["results"])
    taken = min(datetime.fromisoformat(p["fetched_at"]) for p in pages.values())
    return SplitCapture(taken.date(), manifest.name, tuple(splits))


def map_splits(
    records: Iterable[VendorSplitRecord],
    spans: Sequence[tuple[str, str, date, date | None]],
    last_sessions: Mapping[str, date],
) -> tuple[list[MappedSplit], list[VendorSplitRecord]]:
    """(mapped, unmapped). ``spans`` are (symbol, ticker, valid_from, valid_to). A dead name's open
    span ends at its listing end, so a later user of the ticker is never credited to it."""
    by_ticker: dict[str, list[tuple[str, date, date | None]]] = {}
    for symbol, ticker, first, end in spans:
        last = last_sessions.get(symbol)
        if last is not None:
            stop = last + timedelta(days=1)
            end = stop if end is None else min(end, stop)
        by_ticker.setdefault(ticker, []).append((symbol, first, end))
    mapped: list[MappedSplit] = []
    unmapped: list[VendorSplitRecord] = []
    for record in records:
        day = record.execution_date
        holder = next(
            (
                s
                for s, first, end in by_ticker.get(record.ticker, [])
                if first <= day and (end is None or day < end)
            ),
            None,
        )
        if holder is None:
            unmapped.append(record)
        else:
            mapped.append(MappedSplit(holder, record))
    return mapped, unmapped


def row_dates(day: date, archive_end: date, days: int) -> tuple[date, date]:
    """The effective dates a row may carry and hold a split executed on ``day``. A row is dated at
    the last session on the old scale, and canonical takes Massive no further than the archive end,
    so that session can be well before a later ex-date."""
    return min(day, archive_end) - timedelta(days=days), day + timedelta(days=days)


def _distinct_rows(
    rows: Sequence[tuple[date, float]], days: int, rel_tol: float
) -> list[tuple[date, float]]:
    """One entry per recorded split: a second source's row for it (same factor, within ``days``)
    must not be left over to hold the name's next split."""
    kept: list[tuple[date, float]] = []
    for effective, factor in sorted(rows):
        if not any(
            (effective - other).days <= days and math.isclose(factor, have, rel_tol=rel_tol)
            for other, have in kept
        ):
            kept.append((effective, factor))
    return kept


def match_recorded(
    mapped: Iterable[MappedSplit],
    recorded: Mapping[str, Sequence[tuple[date, float]]],
    bounds: Callable[[date], tuple[date, date]],
    rel_tol: float,
    same_row_days: int,
) -> tuple[list[MappedSplit], list[MappedSplit]]:
    """(held by a row, not held). ``recorded`` is {symbol: [(effective_date, factor)]} and
    ``bounds`` gives the effective dates that may hold a split of a given execution date. One row
    holds one split, so a second split of the same factor needs its own row; taking the earliest
    free row in execution order matches as many splits as can be. A record the vendor lists twice
    is one split."""
    free = {s: _distinct_rows(rows, same_row_days, rel_tol) for s, rows in recorded.items()}
    unique = {(m.symbol, m.record.execution_date, m.record.factor): m for m in mapped}
    held: list[MappedSplit] = []
    missing: list[MappedSplit] = []
    for split in sorted(unique.values(), key=lambda m: (m.record.execution_date, m.symbol)):
        low, high = bounds(split.record.execution_date)
        rows = free.get(split.symbol, [])
        for i, (effective, factor) in enumerate(rows):
            if low <= effective <= high and math.isclose(
                factor, split.record.factor, rel_tol=rel_tol
            ):
                del rows[i]
                held.append(split)
                break
        else:
            missing.append(split)
    return held, missing


def is_spin_off(symbol: str, day: date, spin_offs: Collection[tuple[str, date]]) -> bool:
    return any(
        listed_symbol == symbol and abs((listed - day).days) <= SPIN_OFF_MATCH_DAYS
        for listed_symbol, listed in spin_offs
    )


def split_kind(
    split: MappedSplit, rule: SplitRatioRule, spin_offs: Collection[tuple[str, date]]
) -> str:
    if is_spin_off(split.symbol, split.record.execution_date, spin_offs):
        return SPIN_OFF
    if split.record.adjustment_type == "stock_dividend":
        return SPLIT
    return SPLIT if recognised_split_ratio(split.record.factor, rule) is not None else ODD_RATIO
