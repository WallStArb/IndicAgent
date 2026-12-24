"""Dividend kernels: the trailing dividend yield (todo 584 item 8).

One stored column, `dividend_yield`, computed on the daily reference grid and broadcast to
every timeframe by date (the beta cadence contract). The definition is the pinned spec's,
verbatim (docs/plans/2026-10-28-pre-rebuild-feature-additions-draft.md, item 8):

- `dividend_yield[t]` = sum of dividend_events amount over the trailing
  `feature.dividend_yield.window` (default 252, [conventional] trailing twelve months) grid
  dates divided by close[t]. A date takes the first coverage source, in the research snapshot's
  order (Yahoo, then Massive: `dividends.COVERAGE_SOURCES`), whose span minus its recorded gaps
  covers it, and that source's events: under Yahoo one event per ex-date, Yahoo amount first
  with IBKR fallback (the view's documented naive default; 606 of 42,926 two-source events
  disagree beyond rounding, bounded except part-stock specials); under Massive its own amounts,
  and a date with a Massive event declared after its ex-date is unknown (not knowable there).
  Massive serves amounts as declared, so they are put on the close's split basis first
  (`split_adjusted_amounts`); undivided, every date before a later split read inflated or
  deflated by the factor, a lookahead. A Yahoo or IBKR amount carries the splits known when it was
  captured and is divided by the later ones.
  Outside every coverage the window is unknown, never zero: the builder supplies NaN for
  out-of-coverage dates and a window holding one is NaN (no_fill). 0.0 over a fully covered
  window is measured (zero_is_state). Before todo 684 the stored column read Yahoo only, so
  a name only Massive covers was all NaN while the snapshot counted it covered.

`days_to_ex_dividend` is NOT in this pass: `dividend_events` and `dividend_events_reconciled`
carry ex-date, amount and prev-close only, with no declaration/announcement timestamp, so
"days to the next ex-date" cannot be computed at t without reading the future (pin-down 3).
It stays research-layer-only until the dividend layer records availability times.

The builder takes the per-date amount series as supplied input; `reconciled_amounts` applies the
coverage rule to it, and the queries are service-side wiring (`build_daily_records`). The supplied mapping carries the
reconciled per-date amount: the amount on an ex-date, 0.0 on a covered date with no event,
and NaN (or no entry) on a date outside `dividend_event_coverage`; a missing key is unknown,
never 0.0. The trailing window runs over the symbol's own daily bars (the finite rows of the
daily reference grid), the `build_symbol_beta_series` convention. A window is full-window
only: NaN until it fills, NaN while it holds an unknown date, and a measured 0.0 is stored
(zero_is_state). A history-dependent statistic appends only values computed over its own full
declared window (D1 rule 5); never a 0.0 fill.
"""

from __future__ import annotations

import dataclasses
import math
from bisect import bisect_left
from collections import deque
from datetime import date
from typing import TYPE_CHECKING

import numpy as np

from src.intelligence.features.contract.registry import Alignment, ExternalInput, Kernel
from src.intelligence.features.kernels._primitives import EPS
from src.intelligence.features.kernels.macro import _grid_bars

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from src.intelligence.features.feature_factory_config import FeatureFactoryConfig


def _require_window(config: FeatureFactoryConfig) -> int:
    """The declared trailing window, at least 2 (a one-date sum is an event lookup, not a
    trailing window), else ValueError."""
    window = config.dividend_yield_window
    if window < 2:
        raise ValueError(f"dividend_yield window must be >= 2, got {window}")
    return window


def build_dividend_yield_series(
    symbol_1d_bars: list[dict],
    dividend_amounts: Mapping[date, float],
    config: FeatureFactoryConfig,
) -> dict:
    """date -> dividend_yield for one symbol over its daily bars; NaN is unknown, never 0.0.

    The trailing window sums the supplied per-date amounts over the symbol's own bar dates
    (one value per date, already reconciled to one event per ex-date by the wiring) and
    divides by that date's close. A window holding one NaN (an out-of-coverage or missing
    date) is NaN until the unknown date leaves it; a non-positive close divides nothing.
    """
    window = _require_window(config)

    amounts: deque = deque(maxlen=window)
    result: dict = {}

    for bar in symbol_1d_bars:
        d = bar["ts"].date()
        amounts.append(float(dividend_amounts.get(d, math.nan)))
        value = math.nan
        if len(amounts) == window:
            window_arr = np.asarray(amounts)
            close = float(bar["close"])
            if not bool(np.isnan(window_arr).any()) and close > EPS:
                value = float(np.sum(window_arr)) / close
        result[d] = value

    return result


def split_adjusted_amounts(
    amounts: Mapping[date, float], splits: Sequence[tuple[date, float]]
) -> dict[date, float]:
    """As-declared per-share amounts on the split basis of the canonical close: each amount
    divided by the factor of every market split (effective_date, old-scale / new-scale factor)
    whose effective_date, the last day on the old scale, is on or after its ex-date: the rule
    the close of that date is divided by (daily_rule.split_scale). `splits` are the ones the
    amounts do not carry yet: all of them for Massive (served as declared), those effective on
    or after the capture date for a Yahoo or IBKR row."""
    if any(not (math.isfinite(factor) and factor > 0) for _, factor in splits):
        raise ValueError(f"unusable split factor in {list(splits)!r}")
    ordered = sorted(splits)
    return {
        ex_date: float(amount) / math.prod(f for effective, f in ordered if ex_date <= effective)
        for ex_date, amount in amounts.items()
    }


@dataclasses.dataclass(frozen=True)
class CoverageSource:
    """One dividend source's claim on a symbol: its `dividend_event_coverage` span, the gaps
    inside it (`dividend_event_coverage_gap`), one amount per ex-date, and the ex-dates that are
    not knowable at their own date (declared after them)."""

    span: tuple[date, date]
    amounts: Mapping[date, float]
    gaps: tuple[tuple[date, date], ...] = ()
    unknowable: frozenset[date] = frozenset()
    # ex-date -> (yield to apply, unconfirmed yield), as the research dividend grid reads it.
    yields: Mapping[date, tuple[float, float]] = dataclasses.field(default_factory=dict)

    def covers(self, d: date) -> bool:
        lo, hi = self.span
        return lo <= d <= hi and not any(a <= d <= b for a, b in self.gaps)


def coverage_sources(
    order: Sequence[str],
    spans: Mapping[str, tuple[date, date]],
    gaps: Mapping[str, Iterable[tuple[date, date]]],
    amounts: Mapping[str, Mapping[date, float]],
    unknowable: Mapping[str, Iterable[date]],
    yields: Mapping[str, Mapping[date, tuple[float, float]]] | None = None,
) -> list[CoverageSource]:
    """One symbol's coverage sources in `order`, each source with a span (the others have no
    claim): the one assembly the factory's stored yield and the column screen's clock share."""
    return [
        CoverageSource(
            spans[src],
            amounts.get(src, {}),
            tuple(sorted(gaps.get(src, ()))),
            frozenset(unknowable.get(src, ())),
            (yields or {}).get(src, {}),
        )
        for src in order
        if src in spans
    ]


def event_yields(
    yahoo_yield: float | None,
    ibkr_yield: float | None,
    ibkr_prev_close: float | None,
    rel_tolerance: float,
    noise_margin: float,
) -> tuple[float, float]:
    """(yield to apply, unconfirmed yield) for one reconciled ex-date: the rule of
    research.dividends.resolve_event, restated here because an import would put the research
    package in the rebuild code key. A unit test binds the two."""
    if yahoo_yield is not None and ibkr_yield is not None:
        if ibkr_prev_close is None:
            raise ValueError("an IBKR yield needs its prior close")
        bound = noise_margin * 0.02 / ibkr_prev_close
        if abs(ibkr_yield - yahoo_yield) <= max(rel_tolerance * yahoo_yield, bound):
            return yahoo_yield, 0.0
        return ibkr_yield, max(ibkr_yield, yahoo_yield)
    y = yahoo_yield if yahoo_yield is not None else ibkr_yield
    if y is None:
        raise ValueError("an event needs at least one source's yield")
    return y, y


def reconciled_amounts(
    bar_dates: Iterable[date],
    sources: Sequence[CoverageSource],
    suspect_yield: float | None = None,
) -> dict[date, float]:
    """The per-date amount series `build_dividend_yield_series` takes, for one symbol.

    `sources` in precedence order (Yahoo, then Massive, as the research snapshot's
    `dividend_grid`): a bar date belongs to the first source that covers it and is 0.0 there,
    plus the amounts of that source's events whose ex-date falls on it (an ex-date without a
    bar goes to the next bar; one before the first or after the last bar is ignored). An
    unknowable event makes its date NaN. So does a suspect date under `suspect_yield`, judged as
    research.dividends.total_return judges it: an unconfirmed yield above it, or yields summing
    to 1. The panel splits the name there, so no window may hold that date. A date no source covers, or any date of a symbol with
    no source, is NaN (unknown, never 0.0).
    """
    dates = sorted(bar_dates)
    owner: dict[date, int] = {}
    for k, source in enumerate(sources):
        for d in dates:
            if d not in owner and source.covers(d):
                owner[d] = k
    amounts = {d: (0.0 if d in owner else math.nan) for d in dates}

    def landing(k: int, ex_date: date) -> date | None:
        """The bar date of source k's event, or None if k does not own it."""
        position = bisect_left(dates, ex_date)
        if not dates or ex_date < dates[0] or position == len(dates):
            return None
        return dates[position] if owner.get(dates[position]) == k else None

    for k, source in enumerate(sources):
        for ex_date, amount in sorted(source.amounts.items()):
            at = landing(k, ex_date)
            if at is not None:
                unknown = ex_date in source.unknowable
                amounts[at] = math.nan if unknown else amounts[at] + float(amount)
    if suspect_yield is None:
        return amounts
    total: dict[date, float] = {}
    for k, source in enumerate(sources):
        for ex_date, (applied, unconfirmed) in source.yields.items():
            at = landing(k, ex_date)
            if at is None or ex_date in source.unknowable:
                continue
            total[at] = total.get(at, 0.0) + applied
            if unconfirmed > suspect_yield or total[at] >= 1.0:
                amounts[at] = math.nan
    return amounts


_DIVIDEND_GRID_OUTPUTS: tuple[str, ...] = ("_dy_dividend_yield",)


def _compute_dividend_yield_daily(x, config):
    ts_dt = x["ts_dt"]
    closes = np.asarray(x["ref_sym_close"], dtype=float)
    # The amount column keeps its NaN (out-of-coverage) on the symbol's own dates; holes in
    # the symbol's close column never enter the window (the builder runs on its own bars).
    amounts_by_date = {
        ts_dt[i].date(): float(x["ref_dividend_amount"][i])
        for i in np.flatnonzero(np.isfinite(closes))
    }
    records = build_dividend_yield_series(_grid_bars(ts_dt, closes), amounts_by_date, config)
    out = {name: np.full(len(ts_dt), np.nan) for name in _DIVIDEND_GRID_OUTPUTS}
    for i, stamp in enumerate(ts_dt):
        value = records.get(stamp.date())
        if value is not None:
            for name in _DIVIDEND_GRID_OUTPUTS:
                out[name][i] = value
    return out


EXTERNAL_INPUTS = (
    ExternalInput("ext_dividend_yield", np.dtype(np.float64), Alignment.DAILY_ASOF_CLOSE),
    # The reconciled per-date dividend amount on the daily reference grid: the amount on an
    # ex-date, 0.0 on a covered date with no event, NaN outside dividend_event_coverage. The
    # wiring builds it; only this module's daily-grid kernel reads it.
    ExternalInput("ref_dividend_amount", np.dtype(np.float64), Alignment.DAILY_REFERENCE_GRID),
)


def _compute_dividend_yield_pass_through(x, config):
    return {"dividend_yield": np.asarray(x["ext_dividend_yield"], dtype=np.float64).copy()}


KERNELS = (
    Kernel(
        name="dividend_yield_daily",
        outputs=_DIVIDEND_GRID_OUTPUTS,
        inputs=("ts_dt", "ref_sym_close", "ref_dividend_amount"),
        # The spec's pinned memory: window + 1 (the amounts' trailing window plus the close).
        memory=lambda c: c.dividend_yield_window + 1,
        compute=_compute_dividend_yield_daily,
    ),
    Kernel(
        name="dividend_yield_pass_through",
        outputs=("dividend_yield",),
        inputs=("ext_dividend_yield",),
        # Pass-through, the macro_pass_through contract: warmup and the coverage NaN are the
        # builder's own discipline.
        memory=lambda config: 0,
        compute=_compute_dividend_yield_pass_through,
        zero_is_state=frozenset({"dividend_yield"}),
        # The first row the builder's value exists: the trailing window of amounts is full
        # (todo 674); a member's reach.
        definition=lambda c, tf: c.dividend_yield_window - 1,
    ),
)
