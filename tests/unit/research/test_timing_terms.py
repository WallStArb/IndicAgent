"""Per-name terms of the E17 tested series (todo 747, Task 2): the terms a segment sums are exactly
the terms `timing_series` and `timing_influence` summed, the `live` rule and the memory-lagged
expanding mean fbar_L included, so the segment series add up to the pooled series."""

import numpy as np
import pytest

from src.intelligence.research.segments import influence_terms, timing_terms
from src.intelligence.research.timing import timing_influence, timing_series


def _case(bps: int, seed: int):
    """Random weights and returns with holes, a late lister, a non-position stretch, an unscored
    session and a short-history name, so every branch of the `live` rule is hit."""
    rng = np.random.default_rng(seed)
    s_n, m = 120, 9
    n = s_n * bps
    weights = rng.normal(size=(n, m))
    fwd = rng.normal(0.001, 0.01, (n, m))
    fwd[rng.random((n, m)) < 0.15] = np.nan  # holes
    fwd[: 70 * bps, 0] = np.nan  # a name that lists late
    fwd[: 105 * bps, 1] = (
        np.nan
    )  # a name whose history never reaches the floor (at most 7 sessions below s - L)
    has = rng.random(n) > 0.2
    has[40 * bps : 50 * bps] = False  # a stretch with no position
    trade = np.ones(n, dtype=bool)
    trade[: 5 * bps] = False
    trade[30 * bps : 31 * bps] = False  # an unscored session
    if bps > 1:
        trade[20 * bps + 1] = False  # one bar out of trade
    kw = dict(warmup_sessions=10, memory_sessions=7, min_history_sessions=12)
    return weights, fwd, has, trade, kw


@pytest.mark.parametrize("bps", [1, 4])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_terms_add_up_to_the_tested_series(bps, seed):
    weights, fwd, has, trade, kw = _case(bps, seed)
    series = timing_series(weights, fwd, has, trade, bars_per_session=bps, **kw)
    terms = timing_terms(weights, fwd, has, trade, bars_per_session=bps, **kw)
    assert terms.shape == (series.size, weights.shape[1])
    tested = np.isfinite(series)
    assert tested.sum() > 50
    np.testing.assert_array_equal(np.isnan(terms).all(axis=1), ~tested)
    assert np.isfinite(terms[tested]).all()
    np.testing.assert_allclose(terms[tested].sum(axis=1), series[tested], rtol=0, atol=1e-12)


@pytest.mark.parametrize("bps", [1, 4])
def test_a_name_outside_the_live_rule_contributes_zero(bps):
    weights, fwd, has, trade, kw = _case(bps, 0)
    terms = timing_terms(weights, fwd, has, trade, bars_per_session=bps, **kw)
    tested = np.isfinite(terms).all(axis=1)
    assert (terms[tested, 1] == 0.0).all()  # never reaches the history floor
    no_position = np.zeros(terms.shape[0], dtype=bool)
    no_position[40:50] = True
    assert (terms[tested & no_position] == 0.0).all()


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_influence_terms_add_up_to_the_influence_series(seed):
    weights, fwd, has, trade, kw = _case(1, seed)
    psi, total, tested = timing_influence(weights, fwd, has, trade, **kw)
    terms = influence_terms(weights, fwd, has, trade, **kw)
    assert terms.shape == (psi.size, weights.shape[1])
    np.testing.assert_allclose(terms.sum(axis=1), psi, rtol=0, atol=1e-12)
    np.testing.assert_allclose(terms.sum(), total, rtol=0, atol=1e-10)
    assert tested > 50


def test_influence_terms_refuse_an_intraday_shape():
    weights, fwd, has, trade, kw = _case(1, 0)
    with pytest.raises(ValueError, match="trade"):
        influence_terms(weights, fwd, has, trade[:-1], **kw)
