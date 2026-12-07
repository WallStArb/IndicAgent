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
    return power.MemberPowerProblem(
        plant=sm.MemberPlant.draw(TAUS, 0.5, seed=2),
        plant_coef=plant_coef,
        finite_mask_path=str(tmp_path / "finite.npy"),
        target_mask_path=str(tmp_path / "target.npy"),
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
