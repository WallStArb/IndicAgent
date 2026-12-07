"""Plan 2 T11: the combined-feature member plant (draws, independence, oracle effect,
calibration)."""

import numpy as np
import pytest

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
    rep = sm.replicate(_plant(), finite, target_mask, seed=5, block_rows=64)
    y = rep.target(0.0, target_mask)
    assert np.array_equal(y, sm.null_target(5, n, m))
    members, _ = sm.MemberRows(_plant(), finite, seed=5).rows(0, n)
    for j in (k for k, tau in enumerate(TAUS) if tau <= 5):
        corr = np.corrcoef(members[:, :, j].ravel(), y.ravel())[0, 1]
        assert abs(corr) < 0.02


def test_streamed_oracle_effect_equals_a_direct_in_memory_computation():
    finite, target_mask = _masks()
    plant = _plant()
    rep = sm.replicate(plant, finite, target_mask, seed=9, block_rows=13)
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
    coef = sm.calibrate(_plant(), finite, target_mask, target_ic=0.05, tolerance=0.002, **kw)
    reps = [sm.replicate(_plant(), finite, target_mask, 21 + i, 40) for i in range(3)]
    got = np.mean([sm.planted_effect(r, coef, target_mask, 10) for r in reps])
    assert got == pytest.approx(0.05, abs=0.002)


def test_adjacent_rows_share_no_draws():
    """The row sits in its own counter word: row r + 1 is not row r shifted by one block."""
    a, b = sm.row_normals(1, "x", 0, 400), sm.row_normals(1, "x", 1, 400)
    assert not set(a.tolist()) & set(b.tolist())
