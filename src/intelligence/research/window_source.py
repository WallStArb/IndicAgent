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


# The ranking the writer picked winning bars by (read_raw_params), for the record's parameters.
KIND_SQL = (
    "SELECT code, sort_order FROM controlled_vocabulary "
    "WHERE namespace = 'bar_kind' AND NOT is_deprecated"
)
RECORD_SQL = (
    "SELECT code_key, params, names, off_basis, completed_at FROM session_window_price_build "
    "WHERE split_horizon = $1 AND build_start = $2 AND build_end = $3"
)


def build_refusal(record: Any, symbols: Sequence[str], code_key: str, params: dict) -> str | None:
    """Why the build behind these rows cannot be read (None: it can)."""
    if record is None:
        return "no build record for these rows"
    if record["completed_at"] is None:
        return "the build is not finished"
    if record["code_key"] != code_key:
        return "the build used other code than this tree holds"
    if record["params"] != params:
        return "the build used other parameters than the registry holds"
    missing = sorted(set(symbols) - set(record["names"]))
    if missing:
        return f"the build did not cover {len(missing)} of the panel's names, first {missing[0]}"
    return None


def window_array(
    rows: Sequence[Any],
    dates: np.ndarray,
    symbols: Sequence[str],
    close: np.ndarray,
    *,
    min_bar_share: float,
    start: date,
    end_exclusive: date,
    record: Any,
    code_key: str,
    params: dict,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """(window price [n, m], under-floor mask [n, m], manifest entry) from the table's rows over `dates` and `symbols`,
    checked against the panel's raw `close` (before any total-return scaling)."""
    if not rows:
        raise ValueError("no session_window_price rows for this panel: build the table first")
    # one build: the record checked below is that build's
    builds = {(r["split_horizon"], r["build_start"], r["build_end"]) for r in rows}
    if len(builds) != 1:
        raise ValueError(
            f"session_window_price rows come from {len(builds)} builds "
            "(split_horizon, build_start, build_end): rebuild under one"
        )
    ((split_horizon, begun, built),) = builds
    if begun > start or built < end_exclusive:
        raise ValueError(
            f"session_window_price built over [{begun}, {built}) does not cover "
            f"[{start}, {end_exclusive})"
        )
    refusal = build_refusal(record, symbols, code_key, params)
    if refusal is not None:
        raise ValueError(f"session_window_price refused: {refusal}")
    day = {d: i for i, d in enumerate(dates.astype("datetime64[D]").tolist())}
    col = {s: j for j, s in enumerate(symbols)}
    out = np.full(close.shape, np.nan)
    below = np.zeros(close.shape, dtype=bool)
    moved, named = [], set()
    for r in rows:
        i, j = day.get(r["session_date"]), col[r["symbol"]]
        named.add(j)
        if i is None or close[i, j] != r["daily_close"]:
            moved.append((r["symbol"], r["session_date"]))
            continue
        if r["n_bars"] < min_bar_share * r["n_window_bars"]:
            below[i, j] = True
            continue
        out[i, j] = r["avg_close"]
    if moved:
        raise ValueError(
            f"{len(moved)} session_window_price rows whose daily_close is not the panel's, "
            f"first {moved[0][0]} {moved[0][1]}: rebuild them before this run"
        )
    return (
        out,
        below,
        {
            "split_horizon": str(split_horizon),
            "build_start": str(begun),
            "build_end": str(built),
            "min_bar_share": min_bar_share,
            "name_days_below_floor": int(below.sum()),
            "closes_without_window_price": int((np.isfinite(close) & np.isnan(out)).sum()),
            "code_key": code_key,
            "off_basis": sorted(set(record["off_basis"]) & set(symbols)),
            "names_without_rows": sorted(symbols[j] for j in range(len(symbols)) if j not in named),
        },
    )


def under_floor_by_year(below: np.ndarray, member: np.ndarray, dates: np.ndarray) -> dict:
    """Member name-days with some window bars but under the floor, by year: each is an entry the
    target drops although an order would have part filled (a halt inside the window)."""
    years = dates.astype("datetime64[Y]").astype(int) + 1970
    hit = below & member
    return {str(y): int(hit[years == y].sum()) for y in np.unique(years)}
