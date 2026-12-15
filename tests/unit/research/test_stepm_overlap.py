"""Overlap-lag studentization and the block-length bias correction (ledger draft 2026-12-14f)."""

from __future__ import annotations

import numpy as np
import pytest

from scripts.research import select_books, stepm_gaussian_diagnostic
from scripts.research.stepm_null_battery import OVERLAP_STUDENTIZE, stepm_source_sha256
from src.intelligence.research.null_battery_stepm import arm_horizons
from src.intelligence.statistics.hac import hac_total_test
from src.intelligence.statistics.stepm import stepm
from src.intelligence.statistics.stepm_persistent import bias_scale, stepm_persistent

_COMMON = dict(block_mean=30, max_horizon_sessions=21, reps=99, fwer=0.05, seed=3)


def _matrix() -> np.ndarray:
    x = np.random.default_rng(1).normal(0.02, 1.0, (600, 3))
    x[:50, 1] = np.nan
    return x


def test_bias_scale_tends_to_one_as_the_block_shrinks_against_the_series():
    short, long = bias_scale([4000, 400_000], 126)
    assert short == pytest.approx(np.sqrt(1 - 0.0608), abs=1e-3)
    assert 1 - long < 1e-3
    with pytest.raises(ValueError, match="no bias correction"):
        bias_scale([1], 126)


def test_an_overlapping_attempt_is_studentized_at_h_minus_1():
    x = _matrix()
    rows = [{}, {}, {}]
    out = select_books.run_stepm(
        rows, x, persistent=False, studentize="draw_overlap", horizons=[1, 5, 21], **_COMMON
    )
    for k, h in enumerate((1, 5, 21)):
        column = x[np.isfinite(x[:, k]), k]
        expected = hac_total_test(float(column.sum()), column, len(column), h - 1)
        assert out.t[k] == pytest.approx(expected.t, rel=1e-12)


def test_horizon_one_alone_is_the_plain_stepm_and_the_correction_only_raises_p():
    x = _matrix()
    rows = [{}, {}, {}]
    plain = stepm(x, **_COMMON)
    same = select_books.run_stepm(
        rows, x, persistent=False, studentize="draw_overlap", horizons=[1, 1, 1], **_COMMON
    )
    np.testing.assert_array_equal(same.adjusted_p, plain.adjusted_p)
    off = np.zeros(3, dtype=int)
    corrected = stepm_persistent(
        x,
        persistent=off > 0,
        overlap_lags=off,
        persistence_lags=off,
        bias_correct=True,
        **_COMMON,
    )
    assert (corrected.adjusted_p >= plain.adjusted_p).all()


def test_the_default_selection_path_is_unchanged():
    x = _matrix()
    out = select_books.run_stepm([{}] * 3, x, persistent=False, horizons=[1, 5, 21], **_COMMON)
    np.testing.assert_array_equal(out.adjusted_p, stepm(x, **_COMMON).adjusted_p)


def test_a_record_attests_only_its_own_studentization():
    record = {
        "battery": select_books.ATTESTED_BATTERY,
        "schema": "stepm_null_battery_v1",
        "complete": True,
        "sessions": 4000,
        "failures": [],
        "stepm_sha256": "s",
        "studentize": "draw",
        "fwer": 0.05,
        "block_mean": 126.0,
    }
    apr = {"alpha.selection.stepm.fwer": 0.05, "alpha.selection.stepm.block_mean_sessions": 126}
    assert select_books.battery_refusals(record, apr, "s") == []
    wanted = select_books.battery_refusals(record, apr, "s", studentize_mode="draw_overlap")
    assert any("studentize" in reason for reason in wanted)
    both = select_books.battery_refusals(record, apr, "s", True, "draw_overlap")
    assert any("persistent" in reason for reason in both)
    assert stepm_source_sha256(False, "draw") == stepm_source_sha256(False)
    assert stepm_source_sha256(False, OVERLAP_STUDENTIZE[0]) != stepm_source_sha256(False)


def test_arm_horizons_reads_the_daily_arms_only():
    arms = ["plain_book", "plain_h21_reversal_21", "plain_h5_book_equal", "plain_mean5"]
    assert arm_horizons(arms) == [1, 21, 5, 1]


def test_the_diagnostic_scores_each_horizon_and_the_family():
    rng = np.random.default_rng(0)
    t = rng.normal(size=(40, 3))
    t_star = rng.normal(size=(40, 99, 3))
    out = stepm_gaussian_diagnostic.score(t, t_star, np.array([1, 1, 63]), 0.05)
    assert set(out["arm_size_by_horizon"]) == {1, 63}
    assert 0 <= out["familywise"] <= 1
