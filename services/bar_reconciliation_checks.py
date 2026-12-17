"""The corpus-wide reconciliation checks of the D7 audit (plan 185-40, data layer integrity design
sections 5 and 6): pure functions over the corpus's inputs across timeframes (route agreement, stray
sources, switches, completeness and masked grid slots, partial daily bars, confirmed spans).
services/bar_reconciliation_audit.py reads the inputs, loops the names and renders the findings as
integrity_monitor rows. The per-name cores are `judge_name_1d` (src/intelligence/bars/integrity_checks.py)
and services/bar_integrity_intraday.py (todo 702 split this file and the intraday core out).
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple

import numpy as np

from services.bar_hold import Hold
from src.intelligence.bars.gap_plan import (
    COVERAGE_ROUTE,
    AnsweredWindows,
    confirmed_empty_spans,
)
from src.intelligence.bars.scrub_rules import SymbolBars
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.sources import (
    CANONICAL_1D_SOURCES,
    GRID_TIMEFRAMES,
)
from src.intelligence.bars.vendor_kind import (
    DERIVED_PAIR,
)
from src.providers.base import VENUE_ROUTE_ALIASES

KIND_TRADES = "smart_trades"  # raw kind of IBKR SMART TRADES (vendor_kind.BAR_KINDS)
KIND_ADJUSTED = "smart_adjusted"  # raw kind of IBKR SMART ADJUSTED_LAST

# The (vendor, kind) pairs the derivation may leave in each derivation-owned timeframe (plan 191-13: canonical rows carry the pair). The retired
# synthetic_fill class is structurally gone: the pair is NOT NULL and no writer produces it.
ALLOWED_PAIRS: dict[str, frozenset[tuple[str, str]]] = {
    "1d": frozenset(CANONICAL_1D_SOURCES),
    **{tf: frozenset({DERIVED_PAIR}) for tf in GRID_TIMEFRAMES},
}

# The venue study verdict's timeframe for each switch (scripts/ops/bars/ops_venue_study.py).
SWITCH_VERDICT_TF = {"venue_bars_1d": "1d", "venue_bars_intraday": "5m"}

# MAD to standard deviation under normality (a mathematical constant).
_MAD_TO_SIGMA = 1.4826


class CheckResult(NamedTuple):
    """A check's finding count and the subjects behind it (for the log and facts)."""

    n_findings: int
    samples: tuple[str, ...]


# ---------------------------------------------------------------------------
# Pure checks
# ---------------------------------------------------------------------------


def check_route_disagreement(
    rows: Iterable[tuple[str, date, str, float]],
    rel: float,
    *,
    listing: Mapping[str, str] | None = None,
) -> CheckResult:
    """Venue-routed closes that differ from the same day's SMART close by more than `rel`.

    rows: (symbol, bar_date, route, close). A venue row with no SMART row for its
    (symbol, date) has nothing to disagree with and is not judged. With `listing`
    (symbol -> SMART's primary exchange) only the listing venue is judged: the D3 study
    found only the listing venue's close matches SMART's (criterion b), so a non-listing
    venue disagreeing is the expected state, not drift. Venue codes are compared through
    VENUE_ROUTE_ALIASES (route ISLAND is primary exchange NASDAQ).
    """
    rows = list(rows)
    smart = {(s, d): c for s, d, route, c in rows if route == COVERAGE_ROUTE}

    def judged(symbol: str, day: date, route: str) -> bool:
        if route == COVERAGE_ROUTE or (symbol, day) not in smart:
            return False
        return listing is None or VENUE_ROUTE_ALIASES.get(route, route) == listing.get(symbol)

    samples = sorted(
        f"{s}|{d.isoformat()}|{route}"
        for s, d, route, c in rows
        if judged(s, d, route) and abs(c / smart[(s, d)] - 1.0) > rel
    )
    return CheckResult(len(samples), tuple(samples))


def check_adjusted_vs_trades(
    pairs: Mapping[str, Sequence[tuple[date, float, float]]],
    explained_dates: set[tuple[str, date]],
    rel: float,
) -> CheckResult:
    """Steps in the ADJUSTED_LAST / TRADES ratio no dividend or corporate action explains.

    pairs: symbol -> date-sorted (date, trades_close, adjusted_close). IBKR scales every
    adjusted close before an ex-date, so a dividend's step lands on the ex-date itself; a
    recorded split's effective_date is the last day on the old scale (corporate_actions.
    SplitInference), the day before its step. A date on either side of the step explains it.
    """
    samples: list[str] = []
    for symbol in sorted(pairs):
        prev: tuple[date, float] | None = None
        for day, trades, adjusted in pairs[symbol]:
            if trades <= 0 or adjusted <= 0:
                prev = None
                continue
            ratio = adjusted / trades
            if (
                prev is not None
                and abs(ratio / prev[1] - 1.0) > rel
                and (symbol, day) not in explained_dates
                and (symbol, prev[0]) not in explained_dates
            ):
                samples.append(f"{symbol}|{day.isoformat()}")
            prev = (day, ratio)
    return CheckResult(len(samples), tuple(samples))


def value_as_of(
    current: tuple[float, datetime | None] | None,
    displaced: Sequence[tuple[float, datetime]],
    at: datetime,
) -> float | None:
    """The close raw held for one bar at `at`, read back through the revision log (D-191-N:
    raw is last-wins and every overwrite logs the old value under the replacing load).

    `current` is raw's (close, served_at) now; `displaced` the (old close, displacing load's
    time) of each overwrite. The earliest overwrite after `at` displaced the value held at
    `at`. With none, the current value was held if it was served by then; a value first served
    after `at` was not held (None). Pure.
    """
    later = [(loaded_at, close) for close, loaded_at in displaced if loaded_at > at]
    if later:
        return min(later)[1]
    if current is None:
        return None
    close, served_at = current
    return close if served_at is None or served_at <= at else None


class AdjustedRun(NamedTuple):
    run_end: datetime  # the run's last answer plus the request-to-load window (persisted by)
    adjusted_from: datetime | None  # NULL window_start: a whole-history ask
    adjusted_to: datetime | None
    adjusted_answered: datetime


def adjusted_pairs(
    run: AdjustedRun,
    current: Mapping[tuple[str, date], tuple[float, datetime | None]],
    displaced: Mapping[tuple[str, date], Sequence[tuple[float, datetime]]],
    pair_from: date,
) -> list[tuple[date, float, float]]:
    """(day, TRADES close, ADJUSTED_LAST close) for one symbol's latest run with both series:
    each day of the run's ADJUSTED_LAST span from `pair_from` on, complete when answered (a bar
    of the answer's own UTC date may be forming, D-191-J), with both closes as raw held them
    when the run ended (D-191-D read through the revision log, as plan 191-10's dividend
    writer does): the run's own TRADES answer pairs; a TRADES value restated after the run
    never does, its displaced earlier value does. A day missing either close is left out.

    `current` and `displaced` are keyed by (kind, day). Pure.
    """
    answered = run.adjusted_answered.astimezone(UTC).date()
    first = pair_from
    if run.adjusted_from is not None:
        first = max(first, run.adjusted_from.astimezone(UTC).date())
    last = answered - timedelta(days=1)
    if run.adjusted_to is not None:
        last = min(last, run.adjusted_to.astimezone(UTC).date())
    rows: list[tuple[date, float, float]] = []
    day = first
    while day <= last:
        trades, adjusted = (
            value_as_of(current.get((kind, day)), displaced.get((kind, day), ()), run.run_end)
            for kind in (KIND_TRADES, KIND_ADJUSTED)
        )
        if trades is not None and adjusted is not None:
            rows.append((day, trades, adjusted))
        day += timedelta(days=1)
    return rows


def check_unexplained_seams(
    closes: Mapping[str, Sequence[tuple[date, float]]],
    actions: set[tuple[str, date]],
    flags: set[tuple[str, date]],
    sigma: float,
    *,
    judge_from: date,
) -> CheckResult:
    """Close-to-close jumps beyond `sigma` robust scales with no explanation.

    The scale is the MAD of the symbol's log returns over the whole series read (robust to
    the jump itself). Only returns ending on or after `judge_from` are judged. A corporate
    action on either day of the pair explains it (a split's effective_date is the last day
    on the old scale, the pair's first day), and so does a quarantine flag anywhere from the
    pair's first day to its last: the tradeable view drops quarantined bars, so a pair can
    span one.
    """
    flag_days: dict[str, list[date]] = defaultdict(list)
    for flag_symbol, flag_day in flags:
        flag_days[flag_symbol].append(flag_day)
    samples: list[str] = []
    for symbol in sorted(closes):
        series = [(d, c) for d, c in closes[symbol] if c > 0]
        if len(series) < 3:
            continue
        returns = [
            (series[i][0], series[i - 1][0], math.log(series[i][1] / series[i - 1][1]))
            for i in range(1, len(series))
        ]
        values = [r for _, _, r in returns]
        center = statistics.median(values)
        scale = _MAD_TO_SIGMA * statistics.median(abs(v - center) for v in values)
        if scale <= 0:
            continue
        for day, prev_day, r in returns:
            if day < judge_from or abs(r) <= sigma * scale:
                continue
            if (symbol, day) in actions or (symbol, prev_day) in actions:
                continue
            if any(prev_day <= f <= day for f in flag_days.get(symbol, ())):
                continue
            samples.append(f"{symbol}|{day.isoformat()}")
    return CheckResult(len(samples), tuple(samples))


def check_late_heads(inventory: Mapping[str, date], lineage: Mapping[str, date]) -> CheckResult:
    """Names whose canonical 1d head is later than their first known trade.

    inventory: symbol -> first known trade (the earliest venue-routed D1 observation);
    lineage: symbol -> earliest canonical 1d bar. A moved name without recovery fails.
    """
    samples: list[str] = []
    for symbol in sorted(inventory):
        first = inventory[symbol]
        head = lineage.get(symbol)
        if head is None or head > first:
            shown = head.isoformat() if head is not None else "none"
            samples.append(f"{symbol}|first_trade={first.isoformat()}|head={shown}")
    return CheckResult(len(samples), tuple(samples))


def check_listing_venue_coverage(
    inventory: Iterable[str], stored: Mapping[str, tuple[int, int]]
) -> CheckResult:
    """Moved names (the inventory: former-venue spans before the SMART head) that D6's
    listing_venue does not explain: no rows at all, or no closed former-venue span.

    stored: symbol -> (n_rows, n_closed_spans) in listing_venue (plan 185-24, D-25).
    """
    samples: list[str] = []
    for symbol in sorted(set(inventory)):
        n_rows, n_closed = stored.get(symbol, (0, 0))
        if n_rows == 0:
            samples.append(f"{symbol}|no_rows")
        elif n_closed == 0:
            samples.append(f"{symbol}|no_closed_span")
    return CheckResult(len(samples), tuple(samples))


def check_unconfirmed_empty(
    empty_rows: Iterable[tuple[str, datetime, datetime]],
    confirmed: Mapping[str, Sequence[tuple[datetime, datetime]]],
    *,
    slack: timedelta,
) -> CheckResult:
    """ohlcv_empty_history rows no confirmed every-route span covers (D-20).

    empty_rows: (symbol, verified_from, empty_through); confirmed: symbol -> spans every
    required route answered no_data for. Covered within `slack`, the same rule
    reconcile_empty_history keeps a row by.
    """
    samples: list[str] = []
    for symbol, verified_from, empty_through in sorted(empty_rows):
        covered = any(
            start - slack <= verified_from and end + slack >= empty_through
            for start, end in confirmed.get(symbol, ())
        )
        if not covered:
            samples.append(f"{symbol}|{verified_from.date().isoformat()}")
    return CheckResult(len(samples), tuple(samples))


def check_dividend_freshness(
    coverage_end: Mapping[str, date | None],
    last_session: date,
    max_sessions: int,
    *,
    session_dates: Sequence[date],
) -> CheckResult:
    """Symbols whose Yahoo dividend coverage ends more than `max_sessions` sessions before
    `last_session`, or that have no coverage at all (their dividends are unknown)."""
    samples: list[str] = []
    for symbol in sorted(coverage_end):
        end = coverage_end[symbol]
        if end is None:
            samples.append(f"{symbol}|no_coverage")
            continue
        behind = sum(1 for d in session_dates if end < d <= last_session)
        if behind > max_sessions:
            samples.append(f"{symbol}|covered_to={end.isoformat()}")
    return CheckResult(len(samples), tuple(samples))


def check_stray_sources(source_counts: Mapping[tuple[str, tuple[str, str]], int]) -> CheckResult:
    """Rows in a derivation-owned timeframe with a (vendor, kind) nothing sanctioned writes.

    source_counts: (timeframe, (vendor, kind)) -> row count. Timeframes the derivation does
    not own are not judged. The finding count is the stray row count.
    """
    n = 0
    samples: list[str] = []
    for (tf, pair), count in sorted(
        source_counts.items(), key=lambda kv: (kv[0][0], f"{kv[0][1][0]}/{kv[0][1][1]}")
    ):
        allowed = ALLOWED_PAIRS.get(tf)
        if allowed is None or pair in allowed or count <= 0:
            continue
        n += count
        samples.append(f"{tf}:{pair[0]}/{pair[1]}={count}")
    return CheckResult(n, tuple(samples))


def check_switches(apr: Mapping[str, bool], verdict: Mapping[str, bool]) -> CheckResult:
    """Venue switches that differ from the venue study verdict (D-17). The intraday
    recovery unlock is reported when true but is informational, not a finding."""
    samples: list[str] = []
    n = 0
    for key, tf in SWITCH_VERDICT_TF.items():
        value = bool(apr.get(key, False))
        passed = bool(verdict.get(tf, False))
        if value != passed:
            n += 1
            samples.append(f"{key}={str(value).lower()}|verdict_passed={str(passed).lower()}")
    if apr.get("intraday_recovery_unlocked"):
        samples.append("intraday_recovery_unlocked=true (informational)")
    return CheckResult(n, tuple(samples))


def check_nightly_skipped(
    last_nightly_status: Mapping[str, Any] | None, *, now: datetime, max_age_hours: int
) -> CheckResult:
    """The newest nightly run (`nightly_run_status`): anything but a recent success is a finding.

    No run in the window, a run that never finished (status 'started'), a failure (a leg's
    failed_lease_timeout included, D-29) or a success older than `max_age_hours` (a
    skipped night) each count once.
    """
    if not last_nightly_status:
        return CheckResult(1, ("no_status",))
    status = str(last_nightly_status.get("status"))
    if status != "success":
        sample = f"status={status}"
        legs = last_nightly_status.get("lease_timeout_legs") or []
        if legs:
            sample += f"|legs={','.join(legs)}"
        return CheckResult(1, (sample,))
    finished_raw = last_nightly_status.get("finished_at")
    finished = datetime.fromisoformat(finished_raw) if finished_raw else None
    if finished is None or now - finished > timedelta(hours=max_age_hours):
        return CheckResult(1, (f"stale|finished_at={finished_raw}",))
    return CheckResult(0, ())


def nightly_run_status(
    run: Mapping[str, Any] | None, *, now: datetime, running_minutes: int
) -> Mapping[str, Any] | None | str:
    """The newest nightly run as `check_nightly_skipped` reads it, or "running".

    `run` is the newest run's row (finished_at, n_requests, n_failed) or None when no run is in
    the window. A run whose last answer is within `running_minutes` of `now` may still be
    answering, so it is "running" and the caller leaves it unjudged; a run with failed requests is
    a failure; any other run is a success finished at its last answer.
    """
    if run is None:
        return None
    finished = run["finished_at"]
    if now - finished < timedelta(minutes=running_minutes):
        return "running"
    if run["n_failed"]:
        return {"status": f"failed({run['n_failed']} of {run['n_requests']})"}
    return {"status": "success", "finished_at": finished.isoformat()}


def check_held_names(holds: Mapping[str, Sequence[Hold]]) -> CheckResult:
    """Every held 1d name with its cause (bar_hold_current, plan 185-51): a hold is an open
    integrity decision, so each one is a finding until it is released."""
    samples = tuple(
        f"{symbol}: {'; '.join(h.cause() for h in holds[symbol])}" for symbol in sorted(holds)
    )
    return CheckResult(len(samples), samples)


class SplitRow(NamedTuple):
    """A market split row (corporate_action_current, split or reverse_split, not an operator
    route correction). ex_date is None before migration 687 and on rows the audit of design D has
    not filled."""

    symbol: str
    effective_date: date
    recorded_at: datetime
    ex_date: date | None


class SeriesSelection(NamedTuple):
    """When the history a split reaches was last selected, per (symbol, timeframe, split
    effective_date): the newest computed_at among bar_content_digest months that end on or before
    the effective date (those months change only when old history is re-selected; the current
    month changes every night, so a series-wide maximum would clear a stale series), and the
    series' last digest range_end. selected_at is None when no such month exists. The digest is
    the only append-only record of a canonical write (bar_session_choice holds non-plain sessions
    and is rewritten on change)."""

    symbol: str
    timeframe: str
    effective_date: date
    selected_at: datetime | None
    last_range_end: datetime


_FINDING_SAMPLE_CAP = 50


def _capped(samples: list[str]) -> CheckResult:
    count = len(samples)
    if count > _FINDING_SAMPLE_CAP:
        samples = [*samples[:_FINDING_SAMPLE_CAP], f"... and {count - _FINDING_SAMPLE_CAP} more"]
    return CheckResult(count, tuple(samples))


def check_split_recorded_after_selection(
    splits: Iterable[SplitRow], series: Iterable[SeriesSelection]
) -> CheckResult:
    """Splits recorded after the history they reach was last selected: the split is known now but
    the bars still carry the scale chosen without it (SITM's 5m sat 8 days on a 3x step). Judged
    per (series, split) when a digest month ends on or before the effective date and the effective
    date is within the series' digests (a dead name's later-recorded split is not a finding).
    Disclosed with the split's recorded_at and the selection time. Pure."""
    by_key = {(s.symbol, s.timeframe, s.effective_date): s for s in series}
    timeframes = sorted({s.timeframe for s in by_key.values()})
    samples = []
    for sp in sorted(splits, key=lambda r: (r.symbol, r.effective_date)):
        # A digest is appended only on changed content, so a series that already reflected the
        # split never clears by itself. A stale series is a finding only when a sibling timeframe
        # of the name rewrote its pre-split months after the record, proving the split was applied
        # elsewhere while this series stayed behind.
        judged = {
            tf: sel
            for tf in timeframes
            if (sel := by_key.get((sp.symbol, tf, sp.effective_date))) is not None
            and sel.selected_at is not None
            and sp.effective_date <= sel.last_range_end.date()
        }
        rewritten = {tf for tf, sel in judged.items() if sel.selected_at > sp.recorded_at}
        for tf, sel in judged.items():
            if tf in rewritten or not rewritten:
                continue
            samples.append(
                f"{sp.symbol}|{tf}|split effective {sp.effective_date} recorded "
                f"{sp.recorded_at.isoformat()} after last selection {sel.selected_at.isoformat()}; "
                f"{'/'.join(sorted(rewritten))} rewritten since (the 5m series clears when "
                "derivation re-runs: a re-select writes no digest)"
            )
    return _capped(samples)


def check_split_effective_date_basis(splits: Iterable[SplitRow]) -> CheckResult:
    """Market split rows whose effective_date is not the NYSE session before their ex_date
    (design D: effective_date is the last old-scale session; Alpaca's re-serve flip is not).
    Active only once some row has an ex_date; a row with none is not judged. Pure."""
    judged = [r for r in splits if r.ex_date is not None]
    samples = []
    for r in sorted(judged, key=lambda r: (r.symbol, r.effective_date)):
        assert r.ex_date is not None
        expected = max(nyse_sessions(r.ex_date - timedelta(days=14), r.ex_date - timedelta(days=1)))
        if r.effective_date != expected:
            samples.append(
                f"{r.symbol}|effective {r.effective_date} but ex_date {r.ex_date} "
                f"follows session {expected}"
            )
    return _capped(samples)


def wick_window(row: Mapping[str, Any], tf: str) -> tuple[SymbolBars, int]:
    """A candidate row (c_*, and p_*/n_* when that neighbour exists) as the bar array the
    scrub rule reads, with the candidate's index in it."""
    sides = [side for side in ("p", "c", "n") if row[f"{side}_open"] is not None]
    o, h, lo, c = (
        np.array([row[f"{side}_{f}"] for side in sides], dtype=np.float64)
        for f in ("open", "high", "low", "close")
    )
    bars = SymbolBars(
        symbol=row["symbol"],
        tf=tf,
        ts_seconds=np.arange(len(sides), dtype=np.int64),
        open=o,
        high=h,
        low=lo,
        close=c,
        volume=np.ones(len(sides)),
    )
    return bars, sides.index("c")


def check_isolated_wick(served: Iterable[tuple[str, str]]) -> CheckResult:
    """Served bars the isolated_wick rule flags, one (symbol, timeframe) per bar: the count is
    the finding, the samples count them per name and timeframe."""
    per_name = Counter(served)
    samples = tuple(f"{symbol}|{tf}={n}" for (symbol, tf), n in sorted(per_name.items()))
    return CheckResult(sum(per_name.values()), samples)


# ---------------------------------------------------------------------------
# Completeness and masked slots (todo 462)
# ---------------------------------------------------------------------------


def bucket_fine_volume(
    fine: Iterable[tuple[datetime, int]],
    sessions: Mapping[date, tuple[datetime, datetime]],
    minutes: int,
) -> dict[datetime, int]:
    """Sum fine-bar volume into the session-anchored coarse slot each bar falls in.
    Bars outside a regular session are dropped (they belong to no derived slot)."""
    interval = timedelta(minutes=minutes)
    out: dict[datetime, int] = defaultdict(int)
    for ts, volume in fine:
        bounds = sessions.get(ts.date())
        if bounds is None or not bounds[0] <= ts < bounds[1]:
            continue
        slot = bounds[0] + ((ts - bounds[0]) // interval) * interval
        out[slot] += int(volume)
    return dict(out)


@dataclass(frozen=True)
class CompletenessCell:
    symbol: str
    timeframe: str
    year: int
    n_expected: int
    n_complete: int

    @property
    def share(self) -> float:
        return self.n_complete / self.n_expected if self.n_expected else 1.0


def completeness_cells(
    symbol: str,
    timeframe: str,
    expected_slots: Iterable[datetime],
    stored: Iterable[datetime],
    answered_windows: AnsweredWindows,
    interval: timedelta,
    sessions: Mapping[date, tuple[datetime, datetime]] | None = None,
) -> list[CompletenessCell]:
    """Per-year completeness for one (symbol, timeframe): a slot is complete when a stored
    real bar sits on it or the whole slot lies inside an answered request window. With
    `sessions`, a slot ends at the session close when that comes first (the last 1h slot
    of a 16:00 close is 15:30-16:00, and an answered window ends at the close)."""
    stored_set = set(stored)
    expected: dict[int, int] = defaultdict(int)
    complete: dict[int, int] = defaultdict(int)
    for slot in expected_slots:
        expected[slot.year] += 1
        length = interval
        if sessions is not None and slot.date() in sessions:
            length = min(interval, sessions[slot.date()][1] - slot)
        if slot in stored_set or answered_windows.covers(slot, length):
            complete[slot.year] += 1
    return [
        CompletenessCell(symbol, timeframe, year, expected[year], complete[year])
        for year in sorted(expected)
    ]


def check_completeness(
    cells: Iterable[CompletenessCell], min_share: float
) -> tuple[CheckResult, dict[str, float]]:
    """Cells below `min_share` (reported by symbol, timeframe and year) and the pooled share
    per timeframe (the only shape the metric carries)."""
    cells = list(cells)
    samples = tuple(
        f"{c.symbol}|{c.timeframe}|{c.year}|share={c.share:.4f}"
        for c in sorted(cells, key=lambda c: (c.symbol, c.timeframe, c.year))
        if c.n_expected and c.share < min_share
    )
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for c in cells:
        totals[c.timeframe][0] += c.n_complete
        totals[c.timeframe][1] += c.n_expected
    pooled = {tf: done / total for tf, (done, total) in totals.items() if total}
    return CheckResult(len(samples), samples), pooled


def check_masked_slots(
    coarse_rows: Mapping[datetime, str], fine_volume_by_slot: Mapping[datetime, int]
) -> CheckResult:
    """Coarse slots that hide real fine volume: a placeholder or a missing row where the 5m
    bars over the slot carry volume above zero.

    coarse_rows: slot -> 'real' | 'placeholder' | 'partial'. A partial_constituents bar
    carries the real volume of the constituents it has, so it hides nothing; the IO layer
    counts those separately.
    """
    samples = tuple(
        slot.isoformat()
        for slot in sorted(fine_volume_by_slot)
        if fine_volume_by_slot[slot] > 0 and coarse_rows.get(slot) not in ("real", "partial")
    )
    return CheckResult(len(samples), samples)


# ---------------------------------------------------------------------------
# Partial daily bars and confirmed spans
# ---------------------------------------------------------------------------


def check_partial_daily(
    latest: Iterable[tuple[str, date, datetime]],
    sessions: Mapping[date, tuple[datetime, datetime]],
) -> CheckResult:
    """Latest daily observations fetched before their own session closed.

    latest: (symbol, bar_date, fetched_at) of each (symbol, day)'s most recent D1 answer.
    A fetch made mid-session returns the session so far as that day's bar; if nothing
    re-fetched the day afterwards, D1's latest view of it is a partial bar.
    """
    samples = sorted(
        f"{symbol}|{day.isoformat()}|fetched_at={fetched_at.isoformat()}"
        for symbol, day, fetched_at in latest
        if day in sessions and fetched_at < sessions[day][1]
    )
    return CheckResult(len(samples), tuple(samples))


def confirmed_spans_from_requests(
    rows: Iterable[tuple[Any, str, str | None, datetime, datetime]],
    venues: Sequence[str],
    *,
    slack: timedelta,
) -> list[tuple[datetime, datetime]]:
    """Spans SMART and every former venue other than the run's primary answered no_data for,
    within one fetch run, merged across runs (D-20).

    rows: (fetch_run_id, route, primary_exchange, window_start, window_end) of the
    symbol's TRADES requests that answered no_data, plus SMART's `bars` answers (SMART
    answers a head with bars from the listing on, so the span before it is implied). Same
    rule as scripts/infrastructure/backfill/_empty_history.py's _confirmed_spans; services/
    does not import from scripts/, so the request grouping lives here and the confirmation
    itself is gap_plan's. The caller drops spans that hold a real bar.
    """
    runs: dict[Any, dict[str, list[tuple[datetime, datetime]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    primaries: dict[Any, str] = {}
    for run, route, primary, window_start, window_end in rows:
        runs[run][route].append((window_start, window_end))
        if route == COVERAGE_ROUTE and primary:
            primaries[run] = primary
    spans: list[tuple[datetime, datetime]] = []
    for run, windows in runs.items():
        primary = primaries.get(run)
        required = [COVERAGE_ROUTE] + [
            v for v in venues if VENUE_ROUTE_ALIASES.get(v, v) != primary
        ]
        spans.extend(
            (s.start, s.end) for s in confirmed_empty_spans(windows, required, slack=slack)
        )
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + slack:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged
