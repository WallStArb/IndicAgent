"""The book's forward return on the session window price (todo 442; lead rulings 2026-12-30).

fwd[t] = ln(exit / window[t+1]), the mean 5-minute price away from the open and close of the
session after the signal, to the same price `horizon` sessions later. A missing price is decided
by rule, never dropped silently:

- no entry price: no return (the order did not fill);
- no window price at exit: that session's daily close (it traded, so no extension);
- no trade that session: the first daily close of the next `exit_wait` sessions;
- none either: the last daily close from the entry session on;
- a row whose span runs past the panel: no return, so a truncated search never reads as a
  delisting.

A delayed return stays on its own row. Pure.
"""

from __future__ import annotations

import numpy as np

# Dollar volume under which a name's late exits are printed on their own line (lead 2026-12-30).
THIN_DOLLAR_VOLUME = 2_500_000.0
SEGMENT = "~"  # dividends.SEGMENT_SEPARATOR: a total-return split names its later segment

(
    ON_TIME,
    SAME_DAY_CLOSE,
    DELAYED_CLOSE,  # the only branch that exits after the due session
    LAST_CLOSE,
    NO_ENTRY,
    NO_EXIT,
    TRUNCATED,
) = range(7)


def target_span(horizon: int, exit_wait: int) -> int:
    """Rows the target at t reaches past t: the purge, embargo and null memory term."""
    return 1 + horizon + exit_wait


def window_returns(
    window: np.ndarray, close: np.ndarray, *, horizon: int, exit_wait: int
) -> tuple[np.ndarray, np.ndarray]:
    """(returns [n, m], branch code [n, m]) of 1d window and close prices, NaN where missing."""
    if horizon < 1 or exit_wait < 0:
        raise ValueError(f"horizon {horizon} must be >= 1 and exit_wait {exit_wait} >= 0")
    n = window.shape[0]
    rows = max(n - target_span(horizon, exit_wait), 0)
    ret = np.full(window.shape, np.nan)
    branch = np.full(window.shape, TRUNCATED, dtype=np.int8)
    entry = window[1 : rows + 1]
    due = slice(1 + horizon, rows + 1 + horizon)
    exit_price = window[due].copy()
    codes = np.full(entry.shape, ON_TIME, dtype=np.int8)

    def fill(price: np.ndarray, code: int) -> None:
        use = ~np.isfinite(exit_price) & np.isfinite(price)
        exit_price[use] = price[use]
        codes[use] = code

    fill(close[due], SAME_DAY_CLOSE)
    for k in range(1, exit_wait + 1):
        fill(close[1 + horizon + k : rows + 1 + horizon + k], DELAYED_CLOSE)
    # latest first, so the first fill is the last close held
    for k in range(horizon - 1, -1, -1):
        fill(close[1 + k : rows + 1 + k], LAST_CLOSE)
    codes[~np.isfinite(exit_price)] = NO_EXIT
    filled = np.isfinite(entry)
    with np.errstate(invalid="ignore", divide="ignore"):
        ret[:rows] = np.where(filled, np.log(exit_price / entry), np.nan)
    branch[:rows] = np.where(filled, codes, NO_ENTRY)
    return ret, branch


def exit_cases(
    window: np.ndarray,
    close: np.ndarray,
    symbols: tuple[str, ...],
    *,
    horizon: int,
    exit_wait: int,
) -> dict[str, np.ndarray]:
    """[n, m] flags of how the entry of each signal row got out, one per exit case."""
    branch = window_returns(window, close, horizon=horizon, exit_wait=exit_wait)[1]
    return _cases(branch, close, symbols, horizon=horizon, exit_wait=exit_wait)


def _cases(
    branch: np.ndarray,
    close: np.ndarray,
    symbols: tuple[str, ...],
    *,
    horizon: int,
    exit_wait: int,
) -> dict[str, np.ndarray]:
    """A last-close exit is split by why: the column is a total-return segment that ends, the
    name trades again after the span (halted), or it never does (stopped)."""
    span = target_span(horizon, exit_wait)
    rows = max(len(close) - span, 0)
    # any close strictly after the span of row t
    later = np.zeros(close.shape, dtype=bool)
    seen = np.maximum.accumulate(np.isfinite(close)[::-1], axis=0)[::-1]
    later[:rows] = seen[span : rows + span]
    names = set(symbols)
    ends = np.array([f"{base}{SEGMENT}{k + 1}" in names for base, k in map(_segment, symbols)])
    last = branch == LAST_CLOSE
    return {
        "on_time": branch == ON_TIME,
        "same_day_close": branch == SAME_DAY_CLOSE,
        "delayed_close": branch == DELAYED_CLOSE,
        # `later` looks inside the column only, so a split end never has one
        "split_segment_end": last & ends & ~later,
        "halted_trades_again": last & later,
        "stopped_trading": last & ~ends & ~later,
    }


def availability(
    window: np.ndarray,
    close: np.ndarray,
    member: np.ndarray,
    dates: np.ndarray,
    *,
    horizon: int,
    exit_wait: int,
    dollar_volume: np.ndarray | None,
    symbols: tuple[str, ...],
) -> dict:
    """What the exit rule does to the members' entries, by year: availability only, no return.
    `late_exit_share` is the entries that are really out later than due: waited for, or halted
    past the wait."""
    branch = window_returns(window, close, horizon=horizon, exit_wait=exit_wait)[1]
    n = len(dates)
    rows = max(n - target_span(horizon, exit_wait), 0)
    traded = np.isfinite(close)
    cases = _cases(branch, close, symbols, horizon=horizon, exit_wait=exit_wait)
    late = cases["delayed_close"] | cases["halted_trades_again"]
    # the entry is the session after the signal row
    entered = np.zeros(close.shape, dtype=bool)
    entered[:rows] = member[:rows]
    entry_priced = entered & (branch != NO_ENTRY)
    thin = None if dollar_volume is None else dollar_volume < THIN_DOLLAR_VOLUME
    years = dates.astype("datetime64[Y]").astype(int) + 1970

    def share(hit: np.ndarray, of: np.ndarray) -> float | None:
        total = int(of.sum())
        return None if total == 0 else int((hit & of).sum()) / total

    by_year = {}
    for year in np.unique(years):
        here = (years == year)[:, None]
        of = entry_priced & here
        held = member & traded & here
        by_year[str(year)] = {
            "entered": int(of.sum()),
            "no_entry_share": share(branch == NO_ENTRY, entered & traded & here),
            "no_exit": int(((branch == NO_EXIT) & of).sum()),
            "exits": {name: int((hit & of).sum()) for name, hit in cases.items()},
            "late_exit_share": share(late, of),
            "late_exit_share_under_thin_floor": None if thin is None else share(late, of & thin),
            "member_days_without_window_price": share(~np.isfinite(window), held),
        }
    return {"by_year": by_year}


def over_ceiling(report: dict, *, late: float, unpriced: float) -> list[str]:
    """The years that break the spec's declared ceilings."""
    out = []
    for year, row in report["by_year"].items():
        if (row["late_exit_share"] or 0.0) > late:
            out.append(f"{year}: late exit share {row['late_exit_share']:.4f} over {late}")
        missing = row["member_days_without_window_price"] or 0.0
        if missing > unpriced:
            out.append(
                f"{year}: {missing:.4f} of member days without a window price, over {unpriced}"
            )
    return out


def _segment(symbol: str) -> tuple[str, int]:
    """(name, segment number) of a total-return column; a symbol may itself hold the separator."""
    stem, _, suffix = symbol.rpartition(SEGMENT)
    return (stem, int(suffix)) if stem and suffix.isdigit() else (symbol, 0)
