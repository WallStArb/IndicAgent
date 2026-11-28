"""StepM over a universe with attempts scored on the persistence-widened statistic (todo 669)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from src.intelligence.research import null_battery_persistent as persistent_base
from src.intelligence.research import null_battery_persistent_h5_stepm as h5_stepm
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
from src.intelligence.research.timing_persistence import persistent_timing_test
from src.intelligence.statistics import stepm as stepm_module
from src.intelligence.statistics.stepm import stepm
from src.intelligence.statistics.stepm_persistent import effective_block_mean, stepm_persistent

ROOT = Path(__file__).resolve().parents[3]
KW = dict(block_mean=20.0, max_horizon_sessions=5, reps=60, fwer=0.05, seed=11)


def _series(rng: np.random.Generator, n: int = 900, k: int = 4, shift: float = 0.0) -> np.ndarray:
    x = rng.standard_normal((n, k))
    x[:, 0] += shift
    return x


def _none(k: int) -> dict:
    zeros = np.zeros(k, dtype=int)
    return dict(persistent=np.zeros(k, dtype=bool), overlap_lags=zeros, persistence_lags=zeros)


def test_with_no_persistent_attempt_it_is_the_plain_procedure_exactly() -> None:
    x = _series(np.random.default_rng(1), shift=0.12)
    x[:150, 3] = np.nan
    plain = stepm(x, **KW)
    same = stepm_persistent(x, **_none(4), **KW)
    np.testing.assert_array_equal(same.t, plain.t)
    np.testing.assert_array_equal(same.adjusted_p, plain.adjusted_p)
    assert same.block_mean == plain.block_mean


def test_a_persistent_attempt_is_tested_on_the_statistic_its_record_carries() -> None:
    # end to end: one null attempt of the h5 StepM battery, scored as the runner scores it, then
    # stored as the ledger stores it (influence series and the two lags); StepM's observed t on
    # the stored series is the record's t up to floating point (it sums psi, the record sums D_s)
    rng = np.random.default_rng(2)
    first = h5_stepm._panel_scenario(800, h5_stepm.TAUS[0])
    resid, target = persistent_base.null_returns(first, 3)
    window = persistent_base._VOL_WINDOW_SESSIONS
    vol = trailing_vol(resid, window_rows=window, min_finite=window // 2)
    trade = np.zeros(len(resid), dtype=bool)
    trade[persistent_base._WARMUP_SESSIONS :] = True
    alpha = persistent_base.member_alpha(first, 3, resid, 0)
    weights, has = rank_vol_neutral_weights(
        alpha, vol=vol, direction=1.0, coverage_floor=persistent_base._COVERAGE_FLOOR
    )
    record = persistent_timing_test(
        weights,
        target,
        has,
        trade,
        bars_per_session=1,
        warmup_sessions=persistent_base._WARMUP_SESSIONS,
        memory_sessions=persistent_base.cell_memory_sessions(first),
        overlap_sessions=h5_stepm.HORIZON - 1,
    )
    plain = rng.standard_normal(len(resid))
    x = np.column_stack([record.influence, plain])
    out = stepm_persistent(
        x,
        persistent=[True, False],
        overlap_lags=[h5_stepm.HORIZON - 1, 0],
        persistence_lags=[record.persistence_lags, 0],
        **KW,
    )
    assert record.persistence_lags > 0
    assert out.t[0] == pytest.approx(record.hac.t, rel=1e-12)
    assert out.t[1] == pytest.approx(stepm(x[:, 1:], **KW).t[0], rel=1e-12)


def test_the_block_reaches_the_longest_persistent_lag() -> None:
    assert effective_block_mean(20.0, [True, False], [4, 0], [60, 0]) == 65.0
    assert effective_block_mean(20.0, [False, False], [0, 0], [0, 0]) == 20.0
    assert effective_block_mean(80.0, [True], [4], [10]) == 80.0


@pytest.mark.parametrize(
    ("persistent", "q", "p"),
    [
        ([True], [4, 0], [0, 0]),
        ([True, False], [-1, 0], [0, 0]),
        ([True, False], [4, 0], [0, 3]),  # a plain attempt with a lag
        ([False, False], [4, 0], [0, 0]),
    ],
)
def test_flags_and_lags_are_checked(persistent, q, p) -> None:
    x = _series(np.random.default_rng(4), n=300, k=2)
    with pytest.raises(ValueError, match="persistent flag|non-negative"):
        stepm_persistent(x, persistent=persistent, overlap_lags=q, persistence_lags=p, **KW)


def test_the_block_rule_and_levels_are_those_of_the_plain_procedure() -> None:
    x = _series(np.random.default_rng(5), n=300, k=2)
    with pytest.raises(ValueError, match="must exceed the longest holding horizon"):
        stepm_persistent(x, **_none(2), **{**KW, "block_mean": 3.0})
    with pytest.raises(ValueError, match="fwer"):
        stepm_persistent(x, **_none(2), **{**KW, "fwer": 1.5})


def test_deterministic_under_seed() -> None:
    x = _series(np.random.default_rng(6), n=600, k=3, shift=0.1)
    flags = dict(persistent=[True, True, False], overlap_lags=[4, 4, 0], persistence_lags=[9, 9, 0])
    a = stepm_persistent(x, **flags, **KW)
    b = stepm_persistent(x, **flags, **KW)
    np.testing.assert_array_equal(a.adjusted_p, b.adjusted_p)


def test_the_attested_stepm_module_is_the_one_the_recorded_attestation_names() -> None:
    record = json.loads(
        (
            ROOT / "research/certificates/records/stepm_null_battery_s4000_2026-11-23.json"
        ).read_text()
    )
    digest = hashlib.sha256(Path(stepm_module.__file__).read_bytes()).hexdigest()
    assert digest == record["stepm_sha256"], "stepm.py moved: the 2026-11-23 attestation is stale"
