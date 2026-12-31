"""The session window price (todo 442): one price a name and session, the mean of the 5-minute
closes from the session's open plus an offset to its close minus an offset.

Pure Ring 1. The caller passes the selected bars already on the split-adjusted basis
(bars/selection and bars/split_rescale, as canonical 5m is built) and the session's canonical daily
bar. Two checks that both carry one split basis: the average lies inside the day's range, and the
session's last traded 5-minute close is near the daily close (a wide range would hide a small
factor). Each row keeps that daily close, so a later re-adjustment of the daily bar shows as a
mismatch for whoever reads the row.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from src.intelligence.bars.selection import Candidate, session_date
from src.intelligence.bars.sessions import nyse_sessions

_BAR = timedelta(minutes=5)


@dataclass(frozen=True)
class WindowPrice:
    symbol: str
    session_date: date
    avg_close: float
    n_bars: int
    n_window_bars: int
    daily_close: float


@dataclass(frozen=True)
class DailyBar:
    low: float
    high: float
    close: float


@dataclass
class WindowOutcome:
    rows: list[WindowPrice] = field(default_factory=list)
    outside_range: list[date] = field(default_factory=list)
    off_close: list[date] = field(default_factory=list)
    no_daily_bar: list[date] = field(default_factory=list)


def window_prices(
    bars: Iterable[Candidate],
    daily_bars: Mapping[date, DailyBar],
    *,
    open_offset_minutes: int,
    close_offset_minutes: int,
    tolerance_bp: float,
    close_tolerance_bp: float,
    split_sized_ratio: float,
) -> WindowOutcome:
    """The window prices of one symbol's bars. A bar counts when it traded (volume above zero) and
    starts inside [open + offset, close - offset). `daily_bars` maps a session to its canonical
    daily bar. An average outside its range by more than `tolerance_bp`, or a last 5-minute close
    off its close by more than `close_tolerance_bp`, is listed, not written; a miss by the
    split-sized ratio or more raises."""
    by_day: dict[date, list[Candidate]] = {}
    for bar in bars:
        if bar.volume is not None and bar.volume > 0:
            by_day.setdefault(session_date(bar.timestamp), []).append(bar)
    out = WindowOutcome()
    if not by_day:
        return out
    sessions: Mapping[date, tuple[datetime, datetime]] = nyse_sessions(min(by_day), max(by_day))
    tolerance = tolerance_bp / 10_000.0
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
        low, high = daily.low, daily.high
        if average >= high * split_sized_ratio or average * split_sized_ratio <= low:
            raise ValueError(
                f"{symbol} {day}: window average {average} against daily range [{low}, {high}] "
                "is a split-sized miss; the two are not on one basis"
            )
        if not low * (1 - tolerance) <= average <= high * (1 + tolerance):
            out.outside_range.append(day)
            continue
        last = max(held, key=lambda b: b.timestamp).close
        if abs(last / daily.close - 1) > close_tolerance_bp / 10_000.0:
            out.off_close.append(day)
            continue
        out.rows.append(
            WindowPrice(symbol, day, average, len(closes), (end - start) // _BAR, daily.close)
        )
    return out
