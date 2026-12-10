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
    full = power.masked_shock_vol(3, bar_mask, window_rows=20, min_finite=10)
    np.testing.assert_array_equal(full, sm.shock_vol(3, N, M, window_rows=20, min_finite=10))
    bar_mask[:60, 0] = False  # name 0 in S1 warm-up for 60 sessions
    vol = power.masked_shock_vol(3, bar_mask, window_rows=20, min_finite=10)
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
