"""The E17 H0 battery for family 1, the short interest members (methodology-change-ledger E17,
condition 2; prereg docs/plans/2026-12-04-family1-short-interest-prereg-draft.md section 6 item 5;
driver scripts/research/e17_null_battery.py --battery
src.intelligence.research.null_battery_short_interest).

The daily residual battery's return panels and stresses (null_battery_daily_residual) at this
family's horizon, plus a synthetic days-to-cover record per name, scored through the run's own
route: versions on a twice-monthly settlement calendar with FINRA's publication lag go through
`short_interest_panel` (point in time, the 45-day staleness bound, the change from the previous
settlement), then the registered members (research/specs/short_interest_h21.yaml, never retyped)
over R1 and timing.timing_test.

H0: days to cover carries no information about future returns. Its log is a name level, a slow
AR(1) state whose innovations load on the same session's return (shorts react to past moves), an
iid term per settlement, and a term that falls with the size of the last two weeks' moves (volume,
the denominator, rises with them). Nothing reads a later return. The persistence and dispersion are
measured on the 2026-12-19 capture (input values only, universe names, 2018 to 2025 settlements):
name-level sd 1.16, within-name sd 1.01 with autocorrelation 0.62, 0.52, 0.35 and 0.23 at lags of
1, 2, 6 and 12 settlements, which is a slow state of sd 0.83 and time constant 115 sessions plus an
iid term of sd 0.57. The return and move-size loadings are declared assumptions, not measured
(section 8 of the prereg forbids joining the data to a return); a stress cell raises the first.

The slow state's time constant is longer than the members' declared memory of 65 sessions, so with
static per-name means the state carries drift from beyond the E17 memory L. That is the case this
battery exists to measure.

Status 2026-12-23: not to be run or bound. As the family is registered (memory 65 sessions, E17
L = 86) the `days_to_cover` arm over-rejects under this null, in the hypothesis direction: the
static-mean cell at 100 names rejects about 24 percent of 300 sims at 0.05, mean t +0.96, and
about 3 percent with the return loading at 0, so the cause is the state carrying returns older
than L. The bias does not shrink with width while the noise does, so 100 names understates it.
The memory declaration (and then this battery's width and gating cells) is to be settled first.

Every constant is a named value here, declared in the registration ledger line before the first
block, and changed only by a dated amendment. Compute only.
"""

from __future__ import annotations

import dataclasses
import functools
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import lfilter

from src.intelligence.research import battery_pass, member_sources, static_sizes
from src.intelligence.research import null_battery_daily_residual as daily
from src.intelligence.research.combiner import EqualWeight
from src.intelligence.research.families.short_interest import short_interest_panel
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
from src.intelligence.research.spec import load_spec_from_file
from src.intelligence.research.timing import e17_memory, timing_test

_REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC_PATH = "research/specs/short_interest_h21.yaml"
# The real run scores 2018-03-01 to 2025-12-23 with history before it; a longer tested span here
# would hide small-sample size distortion. Warmup, the E17 memory L and the target's reach come
# out of this panel, which leaves about 1,820 tested sessions, as the real span does.
SESSIONS = 2035
_S1_EXTRA_SESSIONS = 273  # the S1 cell's loading warmup, so its tested span matches the others
NAMES = 100  # the daily residual battery's width

GATE_STATIC_SD = 0.06  # per-name mean, in units of the idiosyncratic daily sd (the daily battery's)
GATE_MARKET_MEAN = 0.04
MAX_AGE_DAYS = 45  # the reader's staleness bound (short_interest_source.MAX_AGE_DAYS)

# The days-to-cover generator (natural log of the ratio). Declared before any block.
LEVEL_SD = 1.16  # per-name level, measured
STATE_SD = 0.83  # stationary sd of the slow AR(1) state, measured
STATE_TAU = 115.0  # its time constant in sessions, measured
NOISE_SD = 0.57  # iid per settlement, measured
RETURN_LOADING = 0.3  # correlation of the state's innovation with that session's return: assumed
STRESS_LOADING = 0.7  # stress cell
MOVE_LOADING = 0.15  # fall in the log ratio per unit of mean |return| above its normal value
HOLE_FRACTION = 0.01  # hostile cells: share of settlements with no volume (NaN, never filled)
_SETTLEMENT_GAPS = (10, 11)  # sessions between settlements, alternating (twice a month)
_PUBLICATION_LAG = 7  # sessions from settlement to FINRA's publication
_ABS_NORMAL_MEAN = math.sqrt(2.0 / math.pi)
_STREAM = 1  # SeedSequence stream of this generator, apart from the return panel's


@dataclasses.dataclass(frozen=True)
class ShortInterestScenario(daily.DailyScenario):
    names: int = NAMES
    return_loading: float = RETURN_LOADING
    hole_fraction: float = 0.0


DIAGNOSTIC_CELLS = frozenset(
    {"short_interest_static_3x_diagnostic", "short_interest_loading_stress"}
)


@functools.lru_cache(maxsize=1)
def _spec():
    return load_spec_from_file(_REPO_ROOT / SPEC_PATH, root=_REPO_ROOT).model


def calendar(sessions: int) -> tuple[np.ndarray, np.ndarray]:
    """(session days datetime64[D], decision times datetime64[s]): weekdays from 2000-01-03, each
    row deciding at the next session's open."""
    days = np.busday_offset(np.datetime64("2000-01-03"), np.arange(sessions + 1))
    decision = days[1:].astype("datetime64[s]") + np.timedelta64(14 * 3600 + 1800, "s")
    return days[:-1], decision


def settlement_rows(sessions: int) -> np.ndarray:
    """Session rows of the settlement dates whose publication falls inside the panel."""
    gaps = np.resize(_SETTLEMENT_GAPS, sessions // min(_SETTLEMENT_GAPS) + 1)
    rows = np.cumsum(gaps) - gaps[0]
    return rows[rows + _PUBLICATION_LAG < sessions]


def synthetic_versions(
    sc: ShortInterestScenario, resid: np.ndarray, seed: int
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Per name (settlement, available_at, days to cover) of one H0 panel. A value reads returns up
    to its settlement session only and is available from the end of its publication day. A name has
    no version before it lists."""
    rng = np.random.default_rng([seed, _STREAM])
    sessions, m = resid.shape
    # The S1 cell hands back residual returns at the price scale; every other cell is at unit sd.
    u = np.nan_to_num(resid) / (daily._PRICE_SCALE if sc.s1 else 1.0)
    phi = math.exp(-1.0 / STATE_TAU)
    c = sc.return_loading
    shock = c * u + math.sqrt(1.0 - c * c) * rng.standard_normal(u.shape)
    scale = math.sqrt(1.0 - phi * phi)
    shock[0] /= scale  # start from the stationary law
    state = STATE_SD * lfilter([scale], [1.0, -phi], shock, axis=0)
    days, _ = calendar(sessions)
    rows = settlement_rows(sessions)
    moves = np.abs(u).cumsum(axis=0)
    width = _SETTLEMENT_GAPS[0]
    before = np.where((rows >= width)[:, None], moves[rows - width], 0.0)
    count = np.minimum(rows + 1, width)[:, None]
    move = (moves[rows] - before) / count
    log_ratio = (
        rng.normal(0.0, LEVEL_SD, m)
        + state[rows]
        + NOISE_SD * rng.standard_normal((len(rows), m))
        - MOVE_LOADING * (move - _ABS_NORMAL_MEAN)
    )
    ratio = np.exp(log_ratio)
    if sc.hole_fraction:
        ratio[rng.random(ratio.shape) < sc.hole_fraction] = np.nan
    settlement = days[rows]
    available = (days[rows + _PUBLICATION_LAG] + 1).astype("datetime64[s]") + np.timedelta64(
        5 * 3600, "s"
    )
    listed = np.isfinite(resid)
    first = np.where(listed.any(axis=0), listed.argmax(axis=0), sessions)
    return [
        (settlement[rows >= first[k]], available[rows >= first[k]], ratio[rows >= first[k], k])
        for k in range(m)
    ]


@dataclasses.dataclass(frozen=True)
class _Panel:
    """The fields `member_sources.compute_panel_members` reads from a panel, with no mask."""

    short_interest_level: np.ndarray
    short_interest_change: np.ndarray
    member: None = None


def member_arrays(spec, sc: ShortInterestScenario, resid: np.ndarray, seed: int) -> dict:
    """What the run computes for this spec from the versions: the reader's arrays, then each
    member over its panel field. NaN on a row the name has no return, as the reader gives no value
    on a session with no bar."""
    _, decision = calendar(len(resid))
    level, change = short_interest_panel(
        decision, synthetic_versions(sc, resid, seed), max_age_days=MAX_AGE_DAYS
    )
    listed = np.isfinite(resid)
    panel = _Panel(np.where(listed, level, np.nan), np.where(listed, change, np.nan))
    return member_sources.compute_panel_members(spec, panel, bars_per_session=1)  # type: ignore[arg-type]  # _Panel is the duck-typed Panel the member kernels read


def _score(alpha, vol, target, trade, memory: int):
    """R1 and the E17 timing test with the spec's construction, horizon and warmup."""
    spec = _spec()
    weights, has = rank_vol_neutral_weights(
        alpha, vol=vol, direction=1.0, coverage_floor=spec.construction.coverage_floor
    )
    return timing_test(
        weights,
        target,
        has,
        trade,
        bars_per_session=1,
        warmup_sessions=spec.scoring.warmup_sessions,
        memory_sessions=e17_memory(memory, spec.horizon, 1, spec.construction.vol_window_sessions),
        overlap_sessions=spec.horizon - 1,
    )


def _arms(sc: ShortInterestScenario, seed: int):
    spec = _spec()
    resid, target = daily.null_panel(sc, seed)
    window = spec.construction.vol_window_sessions
    vol = trailing_vol(
        resid,
        window_rows=window,
        min_finite=math.ceil(spec.construction.vol_min_finite_fraction * window),
    )
    trade = np.zeros(len(resid), dtype=bool)
    trade[spec.scoring.warmup_sessions + (len(resid) - SESSIONS) :] = True
    arrays = member_arrays(spec, sc, resid, seed)
    alphas = []
    for member in spec.members:
        alphas.append(arrays[member.name])
        yield member.name, _score(
            arrays[member.name], vol, target, trade, member.slot_history_sessions
        )
    book = EqualWeight((1.0,) * len(alphas)).combine(np.stack(alphas, axis=2), None)  # type: ignore[arg-type]  # target is unread: fixed signs, no fold
    yield "book_equal", _score(
        book, vol, target, trade, max(m.slot_history_sessions for m in spec.members)
    )


def simulate(sc: ShortInterestScenario, seed: int) -> dict[str, tuple[float, float]]:
    """One H0 panel: {arm: (t, p)} for each member and the equal-weight book."""
    return {name: (r.hac.t, r.hac.p) for name, r in _arms(sc, seed)}


def simulate_series(sc: ShortInterestScenario, seed: int) -> dict[str, np.ndarray]:
    """One H0 panel: {arm: D_s series} for the StepM battery."""
    return {name: r.series for name, r in _arms(sc, seed)}


def scenarios() -> tuple[ShortInterestScenario, ...]:
    """The gating cells and two diagnostics (the list and its order are declared in the
    registration ledger line)."""
    base: dict[str, Any] = dict(
        market_mean=GATE_MARKET_MEAN, sessions=SESSIONS, horizon=_spec().horizon
    )
    static: dict[str, Any] = dict(base, static_sd=GATE_STATIC_SD)
    other: dict[str, Any] = dict(
        t4_noise=True,
        factor_sd=0.5,
        vol_clustering=True,
        late_fraction=0.4,
        late_name=True,
        hole_fraction=HOLE_FRACTION,
    )
    cell = ShortInterestScenario
    return (
        cell("short_interest_gaussian", **base),
        cell("short_interest_static_means", **static),
        cell(
            "short_interest_static_means_negative_loading", return_loading=-RETURN_LOADING, **static
        ),
        cell("short_interest_late_listings", late_fraction=0.4, late_name=True, **base),
        cell("short_interest_hostile", **static, **other),
        cell("short_interest_hostile_no_static", **base, **other),
        cell(
            "short_interest_s1_hostile",
            s1=True,
            **{**static, "sessions": SESSIONS + _S1_EXTRA_SESSIONS},
            **other,
        ),
        cell("short_interest_static_3x_diagnostic", **{**static, "static_sd": 3 * GATE_STATIC_SD}),
        cell("short_interest_loading_stress", return_loading=STRESS_LOADING, **static),
    )


def inputs_mismatch(spec) -> list[str]:
    """What this battery simulates that the family spec does not say (battery_pass.make_record
    refuses a bind while this is non-empty)."""
    out = []
    if battery_pass.battery_input_hash(spec) != battery_pass.battery_input_hash(_spec()):
        out.append(f"inputs differ from {SPEC_PATH}")
    sources = {m.panel_source for m in spec.members}
    if sources != {"short_interest_level", "short_interest_change"}:
        out.append(f"members: the battery simulates the two short interest fields, not {sources}")
    if spec.construction.direction != 1:
        out.append("direction")
    return out


def static_gate() -> static_sizes.StaticGate:
    """The gating cells' declared static per-name sd and market mean (in absolute value), one cell
    row per session, as the sibling batteries declare them. The hostile cells, with volatility
    clustering, realise less than declared (about 0.04 and 0.03 measured)."""
    return static_sizes.gate_from_cells(
        __name__,
        1,
        scenarios(),
        DIAGNOSTIC_CELLS,
        static=lambda c: (c.static_sd,),
        time_of_day=lambda c: (abs(c.market_mean),),
    )
