"""StepM with per-series overlap and persistence lags (todo 669): reproduces the plain procedure at
zero lags, is wider for a persistent series, and leaves `stepm.py` (the attested module) alone."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import lfilter

from src.intelligence.statistics import stepm as stepm_module
from src.intelligence.statistics.stepm import stepm
from src.intelligence.statistics.stepm_persistent import stepm_persistent

ROOT = Path(__file__).resolve().parents[3]
KW = dict(block_mean=20.0, max_horizon_sessions=5, reps=60, fwer=0.05, seed=11)


def _series(rng: np.random.Generator, n: int = 900, k: int = 4, shift: float = 0.0) -> np.ndarray:
    x = rng.standard_normal((n, k))
    x[:, 0] += shift
    return x


def test_zero_lags_reproduce_the_plain_procedure() -> None:
    x = _series(np.random.default_rng(1), shift=0.12)
    zeros = np.zeros(x.shape[1], dtype=int)
    plain = stepm(x, **KW)
    same = stepm_persistent(x, overlap_lags=zeros, persistence_lags=zeros, **KW)
    np.testing.assert_allclose(same.t, plain.t, rtol=1e-9)
    np.testing.assert_array_equal(same.selected, plain.selected)
    np.testing.assert_allclose(same.adjusted_p, plain.adjusted_p, rtol=0, atol=1e-12)


def test_a_persistent_series_gets_a_wider_standard_error() -> None:
    rng = np.random.default_rng(2)
    slow = lfilter([1.0], [1.0, -0.97], rng.standard_normal(1500)) * 0.05 + 0.02
    x = np.column_stack([slow, rng.standard_normal(1500)])
    plain = stepm_persistent(x, overlap_lags=[0, 0], persistence_lags=[0, 0], **KW)
    wide = stepm_persistent(x, overlap_lags=[4, 0], persistence_lags=[60, 0], **KW)
    assert abs(wide.t[0]) < abs(plain.t[0])
    assert wide.t[1] == pytest.approx(plain.t[1])


def test_nans_are_missing_sessions_never_filled() -> None:
    x = _series(np.random.default_rng(3), n=700, k=3)
    x[:200, 2] = np.nan
    out = stepm_persistent(x, overlap_lags=[4] * 3, persistence_lags=[5] * 3, **KW)
    assert np.isfinite(out.t).all() and ((0 < out.adjusted_p) & (out.adjusted_p <= 1)).all()


@pytest.mark.parametrize(
    ("q", "p"), [([4], [0, 0]), ([4, 4], [0]), ([-1, 0], [0, 0]), ([0, 0], [0, -2])]
)
def test_lags_must_be_one_non_negative_pair_per_attempt(q, p) -> None:
    x = _series(np.random.default_rng(4), n=300, k=2)
    with pytest.raises(ValueError, match="one non-negative"):
        stepm_persistent(x, overlap_lags=q, persistence_lags=p, **KW)


def test_the_block_rule_and_levels_are_those_of_the_plain_procedure() -> None:
    x = _series(np.random.default_rng(5), n=300, k=2)
    z = [0, 0]
    with pytest.raises(ValueError, match="must exceed the longest holding horizon"):
        stepm_persistent(x, overlap_lags=z, persistence_lags=z, **{**KW, "block_mean": 3.0})
    with pytest.raises(ValueError, match="fwer"):
        stepm_persistent(x, overlap_lags=z, persistence_lags=z, **{**KW, "fwer": 1.5})


def test_deterministic_under_seed() -> None:
    x = _series(np.random.default_rng(6), n=600, k=3, shift=0.1)
    a = stepm_persistent(x, overlap_lags=[4] * 3, persistence_lags=[9] * 3, **KW)
    b = stepm_persistent(x, overlap_lags=[4] * 3, persistence_lags=[9] * 3, **KW)
    np.testing.assert_array_equal(a.adjusted_p, b.adjusted_p)


def test_the_attested_stepm_module_is_the_one_the_recorded_attestation_names() -> None:
    record = json.loads(
        (
            ROOT / "research/certificates/records/stepm_null_battery_s4000_2026-11-23.json"
        ).read_text()
    )
    digest = hashlib.sha256(Path(stepm_module.__file__).read_bytes()).hexdigest()
    assert digest == record["stepm_sha256"], "stepm.py moved: the 2026-11-23 attestation is stale"
