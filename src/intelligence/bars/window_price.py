"""The session window price (todo 442): one price a name and session, the mean of the 5-minute
closes from the session's open plus an offset to its close minus an offset.

Pure Ring 1. The caller passes the selected bars already on the split-adjusted basis
(bars/selection and bars/split_rescale, as canonical 5m is built) and the session's canonical daily
bar. Two checks that both carry one split basis. The average is nowhere near outside the day's
range. And the session's last traded 5-minute close does not differ from the daily close by one
steady ratio session after session, which a small factor inside a wide range would (a single day's
gap is a closing-auction move and is only counted). Either fault raises BasisMismatch. Each row
keeps the daily close, so a later re-adjustment of the daily bar shows as a mismatch for whoever
reads the row.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from src.intelligence.bars.selection import Candidate, session_date
from src.intelligence.bars.sessions import nyse_sessions

_BAR = timedelta(minutes=5)


# The files that define a stored price: a build record carries their hash, and S0 refuses a build
# made by other code.
CODE_FILES = (
    "src/intelligence/bars/window_price.py",
    "src/intelligence/bars/selection.py",
    "src/intelligence/bars/sessions.py",  # the window's open and close times
    "src/intelligence/bars/split_rescale.py",  # the split factors
    "services/bar_selection.py",
    "services/session_window_price_writer.py",
)
# The registry keys of a build's parameters, by WindowParams field.
PARAM_KEYS = {
    "open_offset_minutes": "infra.bars.window_price.open_offset_minutes",
    "close_offset_minutes": "infra.bars.window_price.close_offset_minutes",
    "tolerance_bp": "infra.bars.window_price.range_tolerance_bp",
    "close_tolerance_bp": "infra.bars.window_price.close_tolerance_bp",
    "close_run_sessions": "infra.bars.window_price.close_run_sessions",
    "split_sized_ratio": "infra.bars.split_gap.min_ratio",
}


def recorded_params(values: Mapping, kind_order: Mapping[str, int]) -> dict:
    """A build record's parameters: the WindowParams fields and the vocabulary ranking of the
    source kinds, which picks the winning bar."""
    return {**values, "kind_order": dict(kind_order)}


def build_code_key(root: Path | None = None) -> str:
    """sha256 over CODE_FILES under `root` (this repository by default)."""
    base = Path(__file__).resolve().parents[3] if root is None else root
    digest = hashlib.sha256()
    for path in CODE_FILES:
        digest.update(path.encode() + b"\0" + (base / path).read_bytes() + b"\0")
    return digest.hexdigest()


class BasisMismatch(ValueError):
    """The 5-minute and daily bars of one name are not on one split basis."""


@dataclass(frozen=True)
class WindowPrice:
    symbol: str
    session_date: date
    avg_close: float
    n_bars: int
    n_window_bars: int
    daily_close: float
    vendor: str  # one session is one vendor's (selection's session rule)
    kind: str


@dataclass(frozen=True)
class DailyBar:
    low: float
    high: float
    close: float


@dataclass
class WindowOutcome:
    rows: list[WindowPrice] = field(default_factory=list)
    outside_range: list[date] = field(default_factory=list)
    off_close: list[date] = field(default_factory=list)  # written; counted only
    no_daily_bar: list[date] = field(default_factory=list)


def window_prices(
    bars: Iterable[Candidate],
    daily_bars: Mapping[date, DailyBar],
    *,
    open_offset_minutes: int,
    close_offset_minutes: int,
    tolerance_bp: float,
    close_tolerance_bp: float,
    close_run_sessions: int,
    split_sized_ratio: float,
) -> WindowOutcome:
    """The window prices of one symbol's bars. A bar counts when it traded (volume above zero) and
    starts inside [open + offset, close - offset). `daily_bars` maps a session to its canonical
    daily bar. An average outside its range by more than `tolerance_bp` is listed, not written. A
    last 5-minute close off the daily close by more than `close_tolerance_bp` is listed and still
    written. BasisMismatch: an average outside the range by `split_sized_ratio`, or
    `close_run_sessions` sessions in a row off the close by the ratio of the first of them
    (within the tolerance)."""
    by_day: dict[date, list[Candidate]] = {}
    for bar in bars:
        if bar.volume is not None and bar.volume > 0:
            by_day.setdefault(session_date(bar.timestamp), []).append(bar)
    out = WindowOutcome()
    if not by_day:
        return out
    sessions: Mapping[date, tuple[datetime, datetime]] = nyse_sessions(min(by_day), max(by_day))
    tolerance = tolerance_bp / 10_000.0
    close_tolerance = close_tolerance_bp / 10_000.0
    first_ratio, run_length = 1.0, 0
    for day, held in sorted(by_day.items()):
        if day not in sessions:
            continue
        opened, closed = sessions[day]
        start = opened + timedelta(minutes=open_offset_minutes)
        end = closed - timedelta(minutes=close_offset_minutes)
        closes = [b.close for b in held if start <= b.timestamp < end]
        if not closes:
            continue
        symbol = held[0].symbol
        average = sum(closes) / len(closes)
        if day not in daily_bars:
            out.no_daily_bar.append(day)
            continue
        daily = daily_bars[day]
        last = max(held, key=lambda b: b.timestamp).close
        ratio = last / daily.close
        if abs(ratio - 1) <= close_tolerance:
            run_length = 0
        else:
            if run_length and abs(ratio / first_ratio - 1) <= close_tolerance:
                run_length += 1
            else:
                first_ratio, run_length = ratio, 1
            if run_length >= close_run_sessions:
                raise BasisMismatch(
                    f"{symbol} {day}: the last 5-minute close is {ratio:.4f} of the daily close "
                    f"for {run_length} sessions; the two are not on one basis"
                )
        low, high = daily.low, daily.high
        if average >= high * split_sized_ratio or average * split_sized_ratio <= low:
            raise BasisMismatch(
                f"{symbol} {day}: window average {average} against daily range [{low}, {high}] "
                "is a split-sized miss; the two are not on one basis"
            )
        if not low * (1 - tolerance) <= average <= high * (1 + tolerance):
            out.outside_range.append(day)
            continue
        if run_length:
            out.off_close.append(day)
        out.rows.append(
            WindowPrice(
                symbol,
                day,
                average,
                len(closes),
                -((start - end) // _BAR),  # bars starting inside: rounded up
                daily.close,
                held[0].vendor,
                held[0].kind,
            )
        )
    return out
