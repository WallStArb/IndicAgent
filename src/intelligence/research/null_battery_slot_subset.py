"""The H0 battery for family 1 slot-subset configurations (todo 457 step 3, design 2026-12-22
family1-slot-subset section 8; E17 condition 2).

The cells are family 1's twenty (`null_battery.scenarios()`, same names and order, so seeds by
position do not move). One simulation draws the panel once (the same random draws as
`null_battery.null_panel`, none after), fits S1 once per target horizon, and scores seven
declared configurations with both members (same-slot means of 5 and 20 sessions) on that one
panel:

    trade slots [0], [12], [0, 12] x keep none and 0.1 at horizon 2, plus [0] at keep 0.1 at
    horizon `bars_per_session` (the auction-to-auction hold: open to the session's close).

19 of the 20 cells have 8 rows a session, so they have no slot 12: the closing slot is the
session's last slot there (slot 3, `_cell_slots`); the 26-row cell (real_grid_hostile) is
unchanged. The keep gate is applied to the traded rows only; with E17's trade
mask the rows outside carry no weight in D_s, so the result equals gating every row and then
masking (a test pins it bit for bit). The battery ignores a cell's combiner: the book arms of
family 1's cells are not scored here.

Compute only: no I/O, no database. The driver is scripts/research/e17_null_battery.py with
`--battery src.intelligence.research.null_battery_slot_subset`; a pass is bound once per
configuration through battery_pass.make_record (each configuration has its own input hash).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from src.intelligence.research import keep_gate, null_battery, static_sizes
from src.intelligence.research.families.intraday_periodicity import SLOT_BARS, same_slot_mean
from src.intelligence.research.null_battery import (
    DIAGNOSTIC_CELLS,
    NullScenario,
    listing_mask,
    scenarios,
)
from src.intelligence.research.panel import Panel
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
from src.intelligence.research.timing import TimingResult, e17_memory, timing_test

__all__ = ["DIAGNOSTIC_CELLS", "scenarios"]

MEMBER_WINDOWS = (5, 20)  # the hold's members
CLOSING_SLOT = 12  # slot 12 of 13 at 26 rows a session; the last slot on a shorter session
_COVERAGE_FLOOR = 20
_VOL_WINDOW_SESSIONS = 20
_VOL_MIN_FINITE_SHARE = 0.5  # of the vol window's rows
_WARMUP_SESSIONS = 252
_DIRECTION = 1.0
_FACTOR_SPEC = "vintage_1"
HOLD_HORIZON = 26  # spec horizon of the hold: bars_per_session at the production grid


@dataclasses.dataclass(frozen=True)
class Configuration:
    slots: tuple[int, ...]
    keep: float | None
    hold: bool = False  # target: open to the session's close (horizon bars_per_session)

    @property
    def name(self) -> str:
        keep = "all" if self.keep is None else f"keep{self.keep:g}"
        slots = "_".join(str(j) for j in self.slots)
        return f"slots{slots}_{keep}" + ("_hold" if self.hold else "")

    @property
    def horizon(self) -> int:
        return HOLD_HORIZON if self.hold else SLOT_BARS


CONFIGURATIONS = (
    *(
        Configuration(slots, keep)
        for slots in ((0,), (CLOSING_SLOT,), (0, CLOSING_SLOT))
        for keep in (None, 0.1)
    ),
    Configuration((0,), 0.1, hold=True),
)
_DECLARED = {(c.slots, c.keep, c.horizon) for c in CONFIGURATIONS}


def _spec_key(spec) -> tuple[tuple[int, ...] | None, float | None, int]:
    c = spec.construction
    return (None if c.trade_slots is None else tuple(c.trade_slots), c.keep, spec.horizon)


def is_declared(spec) -> bool:
    """True when the spec's (trade_slots, keep, horizon) is one of the seven configurations on
    the production session grid: slot 12 and the hold's horizon mean something else on another,
    and the battery input hash does not carry the grid."""
    return spec.panel.analysis_bars_per_session == HOLD_HORIZON and _spec_key(spec) in _DECLARED


def declared_text() -> str:
    return "; ".join(
        f"slots {list(s)} keep {k} horizon {h}" for s, k, h in sorted(_DECLARED, key=str)
    )


def arms_for(spec) -> tuple[str, ...]:
    """The arms of the spec's own configuration: a pass judges these and no others, at the bound
    quantile of their own checks (battery_pass.problems). Raises for an undeclared spec."""
    for c in CONFIGURATIONS:
        if (c.slots, c.keep, c.horizon) == _spec_key(spec):
            return tuple(f"{c.name}/mean{w}" for w in MEMBER_WINDOWS)
    raise ValueError(f"configuration {_spec_key(spec)} is not one of the seven declared")


def inputs_mismatch(spec) -> list[str]:
    """Why a spec is not what this battery simulates (battery_pass.make_record refuses): its
    configuration is undeclared, a member is not a same-slot mean of 5 or 20 sessions, or a
    session grid, construction or scoring field differs from the battery's own."""
    out = []
    bps = spec.panel.analysis_bars_per_session
    if bps != HOLD_HORIZON:
        out.append(f"{bps} rows a session, not the battery's {HOLD_HORIZON} rows")
    if _spec_key(spec) not in _DECLARED:
        out.append(f"configuration {_spec_key(spec)} is not one of the seven declared")
    for m in spec.members:
        if not m.signal.endswith(".same_slot_mean") or m.params.get("window_sessions") not in (
            MEMBER_WINDOWS
        ):
            out.append(f"member {m.name} is not a same-slot mean of {MEMBER_WINDOWS} sessions")
    c = spec.construction
    window = _VOL_WINDOW_SESSIONS * bps
    checks = {
        "direction": (_DIRECTION, c.direction),
        "coverage_floor": (_COVERAGE_FLOOR, c.coverage_floor),
        "vol_window_sessions": (_VOL_WINDOW_SESSIONS, c.vol_window_sessions),
        "vol_min_finite": (
            int(window * _VOL_MIN_FINITE_SHARE),
            math.ceil(c.vol_min_finite_fraction * c.vol_window_sessions * bps),
        ),
        "warmup_sessions": (_WARMUP_SESSIONS, spec.scoring.warmup_sessions),
        "factor_spec": (_FACTOR_SPEC, spec.factor_spec),
    }
    out += [name for name, (battery, registered) in checks.items() if battery != registered]
    return out


def static_gate() -> static_sizes.StaticGate:
    """Family 1's gate (static sizes are a property of the panel) under this battery's name."""
    return dataclasses.replace(null_battery.static_gate(), battery=__name__)


def _cell_slots(slots: tuple[int, ...], bars_per_session: int) -> tuple[int, ...]:
    last = bars_per_session // SLOT_BARS - 1
    return tuple(sorted({min(j, last) for j in slots}))


def _s1_residuals(
    bars: np.ndarray, sc: NullScenario, horizon: int
) -> tuple[np.ndarray, np.ndarray]:
    """null_battery._s1 at another target horizon (equal to it at SLOT_BARS; a test pins that)."""
    from src.intelligence.research.runner import FACTOR_SPECS, compute_residuals

    bps = sc.bars_per_session
    n, m = bars.shape
    close = np.exp(np.log(100.0) + np.nancumsum(0.01 * bars, axis=0))
    opens = np.vstack([np.full((1, m), 100.0), close[:-1]])
    opens[np.isnan(bars)] = np.nan
    close[np.isnan(bars)] = np.nan
    days = np.repeat(np.arange(sc.sessions), bps) * np.timedelta64(1, "D")
    stamps = (
        np.datetime64("2000-01-03T14:30")
        + days
        + np.tile(np.arange(bps), sc.sessions) * (np.timedelta64(15, "m"))
    )
    panel = Panel(
        tf="15m",
        symbols=tuple(f"s{j}" for j in range(m)),
        timestamps=stamps,
        bars_per_session=bps,
        valid=np.ones(n, dtype=bool),
        open=opens,
        close=close,
        volume=np.ones((n, m)),
    )
    res = compute_residuals(panel, horizon=horizon, factor_spec=FACTOR_SPECS[_FACTOR_SPEC])
    return res.bar, res.fwd


def draw_panel(sc: NullScenario, seed: int):
    """(rng, u [S, J, m] slot returns, listed [n, m], bars [n, m]): every random draw of a
    simulation, in null_battery.null_panel's order. Nothing after this draws."""
    rng = np.random.default_rng(seed)
    u = null_battery._slot_returns(sc, rng)
    listed = listing_mask(sc, rng)
    bars = null_battery._bars(u, rng)
    bars[~listed] = np.nan
    return rng, u, listed, bars


def _panels(sc: NullScenario, seed: int) -> dict[bool, tuple[np.ndarray, np.ndarray]]:
    """{hold: (residual bar returns, target)}: the horizon-2 panel and the hold's."""
    bps = sc.bars_per_session
    _, u, listed, bars = draw_panel(sc, seed)
    if sc.s1:
        return {False: _s1_residuals(bars, sc, SLOT_BARS), True: _s1_residuals(bars, sc, bps)}
    target = null_battery._target(u, bps)
    target[~listed] = np.nan
    slot_ok = listed.reshape(sc.sessions, -1, SLOT_BARS, sc.names).all(axis=2)
    target[np.isnan(null_battery._target(np.where(slot_ok, u, np.nan), bps))] = np.nan
    # the hold: the whole next session's return at slot 0's row, NaN unless every slot is whole
    total = np.where(slot_ok.all(axis=1, keepdims=True), u.sum(axis=1, keepdims=True), np.nan)
    hold = null_battery._target(total, bps)
    hold[~listed] = np.nan
    return {False: (bars, target), True: (bars, hold)}


def masked_weights(
    alpha: np.ndarray, vol: np.ndarray, mask: np.ndarray, keep: float | None
) -> tuple[np.ndarray, np.ndarray]:
    """The rank (keep None) or keep-gated weights on the rows of `mask` only; zero weights and
    no position elsewhere. Equals computing every row and then masking, row by row."""
    rows = np.flatnonzero(mask)
    if keep is None:
        sub, has_sub = rank_vol_neutral_weights(
            alpha[rows], vol=vol[rows], direction=_DIRECTION, coverage_floor=_COVERAGE_FLOOR
        )
    else:
        sub, has_sub = keep_gate.keep_gate_weights(
            alpha[rows],
            vol[rows],
            keep=keep,
            coverage_floor=_COVERAGE_FLOOR,
            direction=_DIRECTION,
        )
    weights = np.zeros(alpha.shape)
    has = np.zeros(len(alpha), dtype=bool)
    weights[rows], has[rows] = sub, has_sub
    return weights, has


def simulate_timings(sc: NullScenario, seed: int) -> dict[str, TimingResult]:
    """{configuration/member: E17 timing result} for the seven configurations on one H0 panel."""
    bps = sc.bars_per_session
    window = _VOL_WINDOW_SESSIONS * bps
    base_trade = np.zeros(sc.sessions * bps, dtype=bool)
    base_trade[_WARMUP_SESSIONS * bps :] = True
    out: dict[str, TimingResult] = {}
    for hold, (resid, target) in _panels(sc, seed).items():
        vol = trailing_vol(
            resid, window_rows=window, min_finite=int(window * _VOL_MIN_FINITE_SHARE)
        )
        alphas = {
            w: same_slot_mean(
                resid, bars_per_session=bps, coverage_floor=_COVERAGE_FLOOR, window_sessions=w
            )
            for w in MEMBER_WINDOWS
        }
        for cfg in (c for c in CONFIGURATIONS if c.hold == hold):
            mask = keep_gate.slot_rows(len(resid), bps, _cell_slots(cfg.slots, bps))
            for w, alpha in alphas.items():
                weights, has = masked_weights(alpha, vol, mask, cfg.keep)
                out[f"{cfg.name}/mean{w}"] = timing_test(
                    weights,
                    target,
                    has,
                    base_trade & mask,
                    bars_per_session=bps,
                    warmup_sessions=_WARMUP_SESSIONS,
                    memory_sessions=e17_memory(
                        w, bps if hold else SLOT_BARS, bps, _VOL_WINDOW_SESSIONS
                    ),
                )
    return out


def simulate(sc: NullScenario, seed: int) -> dict[str, tuple[float, float]]:
    """One H0 panel: {configuration/member: (t, p)}, the driver's contract."""
    return {arm: (r.hac.t, r.hac.p) for arm, r in simulate_timings(sc, seed).items()}
