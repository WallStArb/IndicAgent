"""The combined-feature battery runs the book's position scope (442 universe proposal page 1):
names not yet scored get no weight, ranked names' vol is floored, and the null names have the
measured spread of residual volatility."""

import numpy as np
import pytest

from src.intelligence.research import certificate
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research.construction import RankVolNeutral, scored_name_vol
from src.intelligence.research.null_battery_daily_residual import null_panel as daily_null_panel
from src.intelligence.research.portfolio import trailing_vol
from src.intelligence.research.timing_persistence import persistent_book_timing

SMALL = nb.CombinedScenario("s", members=4, names=400, sessions=600, vol_spread=True)


def test_every_cell_carries_the_measured_volatility_spread():
    assert all(sc.vol_spread for sc in nb.scenarios())
    resid, target = nb.null_panel(SMALL, seed=1)
    flat_resid, flat_target = nb.null_panel(nb.CombinedScenario("s", names=400, sessions=600), 1)
    scale = np.nanmedian(resid / flat_resid, axis=0)
    np.testing.assert_allclose(np.nanmedian(target / flat_target, axis=0), scale)
    p5, p50, p95 = np.percentile(scale, [5, 50, 95])
    want_low, want_mid, want_high = nb.RESID_VOL_PCT
    np.testing.assert_allclose(p50, 1.0, rtol=0.1)
    np.testing.assert_allclose(p5, want_low / want_mid, rtol=0.2)
    np.testing.assert_allclose(p95, want_high / want_mid, rtol=0.2)


def test_the_cells_hand_the_statistic_the_scoped_vol_and_the_floored_rule(monkeypatch):
    seen = {}

    def spy(stack, target, vol, trade, *, rule, memory_sessions, **kw):
        seen.update(target=target, vol=vol, trade=trade, rule=rule, memory=memory_sessions)
        raise StopIteration

    monkeypatch.setattr(nb, "persistent_book_timing", spy)
    sc = nb.CombinedScenario(
        "s", members=4, names=30, sessions=1600, max_member_memory=100, vol_spread=True
    )
    try:
        nb.simulate_detail(sc, 1)
    except StopIteration:
        pass
    assert seen["rule"].vol_floor_quantile == nb.VOL_FLOOR_QUANTILE
    scored = nb.scored_name_vol(
        np.ones_like(seen["vol"]),
        seen["target"],
        seen["trade"],
        memory_sessions=seen["memory"],
        bars_per_session=1,
    )
    assert not np.isfinite(seen["vol"][np.isnan(scored)]).any()
    assert np.isfinite(seen["vol"]).any()


def test_the_certificate_binds_the_scope_the_cells_ran():
    config = certificate.ridge_multi_config(nb)
    assert config["scored_names_only"] is True
    assert config["vol_floor_quantile"] == nb.VOL_FLOOR_QUANTILE == 0.1
    listed = certificate.certified_code("ridge_multi")
    for name in ("scored_name_vol", "floored_vol"):
        assert ("src/intelligence/research/construction.py", name) in listed


def test_the_mask_removes_no_tested_session_from_the_books_statistic():
    """End to end with the real rule's has_position: the history count runs on traded sessions,
    so an unscored book does not start the count a second time."""
    sc = nb.CombinedScenario(
        "s", members=4, names=60, sessions=1700, max_member_memory=100, vol_spread=True
    )
    resid, target = nb.null_panel(sc, 2)
    stack = nb.member_stack(sc, 2, resid)
    vol = trailing_vol(resid, window_rows=nb.VOL_WINDOW_SESSIONS, min_finite=30)
    trade = np.zeros(len(resid), dtype=bool)
    trade[nb._WARMUP_SESSIONS :] = True
    memory = nb.cell_memory_sessions(sc)
    masked = scored_name_vol(vol, target, trade, memory_sessions=memory, bars_per_session=1)
    tested = [
        persistent_book_timing(
            stack,
            target,
            v,
            trade,
            combiner=nb.spec_for(sc),
            rule=RankVolNeutral(1.0, nb.COVERAGE_FLOOR),
            bars_per_session=1,
            warmup_sessions=nb._WARMUP_SESSIONS,
            memory_sessions=memory,
            overlap_sessions=nb.HORIZON - 1,
            row_session_dates=nb._session_bounds(sc.sessions)[0],
        ).timing
        for v in (vol, masked)
    ]
    assert tested[0].hac.n == tested[1].hac.n > 0
    first = [int(np.flatnonzero(np.isfinite(t.series))[0]) for t in tested]
    assert first[0] == first[1]


def _realised_market_mean(resid: np.ndarray) -> float:
    """The static gate's time-of-day size: the mean cross-sectional mean over the pooled sd of
    what is left (static_sizes.measure)."""
    xs = np.nanmean(resid, axis=1, keepdims=True)
    return float(np.nanmean(xs) / np.nanstd(resid - xs))


def test_the_spread_keeps_the_market_mean_the_static_gate_reports():
    sc = nb.CombinedScenario(
        "s", names=600, sessions=4000, market_mean=nb.GATE_MARKET_MEAN, vol_spread=True
    )
    resid, _ = nb.null_panel(sc, 3)
    np.testing.assert_allclose(_realised_market_mean(resid), nb.GATE_MARKET_MEAN, rtol=0.05)
    e = resid - np.nanmean(resid, axis=1, keepdims=True)
    # no static mean per name: what is left is sampling noise, sd 1 / sqrt(4000)
    assert np.nanstd(np.nanmean(e, axis=0)) / np.nanstd(e) < 0.025


def test_s1_cells_see_the_unequal_volatilities():
    sc = nb.CombinedScenario("s", names=60, sessions=900, s1=True, vol_spread=True)
    seen = {}
    from src.intelligence.research import runner

    real = runner.compute_residuals

    def spy(panel, **kw):
        seen["sd"] = np.nanstd(np.diff(np.log(panel.close), axis=0), axis=0)
        return real(panel, **kw)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(runner, "compute_residuals", spy)
        nb.null_panel(sc, 4)
    low, high = np.percentile(seen["sd"], [5, 95])
    assert high / low > 4  # equal volatilities would give about 1.1


@pytest.mark.parametrize("s1", [False, True])
def test_a_cell_without_the_spread_is_the_daily_generator_bit_for_bit(s1):
    sc = nb.CombinedScenario(
        "s",
        names=30,
        sessions=700,
        market_mean=0.04,
        late_fraction=0.4,
        factor_sd=0.5,
        static_cell_sd=0.04,
        s1=s1,
    )
    for got, want in zip(nb.null_panel(sc, 6), daily_null_panel(nb._daily(sc), 6), strict=True):
        np.testing.assert_array_equal(got, want)
