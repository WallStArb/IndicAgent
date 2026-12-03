"""Per-session rank IC: exact against scipy per session, with holes, ties and constants."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import spearmanr

from src.intelligence.measure.session_ic import session_rank_ic


def _panel(seed: int = 7, n: int = 12, m: int = 40, k: int = 5):
    rng = np.random.default_rng(seed)
    features = rng.standard_normal((n, m, k))
    target = 0.3 * features[:, :, 0] + rng.standard_normal((n, m))
    exists = rng.random((n, m)) > 0.1
    # holes in two features and in the target, ties in one feature
    features[rng.random((n, m)) > 0.85, 1] = np.nan
    features[rng.random((n, m)) > 0.9, 3] = np.nan
    target[rng.random((n, m)) > 0.95] = np.nan
    features[:, :, 2] = np.round(features[:, :, 2])
    return features, target, exists


def test_matches_scipy_per_session_and_feature():
    features, target, exists = _panel()
    got = session_rank_ic(features, target, exists, min_names=5)
    for i in range(features.shape[0]):
        for f in range(features.shape[2]):
            ok = exists[i] & np.isfinite(target[i]) & np.isfinite(features[i, :, f])
            if ok.sum() < 5:
                assert np.isnan(got[i, f])
                continue
            want = spearmanr(features[i, ok, f], target[i, ok]).statistic
            assert got[i, f] == pytest.approx(want, abs=1e-12)


def test_name_order_does_not_matter():
    features, target, exists = _panel()
    order = np.random.default_rng(3).permutation(features.shape[1])
    a = session_rank_ic(features, target, exists, min_names=5)
    b = session_rank_ic(features[:, order], target[:, order], exists[:, order], min_names=5)
    np.testing.assert_allclose(a, b, atol=1e-12, equal_nan=True)


def test_nan_below_min_names_and_for_constant_columns():
    features, target, exists = _panel(m=12)
    got = session_rank_ic(features, target, exists, min_names=100)
    assert np.isnan(got).all()
    features[:, :, 0] = 1.0
    got = session_rank_ic(features, target, np.ones_like(exists), min_names=5)
    assert np.isnan(got[:, 0]).all()
    assert np.isfinite(got[:, 4]).any()


def test_slot_that_does_not_exist_is_not_an_observation():
    features, target, exists = _panel()
    changed = features.copy()
    changed[~exists] = 1e6  # moving values on non-existing slots changes nothing
    a = session_rank_ic(features, target, exists, min_names=5)
    b = session_rank_ic(changed, target, exists, min_names=5)
    np.testing.assert_array_equal(a, b)


def test_shape_and_min_names_refused():
    features, target, exists = _panel()
    with pytest.raises(ValueError):
        session_rank_ic(features, target[:, :-1], exists, min_names=5)
    with pytest.raises(ValueError):
        session_rank_ic(features, target, exists, min_names=2)


def test_features_sharing_a_hole_pattern_match_scipy():
    features, target, exists = _panel()
    features[:, :, 4] = features[:, :, 1] * 2 + 0.1  # same finite names as feature 1
    got = session_rank_ic(features, target, exists, min_names=5)
    for f in (1, 4):
        for i in range(features.shape[0]):
            ok = exists[i] & np.isfinite(target[i]) & np.isfinite(features[i, :, f])
            if ok.sum() >= 5:
                want = spearmanr(features[i, ok, f], target[i, ok]).statistic
                assert got[i, f] == pytest.approx(want, abs=1e-12)
    np.testing.assert_allclose(got[:, 1], got[:, 4], atol=1e-12, equal_nan=True)


# --- session_mean_ic: the intraday cell series ----------------------------------------------


def _naive_session_mean(bar_ic, bps, bars_in_session, fraction):
    import math

    out = np.full((len(bars_in_session), bar_ic.shape[1]), np.nan)
    for s in range(len(bars_in_session)):
        rows = bar_ic[s * bps : (s + 1) * bps]
        for f in range(bar_ic.shape[1]):
            vals = [v for v in rows[:, f] if np.isfinite(v)]
            if len(vals) >= max(math.ceil(fraction * bars_in_session[s] - 1e-9), 1):
                total = 0.0
                for v in vals:
                    total += v
                out[s, f] = total / len(vals)
    return out


@pytest.mark.parametrize("bps,fraction", [(78, 0.2), (26, 0.2), (7, 0.2), (5, 0.5), (3, 1.0)])
def test_session_mean_equals_a_naive_loop_and_is_independent_of_block_width(bps, fraction):
    from src.intelligence.measure.session_ic import session_mean_ic

    rng = np.random.default_rng(bps)
    sessions, width = 9, 6
    ic = rng.standard_normal((sessions * bps, width)) * 0.05
    ic[rng.random(ic.shape) < 0.3] = np.nan
    ic[: bps - 1, 0] = np.nan  # a session with one bar left
    ic[bps : 2 * bps, 1] = np.nan  # a session with none
    bars = np.full(sessions, bps)
    bars[3] = max(bps - 2, 1)  # a half day
    want = _naive_session_mean(ic, bps, bars, fraction)
    got = session_mean_ic(ic, bars_per_session=bps, bars_in_session=bars, min_fraction=fraction)
    assert got.tobytes() == want.tobytes()
    for first in range(width):  # one column at a time: the same bits (no pairwise sum)
        one = session_mean_ic(
            ic[:, first : first + 1],
            bars_per_session=bps,
            bars_in_session=bars,
            min_fraction=fraction,
        )
        assert one.tobytes() == want[:, first : first + 1].tobytes()
    for cut in range(1, sessions):  # any whole-session chunking
        parts = [
            session_mean_ic(
                ic[a * bps : b * bps],
                bars_per_session=bps,
                bars_in_session=bars[a:b],
                min_fraction=fraction,
            )
            for a, b in ((0, cut), (cut, sessions))
        ]
        assert np.concatenate(parts).tobytes() == want.tobytes()


def test_session_mean_at_one_bar_per_session_is_the_ic_itself():
    from src.intelligence.measure.session_ic import session_mean_ic

    ic = np.array([[0.1, np.nan], [-0.2, 0.3], [np.nan, np.nan]])
    got = session_mean_ic(ic, bars_per_session=1, bars_in_session=np.ones(3, int), min_fraction=0.2)
    assert np.array_equal(got, ic, equal_nan=True)


def test_session_mean_floor_is_a_fraction_of_the_sessions_own_bars():
    from src.intelligence.measure.session_ic import session_mean_ic

    ic = np.full((10, 1), np.nan)
    ic[:2, 0] = 0.4  # 2 of 10 bars: exactly 0.2
    kept = session_mean_ic(
        ic, bars_per_session=10, bars_in_session=np.array([10]), min_fraction=0.2
    )
    assert kept[0, 0] == 0.4
    ic[1, 0] = np.nan  # 1 of 10 bars: below the floor
    thin = session_mean_ic(
        ic, bars_per_session=10, bars_in_session=np.array([10]), min_fraction=0.2
    )
    assert np.isnan(thin[0, 0])
    # a half day of 5 bars needs ceil(0.2 * 5) = 1
    half = session_mean_ic(ic, bars_per_session=10, bars_in_session=np.array([5]), min_fraction=0.2)
    assert half[0, 0] == 0.4


def test_session_mean_refuses_ragged_input():
    from src.intelligence.measure.session_ic import session_mean_ic

    with pytest.raises(ValueError, match="whole"):
        session_mean_ic(
            np.zeros((7, 1)), bars_per_session=3, bars_in_session=np.ones(2, int), min_fraction=0.2
        )
    with pytest.raises(ValueError):
        session_mean_ic(
            np.zeros((6, 1)), bars_per_session=3, bars_in_session=np.ones(1, int), min_fraction=0.2
        )
    with pytest.raises(ValueError):
        session_mean_ic(
            np.zeros((6, 1)), bars_per_session=3, bars_in_session=np.ones(2, int), min_fraction=0.0
        )
