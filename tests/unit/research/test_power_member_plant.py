"""Plan 2 T11, Group B: power dispatch onto the member plant (R11). A member-plant problem runs
the plant's members through the certified ridge_multi walker as a row source and scores with
`persistent_book_timing`; its vol is the trailing vol of the plant's own null shocks."""

import dataclasses

import numpy as np
import pytest

from src.intelligence.research import evaluate, power
from src.intelligence.research import synthetic_members as sm
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec
from src.intelligence.research.construction import RankVolNeutral
from src.intelligence.research.portfolio import trailing_vol
from src.intelligence.research.runner import _stored_combiner

N, M, TAUS = 150, 40, (5, 20, 60, 200)


@dataclasses.dataclass(frozen=True)
class _Cfg:
    warmup_sessions: int = 5


def _problem(tmp_path, plant_coef: float) -> power.MemberPowerProblem:
    rng = np.random.default_rng(1)
    finite = rng.random((N, M, len(TAUS))) > 0.15
    target = rng.random((N, M)) > 0.05
    np.save(tmp_path / "finite.npy", finite)
    np.save(tmp_path / "target.npy", target)
    np.save(tmp_path / "bar.npy", np.ones((N, M), dtype=bool))
    return power.MemberPowerProblem(
        plant=sm.MemberPlant.draw(TAUS, 0.5, seed=2),
        plant_coef=plant_coef,
        finite_mask_path=str(tmp_path / "finite.npy"),
        target_mask_path=str(tmp_path / "target.npy"),
        vol_mask_path=str(tmp_path / "bar.npy"),
        dates=np.arange(N),
        valid=np.ones(N, dtype=bool),
        rule=RankVolNeutral(direction=1, coverage_floor=10),
        combiner=_stored_combiner(MultiInputRidgeSpec(30, 10, 6, (1.0, 10.0), 3, 0.08, 2), 10),
        vol_window_rows=20,
        vol_min_finite=10,
        cfg=_Cfg(),
        memory_sessions=10,
        bar=0.05,
        unequal=None,
    )


@pytest.fixture
def _all_rows_traded(monkeypatch):
    monkeypatch.setattr(evaluate, "trade_mask", lambda dates, cfg: np.ones(len(dates), bool))


def test_plant_signal_is_the_member_rows_signal():
    finite = np.ones((20, 5, 2), dtype=bool)
    _, sig = sm.MemberRows(sm.MemberPlant.draw((5, 20), 0.5, seed=1), finite, 3).rows(0, 20)
    assert np.array_equal(power.plant_signal(3, 20, 5), sig)


def test_run_replicate_dispatches_a_member_problem(tmp_path, _all_rows_traded):
    problem = _problem(tmp_path, 0.0)
    a = power.run_replicate(problem, 7)
    assert a == power.run_member_replicate(problem, 7)  # deterministic in the seed
    assert np.isfinite(a.t) and 0.0 <= a.p <= 1.0


def test_a_strong_plant_is_found(tmp_path, _all_rows_traded):
    outcome = power.run_replicate(_problem(tmp_path, 2.0), 7)
    assert outcome.t > 2.0


def test_null_plant_rejects_at_about_nominal_over_200_seeds(tmp_path, _all_rows_traded):
    """A sanity check, not a certificate: at planted IC 0 the one-sided test at 0.05 rejects in
    about 5 percent of 200 replicates (binomial sd 1.5 points; the band is about 3 sd)."""
    problem = _problem(tmp_path, 0.0)
    outcomes = [power.run_replicate(problem, s) for s in sm.replicate_seeds(1000, 200)]
    rate = float(np.mean([o.passed for o in outcomes]))
    assert 0.005 <= rate <= 0.10, rate


def test_masked_shock_vol_is_nan_where_s1_has_no_residual():
    """R1's vol on the plant is NaN for a name in S1 warm-up, as in the real R1, and equals the
    unmasked shock vol where every bar is available."""
    bar_mask = np.ones((N, M), dtype=bool)
    full = power.masked_shock_vol(3, bar_mask, window_rows=20, min_finite=10, unequal=None)
    np.testing.assert_array_equal(full, sm.shock_vol(3, N, M, window_rows=20, min_finite=10))
    bar_mask[:60, 0] = False  # name 0 in S1 warm-up for 60 sessions
    vol = power.masked_shock_vol(3, bar_mask, window_rows=20, min_finite=10, unequal=None)
    assert np.isnan(vol[:60, 0]).all()
    assert np.isfinite(vol[80:, 0]).all()
    np.testing.assert_array_equal(vol[:, 1:], full[:, 1:])


def test_power_code_key_covers_power_module(monkeypatch, tmp_path):
    from src.core import code_identity

    name = "src.intelligence.research.power"
    assert name in code_identity.import_closure([name])
    before = power.power_code_key()
    assert before == power.power_code_key()
    edited = tmp_path / "power.py"
    original = code_identity.source_path
    edited.write_bytes(original(name).read_bytes() + b"\n_EDIT = 1\n")
    monkeypatch.setattr(
        code_identity, "source_path", lambda n: edited if n == name else original(n)
    )
    assert power.power_code_key() != before


def test_vol_window_is_the_books_formula():
    from types import SimpleNamespace

    from src.intelligence.research.runner import vol_window

    c = SimpleNamespace(vol_window_sessions=63, vol_min_finite_fraction=0.5)
    assert vol_window(c, 1) == (63, 32)
    assert vol_window(c, 78) == (63 * 78, 2457)


def test_member_masks_unpack_the_store_availability(tmp_path):
    from src.intelligence.research.member_store import MemberStore
    from src.intelligence.research.runner import write_member_masks

    rng = np.random.default_rng(4)
    n, m, k = 12, 5, 11
    store = MemberStore(tmp_path, n, m, k)
    planes = np.where(rng.random((k, n, m)) > 0.3, rng.normal(size=(k, n, m)), np.nan)
    for j in range(k):
        store.write(j, planes[j].astype(np.float32))
    stored = store.finish(block_rows=5)
    path = write_member_masks(stored, block_rows=4)
    np.testing.assert_array_equal(np.load(path), np.isfinite(np.moveaxis(planes, 0, 2)))


@pytest.mark.parametrize("window,fraction,bps", [(63, 0.5, 1), (20, 0.75, 78), (21, 0.33, 2)])
def test_vol_window_matches_the_books_vol(monkeypatch, window, fraction, bps):
    """`_vol` (hashed by the battery key, so it keeps its own body) and `vol_window` agree."""
    from types import SimpleNamespace

    from src.intelligence.research import runner

    seen = {}
    monkeypatch.setattr(runner, "trailing_vol", lambda x, **kw: seen.update(kw))
    c = SimpleNamespace(vol_window_sessions=window, vol_min_finite_fraction=fraction)
    runner._vol(SimpleNamespace(construction=c), np.zeros((1, 1)), bps)
    assert (seen["window_rows"], seen["min_finite"]) == runner.vol_window(c, bps)


# Unequal volatility (todo 442 plan B, item 2): the signal is planted in two forms, the caller
# names the form and the log-volatility spread, and equal volatility stays today's plant.
SPREAD = 0.5  # a test setting inside the measured 0.41 to 0.55
IC_N, IC_M = 500, 60


def _ic_panel(seed: int, coef: float, unequal, finite, target_mask) -> float:
    """The rank IC of the oracle forecast against the raw target the power path builds."""
    plant = sm.MemberPlant.draw(TAUS, 0.5, seed=2)
    rep = sm.replicate(plant, finite, target_mask, seed, 100, unequal=unequal)
    return sm.planted_effect(rep, coef, target_mask, 10)


def _calibrated(unequal, finite, target_mask, tolerance: float = 0.002) -> float:
    return sm.calibrate(
        sm.MemberPlant.draw(TAUS, 0.5, seed=2),
        finite,
        target_mask,
        target_ic=0.1,
        tolerance=tolerance,
        n_panels=12,
        seed=3,
        coverage_floor=10,
        block_rows=100,
        unequal=unequal,
    ).plant_coef


def test_both_forms_plant_the_same_rank_ic():
    rng = np.random.default_rng(4)
    finite = rng.random((IC_N, IC_M, len(TAUS))) > 0.15
    target_mask = rng.random((IC_N, IC_M)) > 0.05
    forms = [sm.VolPlant(form, SPREAD) for form in sm.VOL_FORMS]
    coefs = [_calibrated(u, finite, target_mask) for u in forms]
    seeds = sm.replicate_seeds(500, 20)  # never the calibration seeds
    a, b = (
        np.array([_ic_panel(s, c, u, finite, target_mask) for s in seeds])
        for u, c in zip(forms, coefs, strict=True)
    )

    def gap(other: np.ndarray) -> tuple[float, float]:
        d = a - other
        return abs(float(d.mean())), 3 * float(d.std(ddof=1) / np.sqrt(len(d))) + 0.004

    got, allowed = gap(b)
    assert got <= allowed, (got, allowed)
    # the check can fail: one form 20 percent too strong is told apart
    strong = np.array([_ic_panel(s, 1.2 * coefs[1], forms[1], finite, target_mask) for s in seeds])
    got, allowed = gap(strong)
    assert got > allowed, (got, allowed)


@pytest.mark.parametrize("form", ["score", "score_times_vol"])
def test_zero_spread_reproduces_the_equal_volatility_plant(form):
    signal = power.plant_signal(7, N, M)
    null = sm.null_target(7, N, M)
    flat = sm.VolPlant(form, 0.0)
    planted, noise = sm.target_parts(flat, 7, signal, null)
    assert np.array_equal(0.3 * planted + noise, 0.3 * signal + null)
    bar = np.random.default_rng(5).random((N, M)) > 0.1
    for mask in (bar, np.ones((N, M), dtype=bool)):
        old = trailing_vol(
            np.where(mask, sm.null_shocks(7, N, M), np.nan), window_rows=20, min_finite=10
        )
        got = power.masked_shock_vol(7, mask, window_rows=20, min_finite=10, unequal=flat)
        assert np.array_equal(got, old, equal_nan=True)


def test_unequal_volatility_scales_noise_and_vol_and_only_one_form_scales_the_signal():
    signal, null = power.plant_signal(7, N, M), sm.null_target(7, N, M)
    scale = sm.name_vol(sm.VolPlant("score", SPREAD), 7, M)
    assert 0.3 < np.log(scale).std() < 0.75  # the spread, on 40 names
    for form, signal_scale in (("score", 1.0), ("score_times_vol", scale)):
        planted, noise = sm.target_parts(sm.VolPlant(form, SPREAD), 7, signal, null)
        assert np.array_equal(planted, signal * signal_scale)
        assert np.array_equal(noise, null * scale)
    mask = np.ones((N, M), dtype=bool)
    flat = power.masked_shock_vol(7, mask, window_rows=20, min_finite=10, unequal=None)
    got = power.masked_shock_vol(
        7, mask, window_rows=20, min_finite=10, unequal=sm.VolPlant("score", SPREAD)
    )
    assert np.allclose(got[-1] / flat[-1], scale)


def test_zero_signal_under_unequal_volatility_does_not_move_the_null_up(tmp_path, _all_rows_traded):
    """On this small panel the persistent statistic's null t sits below zero under either plant
    (about -0.45 at 150 sessions and 40 names), so centring on zero is not the test. It is: under
    unequal volatility the null t is not above zero and stays near today's on the same seeds
    (600 seeds put the shift at +0.06, se 0.03)."""
    flat = _problem(tmp_path, 0.0)
    unequal = dataclasses.replace(flat, unequal=sm.VolPlant("score_times_vol", SPREAD))
    a, b = (
        np.array([power.run_replicate(p, s).t for s in sm.replicate_seeds(2000, 200)])
        for p in (flat, unequal)
    )
    assert b.mean() <= 3 * b.std(ddof=1) / np.sqrt(len(b)), b.mean()
    assert abs(float((b - a).mean())) <= 0.25, (a.mean(), b.mean())


@pytest.mark.parametrize("form, spread", [("both", 0.5), ("score", -0.1), ("score", float("nan"))])
def test_vol_plant_refuses_an_unknown_form_or_a_bad_spread(form, spread):
    with pytest.raises(ValueError):
        sm.VolPlant(form, spread)
