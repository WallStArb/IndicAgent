"""The unified canonical 1d rule d2-v6 (phase 185 plans 36 and 52; data layer integrity design
sections 2 and 4 and its Amendment 2026-10-07,
docs/plans/archive/2026-10-06-data-layer-integrity-design.md; d2-v4 is D-191-Q of
docs/plans/2026-10-12-unified-raw-bar-table-design.md, todo 545 step 3; d2-v5 is todo 587's
calendar split rescale, Scale below; d2-v6 is todo 600's Massive route and split sources,
Massive below).

One pure function, derive_daily, replaces both D2's d2-v1 rule and the Tradier loader's inline rule
(tradier-v1): D1 observations of both vendors, the bar_source_policy rows and the current
corporate actions in; canonical 1d bars, their flags and the refused interior dates out.

Per bar date, the policy row that covers it (a symbol row beats the timeframe default; no row
raises) names the primary and fallback source:

- primary: the latest current-scale observation of the primary vendor. Tradier observations are
  route TRADIER (canonical identity (tradier, consolidated)); IBKR observations are route SMART
  TRADES, then the LEGACY_IMPORT copy of the stored corpus as a lower rank (identity
  (ibkr, named) when IBKR is primary); Alpaca observations are route ALPACA, the split-adjusted
  SIP daily answer (identity (alpaca, sip_rth), the raw kind, as canonical 5m carries it).
  Venue routes are never read (the D-17 venue study failed). A primary that names a fallback
  is Tradier or Alpaca, and its fallback is IBKR; Tradier's head and interior rules below apply
  to either (the "primary vendor" of the date's policy row).
- a primary with only stale-scale observations (d2-v3, plan 185-52, todo 517): when the policy
  names a fallback and the fallback has a current-scale answer for the date, that answer is
  served (identity (ibkr, fallback), the date listed in restated) if the basis over the
  basis_window_sessions common sessions nearest the date (as for an interior hole, below) is
  within basis_tolerance_bp of 1. Otherwise, or with no current fallback answer, the latest
  stale observation is served with the pre_split_unrefetched flag (quarantined per APR), never a
  silently mixed scale. This is the path that keeps a name's Tradier history before
  D = 2026-10-07 tradeable after a later split: Tradier is never asked again, IBKR's split
  re-fetch answers on the new scale;
- otherwise the fallback (IBKR under the Tradier default), current scale only, identity
  (ibkr, fallback):
  - head, a date before Tradier's first observation: admitted only when the seam (the median
    IBKR/Tradier close ratio over the first basis_window_sessions common sessions from Tradier's
    head) is within basis_tolerance_bp of 1, the interior test's tolerance; then one
    fallback_seam flag on the first Tradier bar records it. Otherwise every head date is listed
    in refused_head and has no canonical bar: a 2:1 basis at the seam would be a false return
    (plan 185-38; 185-36 found XLY, XAR, XHS and XSW at about 5,000 bp);
  - interior hole: admitted only when the median IBKR/Tradier close ratio over the
    basis_window_sessions common sessions nearest the hole (by session distance, both sides,
    ties to the earlier session) is within basis_tolerance_bp of 1. Otherwise the date has no
    canonical bar and is listed in refused_interior. Tradier observations end at 2026-10-06 (the
    loader is deleted, plan 185-48), so no Tradier re-ask exists; IBKR's latest answer is.
  - a session whose primary has no raw answer and which no fallback bar reaches (an IBKR
    symbol row names none) has no canonical bar and is listed in unserved_primary: by-design
    silence, recorded rather than skipped (todo 566, class B). The session axis is the dates
    some vendor answered, so the list inventories exactly the unserved sessions the raw
    answers prove.

Alpaca (d2-v4, D-191-Q). Which vendor serves a date is the policy's decision, never the rule's:
under an Alpaca-primary row Alpaca serves every session it answered with a trade, and IBKR falls
back only where Alpaca has no tradeable bar. Where Alpaca's level is wrong for the contract (a
spin-off its split adjustment leaves unadjusted, a reused ticker splicing a predecessor), a dated
IBKR symbol row says so, written from the D-191-Q three-vendor arbitration while Tradier data
still existed (its code was deleted with that data on 2026-11-29; git history keeps it). A
runtime agreement test inside the rule was tried and rejected (review of 2026-10-27): it trusted
IBKR wherever the two disagreed, which Tradier shows is often false (OKE drifts 0.76 to 1.42,
RJF is exactly 2/3 before 2021-09-22), and its start date depended on future data. Two guards
remain, both about tradeability, not about which vendor is right:

- a zero-volume (or volume-less) Alpaca bar is no trade: Alpaca serves carry-forward placeholders
  across dead-ticker gaps. It is dropped before anything else reads it (no basis measurement, no
  head) and listed in zero_volume; the session falls to the IBKR fallback under the ordinary
  interior or head rule, or has no bar;
- under an Alpaca primary, a zero-volume IBKR fallback bar is never served either: the session
  has no bar and is listed in zero_volume_fallback. (Under a Tradier or IBKR primary d2-v3 is
  unchanged.)

One volume basis from the Alpaca era on (second review M1): on or after the first valid_from of
a default row naming Alpaca primary (alpaca_era_start), every session IBKR serves, whether as
the fallback or under an IBKR symbol row the arbitration wrote, carries (ibkr, fallback), so the
tradeable view reads its SMART volume as NULL. Before the era, and under any policy that never
names Alpaca, an IBKR primary serves (ibkr, named) as in d2-v3. A dedicated kind would say the
same with a CVR migration; fallback already means "an IBKR bar the consolidated series lacks".

Session dates: the raw read dates each series by its own stamp convention
(RAW_DAILY_SESSION_ZONE, raw_session_date): IBKR and Tradier stamp 1d at 00:00 UTC, Alpaca at
midnight New York (04:00 or 05:00 UTC). Observations carry the session date, the rule compares
sessions only, and every canonical bar is one row per session at 00:00 UTC.

Scale (D-21): an observation is stale for a date on or before some recorded split's
effective_date (the last day on the old scale, migration 400; the bar on that date is old-scale,
d2-v5 fixed the d2-v4 off-by-one) and was fetched before that split's recorded_at, unless its request is
the split's evidence (the refetch that revealed it). LEGACY_IMPORT observations are always stale
for a split-affected date: they re-import the stored corpus. The splits are the rows of
corporate_action_current, so a voided or superseded split never reaches the rule.

Calendar rescale (d2-v5, todo 587): a calendar_audit split stales no one. Its row names the raw
series measured on the old scale before it (detail.unadjusted_routes, RESCALABLE_SERIES), and
an observation of those series dated on or before its effective_date has its prices divided by
the product of every such split's factor (multiplied in effective-date order, one division) and
its volume multiplied by it (corporate_actions.rescale_volume). Each series is measured on its own
observations, never assumed from another's: a route the row does not name keeps its scale.

Split sources (d2-v6, corporate_actions.SPLIT_SOURCES): a split row's inferred_by fixes what it
does. Only a restatement split (seam audit, nightly overlap, Tradier refetch, operator) stales;
a calendar_audit split rescales its named routes; a massive_reference split, the vendor
reference's record of a market split the incumbents already carry adjusted, does neither to an
incumbent observation, and a calendar_market split (todo 630: the Yahoo calendar lists it, the
incumbents read adjusted, Massive's reference omits it) means the same. The daily read refuses a code it does not know (bar_derivation.split_record),
so a row inserted by hand under a new code fails loudly instead of being read as a stale split.

Massive (d2-v6, todo 600, admission design section 5): Massive's served day bar (massive,
sip_flat) is route MASSIVE, stamped at midnight New York (window_start). It is served unadjusted,
so it is never stale; every observation dated on or before a market split's effective_date is
divided by the product of every such split's factor (the calendar rescale's arithmetic, the
selection rescale's set: corporate_actions.is_market_split, never an incumbent route correction).
A Massive primary serves as (massive, sip_flat_adj), the canonical kind that never says
unadjusted, and names no fallback (ruling 2: IBKR serves only through gap-list symbol rows).

Basis: the ratio of IBKR's current-scale close to Tradier's close on the current scale. Where
Tradier has only stale observations, its latest stale close divided by the factors of the splits
that make it stale (corporate_action.factor = old-scale price / new-scale price) is that
measurement. The rescaled Tradier close is a measurement only and is never served (a vendor scale
correction was rejected in plan 185-49). A wrong recorded factor therefore shows as a basis break
and restates nothing. A common session is a date where IBKR has a current-scale observation and
Tradier a current or restated close; the session axis is the sorted set of dates either vendor
answered.

Volume: the chosen observation's volume, never rescaled or spliced. A fallback bar (head,
interior or restated) keeps IBKR's raw volume in market_data_ohlcv and reads NULL through
market_data_ohlcv_tradeable (migration 446), so no IBKR SMART volume is spliced into a Tradier
volume series (IBKR SMART counts about half of Tradier's consolidated volume; todo 518). A
missing provider volume carries the no_provider_volume flag.

Inputs from raw (phase 191 plan 08): the stage reads the current ohlcv_raw 1d rows of
RAW_DAILY_SERIES, one per (date, vendor, kind), and observation_from_raw turns each into the
rule's Observation: Tradier consolidated is route TRADIER, IBKR smart_trades is route SMART, or
LEGACY_IMPORT when the request that first served the value was the corpus import, Alpaca sip_rth
is route ALPACA (iex_rth is raw only and never read). fetched_at is
the raw row's served_at (when the current value was first served; an unchanged re-serve does not
move it), request_id the request that first served it. Raw is last-wins (D-191-N), so a date
carries one value per series and the rule's choice among observations collapses to that value.

Pure: no database, no APR reads (thresholds are parameters), deterministic under input order.
"""

from __future__ import annotations

import calendar
import math
import statistics
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from src.intelligence.bars.corporate_actions import CALENDAR_AUDIT_SOURCE, rescale_volume
from src.intelligence.bars.derivation import CanonicalBar, Observation, SplitRecord
from src.intelligence.bars.sources import ROUTE_ALPACA, ROUTE_ALPACA_RAW
from src.intelligence.bars.vendor_basis import BP

RULE_VERSION = "d2-v6"

TIMEFRAME = "1d"
ROUTE_SMART = "SMART"
ROUTE_LEGACY = "LEGACY_IMPORT"
ROUTE_TRADIER = "TRADIER"  # policy data of the closed pre-D row; sources.py no longer defines it
VENDOR_TRADIER = "tradier"
VENDOR_IBKR = "ibkr"
VENDOR_ALPACA = "alpaca"
VENDOR_MASSIVE = "massive"
ROUTE_MASSIVE = "MASSIVE"

FLAG_FALLBACK_SEAM = "fallback_seam"
FLAG_PRE_SPLIT = "pre_split_unrefetched"
FLAG_NO_VOLUME = "no_provider_volume"

# Informational flag fields per rule; identifiers, not tunables.
FLAG_FIELDS: dict[str, tuple[str, ...]] = {
    FLAG_FALLBACK_SEAM: ("close",),
    FLAG_PRE_SPLIT: ("open", "high", "low", "close"),
    FLAG_NO_VOLUME: ("volume",),
}

# The canonical (vendor, kind) identity each policy primary serves under (plan 191-13). The
# single definition: integrity_checks imports these rather than retyping the pairs.
PRIMARY_PAIR = {
    VENDOR_TRADIER: ("tradier", "consolidated"),
    VENDOR_IBKR: ("ibkr", "named"),
    VENDOR_ALPACA: ("alpaca", "sip_rth"),
    VENDOR_MASSIVE: ("massive", "sip_flat_adj"),
}
# What an Alpaca primary serves from an as-traded sip_raw observation (todo 770): the canonical
# kind that never says unadjusted, as (massive, sip_flat_adj) is for Massive. A session is served
# under exactly one of the two Alpaca pairs, by the route of the observation that won it.
ALPACA_RAW_PAIR = ("alpaca", "sip_adj")
FALLBACK_PAIR = ("ibkr", "fallback")
# The one fallback each primary may name; IBKR, the contract-keyed vendor, names none.
FALLBACK_FOR = {VENDOR_TRADIER: VENDOR_IBKR, VENDOR_ALPACA: VENDOR_IBKR}

# The raw 1d series d2-v4 reads, as (vendor, kind). Listing-venue kinds, smart_adjusted and
# Alpaca's iex_rth are never inputs (the D-17 venue study failed; adjusted bars are never
# canonical; iex_rth is not a consolidated basis, D-191-A).
RAW_DAILY_SERIES: tuple[tuple[str, str], ...] = (
    (VENDOR_TRADIER, "consolidated"),
    (VENDOR_IBKR, "smart_trades"),
    (VENDOR_ALPACA, "sip_rth"),
    (VENDOR_ALPACA, "sip_raw"),
    (VENDOR_MASSIVE, "sip_flat"),
)
# The zone whose calendar date of a series' 1d stamp is the NYSE session date: IBKR and Tradier
# stamp 00:00 UTC, Alpaca and Massive (its window_start) midnight New York. An identifier of each vendor's convention, not a
# tunable; the daily read dates rows with it, so canonical keeps one row per session.
RAW_DAILY_SESSION_ZONE: dict[tuple[str, str], str] = {
    (VENDOR_TRADIER, "consolidated"): "UTC",
    (VENDOR_IBKR, "smart_trades"): "UTC",
    (VENDOR_ALPACA, "sip_rth"): "America/New_York",
    (VENDOR_ALPACA, "sip_raw"): "America/New_York",
    (VENDOR_MASSIVE, "sip_flat"): "America/New_York",
}
_ROUTE_VENDOR = {
    ROUTE_TRADIER: VENDOR_TRADIER,
    ROUTE_SMART: VENDOR_IBKR,
    ROUTE_LEGACY: VENDOR_IBKR,
    ROUTE_ALPACA: VENDOR_ALPACA,
    ROUTE_ALPACA_RAW: VENDOR_ALPACA,
    ROUTE_MASSIVE: VENDOR_MASSIVE,
}
_VENDORS = (VENDOR_TRADIER, VENDOR_IBKR, VENDOR_ALPACA, VENDOR_MASSIVE)


@dataclass(frozen=True)
class PolicyRow:
    """One bar_source_policy decision (migration 446), [valid_from, valid_to)."""

    timeframe: str
    symbol: str | None
    valid_from: date
    valid_to: date | None
    ingress_mode: str
    primary_source: str
    fallback_source: str | None

    def covers(self, bar_date: date) -> bool:
        return self.valid_from <= bar_date and (self.valid_to is None or bar_date < self.valid_to)


@dataclass(frozen=True)
class DerivedFlag:
    """A flag the rule raises on one canonical bar; detail is JSON-safe."""

    bar_date: date
    rule: str
    fields: tuple[str, ...]
    detail: dict[str, Any] = field(compare=True, hash=False)


@dataclass(frozen=True)
class DailyV2Result:
    """Canonical bars sorted by date, their flags, and how each fallback date was decided."""

    bars: list[CanonicalBar]
    flags: list[DerivedFlag]
    refused_interior: list[date]
    head: list[date] = field(default_factory=list)
    admitted_interior: list[date] = field(default_factory=list)
    # Dates answered only on a stale scale by a vendor the rule may not use stale.
    stale_only: list[date] = field(default_factory=list)
    # Head dates refused because the seam is outside the basis tolerance (or unmeasurable).
    refused_head: list[date] = field(default_factory=list)
    # Dates whose primary answered only on a stale scale and whose fallback's current-scale
    # answer was served instead (d2-v3).
    restated: list[date] = field(default_factory=list)
    # d2-v4 guards (module docstring): zero-volume Alpaca dates, and dates whose only fallback
    # under an Alpaca primary was a zero-volume IBKR bar.
    zero_volume: list[date] = field(default_factory=list)
    zero_volume_fallback: list[date] = field(default_factory=list)
    # Sessions whose primary has no raw answer and which no fallback bar reaches (an IBKR
    # symbol row names none): by-design silence, recorded rather than skipped. The axis holds
    # only dates some vendor answered, so this inventories the unserved sessions the raw
    # answers prove, never more.
    unserved_primary: list[date] = field(default_factory=list)


def observation_from_raw(
    *,
    request_id: str | None,
    vendor: str,
    kind: str,
    bar_date: date,
    open: float,
    high: float,
    low: float,
    close: float,
    volume: int | None,
    served_at: datetime | None,
    legacy: bool,
) -> Observation:
    """One current ohlcv_raw 1d row as the rule's Observation (module docstring, Inputs).

    A row without served_at has no arrival time to judge its scale by; the ingress contract
    refuses such a write and the 1d backfill stamped every row, so one here is a defect and
    raises rather than guessing current or stale. A NULL request_id (a legacy migrated row)
    becomes the empty id: it is no split's evidence.
    """
    if served_at is None:
        raise ValueError(f"raw 1d row ({vendor}, {kind}) on {bar_date} has no served_at")
    if (vendor, kind) == (VENDOR_TRADIER, "consolidated"):
        route = ROUTE_TRADIER
    elif (vendor, kind) == (VENDOR_IBKR, "smart_trades"):
        route = ROUTE_LEGACY if legacy else ROUTE_SMART
    elif (vendor, kind) == (VENDOR_ALPACA, "sip_rth"):
        route = ROUTE_ALPACA
    elif (vendor, kind) == (VENDOR_ALPACA, "sip_raw"):
        route = ROUTE_ALPACA_RAW
    elif (vendor, kind) == (VENDOR_MASSIVE, "sip_flat"):
        route = ROUTE_MASSIVE
    else:
        raise ValueError(f"raw ({vendor!r}, {kind!r}) is not a d2-v4 input series")
    return Observation(
        request_id=request_id or "",
        route=route,
        bar_date=bar_date,
        open=open,
        high=high,
        low=low,
        close=close,
        volume=volume,
        fetched_at=served_at,
        legacy=route == ROUTE_LEGACY,
    )


def raw_session_date(vendor: str, kind: str, stamp: datetime) -> date:
    """The NYSE session date of a raw 1d row: its stamp's calendar date in the series' zone
    (RAW_DAILY_SESSION_ZONE). The daily read computes the same in SQL; this is the definition."""
    try:
        zone = RAW_DAILY_SESSION_ZONE[(vendor, kind)]
    except KeyError:
        raise ValueError(f"raw ({vendor!r}, {kind!r}) is not a d2-v4 input series") from None
    if stamp.tzinfo is None:
        raise ValueError("a raw 1d stamp must be timezone-aware")
    return stamp.astimezone(ZoneInfo(zone)).date()


def alpaca_era_start(rows: Sequence[PolicyRow]) -> date | None:
    """The first valid_from of a 1d default row naming Alpaca primary, or None (module
    docstring, one volume basis)."""
    starts = [
        r.valid_from
        for r in rows
        if r.timeframe == TIMEFRAME and r.symbol is None and r.primary_source == VENDOR_ALPACA
    ]
    return min(starts, default=None)


# The routes served unadjusted: never stale, divided by every market split (d2-v6, todo 770).
_UNADJUSTED_ROUTES = frozenset({ROUTE_MASSIVE, ROUTE_ALPACA_RAW})


def is_primary_pair(vendor: str, pair: tuple[str, str]) -> bool:
    """Whether `pair` is an identity a policy primary `vendor` serves under (either Alpaca kind)."""
    return pair == PRIMARY_PAIR[vendor] or (vendor == VENDOR_ALPACA and pair == ALPACA_RAW_PAIR)


def _served_pair(
    obs: Observation, vendor: str, day: date, era_start: date | None
) -> tuple[str, str]:
    """The identity a primary's winning observation serves under: the canonical raw kind for an
    as-traded Alpaca row, else the policy primary's pair."""
    if obs.route == ROUTE_ALPACA_RAW:
        return ALPACA_RAW_PAIR
    return primary_pair(vendor, day, era_start)


def primary_pair(vendor: str, day: date, era_start: date | None) -> tuple[str, str]:
    """The canonical identity a policy primary serves under on `day`: an IBKR primary inside the
    Alpaca era serves as (ibkr, fallback)."""
    if vendor == VENDOR_IBKR and era_start is not None and day >= era_start:
        return FALLBACK_PAIR
    return PRIMARY_PAIR[vendor]


def resolve_policy(rows: Sequence[PolicyRow], symbol: str, bar_date: date) -> PolicyRow:
    """The 1d policy row for (symbol, date): a symbol row beats the default; none raises."""
    covering = [r for r in rows if r.timeframe == TIMEFRAME and r.covers(bar_date)]
    for scope in (symbol, None):
        matched = [r for r in covering if r.symbol == scope]
        if len(matched) > 1:
            raise LookupError(
                f"bar_source_policy rows overlap for ({TIMEFRAME}, {scope}) on {bar_date}"
            )
        if matched:
            return matched[0]
    raise LookupError(f"no bar_source_policy row covers ({TIMEFRAME}, {symbol}) on {bar_date}")


def _epoch(dt: datetime) -> float:
    if dt.tzinfo is None:
        return float(calendar.timegm(dt.timetuple())) + dt.microsecond / 1e6
    return dt.timestamp()


def _stale_for(obs: Observation, split: SplitRecord) -> bool:
    if obs.route in _UNADJUSTED_ROUTES:
        return False  # served unadjusted: rescaled by every market split, never stale (d2-v6)
    if split.rescale_routes or not split.stales:
        # a calendar_audit split rescales its routes and stales no one (todo 587); a
        # massive_reference split is one the incumbents carry adjusted as served (d2-v6)
        return False
    if obs.bar_date > split.effective_date:
        return (
            False  # effective_date is the last day on the old scale (migration 400): its bar is old
        )
    if obs.legacy:
        return True
    return _epoch(obs.fetched_at) < _epoch(split.recorded_at) and (
        obs.request_id not in split.evidence_request_ids
    )


def _is_current(obs: Observation, splits: Sequence[SplitRecord]) -> bool:
    return not any(_stale_for(obs, split) for split in splits)


def _restated_close(obs: Observation, splits: Sequence[SplitRecord]) -> float | None:
    """A stale close on the current scale (measurement only), or None when it has none."""
    if obs.legacy:
        return None
    scale = 1.0
    for split in sorted(splits, key=lambda s: (s.effective_date, _epoch(s.recorded_at))):
        if _stale_for(obs, split):
            if not (math.isfinite(split.factor) and split.factor > 0):
                return None
            scale *= split.factor
    return obs.close / scale


def _best(candidates: Sequence[Observation]) -> Observation:
    """SMART before LEGACY_IMPORT, then the latest fetch, then the larger request id."""
    return max(candidates, key=lambda o: (not o.legacy, _epoch(o.fetched_at), o.request_id))


@dataclass
class _VendorDay:
    current: Observation | None = None
    stale: Observation | None = None


def _basis_close(day: _VendorDay, splits: Sequence[SplitRecord]) -> float | None:
    """A primary vendor's close on the current scale for the basis (module docstring, Basis)."""
    if day.current is not None:
        return day.current.close
    if day.stale is not None:
        return _restated_close(day.stale, splits)
    return None


# corporate_action.inferred_by of a split recovered from the external calendar (migration 567):
# the one kind of split the rule applies as a route rescale (todo 587); the one definition is
# corporate_actions' table of split sources.
CALENDAR_AUDIT = CALENDAR_AUDIT_SOURCE


# The raw 1d series a calendar_audit split can record unadjusted (its detail.unadjusted_routes,
# one {vendor, kind} per series measured on the old scale against the calendar), and the
# observation routes each carries (todo 587). They are the series canonical serves under the
# current policy (IBKR primary and fallback, Alpaca primary); Tradier is policy data of the closed
# pre-D row and serves nothing, so the audit never measures it and no row can name it.
RESCALABLE_SERIES: dict[tuple[str, str], frozenset[str]] = {
    (VENDOR_IBKR, "smart_trades"): frozenset({ROUTE_SMART, ROUTE_LEGACY}),
    (VENDOR_ALPACA, "sip_rth"): frozenset({ROUTE_ALPACA}),
}


def rescale_routes(vendor: str, kind: str) -> frozenset[str]:
    """The observation routes of one raw series a calendar_audit split measured unadjusted."""
    try:
        return RESCALABLE_SERIES[(vendor, kind)]
    except KeyError:
        raise ValueError(f"raw ({vendor!r}, {kind!r}) is no rescalable 1d series") from None


def _rescales(obs: Observation, split: SplitRecord) -> bool:
    """Whether a split divides the observation's route: every market split divides the
    unadjusted Massive route (d2-v6); a calendar_audit split divides the routes it names."""
    if obs.route in _UNADJUSTED_ROUTES:
        return split.market_fact
    return obs.route in split.rescale_routes


def _rescale_factors(obs: Observation, splits: Sequence[SplitRecord]) -> list[float]:
    """The factors of the rescale splits over the observation's route dated on or after its bar
    (effective_date is the last day on the old scale), in effective-date order (todo 587)."""
    return [
        split.factor
        for split in sorted(splits, key=lambda s: s.effective_date)
        if _rescales(obs, split) and obs.bar_date <= split.effective_date
    ]


def split_scale(obs: Observation, splits: Sequence[SplitRecord]) -> float:
    """The cumulative factor dividing an observation's prices: the product of _rescale_factors,
    multiplied left to right in effective-date order (1.0 when none applies). The order and the
    single division are the lineage view's (canonical_bar_lineage, migration 568), so the two
    stay bit-exact."""
    scale = 1.0
    for factor in _rescale_factors(obs, splits):
        scale *= factor
    return scale


def _rescaled(obs: Observation, splits: Sequence[SplitRecord]) -> Observation:
    """Prices divided by split_scale, volume (a share count) multiplied by it through
    corporate_actions.rescale_volume, the rounding the lineage view repeats. An observation no
    rescale split covers is returned as is."""
    if not _rescale_factors(obs, splits):
        return obs
    scale = split_scale(obs, splits)
    return replace(
        obs,
        open=obs.open / scale,
        high=obs.high / scale,
        low=obs.low / scale,
        close=obs.close / scale,
        volume=rescale_volume(obs.volume, scale),
    )


def _by_vendor_day(
    observations: Sequence[Observation], splits: Sequence[SplitRecord]
) -> dict[str, dict[date, _VendorDay]]:
    pools: dict[str, dict[date, tuple[list[Observation], list[Observation]]]] = {
        vendor: {} for vendor in _VENDORS
    }
    for obs in observations:
        if obs.what_to_show != "TRADES":
            raise ValueError(
                f"observation {obs.request_id} is {obs.what_to_show!r}; derive_daily takes "
                "TRADES observations only (the caller must filter)"
            )
        vendor = _ROUTE_VENDOR.get(obs.route)
        if vendor is None:
            continue
        obs = _rescaled(obs, splits)
        current, stale = pools[vendor].setdefault(obs.bar_date, ([], []))
        (current if _is_current(obs, splits) else stale).append(obs)
    return {
        vendor: {
            day: _VendorDay(
                current=_best(current) if current else None,
                stale=_best(stale) if stale else None,
            )
            for day, (current, stale) in days.items()
        }
        for vendor, days in pools.items()
    }


def _median_ratio(dates: Sequence[date], ratios: dict[date, float]) -> float | None:
    return statistics.median(ratios[d] for d in dates) if dates else None


def _nearest(
    hole_index: int, common_index: Sequence[int], common_dates: Sequence[date], n: int
) -> list[date]:
    """The n common sessions nearest the hole by session distance; ties to the earlier one."""
    right = bisect_left(common_index, hole_index)
    left = right - 1
    chosen: list[date] = []
    while len(chosen) < n and (left >= 0 or right < len(common_index)):
        left_gap = hole_index - common_index[left] if left >= 0 else None
        right_gap = common_index[right] - hole_index if right < len(common_index) else None
        if right_gap is None or (left_gap is not None and left_gap <= right_gap):
            chosen.append(common_dates[left])
            left -= 1
        else:
            chosen.append(common_dates[right])
            right += 1
    return chosen


def _bar(obs: Observation, pair: tuple[str, str], flags: tuple[str, ...]) -> CanonicalBar:
    if obs.volume is None:
        flags = flags + (FLAG_NO_VOLUME,)
    return CanonicalBar(
        bar_date=obs.bar_date,
        open=obs.open,
        high=obs.high,
        low=obs.low,
        close=obs.close,
        volume=obs.volume,
        vendor=pair[0],
        kind=pair[1],
        request_ids=(obs.request_id,),
        flags=flags,
    )


def _check_policy(policy: PolicyRow) -> None:
    if policy.ingress_mode != "observed":
        raise ValueError(
            f"1d policy is {policy.ingress_mode!r}; d2-v4 derives only an observed timeframe"
        )
    if policy.primary_source not in PRIMARY_PAIR:
        raise ValueError(f"1d primary source {policy.primary_source!r} has no d2-v4 rule")
    if (
        policy.fallback_source is not None
        and FALLBACK_FOR.get(policy.primary_source) != policy.fallback_source
    ):
        raise ValueError(
            f"fallback {policy.fallback_source!r} under primary {policy.primary_source!r} has "
            "no d2-v4 rule (only IBKR may fall back, for Tradier or Alpaca)"
        )


def _is_trade(obs: Observation) -> bool:
    return obs.volume is not None and obs.volume > 0


def _basis_ratios(
    primary: dict[date, _VendorDay], ibkr: dict[date, _VendorDay], splits: Sequence[SplitRecord]
) -> dict[date, float]:
    """IBKR's current close over the primary's basis close, per common session (sorted)."""
    return {
        d: ibkr_current.close / primary_close
        for d in sorted(primary)
        if d in ibkr
        and (ibkr_current := ibkr[d].current) is not None
        and (primary_close := _basis_close(primary[d], splits)) is not None
        # A non-positive close is a provider defect the scrub flags; it measures no basis.
        and primary_close > 0
    }


def _within(ratio: float | None, tolerance_bp: float) -> bool:
    return ratio is not None and abs(ratio - 1.0) * BP <= tolerance_bp


@dataclass(frozen=True)
class _Screened:
    """The vendor-day pools after the zero-volume guard, and the Alpaca dates it dropped."""

    days: dict[str, dict[date, _VendorDay]]
    zero_volume: list[date]


def _screen(observations: Sequence[Observation], splits: Sequence[SplitRecord]) -> _Screened:
    is_alpaca = [_ROUTE_VENDOR.get(o.route) == VENDOR_ALPACA for o in observations]
    traded = {
        o.bar_date for o, a in zip(observations, is_alpaca, strict=True) if a and _is_trade(o)
    }
    zero_volume = sorted(
        {o.bar_date for o, a in zip(observations, is_alpaca, strict=True) if a} - traded
    )
    days = _by_vendor_day(
        [o for o, a in zip(observations, is_alpaca, strict=True) if not a or _is_trade(o)],
        splits,
    )
    return _Screened(days, zero_volume)


def servable_primary_dates(
    observations: Sequence[Observation], splits: Sequence[SplitRecord]
) -> dict[str, frozenset[date]]:
    """Per primary that names a fallback (Tradier, Alpaca): the dates it can serve on the
    current scale, after the zero-volume guard. Where it cannot, an (ibkr, fallback) bar conforms
    to the policy (integrity_checks.policy_conformance)."""
    days = _screen(observations, splits).days
    return {
        vendor: frozenset(d for d, v in days[vendor].items() if v.current is not None)
        for vendor in FALLBACK_FOR
    }


@dataclass(frozen=True)
class _BasisFrame:
    """One primary vendor against the IBKR fallback: its head, the common sessions on the pair's
    own session axis (the dates either answered), and the head seam verdict."""

    head: date | None
    position: dict[date, int]
    ratios: dict[date, float]
    common_dates: list[date]
    common_index: list[int]
    head_admitted: bool

    @classmethod
    def build(
        cls,
        primary: dict[date, _VendorDay],
        ibkr: dict[date, _VendorDay],
        splits: Sequence[SplitRecord],
        window_sessions: int,
        tolerance_bp: float,
    ) -> _BasisFrame:
        head = min(primary, default=None)
        position = {d: i for i, d in enumerate(sorted(set(primary) | set(ibkr)))}
        ratios = _basis_ratios(primary, ibkr, splits)
        common_dates = sorted(ratios)
        seam = [d for d in common_dates if d >= head][:window_sessions] if head else []
        return cls(
            head=head,
            position=position,
            ratios=ratios,
            common_dates=common_dates,
            common_index=[position[d] for d in common_dates],
            head_admitted=_within(_median_ratio(seam, ratios), tolerance_bp),
        )

    def within_tolerance(self, day: date, window_sessions: int, tolerance_bp: float) -> bool:
        window = _nearest(self.position[day], self.common_index, self.common_dates, window_sessions)
        return _within(_median_ratio(window, self.ratios), tolerance_bp)


def apply_kind_gate(
    observations: Sequence[Observation], cutover_from: date | None
) -> list[Observation]:
    """The 1d kind gate (todo 770): without a cutover record sip_raw observations are ignored; from
    `cutover_from` on sip_rth observations are ignored (no fallback between the two kinds), and
    sip_raw is read only from there. A session is whole in one kind."""
    out = []
    for o in observations:
        if o.route == ROUTE_ALPACA_RAW and (cutover_from is None or o.bar_date < cutover_from):
            continue
        if o.route == ROUTE_ALPACA and cutover_from is not None and o.bar_date >= cutover_from:
            continue
        out.append(o)
    return out


def _refuse_raw_basis_change(observations: Sequence[Observation], tolerance_bp: float) -> None:
    """A basis-change signature on sip_raw is a loud anomaly (todo 770): two as-traded answers of
    one session whose closes differ by more than the basis tolerance mean the vendor changed basis
    (a split-sized ratio), which last-wins would otherwise resolve silently to the newer."""
    closes: dict[date, list[float]] = {}
    for o in observations:
        if o.route == ROUTE_ALPACA_RAW and o.close > 0:
            closes.setdefault(o.bar_date, []).append(o.close)
    for day, values in sorted(closes.items()):
        if len(values) > 1 and not _within(max(values) / min(values), tolerance_bp):
            raise ValueError(
                f"sip_raw basis change on {day}: as-traded closes {sorted(values)} differ by more "
                "than the basis tolerance; resolve by a split row or a re-ask, not last-wins"
            )


def derive_daily(
    observations: Sequence[Observation],
    policy_rows: Sequence[PolicyRow],
    splits: Sequence[SplitRecord],
    *,
    symbol: str,
    basis_window_sessions: int,
    basis_tolerance_bp: float,
    cutover_from: date | None = None,
) -> DailyV2Result:
    """The canonical 1d bars of one symbol under d2-v6 (module docstring). `cutover_from` is the
    from_session of the symbol's 1d bar_kind_cutover in force at the derivation horizon."""
    observations = apply_kind_gate(observations, cutover_from)
    _refuse_raw_basis_change(observations, basis_tolerance_bp)
    if basis_window_sessions < 1:
        raise ValueError("basis_window_sessions must be at least 1")
    screened = _screen(observations, splits)
    days = screened.days
    frames = {
        vendor: _BasisFrame.build(
            days[vendor], days[VENDOR_IBKR], splits, basis_window_sessions, basis_tolerance_bp
        )
        for vendor in FALLBACK_FOR
    }
    # The session axis is the dates any vendor answered, Massive only once a policy row names it
    # (d2-v6): raw Massive lands before the policy switch, and its sessions are no unserved
    # sessions of an incumbent primary. Every other vendor's dates stay on the axis, so a date no
    # policy row covers still fails loudly in resolve_policy.
    massive_named = any(r.primary_source == VENDOR_MASSIVE for r in policy_rows)
    axis = sorted(set().union(*(days[v] for v in _VENDORS if v != VENDOR_MASSIVE or massive_named)))
    era_start = alpaca_era_start(policy_rows)

    bars: list[CanonicalBar] = []
    flags: list[DerivedFlag] = []
    head: list[date] = []
    seam_heads: dict[str, list[date]] = {vendor: [] for vendor in FALLBACK_FOR}
    refused_head: list[date] = []
    admitted: list[date] = []
    refused: list[date] = []
    stale_only: list[date] = []
    restated: list[date] = []
    zero_volume_fallback: list[date] = []
    unserved_primary: list[date] = []

    for day in axis:
        policy = resolve_policy(policy_rows, symbol, day)
        _check_policy(policy)
        vendor = policy.primary_source
        primary = days[vendor].get(day)
        if primary is not None and primary.current is not None:
            bars.append(
                _bar(primary.current, _served_pair(primary.current, vendor, day, era_start), ())
            )
            continue
        fallback = days[policy.fallback_source].get(day) if policy.fallback_source else None
        frame = frames.get(vendor)
        if primary is not None and primary.stale is not None:
            if (
                fallback is not None
                and fallback.current is not None
                and (vendor != VENDOR_ALPACA or _is_trade(fallback.current))
                and frame is not None
                and frame.within_tolerance(day, basis_window_sessions, basis_tolerance_bp)
            ):
                restated.append(day)
                bars.append(_bar(fallback.current, FALLBACK_PAIR, ()))
            else:
                bars.append(
                    _bar(
                        primary.stale,
                        _served_pair(primary.stale, vendor, day, era_start),
                        (FLAG_PRE_SPLIT,),
                    )
                )
            continue
        if fallback is None or frame is None:
            # The primary has no raw answer and no fallback bar reaches the session: either the
            # policy names no fallback (an IBKR symbol row names none, todo 566 class B) or the
            # named fallback did not answer either. No canonical bar, recorded rather than
            # silent.
            unserved_primary.append(day)
            continue
        if fallback.current is None:
            stale_only.append(day)
            continue
        if vendor == VENDOR_ALPACA and not _is_trade(fallback.current):
            zero_volume_fallback.append(day)
            continue
        if frame.head is None:
            # No primary answer at all: nothing to splice against, the fallback is the series.
            head.append(day)
        elif day < frame.head:
            if not frame.head_admitted:
                refused_head.append(day)
                continue
            head.append(day)
            seam_heads[vendor].append(day)
        else:
            if not frame.within_tolerance(day, basis_window_sessions, basis_tolerance_bp):
                refused.append(day)
                continue
            admitted.append(day)
        bars.append(_bar(fallback.current, FALLBACK_PAIR, ()))

    for vendor, vendor_head in seam_heads.items():
        if vendor_head:
            bars = _with_seam(
                bars, flags, vendor, vendor_head, frames[vendor], basis_window_sessions
            )

    for bar in bars:
        for rule in bar.flags:
            if rule != FLAG_FALLBACK_SEAM:
                flags.append(
                    DerivedFlag(
                        bar.bar_date,
                        rule,
                        FLAG_FIELDS[rule],
                        {"vendor": bar.vendor, "kind": bar.kind},
                    )
                )
    flags.sort(key=lambda f: (f.bar_date, f.rule))
    return DailyV2Result(
        bars=bars,
        flags=flags,
        refused_interior=refused,
        head=head,
        admitted_interior=admitted,
        stale_only=stale_only,
        refused_head=refused_head,
        restated=restated,
        unserved_primary=unserved_primary,
        zero_volume=screened.zero_volume,
        zero_volume_fallback=zero_volume_fallback,
    )


def _with_seam(
    bars: list[CanonicalBar],
    flags: list[DerivedFlag],
    vendor: str,
    head: list[date],
    frame: _BasisFrame,
    window_sessions: int,
) -> list[CanonicalBar]:
    """Mark the first primary bar after an admitted head with the measured seam."""
    primary_head = frame.head
    assert primary_head is not None  # a seam head exists only before a primary head
    first = next(
        (
            i
            for i, b in enumerate(bars)
            if is_primary_pair(vendor, (b.vendor, b.kind)) and b.bar_date >= primary_head
        ),
        None,
    )
    if first is None:
        return bars
    overlap = [d for d in frame.common_dates if d >= primary_head][:window_sessions]
    median = _median_ratio(overlap, frame.ratios)
    seam_bar = bars[first]
    flags.append(
        DerivedFlag(
            seam_bar.bar_date,
            FLAG_FALLBACK_SEAM,
            FLAG_FIELDS[FLAG_FALLBACK_SEAM],
            {
                "fallback_source": VENDOR_IBKR,
                "head_first": head[0].isoformat(),
                "head_last": head[-1].isoformat(),
                "n_head_bars": len(head),
                "window_sessions": window_sessions,
                "n_common": len(overlap),
                "median_ratio": median,
                "deviation_bp": None if median is None else abs(median - 1.0) * BP,
            },
        )
    )
    seam = replace(seam_bar, flags=seam_bar.flags + (FLAG_FALLBACK_SEAM,))
    return [*bars[:first], seam, *bars[first + 1 :]]
