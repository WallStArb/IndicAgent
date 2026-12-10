"""The segment table (todo 747, Task 3): segment series add up to the pooled series, the segment HAC
t uses the pooled statistic's own rule (series, overlap and persistence lags), a planted effect
shows in its segment only, a thin segment reports a mean and no t, and the overlap matrix never
divides by an empty cell. Synthetic arrays only."""

import numpy as np
import pytest

from src.intelligence.research.segments import (
    UNCLASSIFIED,
    HacRule,
    hac_rule,
    overlap_matrix,
    segment_table,
)
from src.intelligence.research.timing import timing_influence, timing_series, timing_test
from src.intelligence.research.timing_persistence import persistent_timing_test

_KW = dict(warmup_sessions=10, memory_sessions=5, min_history_sessions=20)


def _case(seed: int = 0, s_n: int = 300, m: int = 30, bps: int = 1):
    rng = np.random.default_rng(seed)
    n = s_n * bps
    weights = rng.normal(size=(n, m))
    fwd = rng.normal(0, 0.01, (n, m))
    fwd[rng.random((n, m)) < 0.1] = np.nan
    has = rng.random(n) > 0.1
    trade = np.ones(n, dtype=bool)
    trade[:3] = False
    labels = rng.integers(-1, 3, (s_n, m)).astype(np.int8)
    return weights, fwd, has, trade, labels


def _table(weights, fwd, has, trade, labels, rule, bps=1, floor=10):
    return segment_table(
        weights,
        fwd,
        has,
        trade,
        labels,
        axis="liquidity",
        rule=rule,
        bars_per_session=bps,
        min_tested_sessions=floor,
        **_KW,
    )


@pytest.mark.parametrize("bps", [1, 4])
def test_segment_series_add_up_to_the_pooled_series(bps):
    weights, fwd, has, trade, labels = _case(bps=bps)
    table = _table(weights, fwd, has, trade, labels, HacRule("timing"), bps=bps)
    pooled = timing_series(weights, fwd, has, trade, bars_per_session=bps, **_KW)
    tested = np.isfinite(pooled)
    total = sum(row.series for row in table.rows)
    np.testing.assert_allclose(total[tested], pooled[tested], rtol=0, atol=1e-12)
    assert {row.label for row in table.rows} == {0, 1, 2, UNCLASSIFIED}
    assert table.series == "timing"
    assert sum(row.name_days for row in table.rows) == tested.sum() * weights.shape[1]
    np.testing.assert_allclose(sum(row.share_of_pooled_mean for row in table.rows), 1.0)


def test_segment_influence_series_add_up_to_the_pooled_influence():
    weights, fwd, has, trade, labels = _case()
    table = _table(weights, fwd, has, trade, labels, HacRule("influence", overlap_lags=4))
    psi, total, _ = timing_influence(weights, fwd, has, trade, **_KW)
    np.testing.assert_allclose(sum(row.influence for row in table.rows), psi, atol=1e-12)
    np.testing.assert_allclose(sum(row.total for row in table.rows), total, atol=1e-12)


@pytest.mark.parametrize(
    ("rule", "pooled"),
    [
        (HacRule("timing"), lambda *a: timing_test(*a, bars_per_session=1, **_KW).hac),
        (
            HacRule("influence", overlap_lags=4),
            lambda *a: timing_test(*a, bars_per_session=1, overlap_sessions=4, **_KW).hac,
        ),
    ],
    ids=["e17", "e17-daily-overlap"],
)
def test_one_segment_holding_every_name_reproduces_the_pooled_test(rule, pooled):
    weights, fwd, has, trade, _ = _case()
    labels = np.zeros((300, 30), dtype=np.int8)
    row = next(r for r in _table(weights, fwd, has, trade, labels, rule).rows if r.label == 0)
    want = pooled(weights, fwd, has, trade)
    assert row.lag == want.lag
    np.testing.assert_allclose(row.t, want.t, rtol=1e-12)
    np.testing.assert_allclose(row.mean, want.mean, rtol=1e-12)


@pytest.mark.parametrize(("bps", "overlap"), [(1, None), (1, 4), (4, None)])
def test_the_persistent_rule_uses_the_pooled_widened_bandwidth(bps, overlap):
    rng = np.random.default_rng(7)
    weights, fwd, has, trade, _ = _case(seed=7, bps=bps)
    weights = np.cumsum(rng.normal(size=weights.shape), axis=0) / 10  # persistent weights
    pooled = persistent_timing_test(
        weights, fwd, has, trade, bars_per_session=bps, overlap_sessions=overlap, **_KW
    )
    assert pooled.persistence_lags > 0
    rule = hac_rule(
        "e17_persistent",
        bars_per_session=bps,
        overlap_sessions=overlap,
        persistence_lags=pooled.persistence_lags,
    )
    labels = np.zeros((300, 30), dtype=np.int8)
    row = next(
        r for r in _table(weights, fwd, has, trade, labels, rule, bps=bps).rows if r.label == 0
    )
    assert row.lag == pooled.hac.lag
    np.testing.assert_allclose(row.t, pooled.hac.t, rtol=1e-12)


def test_hac_rule_mirrors_the_pooled_tests():
    assert hac_rule("e17", bars_per_session=1, overlap_sessions=None) == HacRule("timing")
    assert hac_rule("e17", bars_per_session=1, overlap_sessions=4) == HacRule("influence", 4)
    assert hac_rule(
        "e17_persistent", bars_per_session=1, overlap_sessions=None, persistence_lags=3
    ) == HacRule("influence", 0, 3)
    assert hac_rule(
        "e17_persistent", bars_per_session=78, overlap_sessions=None, persistence_lags=3
    ) == HacRule("timing", 0, 3)


def test_a_planted_effect_in_the_low_tercile_shows_there_and_nowhere_else():
    rng = np.random.default_rng(3)
    s_n, m = 600, 60
    labels = np.tile(np.repeat(np.array([0, 1, 2], dtype=np.int8), m // 3), (s_n, 1))
    weights = rng.normal(size=(s_n, m))
    fwd = rng.normal(0, 0.01, (s_n, m))
    low = labels[0] == 0
    fwd[:, low] += 0.004 * weights[:, low]  # the signal works on the low tercile only
    has = np.ones(s_n, dtype=bool)
    trade = np.ones(s_n, dtype=bool)
    rows = {r.label: r for r in _table(weights, fwd, has, trade, labels, HacRule("timing")).rows}
    assert rows[0].t > 8
    assert abs(rows[1].t) < 3.5 and abs(rows[2].t) < 3.5
    assert rows[0].share_of_pooled_mean > 0.8
    assert rows[UNCLASSIFIED].name_days == 0 and rows[UNCLASSIFIED].t is None


def test_a_thin_segment_reports_a_mean_and_no_t():
    weights, fwd, has, trade, _ = _case()
    labels = np.full((300, 30), UNCLASSIFIED, dtype=np.int8)
    labels[290:, 0] = 2  # the high tercile holds one name on the last 10 sessions
    labels[:, 1:] = 0
    rows = {
        r.label: r
        for r in _table(weights, fwd, has, trade, labels, HacRule("timing"), floor=11).rows
    }
    assert rows[2].active_sessions == 10
    assert rows[2].t is None and rows[2].p is None
    assert np.isfinite(rows[2].mean)
    assert rows[1].name_days == 0 and rows[1].t is None and rows[1].hit_rate is None


def test_labels_must_be_one_per_name_session():
    weights, fwd, has, trade, labels = _case(bps=4)
    with pytest.raises(ValueError, match="labels"):
        _table(weights, fwd, has, trade, np.repeat(labels, 4, axis=0), HacRule("timing"), bps=4)


def test_the_influence_rule_is_daily_only():
    weights, fwd, has, trade, labels = _case(bps=4)
    with pytest.raises(ValueError, match="influence"):
        _table(weights, fwd, has, trade, labels, HacRule("influence", overlap_lags=4), bps=4)


def test_overlap_matrix_shares_and_empty_cells():
    a = np.array([[0, 0, 1, 2], [UNCLASSIFIED, 1, 1, 2]], dtype=np.int8)
    b = np.array([[0, 1, 1, 2], [0, 1, 1, UNCLASSIFIED]], dtype=np.int8)
    got = overlap_matrix(a, b)
    assert got.labels == (0, 1, 2, UNCLASSIFIED)
    assert got.shares.shape == (4, 4)
    np.testing.assert_allclose(got.shares.sum(), 1.0)
    assert got.shares[0, 0] == pytest.approx(1 / 8)
    assert got.shares[1, 1] == pytest.approx(3 / 8)
    assert got.shares[2, 3] == pytest.approx(1 / 8)
    assert got.shares[3, 0] == pytest.approx(1 / 8)
    empty = overlap_matrix(np.zeros((0, 4), dtype=np.int8), np.zeros((0, 4), dtype=np.int8))
    assert (empty.shares == 0).all() and empty.name_days == 0


def test_overlap_matrix_refuses_a_shape_mismatch():
    with pytest.raises(ValueError, match="shape"):
        overlap_matrix(np.zeros((2, 3), dtype=np.int8), np.zeros((3, 2), dtype=np.int8))
