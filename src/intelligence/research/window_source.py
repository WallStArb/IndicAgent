"""S0's read of session_window_price (todo 442): the [n, m] window price of a 1d panel.

The table is derived from the canonical bars by services/session_window_price_writer. A stored
daily_close that differs from the panel's means the bars moved since the build, so the read
refuses rather than mixing two bases. A name-day under the spec's floor of window bars is
missing; the target's exit rule (window_target) decides what that costs.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any

import numpy as np

SQL = (
    "SELECT symbol, session_date, avg_close, n_bars, n_window_bars, daily_close, "
    "split_horizon, build_start, build_end FROM session_window_price "
    "WHERE symbol = ANY($1::text[]) AND session_date >= $2 AND session_date < $3"
)


def window_array(
    rows: Sequence[Any],
    dates: np.ndarray,
    symbols: Sequence[str],
    close: np.ndarray,
    *,
    min_bar_share: float,
    start: date,
    end_exclusive: date,
) -> tuple[np.ndarray, dict]:
    """(window price [n, m], manifest entry) from the table's rows over `dates` and `symbols`,
    checked against the panel's raw `close` (before any total-return scaling)."""
    if not rows:
        raise ValueError("no session_window_price rows for this panel: build the table first")
    horizons = {r["split_horizon"] for r in rows}
    if len(horizons) != 1:
        raise ValueError(f"session_window_price carries {len(horizons)} split_horizon values")
    built = min(r["build_end"] for r in rows)
    begun = max(r["build_start"] for r in rows)
    if begun > start or built < end_exclusive:
        raise ValueError(
            f"session_window_price built over [{begun}, {built}) does not cover "
            f"[{start}, {end_exclusive})"
        )
    day = {d: i for i, d in enumerate(dates.astype("datetime64[D]").tolist())}
    col = {s: j for j, s in enumerate(symbols)}
    out = np.full(close.shape, np.nan)
    below, moved, named = 0, [], set()
    for r in rows:
        i, j = day.get(r["session_date"]), col[r["symbol"]]
        named.add(j)
        if i is None or close[i, j] != r["daily_close"]:
            moved.append((r["symbol"], r["session_date"]))
            continue
        if r["n_bars"] < min_bar_share * r["n_window_bars"]:
            below += 1
            continue
        out[i, j] = r["avg_close"]
    if moved:
        raise ValueError(
            f"{len(moved)} session_window_price rows whose daily_close is not the panel's, "
            f"first {moved[0][0]} {moved[0][1]}: rebuild them before this run"
        )
    (split_horizon,) = horizons
    return out, {
        "split_horizon": str(split_horizon),
        "build_start": str(begun),
        "build_end": str(built),
        "min_bar_share": min_bar_share,
        "name_days_below_floor": below,
        "closes_without_window_price": int((np.isfinite(close) & np.isnan(out)).sum()),
        "names_without_rows": sorted(symbols[j] for j in range(len(symbols)) if j not in named),
    }
