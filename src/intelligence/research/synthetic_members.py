"""The combined-feature book's member power plant (todo 442, plan 2 T11; Group A: it enters the
battery closure through `families.combined_features`, so it is frozen with the battery).

The plant, declared for the registration (docs/plans/2026-12-07-442-plan2-counted-run.md, T11):
a latent signal f per name, AR(1) at tau 20 and sd 1; member k is `rho_k f + noise_k`, the noise
AR(1) at the member's tau class with a name-level common factor per class at 0.3 of its variance
(as in the battery); `rho` drawn once from a seeded normal and scaled so the members' summed
signal variance is `signal_share`; the target is `plant_coef * f + the null target` (an
overlapping h-session sum of per-session cross-sections that carry the battery's cross-name
structure, lead ruling R10). Members and target are written only where the caller's
availability masks say so.

The effect is prereg 9's: the planted rank IC of the oracle combined forecast at horizon 5. The
oracle weights come from the plant's own `rho` and the members' known covariance, so nothing is
fitted. The forecast is accumulated member by member into one `[n, m]` array, an absent member
entering at its mean (zero), the combiner's missing-member rule (prereg 10, question 2).

Every draw is keyed by (seed, stream, row) through a counter-based generator (Philox with the
row as its counter): neither block size nor worker count moves a draw. Pure compute; no I/O.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
from collections.abc import Sequence

import numpy as np
from scipy.special import ndtri

from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import null_panels
from src.intelligence.research.portfolio import trailing_vol
from src.intelligence.research.synthetic import breadth_noise

# Pre-registered plant constants (plan 2 T11; exempt from APR as gate-defining constants).
SIGNAL_TAU = 20
SIGNAL_SD = 1.0
FACTOR_SHARE = nb._FACTOR_SHARE  # the battery's name-level factor share of member noise
TARGET_FACTOR_SD = nb.FACTOR_SD  # the battery's common factor in the null target (R10)
HORIZON = 5  # prereg 9's effect horizon
# The seed rule (plan 2 T11 and T9): a run seeded s gives power replicate r the seed s + r and
# calibration replicate i the seed s + SEED_RANGE + i, both counts below SEED_RANGE, so no
# calibration draw is ever reused by a power replicate of the same run.
SEED_RANGE = 1 << 32


def _seed_count(n: int) -> int:
    if not 0 <= n <= SEED_RANGE:
        raise ValueError(f"{n} replicates: the seed rule allows 0 to {SEED_RANGE}")
    return n


def replicate_seeds(seed: int, n: int) -> range:
    """The power replicates' seeds of a run seeded `seed`: seed + r, r below SEED_RANGE."""
    return range(seed, seed + _seed_count(n))


def calibration_seeds(seed: int, n: int) -> range:
    """The calibration replicates' seeds: seed + SEED_RANGE + i, disjoint from replicate_seeds."""
    return range(seed + SEED_RANGE, seed + SEED_RANGE + _seed_count(n))


@functools.lru_cache(maxsize=4096)
def _key(seed: int, stream: str) -> int:
    digest = hashlib.sha256(f"{int(seed)}|{stream}".encode()).digest()
    return int.from_bytes(digest[:16], "little")


def row_normals(seed: int, stream: str, row: int, width: int) -> np.ndarray:
    """`width` unit normals for one (seed, stream, row): Philox keyed by (seed, stream) with the
    row in the counter's second word (the first word steps within the row, so rows never share
    a block), a fixed count of raw words through the inverse normal CDF."""
    bits = np.random.Philox(key=_key(seed, stream), counter=[0, int(row), 0, 0])
    raw = bits.random_raw(width)
    u = ((raw >> np.uint64(11)).astype(np.float64) + 0.5) * 2.0**-53
    return np.asarray(ndtri(u))


def _phi(tau: int) -> float:
    return float(np.exp(-1.0 / tau))


class _Ar1Stream:
    """A unit-variance AR(1) over `width` names, generated row by row from its keyed draws and
    started at its stationary law, so any block split gives the same rows."""

    def __init__(self, seed: int, stream: str, tau: int, width: int) -> None:
        self.seed, self.stream, self.width = seed, stream, width
        self.phi = _phi(tau)
        self.scale = float(np.sqrt(1.0 - self.phi**2))
        self.next_row = 0
        self.state = np.zeros(width)

    def advance(self, row: int) -> np.ndarray:
        if row != self.next_row:
            raise ValueError(f"stream {self.stream}: row {row}, expected {self.next_row}")
        eps = row_normals(self.seed, self.stream, row, self.width)
        self.state = eps if row == 0 else self.phi * self.state + self.scale * eps
        self.next_row += 1
        return self.state


VOL_FORMS = ("score", "score_times_vol")


@dataclasses.dataclass(frozen=True)
class VolPlant:
    """Names with unequal volatility (todo 442 plan B): each name's null moves are scaled by one
    lognormal `exp(log_vol_spread * z)`, drawn per seed. `form` says what the planted signal is
    proportional to, in return units: the score alone, or the score times the name's volatility.
    Which form the market has is not known, so a caller names it; there is no default. Each form
    is calibrated to the same rank IC of the score against the raw target."""

    form: str
    log_vol_spread: float

    def __post_init__(self) -> None:
        if self.form not in VOL_FORMS:
            raise ValueError(f"form must be one of {VOL_FORMS}: {self.form!r}")
        if not (np.isfinite(self.log_vol_spread) and self.log_vol_spread >= 0):
            raise ValueError(f"log_vol_spread must be finite and >= 0: {self.log_vol_spread}")


def name_vol(unequal: VolPlant, seed: int, m: int) -> np.ndarray:
    """Each name's volatility scale of a seed."""
    return np.exp(unequal.log_vol_spread * row_normals(seed, "target/vol", 0, m))


def target_parts(
    unequal: VolPlant | None, seed: int, signal: np.ndarray, null: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """(the term the plant coefficient multiplies, the null term) of the target `[n, m]`. The one
    place the two meet the volatility scale, for the calibration and the power run alike."""
    if unequal is None:
        return signal, null
    scale = name_vol(unequal, seed, signal.shape[1])
    return (signal * scale if unequal.form == "score_times_vol" else signal), null * scale


@dataclasses.dataclass(frozen=True)
class MemberPlant:
    """The plant's fixed design: each member's tau class and loading. `rho` is drawn once."""

    taus: tuple[int, ...]
    rho: np.ndarray

    @classmethod
    def draw(cls, taus: Sequence[int], signal_share: float, seed: int) -> MemberPlant:
        if signal_share <= 0:
            raise ValueError(f"signal_share must be positive: {signal_share}")
        z = row_normals(seed, "rho", 0, len(taus))
        rho = z * np.sqrt(signal_share / float(np.sum(z**2)))
        return cls(tuple(int(t) for t in taus), rho)

    @property
    def bars_per_session(self) -> int:
        return 1

    def noise_cov(self) -> np.ndarray:
        """The members' noise covariance: unit diagonal, FACTOR_SHARE within a tau class."""
        t = np.asarray(self.taus)
        cov = np.where(t[:, None] == t[None, :], FACTOR_SHARE, 0.0)
        np.fill_diagonal(cov, 1.0)
        return cov

    def oracle_weights(self) -> np.ndarray:
        """E[f | members] weights: (rho rho' + N)^-1 rho, with var f = SIGNAL_SD**2."""
        r = self.rho * SIGNAL_SD
        return np.linalg.solve(np.outer(r, r) + self.noise_cov(), r)


class MemberRows:
    """Row-streamed members of one replicate: `rows(lo, hi)` returns `[hi - lo, m, K]` (NaN
    where `finite_mask[:, :, k]` is false) and the latent signal for the same rows. Reads are
    sequential; a read behind the stream restarts it from row 0 (same draws, same rows)."""

    def __init__(self, plant: MemberPlant, finite_mask: np.ndarray, seed: int) -> None:
        n, m, k = finite_mask.shape
        if k != len(plant.taus):
            raise ValueError(f"mask has {k} members, the plant {len(plant.taus)}")
        self.plant, self.mask, self.seed = plant, finite_mask, seed
        self.shape = (n, m, k)
        self._reset()

    def _reset(self) -> None:
        m = self.shape[1]
        self.signal = _Ar1Stream(self.seed, "signal", SIGNAL_TAU, m)
        self.factors = {t: _Ar1Stream(self.seed, f"factor/{t}", t, m) for t in set(self.plant.taus)}
        self.noise = [
            _Ar1Stream(self.seed, f"member/{j}", t, m) for j, t in enumerate(self.plant.taus)
        ]

    def rows(self, lo: int, hi: int) -> tuple[np.ndarray, np.ndarray]:
        if lo < self.signal.next_row:
            self._reset()
        n, m, k = self.shape
        out = np.full((hi - lo, m, k), np.nan)
        sig = np.empty((hi - lo, m))
        a, b = np.sqrt(1.0 - FACTOR_SHARE), np.sqrt(FACTOR_SHARE)
        for row in range(self.signal.next_row, hi):
            f = SIGNAL_SD * self.signal.advance(row)
            fac = {t: s.advance(row) for t, s in self.factors.items()}
            noise = [s.advance(row) for s in self.noise]
            if row < lo:
                continue
            for j, t in enumerate(self.plant.taus):
                x = self.plant.rho[j] * f + a * noise[j] + b * fac[t]
                out[row - lo, :, j] = np.where(self.mask[row, :, j], x, np.nan)
            sig[row - lo] = f
        return out, sig


def target_loadings(seed: int, m: int) -> np.ndarray:
    """The null target's per-name factor loadings, drawn once per seed on the battery's range."""
    rng = np.random.Generator(np.random.Philox(key=_key(seed, "target/loadings")))
    return null_panels.factor_loadings(rng, m)


def null_shocks(seed: int, n: int, m: int) -> np.ndarray:
    """The null target's per-name one-session shocks `[n, m]`: row r is session r's
    `breadth_noise` cross-section with the battery's common factor (sd TARGET_FACTOR_SD, loadings
    from `target_loadings`; R10), from its own keyed generator (the row in the counter's second
    word), so a row's draws are independent of n."""
    q = target_loadings(seed, m)[:, None]
    scale, key = TARGET_FACTOR_SD**2, _key(seed, "target")
    return np.vstack(
        [
            breadth_noise(
                np.random.Generator(np.random.Philox(key=key, counter=[0, r, 0, 0])), 1, q, scale
            )
            for r in range(n)
        ]
    )


def null_target(seed: int, n: int, m: int, horizon: int = HORIZON) -> np.ndarray:
    """The null target: at row t the sum of the shocks of sessions t + 1 to t + horizon over
    sqrt(h), so the target carries the battery's cross-name structure (R10)."""
    eps = null_shocks(seed, n + horizon, m)
    csum = np.vstack([np.zeros((1, m)), np.cumsum(eps, axis=0)])
    return (csum[1 + horizon : n + 1 + horizon] - csum[1 : n + 1]) / np.sqrt(horizon)


def shock_vol(seed: int, n: int, m: int, *, window_rows: int, min_finite: int) -> np.ndarray:
    """R1's trailing vol `[n, m]` of the null shocks (lead ruling R11): row t sees shocks of
    sessions 0 to t only, never the target's sessions t + 1 onward, through the same
    `portfolio.trailing_vol` the construction rule uses. No real return enters the power path."""
    return trailing_vol(null_shocks(seed, n, m), window_rows=window_rows, min_finite=min_finite)


def oracle_forecast(rows: MemberRows, weights: np.ndarray, block_rows: int):
    """The oracle combined forecast `[n, m]` and the latent signal, accumulated member by member
    per block; an absent member enters at zero."""
    n, m, k = rows.shape
    combined = np.zeros((n, m))
    signal = np.empty((n, m))
    for lo in range(0, n, block_rows):
        hi = min(n, lo + block_rows)
        block, sig = rows.rows(lo, hi)
        for j in range(k):
            combined[lo:hi] += weights[j] * np.nan_to_num(block[:, :, j], nan=0.0)
        signal[lo:hi] = sig
    return combined, signal


def _row_ranks(x: np.ndarray) -> np.ndarray:
    return np.argsort(np.argsort(x, kind="stable"), kind="stable").astype(np.float64)


def mean_rank_ic(
    forecast: np.ndarray, target: np.ndarray, valid: np.ndarray, coverage_floor: int
) -> float:
    """The mean over rows of the Spearman rank IC on `valid` names, rows with at least
    `coverage_floor` such names; NaN when no row qualifies."""
    ics = []
    for t in range(forecast.shape[0]):
        keep = valid[t] & np.isfinite(target[t])
        if keep.sum() < max(coverage_floor, 2):
            continue
        a, b = _row_ranks(forecast[t, keep]), _row_ranks(target[t, keep])
        a, b = a - a.mean(), b - b.mean()
        denom = float(np.sqrt((a * a).sum() * (b * b).sum()))
        if denom > 0:
            ics.append(float((a * b).sum()) / denom)
    return float(np.mean(ics)) if ics else float("nan")


@dataclasses.dataclass(frozen=True)
class Calibration:
    """calibrate's result, read by the power record: the plant coefficient, the mean planted
    effect over the calibration replicates at it, that mean's standard error and the bisection
    steps taken."""

    plant_coef: float
    achieved_ic: float
    ic_se: float
    iterations: int


@dataclasses.dataclass(frozen=True)
class Replicate:
    """One seed's plant-coefficient-free pieces (members fixed, the target linear in the coef)."""

    combined: np.ndarray
    signal: np.ndarray  # the plant coefficient's term (`target_parts`)
    null: np.ndarray
    valid: np.ndarray  # names with any member present and a target allowed

    def target(self, plant_coef: float, target_mask: np.ndarray) -> np.ndarray:
        y = plant_coef * self.signal + self.null
        return np.where(target_mask, y, np.nan)


def replicate(
    plant: MemberPlant,
    finite_mask: np.ndarray,
    target_mask: np.ndarray,
    seed: int,
    block_rows: int,
    *,
    unequal: VolPlant | None,
) -> Replicate:
    rows = MemberRows(plant, finite_mask, seed)
    combined, signal = oracle_forecast(rows, plant.oracle_weights(), block_rows)
    n, m, _ = finite_mask.shape
    valid = finite_mask.any(axis=2) & target_mask
    planted, null = target_parts(unequal, seed, signal, null_target(seed, n, m))
    return Replicate(combined, planted, null, valid)


def planted_effect(
    rep: Replicate, plant_coef: float, target_mask: np.ndarray, coverage_floor: int
) -> float:
    """Prereg 9's effect for one replicate: the oracle forecast's mean rank IC at horizon 5."""
    return mean_rank_ic(
        rep.combined, rep.target(plant_coef, target_mask), rep.valid, coverage_floor
    )


def calibrate(
    plant: MemberPlant,
    finite_mask: np.ndarray,
    target_mask: np.ndarray,
    *,
    target_ic: float,
    tolerance: float,
    n_panels: int,
    seed: int,
    coverage_floor: int,
    block_rows: int,
    unequal: VolPlant | None,
    max_iterations: int = 60,
) -> Calibration:
    """Bisection on plant_coef with common random numbers (the same n_panels replicates at every
    step) until the mean planted effect is within tolerance of target_ic; ValueError if not. The
    replicates draw from the run's calibration seeds, never its power replicates' (the seed rule).
    """
    reps = [
        replicate(plant, finite_mask, target_mask, s, block_rows, unequal=unequal)
        for s in calibration_seeds(seed, n_panels)
    ]

    def effects(coef: float) -> np.ndarray:
        return np.array([planted_effect(r, coef, target_mask, coverage_floor) for r in reps])

    def result(coef: float, values: np.ndarray, iterations: int) -> Calibration:
        se = float(values.std(ddof=1) / np.sqrt(len(values))) if len(values) > 1 else float("nan")
        return Calibration(coef, float(np.mean(values)), se, iterations)

    lo, hi = 0.0, 1.0
    while float(np.mean(effects(hi))) < target_ic:
        hi *= 2.0
        if hi > 1e6:
            raise ValueError(f"no plant_coef reaches planted rank IC {target_ic}")
    for step in range(max_iterations):
        mid = 0.5 * (lo + hi)
        values = effects(mid)
        got = float(np.mean(values))
        if abs(got - target_ic) <= tolerance:
            return result(mid, values, step + 1)
        lo, hi = (mid, hi) if got < target_ic else (lo, mid)
    raise ValueError(f"calibration did not converge to {target_ic} within {tolerance}")
