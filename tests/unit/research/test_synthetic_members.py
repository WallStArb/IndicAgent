"""Plan 2 T11: the combined-feature member plant (draws, independence, oracle effect,
calibration)."""

import numpy as np
import pytest

from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import synthetic_members as sm

N, M = 120, 40
TAUS = (1, 5, 5, 20, 60)


def _plant(share: float = 0.5) -> sm.MemberPlant:
    return sm.MemberPlant.draw(TAUS, share, seed=11)


def _masks(seed: int = 3):
    rng = np.random.default_rng(seed)
    finite = rng.random((N, M, len(TAUS))) > 0.2
    target = rng.random((N, M)) > 0.1
    return finite, target


def test_draws_are_bit_identical_across_block_sizes():
    finite, _ = _masks()
    plant = _plant()
    whole, sig = sm.MemberRows(plant, finite, seed=7).rows(0, N)
    for block in (1, 7, 50):  # splits inside the AR(1) recursion carry its state
        rows = sm.MemberRows(plant, finite, seed=7)
        parts = [rows.rows(lo, min(N, lo + block)) for lo in range(0, N, block)]
        assert np.array_equal(np.concatenate([p[0] for p in parts]), whole, equal_nan=True)
        assert np.array_equal(np.concatenate([p[1] for p in parts]), sig)
    rows = sm.MemberRows(plant, finite, seed=7)
    rows.rows(0, 60)
    assert np.array_equal(rows.rows(10, 30)[0], whole[10:30], equal_nan=True)  # restart behind


def test_members_are_independent_of_the_target_at_plant_coef_zero():
    """At coef 0 the target is the null target alone, from a stream no member reads; the pooled
    correlation is checked on the short-memory members, whose effective sample is large (a
    tau-60 member over 300 rows has too few independent draws for a 0.02 bound)."""
    n, m = 300, 500
    finite = np.ones((n, m, len(TAUS)), dtype=bool)
    target_mask = np.ones((n, m), dtype=bool)
    rep = sm.replicate(_plant(), finite, target_mask, seed=5, block_rows=64, unequal=None)
    y = rep.target(0.0, target_mask)
    assert np.array_equal(y, sm.null_target(5, n, m))
    members, _ = sm.MemberRows(_plant(), finite, seed=5).rows(0, n)
    for j in (k for k, tau in enumerate(TAUS) if tau <= 5):
        corr = np.corrcoef(members[:, :, j].ravel(), y.ravel())[0, 1]
        assert abs(corr) < 0.02


def test_streamed_oracle_effect_equals_a_direct_in_memory_computation():
    finite, target_mask = _masks()
    plant = _plant()
    rep = sm.replicate(plant, finite, target_mask, seed=9, block_rows=13, unequal=None)
    members, f = sm.MemberRows(plant, finite, seed=9).rows(0, N)
    w = plant.oracle_weights()
    direct = np.einsum("nmk,k->nm", np.nan_to_num(members), w)
    assert np.allclose(rep.combined, direct, rtol=0, atol=1e-12)
    y = np.where(target_mask, 0.3 * f + sm.null_target(9, N, M), np.nan)
    valid = finite.any(axis=2) & target_mask
    ics = []
    for t in range(N):
        keep = valid[t] & np.isfinite(y[t])
        a = np.argsort(np.argsort(direct[t, keep]))
        b = np.argsort(np.argsort(y[t, keep]))
        ics.append(np.corrcoef(a, b)[0, 1])
    assert sm.planted_effect(rep, 0.3, target_mask, 10) == pytest.approx(np.mean(ics), abs=1e-12)


def test_the_oracle_weights_are_the_conditional_expectation():
    plant = _plant()
    cov = np.outer(plant.rho, plant.rho) + plant.noise_cov()
    assert np.allclose(cov @ plant.oracle_weights(), plant.rho)
    assert np.sum(plant.rho**2) == pytest.approx(0.5)


def test_calibration_converges_on_a_fixture():
    finite, target_mask = _masks()
    kw = dict(n_panels=3, seed=21, coverage_floor=10, block_rows=40)
    cal = sm.calibrate(
        _plant(), finite, target_mask, target_ic=0.05, tolerance=0.002, **kw, unequal=None
    )
    coef = cal.plant_coef
    reps = [
        sm.replicate(_plant(), finite, target_mask, s, 40, unequal=None)
        for s in sm.calibration_seeds(21, 3)
    ]
    got = np.mean([sm.planted_effect(r, coef, target_mask, 10) for r in reps])
    assert got == pytest.approx(0.05, abs=0.002)


def test_adjacent_rows_share_no_draws():
    """The row sits in its own counter word: row r + 1 is not row r shifted by one block."""
    a, b = sm.row_normals(1, "x", 0, 400), sm.row_normals(1, "x", 1, 400)
    assert not set(a.tolist()) & set(b.tolist())


# --- R10: the null target carries the battery's cross-name structure ------------------------

_R10_SEED, _R10_N, _R10_M = 11, 120_000, 6


def _innovation_cov(loadings: np.ndarray) -> np.ndarray:
    """One session's target innovation covariance: breadth_noise's I + s l l' at the battery's
    factor sd, demeaned across names (C Sigma C, C the centring matrix)."""
    m = len(loadings)
    centre = np.eye(m) - 1.0 / m
    sigma = np.eye(m) + sm.TARGET_FACTOR_SD**2 * np.outer(loadings, loadings)
    return centre @ sigma @ centre


@pytest.fixture(scope="module")
def r10_target():
    return sm.null_target(_R10_SEED, _R10_N, _R10_M)


def test_the_null_target_reads_the_batterys_factor_setting():
    """One source: the plant's factor sd is the battery's, the factor cells' own setting."""
    assert sm.TARGET_FACTOR_SD == nb.FACTOR_SD
    assert sm.FACTOR_SHARE == nb._FACTOR_SHARE
    cells = {sc.name: sc for sc in nb.scenarios(nb.LEGACY_MEMBER_SET)}
    assert cells["cfr_factor"].factor_sd == nb.FACTOR_SD == cells["cfr_hostile"].factor_sd


def test_the_null_targets_cross_section_matches_the_batterys_factor(r10_target):
    """The sample covariance and correlation across names match breadth_noise's demeaned
    I + sd^2 l l' within sampling error (120,000 rows; overlap inflates the variance about 3.4
    times, so one covariance sd is about 0.007). Demeaning leaves only the loadings' spread, so
    the factor's mark is small; the tolerance is set so the no-factor alternative (the demeaned
    identity) lies more than two tolerances from the expectation and is rejected."""
    expected = _innovation_cov(sm.target_loadings(_R10_SEED, _R10_M))
    sample = np.cov(r10_target, rowvar=False)
    tol = 0.025  # about 3.5 sampling sd
    assert np.abs(sample - expected).max() < tol
    d, ds = np.sqrt(np.diag(expected)), np.sqrt(np.diag(sample))
    assert np.abs(sample / np.outer(ds, ds) - expected / np.outer(d, d)).max() < tol
    no_factor = np.eye(_R10_M) - 1.0 / _R10_M
    assert np.abs(expected - no_factor).max() > 2 * tol
    assert np.abs(sample - no_factor).max() > tol


def test_the_null_targets_time_overlap_is_unchanged(r10_target):
    """Per name, the lag-k autocorrelation is (h - k) / h below the horizon and zero at and past
    it: the overlapping h-session sum, as before R10."""
    h = sm.HORIZON
    x = r10_target - r10_target.mean(axis=0)
    for k in range(1, h + 2):
        acf = float(np.mean((x[k:] * x[:-k]).sum(axis=0) / (x * x).sum(axis=0)))
        assert abs(acf - max(h - k, 0) / h) < 0.02, (k, acf)


def test_the_null_target_is_a_prefix_stable_keyed_draw():
    """Row r draws from its own keyed generator: a shorter panel is a prefix of a longer one."""
    np.testing.assert_array_equal(sm.null_target(3, 50, 7), sm.null_target(3, 80, 7)[:50])


# --- the seed rule: calibration and power replicates never share a seed ---------------------


@pytest.mark.parametrize("seed", [0, 7, 2**31 - 1, 2**40])
def test_calibration_and_replicate_seed_ranges_cannot_overlap(seed):
    big = sm.SEED_RANGE
    reps, cal = sm.replicate_seeds(seed, big), sm.calibration_seeds(seed, big)
    assert reps.stop <= cal.start  # every count allowed, so no pair of counts overlaps
    assert set(sm.replicate_seeds(seed, 500)).isdisjoint(sm.calibration_seeds(seed, 500))
    for n in (-1, big + 1):
        with pytest.raises(ValueError, match="seed rule"):
            sm.replicate_seeds(seed, n)
        with pytest.raises(ValueError, match="seed rule"):
            sm.calibration_seeds(seed, n)


def test_calibrate_draws_from_the_calibration_seeds(monkeypatch):
    seen = []

    def fake_replicate(plant, finite_mask, target_mask, seed, block_rows, *, unequal):
        seen.append(seed)
        raise StopIteration

    monkeypatch.setattr(sm, "replicate", fake_replicate)
    with pytest.raises(StopIteration):
        sm.calibrate(
            None,
            None,
            None,
            target_ic=0.01,
            tolerance=0.001,
            n_panels=3,
            seed=5,
            coverage_floor=2,
            block_rows=10,
            unequal=None,
        )
    assert seen == [5 + sm.SEED_RANGE]


def test_estimate_power_uses_the_replicate_seeds(monkeypatch):
    from src.intelligence.research import power

    seen = []
    monkeypatch.setattr(power, "run_replicate", lambda problem, seed: seen.append(seed))
    monkeypatch.setattr(power, "curtail", lambda outcomes, **k: list(outcomes))
    power.estimate_power(None, replicates=4, min_power=0.8, seed=9, workers=1, pool_factory=None)
    assert seen == list(sm.replicate_seeds(9, 4)) == [9, 10, 11, 12]


# --- R11: the plant's shocks, their trailing vol and the calibration record -----------------


def _digest(a: np.ndarray) -> str:
    import hashlib

    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()[:16]


def test_r11_existing_outputs_are_bit_identical_to_values_captured_before_the_edit():
    """Captured on 1818c0c08, before R11 reopened the module: every existing draw is unchanged."""
    finite, target_mask = _masks()
    rep = sm.replicate(_plant(), finite, target_mask, 7, 13, unequal=None)
    assert _digest(sm.null_target(5, 40, 9)) == "0af1ce949165edb1"
    assert _digest(rep.combined) == "ce480e5d4414e5cf"
    assert _digest(rep.signal) == "fa04bddb546c35e0"
    assert _digest(rep.null) == "81d1c9093e4d1b95"
    assert _digest(rep.valid) == "f1909d30102cc659"
    cal = sm.calibrate(
        _plant(),
        finite,
        target_mask,
        target_ic=0.05,
        tolerance=0.002,
        n_panels=3,
        seed=21,
        coverage_floor=10,
        block_rows=40,
        unequal=None,
    )
    assert cal.plant_coef == 0.1484375


def test_null_target_is_the_forward_sum_of_the_null_shocks():
    n, m, h = 30, 7, sm.HORIZON
    eps = sm.null_shocks(4, n + h, m)
    want = np.stack([eps[t + 1 : t + 1 + h].sum(axis=0) for t in range(n)]) / np.sqrt(h)
    np.testing.assert_allclose(sm.null_target(4, n, m), want, rtol=0, atol=1e-12)
    # a row's shocks do not depend on n
    assert np.array_equal(sm.null_shocks(4, 10, m), eps[:10])


def test_shock_vol_is_rs_trailing_vol_of_the_shocks_and_causal():
    from src.intelligence.research.portfolio import trailing_vol

    n, m = 50, 6
    vol = sm.shock_vol(9, n, m, window_rows=10, min_finite=5)
    want = trailing_vol(sm.null_shocks(9, n, m), window_rows=10, min_finite=5)
    assert np.array_equal(vol, want, equal_nan=True)
    # row t sees shocks of sessions up to t only: a longer panel leaves earlier rows unchanged
    # (to rounding: trailing_vol centres on the whole span's mean, which cancels in the sd)
    longer = sm.shock_vol(9, n + 20, m, window_rows=10, min_finite=5)
    np.testing.assert_allclose(longer[:n], vol, rtol=1e-12, atol=0)
    assert np.isfinite(vol[20:]).all()


def test_calibrate_reports_achieved_ic_se_and_iterations():
    finite, target_mask = _masks()
    kw = dict(n_panels=3, seed=21, coverage_floor=10, block_rows=40)
    cal = sm.calibrate(
        _plant(), finite, target_mask, target_ic=0.05, tolerance=0.002, **kw, unequal=None
    )
    reps = [
        sm.replicate(_plant(), finite, target_mask, s, 40, unequal=None)
        for s in sm.calibration_seeds(21, 3)
    ]
    values = [sm.planted_effect(r, cal.plant_coef, target_mask, 10) for r in reps]
    assert cal.achieved_ic == float(np.mean(values))
    assert cal.ic_se == pytest.approx(np.std(values, ddof=1) / np.sqrt(3), rel=1e-12)
    assert cal.iterations >= 1
