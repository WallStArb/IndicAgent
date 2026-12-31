"""The E17 H0 battery for the combined-feature book (todo 442, attempt 1; certificate plan
docs/plans/2026-12-06-combined-feature-book-plan.md, Task 3; spec
docs/plans/2026-12-06-combined-feature-book-prereg-draft.md).

The registered book combines 199 persistent feature members with the multi-input ridge
(`combiner_multi`), builds R1 weights (coverage floor 20, volatility window 60 sessions) and is
scored on the 669 statistic at horizon 5. Each cell draws members that are independent of the
future returns by construction (an AR(1) per name and member at the member's time constant, or,
in `cfr_path`, causal statistics of the null's own returns), routes them through the centred
rank, and scores the book with the walk-forward ridge exactly as the run will. Gating cells
report one arm, `book_ridge`; the diagnostic cell adds the two report arms. Every array is
synthetic. Compute only.

The cells take the longest member memory as a parameter (`max_member_memory`), so the same
battery serves the statistical-reach standard and the exact-memory standard.
"""

from __future__ import annotations

import collections
import dataclasses
import datetime
import json
import math
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

import numpy as np

from src.intelligence.research import static_sizes
from src.intelligence.research.book import book_memory, book_timing
from src.intelligence.research.combiner import EqualWeight, SignFold
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec
from src.intelligence.research.construction import RankVolNeutral, scored_name_vol
from src.intelligence.research.families.features import centred
from src.intelligence.research.horizon import HorizonRule
from src.intelligence.research.null_battery import MEASURED_STATIC_CELL_SD, listing_mask
from src.intelligence.research.portfolio import trailing_vol
from src.intelligence.research.synthetic_daily import (
    _OVERNIGHT_SHARE,
    _WARMUP_SESSIONS,
    GATE_MARKET_MEAN,
    DailyScenario,
    _ar1,
    _forward,
    _price_panel,
    _returns,
    _session_bounds,
    _session_listed,
    _split,
)
from src.intelligence.research.synthetic_daily import null_panel as daily_null_panel
from src.intelligence.research.timing_persistence import persistent_book_timing

# Battery design constants (APR-exempt, pre-registered with the plan): changing one changes the
# gate and needs a rerun.
RIDGE_WINDOW_SESSIONS = 252
RIDGE_REFIT_SESSIONS = 21
HORIZON = 5
# The registered target (todo 442; lead rulings 2026-12-30): the session window price, whose exit
# may wait 5 sessions. The cells' returns stay open to open (no measurable change in the null
# rate, note logs/lead/window-target-null-1230.md, which did not simulate late exits); the purge,
# embargo and E17 memory take the wait.
TARGET_WINDOW: dict[str, Any] = {
    "rule": "session_window",
    "min_bar_share": 0.2,
    "exit_wait_sessions": 5,
}
SPAN_HORIZON = HORIZON + TARGET_WINDOW["exit_wait_sessions"]
MEMBERS = (
    199  # the plan's declared set: the default of a cell and the fallback of `active_member_set`
)
LAMBDA_GRID = (0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0)
INNER_BLOCKS = 5
MIN_OBS_FRACTION = 0.08
MIN_MEMBERS = 100
CONSTRUCTION = "rank_vol_neutral"  # the construction the cells run (RankVolNeutral)
VOL_WINDOW_SESSIONS = 60  # the registered book's construction, not the persistent battery's 20
COVERAGE_FLOOR = 20
SCORED_NAMES_ONLY = True  # the registered book's construction.scored_names_only
VOL_FLOOR_QUANTILE = 0.1  # and its vol_floor_quantile
# p5, p50, p95 of residual daily volatility in percent over eligible common stock and ADRs at
# 2025-12-22 (442 universe proposal page 1); the null names take this spread around a median of 1.
RESID_VOL_PCT = (0.78, 2.06, 6.81)
_Z95 = 1.6448536269514722
_SPREAD_STREAM = 18  # the per-name volatility stream of a seed
# (time constant in sessions, members) of the legacy 199-member set (no member-set file), summing
# to MEMBERS; a different member count thins or repeats the classes evenly (`_taus`). A resolved
# member set carries its own classes (`tau_classes`).
MEMBER_TAU_CLASSES = ((1, 17), (5, 32), (20, 53), (60, 23), (200, 74))
# The prereg map (section 6) from a member's memory in sessions to its null time constant: memory
# 0 gives 1, 1 to 20 give 5, 21 to 63 give 20, 64 to 327 give 60, 328 and more give 200 (the 328
# to 504 band by lead ruling R5, a prereg amendment). (upper bound inclusive, tau), in order.
TAU_MAP = ((0, 1), (20, 5), (63, 20), (327, 60))
TAU_LONGEST = 200
_REFIT_ANCHOR = datetime.date(2004, 1, 2)
_FACTOR_SHARE = 0.3  # share of each AR member's variance from its tau class's name-level factor
FACTOR_SD = 0.5  # the factor cells' common-factor sd (daily battery's, loadings null_panels')
_PATH_WINDOWS = (5, 252)  # cfr_path member windows, geometric between these
_UNDEFINED_BLOCK = 0.25  # share of members undefined together on an undefined name
_STREAM = 17  # the member stream of a seed, as the persistent battery's first member

LEGACY_MAX_MEMBER_MEMORY = 1164
MEMBER_SET_PATH = "research/certificates/e17_member_set_ridge_multi.json"
_CODE_ROOT = Path(__file__).resolve().parents[3]


@dataclasses.dataclass(frozen=True)
class MemberSet:
    """The book's members: the count and the longest member memory the cells stand in for (the
    certificate binds both; E17's L follows the memory) and, once resolved from the landed
    registry, the members by name. `columns` are the sorted member names, `memory_sessions` each
    column's declared memory and `origin` each column's feature-origin group (the kernel
    registry's origin, prereg section 8's nine groups), both as (column, value) pairs in column
    order. `members` and `max_member_memory` are derived from them when they are present, and an
    inconsistent pair is refused. The legacy set carries the two numbers only."""

    members: int
    max_member_memory: int
    columns: tuple[str, ...] = ()
    memory_sessions: tuple[tuple[str, int], ...] = ()
    origin: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if not (self.columns or self.memory_sessions or self.origin):
            return
        cols = self.columns
        if list(cols) != sorted(set(cols)):
            raise ValueError("member columns must be sorted and unique")
        if tuple(c for c, _ in self.memory_sessions) != cols:
            raise ValueError("memory_sessions must name exactly the member columns, in order")
        if tuple(c for c, _ in self.origin) != cols:
            raise ValueError("origin must name exactly the member columns, in order")
        if self.members != len(cols):
            raise ValueError(f"members {self.members} != {len(cols)} named columns")
        longest = max(m for _, m in self.memory_sessions)
        if self.max_member_memory != longest:
            raise ValueError(
                f"max_member_memory {self.max_member_memory} != the longest named memory {longest}"
            )

    def to_json(self) -> dict:
        """The member-set file's content (the resolver writes it; `active_member_set` reads it)."""
        return {
            "columns": list(self.columns),
            "max_member_memory": self.max_member_memory,
            "members": self.members,
            "memory_sessions": dict(self.memory_sessions),
            "origin": dict(self.origin),
        }

    @classmethod
    def from_json(cls, raw: Mapping[str, Any]) -> MemberSet:
        """A resolved file's member set; refuses a file that does not name its members."""
        missing = [f for f in ("columns", "memory_sessions", "origin") if f not in raw]
        if missing:
            raise ValueError(f"member-set file names no {missing}: rerun the resolver")
        cols = tuple(raw["columns"])
        return cls(
            int(raw["members"]),
            int(raw["max_member_memory"]),
            cols,
            tuple((c, int(raw["memory_sessions"][c])) for c in cols),
            tuple((c, str(raw["origin"][c])) for c in cols),
        )


LEGACY_MEMBER_SET = MemberSet(MEMBERS, LEGACY_MAX_MEMBER_MEMORY)


def member_set_from_registry(
    memory_sessions: Mapping[str, int],
    controls: Collection[str],
    origins: Mapping[str, str],
) -> MemberSet:
    """The member set of a column list: `controls` are the columns `concept_registry.is_control`
    flags (read from the registry by the resolver, never a name list); they are never members
    and so count in neither the member count nor the longest memory. `memory_sessions` maps each
    candidate column to its declared memory in sessions and `origins` each to its feature-origin
    group."""
    drop = set(controls)
    kept = {c: int(m) for c, m in memory_sessions.items() if c not in drop}
    if not kept:
        raise ValueError("no member is left once the controls are excluded")
    unknown = sorted(c for c in kept if c not in origins)
    if unknown:
        raise ValueError(f"members with no origin: {unknown[:10]}")
    cols = tuple(sorted(kept))
    return MemberSet(
        len(cols),
        max(kept.values()),
        cols,
        tuple((c, kept[c]) for c in cols),
        tuple((c, str(origins[c])) for c in cols),
    )


def active_member_set(root: Path = _CODE_ROOT) -> MemberSet:
    """The member set the battery stands for: the resolver's committed file when the landed
    registry has been resolved (scripts/research/resolve_combined_member_set.py), else the plan's
    199-member set. Cells, the admission check and the certificate all read this one function; a
    spec whose members differ from it is refused at binding, never certified."""
    path = root / MEMBER_SET_PATH
    if not path.exists():
        return LEGACY_MEMBER_SET
    return MemberSet.from_json(json.loads(path.read_text()))


def member_tau(memory_sessions: int) -> int:
    """A member's null time constant from its member memory (the prereg map, TAU_MAP)."""
    if memory_sessions < 0:
        raise ValueError(f"memory must be non-negative: {memory_sessions}")
    return next((tau for bound, tau in TAU_MAP if memory_sessions <= bound), TAU_LONGEST)


def tau_classes(member_set: MemberSet) -> tuple[tuple[int, int], ...]:
    """The member set's (tau, members) classes, ascending tau, empty classes left out. The
    memory is the member memory the set carries (reach plus max_age_rows, the one definition L
    and the set's longest memory use; lead ruling 2026-12-07). The legacy set, which names no
    members, keeps MEMBER_TAU_CLASSES."""
    if not member_set.memory_sessions:
        return MEMBER_TAU_CLASSES
    counts = collections.Counter(member_tau(m) for _, m in member_set.memory_sessions)
    return tuple((tau, counts[tau]) for tau in sorted(counts))


def _encode_mix(classes: tuple[tuple[int, int], ...]) -> str:
    """A cell's mix as a string of tau:count pairs: JSON-stable, so a driver record's cell
    compares equal to the battery's own after a round trip."""
    return ",".join(f"{tau}:{count}" for tau, count in classes)


def _decode_mix(text: str) -> tuple[tuple[int, int], ...]:
    try:
        pairs = [tuple(int(v) for v in part.split(":")) for part in text.split(",")]
    except ValueError as error:
        raise ValueError(f"tau_mix must be tau:count pairs: {text!r}") from error
    if not pairs or any(len(p) != 2 or p[0] < 1 or p[1] < 1 for p in pairs):
        raise ValueError(f"tau_mix must be tau:count pairs: {text!r}")
    return tuple((p[0], p[1]) for p in pairs)


LEGACY_TAU_MIX = _encode_mix(MEMBER_TAU_CLASSES)
_TAU_PROFILES: dict[str, tuple[tuple[int, int], ...] | None] = {
    "mix": None,  # the cell's own tau_mix (the member set's classes)
    "fast": ((1, 40), (5, 60), (20, 99)),  # tau at most 20
    "slow": ((200, 1),),  # the persistence limit: tau 200 throughout, whatever the member count
}


@dataclasses.dataclass(frozen=True)
class CombinedScenario:
    name: str
    members: int = MEMBERS  # `scenarios()` sets it from `active_member_set()`
    names: int = 60
    sessions: int = 4000
    tau_profile: str = "mix"  # "mix" | "fast" | "slow"
    tau_mix: str = LEGACY_TAU_MIX  # the "mix" profile's classes; `scenarios()` sets it
    path_built: bool = False  # members are causal statistics of the null's own returns
    max_member_memory: int = LEGACY_MAX_MEMBER_MEMORY  # longest declared member memory (L follows)
    market_mean: float = 0.0  # per-session net market mean of the null returns (daily battery's)
    t4_noise: bool = False
    static_cell_sd: float = 0.0
    factor_sd: float = 0.0
    vol_clustering: bool = False
    late_fraction: float = 0.0
    late_name: bool = False
    undefined_share: float = 0.0
    s1: bool = False
    vol_spread: bool = False  # names take the measured residual volatility spread

    def __post_init__(self) -> None:
        if self.tau_profile not in _TAU_PROFILES:
            raise ValueError(f"tau_profile must be one of {sorted(_TAU_PROFILES)}")
        if self.members < 1:
            raise ValueError(f"members must be positive: {self.members}")
        _decode_mix(self.tau_mix)


def scenarios(member_set: MemberSet | None = None) -> tuple[CombinedScenario, ...]:
    """The twelve cells in the order the driver seeds them (by position: append, never insert),
    each at the active member set (the plan's 199 members at memory 1,164 until a landed registry
    is resolved)."""
    ms = member_set or active_member_set()
    # Every cell carries the daily battery's market-mean stress, so the static gate admits a real
    # panel's net market mean (plan 2 T3). A field on each cell: no cell is added, removed or
    # reordered, so seeding by position is unchanged.
    base: dict[str, Any] = dict(
        members=ms.members,
        max_member_memory=ms.max_member_memory,
        market_mean=GATE_MARKET_MEAN,
        vol_spread=True,
        tau_mix=_encode_mix(tau_classes(ms)),
    )
    static = 2 * MEASURED_STATIC_CELL_SD
    hostile: dict[str, Any] = dict(  # prereg section 6: all stresses together, through S1
        **base,
        t4_noise=True,
        factor_sd=FACTOR_SD,
        vol_clustering=True,
        late_fraction=0.4,
        late_name=True,
        static_cell_sd=static,
        s1=True,
    )
    return (
        CombinedScenario("cfr_mix", **base),
        CombinedScenario("cfr_fast", **base, tau_profile="fast"),
        CombinedScenario("cfr_slow", **base, tau_profile="slow"),
        CombinedScenario("cfr_path", **base, path_built=True),
        CombinedScenario("cfr_t4", **base, t4_noise=True),
        CombinedScenario("cfr_factor", **base, factor_sd=FACTOR_SD),
        CombinedScenario("cfr_static", **base, static_cell_sd=static),
        CombinedScenario(
            "cfr_late", **base, late_fraction=0.4, late_name=True, undefined_share=0.2
        ),
        CombinedScenario("cfr_hostile", **hostile),
        CombinedScenario("cfr_hostile_n600", names=600, **hostile),
        CombinedScenario("cfr_static_n600", **base, names=600, static_cell_sd=static),
        # diagnostic only: the known E17 limit, static 0.3 with volatility clustering
        CombinedScenario("cfr_static_vol_stress", **base, static_cell_sd=0.3, vol_clustering=True),
    )


DIAGNOSTIC_CELLS = frozenset({"cfr_static_vol_stress"})
GATING_CELLS: tuple[str, ...] = tuple(
    sc.name for sc in scenarios() if sc.name not in DIAGNOSTIC_CELLS
)


def spec_for(sc: CombinedScenario) -> MultiInputRidgeSpec:
    """The registered book's combiner (the cell fixes it; no cell tunes it)."""
    return MultiInputRidgeSpec(
        window_rows=RIDGE_WINDOW_SESSIONS,
        refit_rows=RIDGE_REFIT_SESSIONS,
        embargo=SPAN_HORIZON + 1,
        lambda_grid=LAMBDA_GRID,
        inner_blocks=INNER_BLOCKS,
        min_obs_fraction=MIN_OBS_FRACTION,
        min_members=min(MIN_MEMBERS, sc.members),  # a small test panel cannot hold 100
        refit_anchor=_REFIT_ANCHOR,
    )


def cell_memory_sessions(sc: CombinedScenario) -> int:
    """The cell's E17 L: book_memory over the longest member memory, the ridge's training reach
    and the 60-session volatility window."""
    return book_memory(
        [sc.max_member_memory],
        [sc.max_member_memory],
        SPAN_HORIZON,
        spec_for(sc),
        HorizonRule(),
        1,
        VOL_WINDOW_SESSIONS,
    ).sessions


# --- the members --------------------------------------------------------------------------


def _taus(sc: CombinedScenario) -> list[int]:
    """One time constant per member: the profile's classes in order, thinned or repeated evenly
    when the cell's member count is not the profile's."""
    classes = _TAU_PROFILES[sc.tau_profile] or _decode_mix(sc.tau_mix)
    full = np.repeat([t for t, _ in classes], [c for _, c in classes])
    idx = np.round(np.linspace(0, len(full) - 1, sc.members)).astype(int)
    return [int(t) for t in full[idx]]


def _lagged_path_member(resid: np.ndarray, window: int, wilder: bool) -> np.ndarray:
    """A causal statistic of the null's own returns, read up to the previous row only: the
    rolling mean over `window` rows or the Wilder recursion with alpha 1 / window, then shifted
    one row so row t sees rows before t. NaN where the name has no return at t - 1."""
    finite = np.isfinite(resid)
    r = np.where(finite, resid, 0.0)
    if wilder:
        from scipy.signal import lfilter

        a = 1.0 / window
        stat = lfilter([a], [1.0, -(1.0 - a)], r, axis=0)
    else:
        pad = np.zeros((1, resid.shape[1]))
        cs = np.vstack([pad, np.cumsum(r, axis=0)])
        cn = np.vstack([pad, np.cumsum(finite, axis=0)])
        lo = np.maximum(np.arange(1, len(resid) + 1) - window, 0)
        count = cn[1:] - cn[lo]
        with np.errstate(invalid="ignore", divide="ignore"):
            stat = np.where(count >= max(window // 2, 1), (cs[1:] - cs[lo]) / count, np.nan)
    out = np.full(resid.shape, np.nan)
    out[1:] = np.where(finite[:-1], stat[:-1], np.nan)
    return out


def member_stack(sc: CombinedScenario, seed: int, resid: np.ndarray) -> np.ndarray:
    """float32 [n, m, K] of centred member alphas. AR members draw one stream per (seed,
    battery); `resid` (the null's returns [n, m], NaN where a name is not listed) sets the
    listing and, in a path cell, the members themselves."""
    n, m = resid.shape
    k = sc.members
    listed = _session_listed(resid, 1)
    stack = np.full((n, m, k), np.nan, dtype=np.float32)
    rng = np.random.default_rng((seed, _STREAM))
    if sc.path_built:
        windows = np.round(np.geomspace(*_PATH_WINDOWS, k)).astype(int)
        raw = (
            _lagged_path_member(resid, int(w), wilder=bool(j % 2)) for j, w in enumerate(windows)
        )
    else:
        raw = _ar1_members(rng, n, m, _taus(sc), listed)
    undefined = None
    if sc.undefined_share > 0:
        names = rng.random(m) < sc.undefined_share
        lo = k // 2
        undefined = (names, slice(lo, lo + max(int(k * _UNDEFINED_BLOCK), 1)))
    for j, x in enumerate(raw):
        if undefined is not None and undefined[1].start <= j < undefined[1].stop:
            x = np.where(undefined[0][None, :], np.nan, x)
        stack[:, :, j] = centred(x, bars_per_session=1, coverage_floor=COVERAGE_FLOOR)
    return stack


def _ar1_members(rng, n: int, m: int, taus: list[int], listed: np.ndarray):
    """AR(1) members, NaN before listing, each sharing 30 percent of its variance with a
    name-level factor of its own time constant."""
    factors: dict[int, np.ndarray] = {}
    own, shared = math.sqrt(1.0 - _FACTOR_SHARE), math.sqrt(_FACTOR_SHARE)
    for tau in taus:
        if tau not in factors:
            factors[tau] = _ar1(rng, n, m, float(tau))
        x = own * _ar1(rng, n, m, float(tau)) + shared * factors[tau]
        x[~listed] = np.nan
        yield x


# --- scoring ------------------------------------------------------------------------------


def _daily(sc: CombinedScenario) -> DailyScenario:
    return DailyScenario(
        sc.name,
        sessions=sc.sessions,
        names=sc.names,
        market_mean=sc.market_mean,
        t4_noise=sc.t4_noise,
        static_sd=sc.static_cell_sd,
        factor_sd=sc.factor_sd,
        vol_clustering=sc.vol_clustering,
        late_fraction=sc.late_fraction,
        late_name=sc.late_name,
        s1=sc.s1,
        horizon=HORIZON,
    )


def null_panel(sc: CombinedScenario, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """The cell's H0 residual returns and target. With `vol_spread`, each name's moves take one
    lognormal volatility with the measured percentiles (its two halves matched to p5 and p95)
    before S1 and the target see them. The market mean is added after, common to every name and
    times rms(scale): in units of the pooled sd it stays the size the static gate reports, and
    it gives no name a static mean of its own. Composed from the daily generator's own steps, in
    its order."""
    daily = _daily(sc)
    if not sc.vol_spread:
        return daily_null_panel(daily, seed)
    low, mid, high = RESID_VOL_PCT
    z = np.random.default_rng([seed, _SPREAD_STREAM]).standard_normal(sc.names)
    sigma = np.where(z < 0, math.log(mid / low), math.log(high / mid)) / _Z95
    scale = np.exp(sigma * z)
    shift = daily.market_mean * math.sqrt(float(np.mean(scale**2)))
    rng = np.random.default_rng(seed)
    u = _returns(dataclasses.replace(daily, market_mean=0.0), rng)
    listed = listing_mask(daily, rng)
    overnight, intraday = (move * scale for move in _split(u, rng))
    overnight += _OVERNIGHT_SHARE * shift
    intraday += (1.0 - _OVERNIGHT_SHARE) * shift
    if daily.s1:
        from src.intelligence.research.runner import FACTOR_SPECS, compute_residuals

        res = compute_residuals(
            _price_panel(overnight, intraday, listed),
            horizon=daily.horizon,
            factor_spec=FACTOR_SPECS["vintage_1"],
        )
        return res.bar, res.fwd
    resid = np.where(listed, overnight + intraday, np.nan)
    target = _forward(
        np.where(listed, overnight, np.nan), np.where(listed, intraday, np.nan), daily.horizon
    )
    return resid, target


def simulate_detail(sc: CombinedScenario, seed: int) -> dict[str, tuple[float, float, int]]:
    """One H0 panel: {arm: (t, p, tested sessions)}. Gating cells report `book_ridge` only; the
    diagnostic cell adds `report_ridge_e17` (the plain timing test) and `report_equal_infold`."""
    resid, target = null_panel(sc, seed)
    stack = member_stack(sc, seed, resid)
    dates = _session_bounds(sc.sessions)[0]
    memory = cell_memory_sessions(sc)
    vol = trailing_vol(resid, window_rows=VOL_WINDOW_SESSIONS, min_finite=VOL_WINDOW_SESSIONS // 2)
    trade = np.zeros(len(resid), dtype=bool)
    trade[_WARMUP_SESSIONS:] = True
    vol = scored_name_vol(vol, target, trade, memory_sessions=memory, bars_per_session=1)
    rule = RankVolNeutral(1.0, COVERAGE_FLOOR, vol_floor_quantile=VOL_FLOOR_QUANTILE)
    common = dict(
        rule=rule,
        bars_per_session=1,
        warmup_sessions=_WARMUP_SESSIONS,
        memory_sessions=memory,
        row_session_dates=dates,
    )
    spec = spec_for(sc)
    arms = {
        "book_ridge": persistent_book_timing(
            stack, target, vol, trade, combiner=spec, overlap_sessions=HORIZON - 1, **common
        ).timing.hac
    }
    if sc.name in DIAGNOSTIC_CELLS:
        arms["report_ridge_e17"] = book_timing(
            stack, target, vol, trade, combiner=spec, **common
        ).timing.hac
        fold = SignFold(
            RIDGE_WINDOW_SESSIONS,
            RIDGE_REFIT_SESSIONS,
            SPAN_HORIZON + 1,
            refit_anchor=_REFIT_ANCHOR,
        )
        arms["report_equal_infold"] = book_timing(
            stack,
            target,
            vol,
            trade,
            combiner=EqualWeight((None,) * sc.members, min_members=spec.min_members, fold=fold),
            **common,
        ).timing.hac
    return {arm: (h.t, h.p, h.n) for arm, h in arms.items()}


def simulate(sc: CombinedScenario, seed: int) -> dict[str, tuple[float, float]]:
    """One H0 panel: {arm: (t, p)}, the driver's interface."""
    return {arm: (t, p) for arm, (t, p, _) in simulate_detail(sc, seed).items()}


# --- admission ----------------------------------------------------------------------------


def certified_inputs() -> dict:
    """The member count and the cell's L the certificate binds (the active member set)."""
    ms = active_member_set()
    return {
        "target_window": dict(TARGET_WINDOW),
        "members": ms.members,
        "max_member_memory": ms.max_member_memory,
        "memory_sessions": cell_memory_sessions(
            CombinedScenario(
                "certified", members=ms.members, max_member_memory=ms.max_member_memory
            )
        ),
    }


MEMBER_SIGNAL = "src.intelligence.research.families.combined_features.centred"


def member_route_mismatch(member, memory: Mapping[str, int]) -> str | None:
    """Why one member is not the route the cells certify, or None: the centred rank
    (`MEMBER_SIGNAL`, no params) on a stored 1d feature column, `max_age_rows` 1, unsmoothed, no
    panel source or orthogonalization, at the member set's declared memory (`memory`, column to
    the member's declared memory rows). The one statement of the route: the family binding
    (`inputs_mismatch`) and the runner's ridge_multi admission (plan 2 T7) both call it."""
    inp = member.input
    route = (
        member.signal == MEMBER_SIGNAL
        and dict(member.params) == {}
        and inp is not None
        and inp.kind == "feature"
        and inp.tf == "1d"
        and inp.max_age_rows == 1
        and member.smoothing_half_life is None
        and member.panel_source is None
        and member.orthogonalize is None
    )
    if not route:
        return f"member {member.name}: not the certified 1d centred feature route"
    if inp.column in memory and member.declared_memory_rows != memory[inp.column]:
        return (
            f"member {member.name}: declared memory {member.declared_memory_rows}, the member set "
            f"has {memory[inp.column]}"
        )
    return None


def inputs_mismatch(spec) -> list[str]:
    """What this battery simulates that the family spec does not say (battery_pass.make_record
    refuses a bind while this is non-empty). The family-level inputs only: the members by name
    against the resolved member set (`active_member_set`, in its sorted column order), horizon 5,
    every member the certified centred rank on a stored 1d feature column (`max_age_rows` 1, no
    smoothing, no sign, no panel source) at its declared memory, and the construction's coverage
    floor, vol window and warmup. The book-level settings (window, refit, lambda grid, anchor,
    ...) are the certificate's (`certificate.ridge_multi_config`), not this function's. An
    unresolved member set (no names) is refused: nothing can be bound to a nameless set."""
    ms = active_member_set()
    out = []
    if not ms.columns:
        out.append("members: the member set is unresolved (no member-set file names its members)")
    else:
        memory = dict(ms.memory_sessions)
        columns = [m.input.column if m.input is not None else None for m in spec.members]
        if columns != list(ms.columns):
            missing = sorted(set(ms.columns) - set(columns))
            extra = sorted(set(map(str, columns)) - set(ms.columns))
            out.append(
                f"members: spec has {len(columns)} columns, the member set {ms.members} "
                f"(missing {missing[:5]}, extra {extra[:5]}, or out of the set's order)"
            )
        out += [r for m in spec.members if (r := member_route_mismatch(m, memory)) is not None]
    window = spec.panel.target_window
    declared = None if window is None else window.target()
    if declared != TARGET_WINDOW:
        out.append(f"target_window: spec has {declared}, battery has {TARGET_WINDOW}")
    c = spec.construction
    checks = {
        "construction": (CONSTRUCTION, c.name),
        "horizon": (HORIZON, spec.horizon),
        "coverage_floor": (COVERAGE_FLOOR, c.coverage_floor),
        "vol_window_sessions": (VOL_WINDOW_SESSIONS, c.vol_window_sessions),
        "vol_min_finite": (
            VOL_WINDOW_SESSIONS // 2,
            math.ceil(c.vol_min_finite_fraction * c.vol_window_sessions),
        ),
        "warmup_sessions": (_WARMUP_SESSIONS, spec.scoring.warmup_sessions),
        "direction": (1, c.direction),
    }
    out += [
        f"{name}: spec has {registered}, battery has {battery}"
        for name, (battery, registered) in checks.items()
        if battery != registered
    ]
    return out


def static_gate() -> static_sizes.StaticGate:
    """The sizes every gating cell holds at: static per-name sd and the market mean (in absolute
    value), one cell row per session, in the form of the daily battery's gate."""
    return static_sizes.gate_from_cells(
        __name__,
        1,
        scenarios(),
        DIAGNOSTIC_CELLS,
        static=lambda c: (c.static_cell_sd,),
        time_of_day=lambda c: (abs(c.market_mean),),
    )
