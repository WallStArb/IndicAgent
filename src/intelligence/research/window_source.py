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


class WindowGrid:
    """The window price [n, m] filled from the table's rows a symbol chunk at a time, so a full
    universe's rows are never held at once. A row is checked against the panel's raw `close`
    (before any total-return scaling)."""

    def __init__(
        self,
        dates: np.ndarray,
        symbols: Sequence[str],
        close: np.ndarray,
        *,
        min_bar_share: float,
    ) -> None:
        self._symbols = list(symbols)
        self._day = {d: i for i, d in enumerate(dates.astype("datetime64[D]").tolist())}
        self._col = {s: j for j, s in enumerate(symbols)}
        self._close = close
        self._share = min_bar_share
        self._out = np.full(close.shape, np.nan)
        self._below = np.zeros(close.shape, dtype=bool)
        self._builds: set = set()
        self._named: set[int] = set()
        self._moved = 0
        self._first_moved: tuple | None = None

    def add(self, rows: Sequence[Any]) -> None:
        for r in rows:
            self._builds.add((r["split_horizon"], r["build_start"], r["build_end"]))
            i, j = self._day.get(r["session_date"]), self._col[r["symbol"]]
            self._named.add(j)
            if i is None or self._close[i, j] != r["daily_close"]:
                self._moved += 1
                self._first_moved = self._first_moved or (r["symbol"], r["session_date"])
                continue
            if r["n_bars"] < self._share * r["n_window_bars"]:
                self._below[i, j] = True
                continue
            self._out[i, j] = r["avg_close"]

    def finish(
        self, *, start: date, end_exclusive: date, record: Any, code_key: str, params: dict
    ) -> tuple[np.ndarray, np.ndarray, dict]:
        """(window price, under-floor mask, manifest entry), or the refusal."""
        if not self._builds:
            raise ValueError("no session_window_price rows for this panel: build the table first")
        # one build: the record checked below is that build's
        if len(self._builds) != 1:
            raise ValueError(
                f"session_window_price rows come from {len(self._builds)} builds "
                "(split_horizon, build_start, build_end): rebuild under one"
            )
        ((split_horizon, begun, built),) = self._builds
        if begun > start or built < end_exclusive:
            raise ValueError(
                f"session_window_price built over [{begun}, {built}) does not cover "
                f"[{start}, {end_exclusive})"
            )
        refusal = build_refusal(record, self._symbols, code_key, params)
        if refusal is not None:
            raise ValueError(f"session_window_price refused: {refusal}")
        if self._moved:
            raise ValueError(
                f"{self._moved} session_window_price rows whose daily_close is not the panel's, "
                f"first {self._first_moved[0]} {self._first_moved[1]}: rebuild them before this run"
            )
        out, symbols = self._out, self._symbols
        return (
            out,
            self._below,
            {
                "split_horizon": str(split_horizon),
                "build_start": str(begun),
                "build_end": str(built),
                "min_bar_share": self._share,
                "name_days_below_floor": int(self._below.sum()),
                "closes_without_window_price": int(
                    (np.isfinite(self._close) & np.isnan(out)).sum()
                ),
                "code_key": code_key,
                "off_basis": sorted(set(record["off_basis"]) & set(symbols)),
                "names_without_rows": sorted(
                    s for j, s in enumerate(symbols) if j not in self._named
                ),
            },
        )


def under_floor_by_year(below: np.ndarray, member: np.ndarray, dates: np.ndarray) -> dict:
    """Member name-days with some window bars but under the floor, by year: each is an entry the
    target drops although an order would have part filled (a halt inside the window)."""
    years = dates.astype("datetime64[Y]").astype(int) + 1970
    hit = below & member
    return {str(y): int(hit[years == y].sum()) for y in np.unique(years)}
