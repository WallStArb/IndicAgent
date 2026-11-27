"""StepM over a universe with attempts scored on the persistence-widened statistic (todo 669)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import lfilter

from src.intelligence.statistics import stepm as stepm_module
from src.intelligence.statistics.hac_persistence import persistent_total_test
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


def test_a_persistent_attempt_is_tested_on_its_own_statistic() -> None:
    rng = np.random.default_rng(2)
    psi = lfilter([1.0], [1.0, -0.97], rng.standard_normal(1500)) * 0.05 + 0.01
    x = np.column_stack([psi, rng.standard_normal(1500)])
    out = stepm_persistent(
        x, persistent=[True, False], overlap_lags=[4, 0], persistence_lags=[30, 0], **KW
    )
    record = persistent_total_test(float(psi.sum()), psi, len(psi), 4, 30)
    assert out.t[0] == pytest.approx(record.t, rel=1e-12)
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
