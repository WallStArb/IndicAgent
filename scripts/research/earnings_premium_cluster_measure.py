"""Control-only measurement for the earnings premium test: the sd of a date's mean residual
return and the correlation of adjacent dates' means, on the placebo window and on random names.

Gate of todo 742 (lead ruling 2026-12-22, declared before any result): the earnings premium is
registered at announcement-date clusters only if the detectable true mean at 80 percent power,
computed from the sd and the adjacent-date correlation measured here, is at most 50 bp
(`REGISTER_AT_MOST_BP`); otherwise the family parks until a wider source exists.

What it reads: the S1 residual forward target of the runner's own path (`compute_residuals`, the
3-session horizon, so row d is the residual log return from the open of d+1 to the open of d+4,
the announcement window) on the daily panel the `daily_residual_h5` spec builds, before
`alpha.validation.oos_start`. It joins no E1 window to a return: the two controls are
  placebo  the announcing names of each date, the window `SHIFT_SESSIONS` sessions later (E1p), and
  random   as many randomly drawn member names as the date has announcing names, the real window,
           `DRAWS` independent draws (seed `SEED`, declared here before any run), each draw one
           realisation per date; the statistics are averaged over draws, the series never.
Both take the dates and the per-date name counts from the held 8-K files; the events are joined to
symbols by ticker string and filing date through `ticker_event_current`, unresolved events dropped
and counted. No write, no ledger row, no look counted (a control is never a member).

Per control it reports the sd of the date means (bp), the lag-1 to lag-`MAX_LAG` autocorrelations
of the date means over consecutive sessions, the effective count (the smaller of the AR(1) and the
Bartlett-weighted counts), and the detectable true mean at 80 percent power at the Bonferroni bar of
`--prior-looks` + 2 looks with the sd estimated (`earnings_premium_power`). The rule reads the
larger detectable mean of the placebo and the random control's mean over draws.

Run (not before 05:00Z on 2026-12-22 and after the step 1 scan exit line; the S0 build is the
read, a heavy-ish one: expect minutes to tens of minutes and several GB, unmeasured):

    .venv/bin/python -m scripts.research.earnings_premium_cluster_measure \
        data/massive/reference/filings_8k_text/20261219 [--snapshot <built panel dir>]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

import numpy as np

from scripts.research.earnings_event_coverage_read import (
    SPANS_SQL,
    events_from_capture,
    resolve_symbol,
)
from scripts.research.earnings_premium_power import bar, detectable_bp
from src.intelligence.earnings_event import EarningsEvent

SEED = 20261222
DRAWS = 20
SHIFT_SESSIONS = 63
HORIZON = 3
MAX_LAG = 20
REGISTER_AT_MOST_BP = 50.0
SCORED_YEARS = (2010, 2011, 2012, 2020, 2021, 2022, 2023, 2024, 2025)
SPEC_PATH = "research/specs/daily_residual_h5.yaml"


def announcement_rows(
    events: Sequence[EarningsEvent],
    spans: Mapping[str, Sequence[tuple[str, date, date | None]]],
    sessions: np.ndarray,
    symbol_col: Mapping[str, int],
    years: Sequence[int] = SCORED_YEARS,
) -> tuple[dict[int, list[int]], dict[str, int]]:
    """{panel row of the filing session: [panel columns of the names announcing]} for events filed
    in `years`, and the counts of events dropped (unresolved ticker, no such session, no column)."""
    rows: dict[int, set[int]] = defaultdict(set)
    dropped = {"unresolved_ticker": 0, "not_a_session": 0, "not_in_panel": 0}
    for event in events:
        if event.filing_date.year not in years:
            continue
        symbol = resolve_symbol(spans, event.ticker, event.filing_date)
        if symbol is None:
            dropped["unresolved_ticker"] += 1
            continue
        row = int(np.searchsorted(sessions, np.datetime64(event.filing_date)))
        if row >= len(sessions) or sessions[row] != np.datetime64(event.filing_date):
            dropped["not_a_session"] += 1
            continue
        col = symbol_col.get(symbol)
        if col is None:
            dropped["not_in_panel"] += 1
            continue
        rows[row].add(col)
    return {r: sorted(c) for r, c in sorted(rows.items())}, dropped


def placebo_means(fwd: np.ndarray, by_row: Mapping[int, Sequence[int]], shift: int) -> np.ndarray:
    """Per announcement row: the mean target of the announcing names `shift` rows later (NaN when
    the shifted row is past the end or no name has a finite target). Length S, NaN elsewhere."""
    out = np.full(len(fwd), np.nan)
    for row, cols in by_row.items():
        if row + shift >= len(fwd):
            continue
        values = fwd[row + shift, list(cols)]
        values = values[np.isfinite(values)]
        if len(values):
            out[row] = values.mean()
    return out


def random_means(
    fwd: np.ndarray, by_row: Mapping[int, Sequence[int]], draws: int, seed: int
) -> np.ndarray:
    """[draws, S]: per announcement row, the mean target of as many random finite names as the row
    has announcing names, the real window (row d). NaN elsewhere."""
    rng = np.random.default_rng(seed)
    out = np.full((draws, len(fwd)), np.nan)
    for row, cols in by_row.items():
        finite = np.flatnonzero(np.isfinite(fwd[row]))
        k = min(len(cols), len(finite))
        if k == 0:
            continue
        for draw in range(draws):
            out[draw, row] = fwd[row, rng.choice(finite, size=k, replace=False)].mean()
    return out


def autocorrelations(series: np.ndarray, max_lag: int = MAX_LAG) -> list[float]:
    """Lag-k Pearson correlation of a session-indexed series with NaN gaps, over the pairs whose
    two ends are both present (so only consecutive sessions pair at lag 1)."""
    out = []
    for lag in range(1, max_lag + 1):
        a, b = series[:-lag], series[lag:]
        ok = np.isfinite(a) & np.isfinite(b)
        if ok.sum() < 3 or a[ok].std() == 0 or b[ok].std() == 0:
            out.append(float("nan"))
        else:
            out.append(float(np.corrcoef(a[ok], b[ok])[0, 1]))
    return out


def effective_count(n: int, acf: Sequence[float]) -> int:
    """The smaller of the AR(1) count n (1 - r1) / (1 + r1) and the Bartlett-weighted count
    n / (1 + 2 sum (1 - k / (L + 1)) r_k); never above n, never below 3. A negative or missing
    correlation counts as zero (the count is never raised above n)."""
    usable = [max(0.0, r) if np.isfinite(r) else 0.0 for r in acf]
    r1 = usable[0]
    ar1 = n * (1.0 - r1) / (1.0 + r1)
    length = len(usable)
    bartlett = n / (1.0 + 2.0 * sum((1.0 - k / (length + 1)) * r for k, r in enumerate(usable, 1)))
    return max(3, int(round(min(float(n), ar1, bartlett))))


def measure(means: np.ndarray, looks: int) -> dict:
    """sd of the date means (bp), autocorrelations, effective count and detectable mean (bp)."""
    present = means[np.isfinite(means)]
    sd_bp = float(present.std(ddof=1)) * 1e4
    acf = autocorrelations(means)
    effective = effective_count(len(present), acf)
    critical = bar(looks, 0.05, effective, estimated_sd=True)
    return {
        "dates": int(len(present)),
        "date_mean_sd_bp": round(sd_bp, 1),
        "autocorrelation_lag1": round(acf[0], 3),
        "autocorrelation_lag1_to_max": [round(r, 3) for r in acf],
        "effective_count": effective,
        "critical_value": round(critical, 3),
        "detectable_bp_at_80_percent": round(
            detectable_bp(sd_bp, effective, critical, estimated_sd=True), 1
        ),
    }


def verdict(placebo: Mapping, random: Mapping) -> dict:
    """The rule reads the larger of the placebo's detectable mean and the random control's mean of
    draws."""
    worst = max(placebo["detectable_bp_at_80_percent"], random["detectable_bp_at_80_percent"])
    return {
        "worst_detectable_bp": worst,
        "register_at_most_bp": REGISTER_AT_MOST_BP,
        "register_at_date_clusters": worst <= REGISTER_AT_MOST_BP,
    }


def _random_summary(draw_means: np.ndarray, looks: int) -> dict:
    """The random control over its draws: the mean of each statistic across draws, the worst draw's
    detectable mean. A draw is one realisation per date, as the real test has; the draws are never
    averaged into one series (that would shrink the sampling noise by the square root of the draws).
    """
    per_draw = [measure(draw_means[i], looks) for i in range(len(draw_means))]
    keys = (
        "date_mean_sd_bp",
        "autocorrelation_lag1",
        "effective_count",
        "detectable_bp_at_80_percent",
    )
    return {
        "draws": len(per_draw),
        "mean_of_draws": {k: round(float(np.mean([d[k] for d in per_draw])), 3) for k in keys},
        "worst_draw_detectable_bp": max(d["detectable_bp_at_80_percent"] for d in per_draw),
    }


async def _panel_and_spans(args):
    from src.config.settings import Settings
    from src.core.database_manager import connect_with_codecs
    from src.intelligence.research import dividends, store, transforms
    from src.intelligence.research import panel as panel_mod
    from src.intelligence.research.runner import (
        FACTOR_SPECS,
        _default_build,
        _prepare_panel,
        _require_current_distributions,
        compute_residuals,
    )
    from src.intelligence.research.spec import load_spec_from_file

    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    spec = load_spec_from_file(Path(SPEC_PATH)).model
    path = (
        Path(args.snapshot)
        if args.snapshot
        else await _default_build(dsn, Path(args.snapshot_dir), spec)
    )
    digest = store.verify(path)
    panel = panel_mod.load(path)
    await _require_current_distributions(dsn, panel.manifest, panel.symbols)
    panel, _ = _prepare_panel(
        spec, panel, source_hash=digest, symbols=None, grid=dividends.load_grid(path)
    )
    residuals = compute_residuals(
        panel,
        horizon=HORIZON,
        factor_spec=FACTOR_SPECS[spec.factor_spec],
        transform=transforms.resolve(spec.panel.transform),
    )
    conn = await connect_with_codecs(dsn)
    try:
        async with conn.transaction(readonly=True):
            span_rows = await conn.fetch(SPANS_SQL)
    finally:
        await conn.close()
    spans: dict[str, list[tuple[str, date, date | None]]] = defaultdict(list)
    for row in span_rows:
        spans[row["ticker"]].append((row["symbol"], row["valid_from"], row["valid_to"]))
    return panel, residuals.fwd, spans, str(digest)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture", type=Path)
    parser.add_argument("--snapshot", default=None, help="reuse a built panel snapshot directory")
    parser.add_argument("--snapshot-dir", default="logs/research/snapshots")
    parser.add_argument("--prior-looks", type=int, default=1897)
    parser.add_argument("--added-series", type=int, default=2)
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args(argv)
    if not args.capture.is_dir():
        print(f"not a directory: {args.capture}", file=sys.stderr)
        return 2
    from src.intelligence.research import snapshot

    panel, fwd, spans, digest = asyncio.run(_panel_and_spans(args))
    sessions = snapshot.session_dates(panel)
    symbol_col = {s: i for i, s in enumerate(panel.symbols)}
    oos_start = date.fromisoformat(str(panel.manifest["end_exclusive"]))
    events = events_from_capture(args.capture, oos_start)
    by_row, dropped = announcement_rows(events, spans, sessions, symbol_col)
    looks = args.prior_looks + args.added_series
    placebo = measure(placebo_means(fwd, by_row, SHIFT_SESSIONS), looks)
    random = _random_summary(random_means(fwd, by_row, DRAWS, SEED), looks)
    print(
        json.dumps(
            {
                "snapshot": digest,
                "announcement_dates": len(by_row),
                "dropped_events": dropped,
                "placebo_shifted_63_sessions": placebo,
                "random_matched_counts": random,
                "verdict": verdict(placebo, random["mean_of_draws"]),
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
