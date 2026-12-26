"""Massive's split list: parse a record and map it to the name that held the ticker.

Pure. The capture is taken and loaded by
``scripts/infrastructure/massive/massive_reference_capture.py``. Massive files spin-offs as
``forward_split`` records, so a record is a share-count split only when its ratio is one a board
declares, or when the vendor calls it a stock dividend (todo 516).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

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
class MappedSplit:
    symbol: str
    record: VendorSplitRecord


def parse_record(row: Mapping) -> VendorSplitRecord:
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
