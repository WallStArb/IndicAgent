"""V1 to V5 of docs/plans/2026-12-24-dividend-data-fix.md, pure.

Thresholds are the frozen ones of that plan. Where the plan leaves a definition open, the choice
made here is named in a comment marked CHOICE.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from scripts.research.dividend_validation.population import Inputs, is_live
from src.intelligence.bars import massive_dividends_v2 as v2

_DAY = timedelta(days=1)
ALL_GROUPS = frozenset(
    v2.Group(t, e, s) for t in v2.CLAIMABLE_TYPES for e in v2.ERAS for s in v2.STATES
)
# The most that could ever be claimed: a group needs V2, and V2 needs cash flow statements. A
# fund has none (CompanyIndex.company_ciks) and the captured ones start too late for 2003-2006.
STATEMENT_SCORABLE_GROUPS = frozenset(
    g for g in ALL_GROUPS if g.security_type in v2.COMPANY_TYPES and g.era != "2003-2006"
)
V3_CUTS = (
    date(2008, 12, 31),
    date(2012, 12, 31),
    date(2016, 12, 30),
    date(2020, 12, 31),
    date(2024, 12, 31),
)
V1_MIN_NAME_YEARS = 200
V1_MIN_AGREEMENT = 0.99
V1_MIN_LOWER_BOUND = 0.98
V1_MAX_TWO_MISSED = 0.005
V1_MAX_MISSED_BP = 5.0
V2_MAX_DIFF = 0.01
V2_MAX_DIFF_UPPER = 0.02
V4_MIN_AGREEMENT = 0.995
V4_MATCH_DAYS = 5
BOOTSTRAP_REPS = 2000
BOOTSTRAP_SEED = 20261224
# CHOICE: the plan names "a split ratio" without listing them.
SPLIT_RATIOS = (1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 15.0, 20.0, 25.0, 50.0)
SPLIT_RATIO_TOLERANCE = 0.02
# CHOICE: a witness history covers a calendar year when it starts and ends within this many days
# of the year's ends.
WITNESS_EDGE_DAYS = 10


def _at_most(value: float, bound: float) -> bool:
    """`value <= bound`, not failed by float rounding when it sits exactly on the bound."""
    return value <= bound + 1e-12


def era_of(day: date) -> str | None:
    return next((n for n, (a, b) in v2.ERAS.items() if a <= day <= b), None)


def state_at(reported: Sequence[date], day: date) -> str:
    """Group state of `day` from ex-dates strictly before it (sorted)."""
    return v2.AFTER_EVENT if bisect_left(reported, day) else v2.NO_EVENT_YET


# -- statements ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FiscalYear:
    period_end: date
    first_filed: date
    paid_from: date | None  # first filing showing common dividends; None: none shows any
    # the period's income statements carry no preferred value at all, so it was read as zero
    preferred_null: bool = False


def fiscal_years(rows: Iterable[Mapping]) -> dict[str, list[FiscalYear]]:
    """By CIK. A filing shows common dividends when the cash flow line exceeds the preferred
    dividends of the same period filed by then (the writer's _V2_STATEMENTS_SQL); a filing
    without a filing date or a dividends value is neither a zero nor a payment."""
    preferred: dict[tuple, list[tuple[date, float]]] = defaultdict(list)
    income: set[tuple] = set()
    flows = []
    for r in rows:
        if not (r["cik"] and r["period_end"] and r["filed_on"]):
            continue
        key = (r["cik"], date.fromisoformat(r["period_end"][:10]))
        filed = date.fromisoformat(r["filed_on"][:10])
        if r["endpoint"] == "income_statements":
            income.add(key)
            if r["preferred"] is not None:
                preferred[key].append((filed, abs(float(r["preferred"]))))
        elif r["dividends"] is not None:
            flows.append((key, filed, -float(r["dividends"])))
    seen: dict[tuple, tuple[date, date | None]] = {}
    for key, filed, amount in flows:
        floor = max((a for d, a in preferred[key] if d <= filed), default=0.0)
        first, paid = seen.get(key, (filed, None))
        if amount > floor:
            paid = min(filed, paid or filed)
        seen[key] = (min(first, filed), paid)
    out: dict[str, list[FiscalYear]] = defaultdict(list)
    for (cik, period_end), (first, paid) in sorted(seen.items()):
        key = (cik, period_end)
        out[cik].append(
            FiscalYear(period_end, first, paid, key in income and not preferred.get(key))
        )
    return dict(out)


def veto_years(years: Iterable[FiscalYear]) -> list[v2.StatementYear]:
    return [v2.StatementYear(y.period_end, y.paid_from) for y in years if y.paid_from]


# -- claims -------------------------------------------------------------------------------


@dataclass(frozen=True)
class NameClaim:
    symbol: str
    start: date
    end: date
    unknown: tuple  # merged holes
    reported: tuple[date, ...]  # sorted listed ex-dates

    def known(self, day: date) -> bool:
        return self.start <= day <= self.end and not any(
            h.gap_from <= day <= h.gap_to for h in self.unknown
        )

    def unknown_in(self, first: date, last: date) -> bool:
        return any(h.gap_from <= last and h.gap_to >= first for h in self.unknown)


def unpriced_dates(collapsed: v2.Collapsed, prev_close: Mapping, symbol: str) -> list[date]:
    closes = prev_close.get(symbol, {})
    return [
        e.ex_date for e in collapsed.events.get(symbol, ()) if not (closes.get(e.ex_date) or 0) > 0
    ]


def claim_of(
    inputs: Inputs,
    collapsed: v2.Collapsed,
    symbol: str,
    statements: Sequence[v2.StatementYear],
    claimed: Collection[v2.Group],
) -> NameClaim | None:
    spans = inputs.index.by_symbol.get(symbol)
    if not spans:
        return None
    facts = v2.name_facts(
        collapsed, symbol, statements, unpriced_dates(collapsed, inputs.prev_close, symbol)
    )
    found = v2.unknown_stretches(
        facts, spans, inputs.index.security_type(symbol), inputs.capture_date, claimed
    )
    if found is None:
        return None
    start, end, stretches = found
    holes = tuple(v2.v1._merge(stretches))
    return NameClaim(symbol, start, end, holes, tuple(sorted(facts.reported)))


def statements_for(inputs: Inputs, years: Mapping[str, list[FiscalYear]], symbol: str) -> list:
    return [y for cik in sorted(inputs.index.company_ciks(symbol)) for y in years.get(cik, ())]


# -- bootstrap ----------------------------------------------------------------------------


def bootstrap(
    clusters: Sequence, statistic: Callable[[list], float], reps: int = BOOTSTRAP_REPS
) -> list[float]:
    """Sorted bootstrap distribution of `statistic` resampling whole names."""
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(clusters)
    return sorted(statistic(rng.choices(clusters, k=n)) for _ in range(reps))


def quantile(ordered: Sequence[float], q: float) -> float:
    return ordered[min(len(ordered) - 1, max(0, math.floor(q * len(ordered))))]


# -- V1 -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Witness:
    """A second source's history of one name: the days it covers and its (ex_date, yield)."""

    first: date
    last: date
    events: tuple[tuple[date, float], ...]


@dataclass(frozen=True)
class NameYear:
    symbol: str
    group: v2.Group
    missed: int  # witness events in a year the rule calls zero
    missed_yield: float


def v1_name_years(claim: NameClaim, security_type: str, witness: Witness) -> list[NameYear]:
    out = []
    edge = timedelta(days=WITNESS_EDGE_DAYS)
    for year in range(2004, 2026):
        first, last = date(year, 1, 1), date(year, 12, 31)
        if first < claim.start or last > claim.end or claim.unknown_in(first, last):
            continue
        if bisect_right(claim.reported, last) > bisect_left(claim.reported, first):
            continue  # not a zero year: Massive lists an event
        if witness.first > first + edge or witness.last < last - edge:
            continue
        hits = [y for d, y in witness.events if first <= d <= last]
        group = v2.Group(security_type, era_of(first), state_at(claim.reported, first))
        out.append(NameYear(claim.symbol, group, len(hits), sum(hits)))
    return out


def v1_score(name_years: Sequence[NameYear]) -> dict[v2.Group, dict]:
    by_group: dict[v2.Group, dict[str, list[NameYear]]] = defaultdict(lambda: defaultdict(list))
    for ny in name_years:
        by_group[ny.group][ny.symbol].append(ny)
    out = {}
    for group, names in by_group.items():
        clusters = [(sum(y.missed == 0 for y in ys), len(ys)) for _, ys in sorted(names.items())]
        flat = [y for ys in names.values() for y in ys]
        n = len(flat)
        agree = sum(y.missed == 0 for y in flat) / n
        lower = quantile(
            bootstrap(clusters, lambda c: sum(a for a, _ in c) / sum(b for _, b in c)), 0.05
        )
        two = sum(y.missed >= 2 for y in flat) / n
        bp = 1e4 * sum(y.missed_yield for y in flat) / n
        out[group] = {
            "name_years": n,
            "names": len(names),
            "agreement": agree,
            "lower_bound": lower,
            "two_missed": two,
            "missed_bp": bp,
            "enough": n >= V1_MIN_NAME_YEARS,
            "pass": n >= V1_MIN_NAME_YEARS
            and agree >= V1_MIN_AGREEMENT
            and lower >= V1_MIN_LOWER_BOUND
            and two <= V1_MAX_TWO_MISSED
            and bp <= V1_MAX_MISSED_BP,
        }
    return out


# -- V2 -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class StatementObservation:
    symbol: str
    group: v2.Group
    live: bool
    paid: bool


def v2_observations(
    claim: NameClaim, security_type: str, live: bool, years: Iterable[FiscalYear]
) -> list[StatementObservation]:
    """Fiscal years with a cash flow statement that the rule, before any veto, calls zero
    throughout. `claim` must be built without statements."""
    out = []
    for year in years:
        first = v2.StatementYear(year.period_end, year.first_filed).period_start
        last = year.period_end
        era = era_of(first)
        if (
            era is None
            or first < claim.start
            or last > claim.end
            or claim.unknown_in(first, last)
            or bisect_right(claim.reported, last) > bisect_left(claim.reported, first)
        ):
            continue
        group = v2.Group(security_type, era, state_at(claim.reported, first))
        out.append(StatementObservation(claim.symbol, group, live, year.paid_from is not None))
    return out


def v2_pooled(observations: Sequence[StatementObservation]) -> dict:
    """Disclosure only: the plan scores V2 by stratum."""
    pooled = v2.Group(v2.CLAIMABLE_TYPES[0], "2003-2006", v2.NO_EVENT_YET)
    everything = [StatementObservation(o.symbol, pooled, o.live, o.paid) for o in observations]
    return v2_score(everything).get(pooled, {})


def _dead_minus_live(clusters: list) -> float:
    paid = [0, 0]
    total = [0, 0]
    for live, p, n in clusters:
        paid[live] += p
        total[live] += n
    if not all(total):
        return math.nan
    return paid[0] / total[0] - paid[1] / total[1]


def v2_score(observations: Sequence[StatementObservation]) -> dict[v2.Group, dict]:
    by_group: dict[v2.Group, dict[str, list[StatementObservation]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for o in observations:
        by_group[o.group][o.symbol].append(o)
    out = {}
    for group, names in by_group.items():
        clusters = [
            (int(obs[0].live), sum(o.paid for o in obs), len(obs))
            for _, obs in sorted(names.items())
        ]
        row = {
            "dead_years": sum(n for live, _, n in clusters if not live),
            "live_years": sum(n for live, _, n in clusters if live),
            "dead_paid": sum(p for live, p, _ in clusters if not live),
            "live_paid": sum(p for live, p, _ in clusters if live),
        }
        diff = _dead_minus_live(clusters)
        if math.isnan(diff):
            row.update(diff=None, upper=None, scorable=False, **{"pass": False})
        else:
            draws = [d for d in bootstrap(clusters, _dead_minus_live) if not math.isnan(d)]
            upper = quantile(sorted(draws), 0.95)
            row.update(
                diff=diff,
                upper=upper,
                scorable=True,
                **{"pass": _at_most(diff, V2_MAX_DIFF) and _at_most(upper, V2_MAX_DIFF_UPPER)},
            )
        out[group] = row
    return out


# -- V3 -----------------------------------------------------------------------------------


def zero_stretches(claim: NameClaim | None, cut: date) -> list[tuple[date, date]]:
    """The known event-free stretches of a claim up to `cut`."""
    if claim is None or claim.start > cut:
        return []
    end = min(claim.end, cut)
    blocked = sorted(
        [(h.gap_from, h.gap_to) for h in claim.unknown] + [(d, d) for d in claim.reported]
    )
    out, cursor = [], claim.start
    for a, b in blocked:
        if a > end:
            break
        if a > cursor:
            out.append((cursor, a - _DAY))
        cursor = max(cursor, b + _DAY)
    if cursor <= end:
        out.append((cursor, end))
    return out


def changed_days(a: list[tuple[date, date]], b: list[tuple[date, date]]) -> int:
    def days(stretches):
        return {
            first + timedelta(k)
            for first, last in stretches
            for k in range((last - first).days + 1)
        }

    return 0 if a == b else len(days(a) ^ days(b))


def v3_changes(
    inputs: Inputs,
    years: Mapping[str, list[FiscalYear]],
    symbols: Sequence[str],
    cuts: Sequence[date] = V3_CUTS,
) -> dict[date, dict]:
    """Rule rebuilt with records and statement filings cut at each date; the ticker index is
    fixed (lead ruling of 2026-12-24). Every group claimed, or the test is vacuous."""
    full = {
        s: claim_of(
            inputs,
            inputs.collapsed,
            s,
            veto_years(statements_for(inputs, years, s)),
            ALL_GROUPS,
        )
        for s in symbols
    }
    out = {}
    for cut in cuts:
        collapsed = v2.collapse_events(
            [r for r in inputs.records if r.ex_date <= cut], inputs.index, inputs.capture_date
        )
        names = days = 0
        for s in symbols:
            statements = [
                y for y in veto_years(statements_for(inputs, years, s)) if y.filed_on <= cut
            ]
            rebuilt = claim_of(inputs, collapsed, s, statements, ALL_GROUPS)
            n = changed_days(zero_stretches(full[s], cut), zero_stretches(rebuilt, cut))
            names += n > 0
            days += n
        out[cut] = {"names_changed": names, "days_changed": days}
    return out


# -- V4 -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pair:
    symbol: str
    ex_date: date
    massive_yield: float
    witness_yield: float
    price: float

    @property
    def agrees(self) -> bool:
        gap = abs(self.massive_yield - self.witness_yield)
        return gap <= max(0.10 * self.witness_yield, 0.02 / self.price)

    @property
    def split_ratio(self) -> bool:
        ratio = self.massive_yield / self.witness_yield
        ratio = max(ratio, 1 / ratio)
        return any(abs(ratio / r - 1) <= SPLIT_RATIO_TOLERANCE for r in SPLIT_RATIOS)


def match_events(
    massive: Sequence[tuple[date, float, float]], witness: Sequence[tuple[date, float]]
) -> list[tuple[date, float, float, float]]:
    """One-to-one pairs within V4_MATCH_DAYS, nearest first: (massive ex-date, massive yield,
    witness yield, price)."""
    candidates = sorted(
        (abs((d - w).days), i, j)
        for i, (d, _, _) in enumerate(massive)
        for j, (w, _) in enumerate(witness)
        if abs((d - w).days) <= V4_MATCH_DAYS
    )
    used_m, used_w, out = set(), set(), []
    for _, i, j in candidates:
        if i not in used_m and j not in used_w:
            used_m.add(i)
            used_w.add(j)
            out.append((massive[i][0], massive[i][1], witness[j][1], massive[i][2]))
    return sorted(out)


def v4_score(pairs: Sequence[Pair]) -> dict:
    bad = [p for p in pairs if not p.agrees]
    split = [p for p in bad if p.split_ratio]
    agreement = 1 - len(bad) / len(pairs) if pairs else math.nan
    return {
        "pairs": len(pairs),
        "names": len({p.symbol for p in pairs}),
        "disagree": len(bad),
        "agreement": agreement,
        "split_ratio_cases": len(split),
        "pass": bool(pairs) and agreement >= V4_MIN_AGREEMENT and not split,
    }


# -- V5 -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Cell:
    symbol: str
    as_of: date
    group: v2.Group | None  # None: a type the rule cannot claim
    live: bool | None  # None: no ticker span


def cells_of(
    inputs: Inputs, members: Iterable[tuple[str, date]], reported: Mapping[str, Sequence[date]]
) -> list[Cell]:
    out = []
    for symbol, as_of in members:
        spans = inputs.index.by_symbol.get(symbol)
        kind = inputs.index.security_type(symbol)
        group = (
            v2.Group(kind, era_of(as_of), state_at(reported.get(symbol, ()), as_of))
            if kind in v2.CLAIMABLE_TYPES
            else None
        )
        out.append(Cell(symbol, as_of, group, is_live(spans) if spans else None))
    return out


def v5_score(
    cells: Sequence[Cell], known: Callable[[Cell], bool], claimed: Collection[v2.Group]
) -> dict:
    """Known share over all cells; dead minus live overall and per claimed stratum."""
    total: dict[tuple, int] = defaultdict(int)
    hit: dict[tuple, int] = defaultdict(int)
    n_known = 0
    for c in cells:
        k = known(c)
        n_known += k
        for stratum in ("all", c.group if c.group in claimed else None):
            if stratum is not None and c.live is not None:
                total[stratum, c.live] += 1
                hit[stratum, c.live] += k

    def gap(stratum) -> float | None:
        if not total[stratum, True] or not total[stratum, False]:
            return None
        return (
            hit[stratum, False] / total[stratum, False] - hit[stratum, True] / total[stratum, True]
        )

    def share(live: bool) -> float | None:
        return hit["all", live] / total["all", live] if total["all", live] else None

    gaps = {g: gap(g) for g in claimed if total[g, True] or total[g, False]}
    scored = {g: v for g, v in gaps.items() if v is not None}
    worst = max(scored, key=lambda g: abs(scored[g])) if scored else None
    share_all = n_known / len(cells) if cells else math.nan
    return {
        "cells": len(cells),
        "known": share_all,
        "dead_known": share(False),
        "live_known": share(True),
        "gap": gap("all"),
        "worst_stratum": worst,
        "worst_gap": scored[worst] if worst else None,
        "strata_outside_2pt": sum(not _at_most(abs(v), 0.02) for v in scored.values()),
        "strata_scored": len(scored),
        "gaps": scored,
        "outside": {g: v for g, v in scored.items() if not _at_most(abs(v), 0.02)},
        "pass": share_all >= 0.95 and all(_at_most(abs(v), 0.02) for v in scored.values()),
    }
