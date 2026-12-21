"""E17 tested series: book session P&L against returns net of the memory-lagged cell mean."""

import numpy as np
import pytest

from src.intelligence.research.timing import (
    MIN_HISTORY_SESSIONS,
    timing_influence,
    timing_series,
    timing_test,
)


def _slow(weights, fwd, has, trade, bps, warmup, memory, floor):
    """Literal reading of the E17 formula, one cell at a time."""
    n, m = weights.shape
    s_n = n // bps
    w = np.where(has[:, None], weights, 0.0)
    scored = [s for s in range(s_n) if trade[s * bps : (s + 1) * bps].any()]
    out = np.full(s_n, np.nan)
    for k, s in enumerate(scored):
        old = [p for p in scored if p < s - memory]
        if k < max(warmup, 1) or len(old) < floor:
            continue
        total = 0.0
        holds = observed = False
        for pos in range(bps):
            row = s * bps + pos
            if not trade[row]:
                continue
            for j in range(m):
                if w[row, j] != 0:
                    holds = True
                    observed = observed or np.isfinite(fwd[row, j])
                if not np.isfinite(fwd[row, j]):
                    continue
                past = [
                    fwd[p * bps + pos, j]
                    for p in old
                    if trade[p * bps + pos] and np.isfinite(fwd[p * bps + pos, j])
                ]
                if len(past) < floor:
                    continue
                total += w[row, j] * (fwd[row, j] - np.mean(past))
        out[s] = np.nan if holds and not observed else total
    return out


@pytest.mark.parametrize("bps", [1, 4])
def test_timing_series_matches_slow_reference(bps):
    rng = np.random.default_rng(bps)
    s_n, m = 80, 7
    n = s_n * bps
    weights = rng.normal(size=(n, m))
    fwd = rng.normal(0, 0.01, (n, m))
    fwd[rng.random((n, m)) < 0.1] = np.nan
    fwd[: 40 * bps, 0] = np.nan  # a name that lists late
    has = rng.random(n) > 0.2
    trade = np.ones(n, dtype=bool)
    trade[: 5 * bps] = False
    trade[20 * bps + 1] = False
    trade[30 * bps : 31 * bps] = False  # an unscored session
    kw = dict(bars_per_session=bps, warmup_sessions=10, memory_sessions=7, min_history_sessions=12)
    got = timing_series(weights, fwd, has, trade, **kw)
    want = _slow(weights, fwd, has, trade, bps, 10, 7, 12)
    assert np.isfinite(want).sum() > 30
    np.testing.assert_allclose(got, want, rtol=1e-12, atol=1e-15, equal_nan=True)


def test_series_is_causal():
    rng = np.random.default_rng(4)
    n, m, bps = 240, 6, 4
    weights = rng.normal(size=(n, m))
    fwd = rng.normal(0, 0.01, (n, m))
    ones = np.ones(n, bool)
    kw = dict(bars_per_session=bps, warmup_sessions=5, memory_sessions=3, min_history_sessions=4)
    base = timing_series(weights, fwd, ones, ones, **kw)
    changed_w, changed_f = weights.copy(), fwd.copy()
    changed_w[31 * bps :] = rng.normal(size=changed_w[31 * bps :].shape)
    changed_f[31 * bps :] = rng.normal(size=changed_f[31 * bps :].shape)
    out = timing_series(changed_w, changed_f, ones, ones, **kw)
    np.testing.assert_array_equal(out[:31], base[:31])


def test_cell_mean_ignores_the_signals_memory():
    """Returns inside the last L sessions never reach fbar_L: changing them moves only the
    sessions where they are scored, not the mean that session s subtracts."""
    rng = np.random.default_rng(8)
    s_n, m, memory = 200, 5, 10
    weights = rng.normal(size=(s_n, m))
    fwd = rng.normal(size=(s_n, m))
    ones = np.ones(s_n, bool)
    kw = dict(
        bars_per_session=1, warmup_sessions=20, memory_sessions=memory, min_history_sessions=20
    )
    s = 150
    base = timing_series(weights, fwd, ones, ones, **kw)[s]
    changed = fwd.copy()
    changed[s - memory : s] += 5.0  # the window a memory-10 signal at s reads
    assert timing_series(weights, changed, ones, ones, **kw)[s] == pytest.approx(base, abs=1e-12)


def test_static_cell_means_do_not_enter_even_for_late_names():
    """A book whose weights load on large static cell means, with a third of the names listing
    late: fbar_L removes each mean, and the history floor keeps a late name out until its
    fbar_L is defined, so the series has zero mean."""
    rng = np.random.default_rng(6)
    s_n, m = 3000, 30
    means = rng.normal(0, 1.0, m)
    fwd = means + rng.normal(0, 1, (s_n, m))
    late = rng.random(m) < 1 / 3
    start = rng.integers(300, 2000, m)
    for j in np.flatnonzero(late):
        fwd[: start[j], j] = np.nan
    weights = np.sign(means) + 0.5 * rng.normal(size=(s_n, m))  # a static tilt on the means
    ones = np.ones(s_n, bool)
    d = timing_series(
        weights, fwd, ones, ones, bars_per_session=1, warmup_sessions=252, memory_sessions=40
    )
    x = d[np.isfinite(d)]
    assert abs(x.mean()) < 4 * x.std() / np.sqrt(len(x))


def test_untested_sessions():
    n, m = 200, 3
    got = timing_series(
        np.ones((n, m)),
        np.ones((n, m)),
        np.ones(n, bool),
        np.ones(n, bool),
        bars_per_session=1,
        warmup_sessions=12,
        memory_sessions=5,
        min_history_sessions=30,
    )
    # Session s needs 12 scored sessions before it and 30 below s - 5 (s - 5 of them): s >= 35.
    assert np.isnan(got[:35]).all() and np.isfinite(got[35:]).all()


def _tail_case():
    """A book that holds one name from session 40; every target is unobserved from session 70 on.
    With these settings the first tested session is 19."""
    rng = np.random.default_rng(7)
    fwd = rng.normal(0, 0.01, (80, 2))
    fwd[70:] = np.nan
    weights = np.zeros((80, 2))
    weights[40:, 0] = 1.0
    ones = np.ones(80, dtype=bool)
    kw = dict(bars_per_session=1, warmup_sessions=10, memory_sessions=7, min_history_sessions=12)
    return weights, fwd, ones, kw


def test_a_tested_session_holding_a_position_with_no_observed_target_is_missing_not_zero():
    weights, fwd, ones, kw = _tail_case()
    # no position anywhere: every tested session is exactly zero, the unobserved tail included
    flat = timing_series(np.zeros_like(weights), fwd, ones, ones, **kw)
    assert np.isnan(flat[:19]).all() and (flat[19:] == 0).all()
    got = timing_series(weights, fwd, ones, ones, **kw)
    assert (got[19:40] == 0).all()  # tested, no position yet
    assert np.isfinite(got[40:70]).all()
    assert np.isnan(got[70:]).all()  # a position is held and its target runs past the panel
    # one held cell with an observed target is enough: the session is scored on it
    mixed_fwd, mixed_weights = fwd.copy(), weights.copy()
    mixed_weights[:, 1] = 0.5
    mixed_fwd[70:, 1] = 0.02
    mixed = timing_series(mixed_weights, mixed_fwd, ones, ones, **kw)
    assert np.isfinite(mixed[19:]).all()
    with_overlap = timing_test(weights, fwd, ones, ones, overlap_sessions=4, **kw)
    assert np.isnan(with_overlap.series[70:]).all()


def test_the_influence_series_marks_the_same_sessions_and_leaves_the_tested_count():
    weights, fwd, ones, kw = _tail_case()
    influence, total, tested = timing_influence(
        weights, fwd, ones, ones, **{k: v for k, v in kw.items() if k != "bars_per_session"}
    )
    assert tested == 51  # sessions 19 to 69: the ten unobserved ones are not tested
    assert np.isnan(influence[70:]).all()
    assert np.isfinite(influence[19:70]).all()
    assert abs(float(np.nansum(influence)) - total) < 1e-12


@pytest.mark.parametrize("memory, floor", [(0, 60), (5, 0)])
def test_nonpositive_memory_or_floor_is_refused(memory, floor):
    one = np.ones((10, 2))
    with pytest.raises(ValueError, match="must be positive"):
        timing_series(
            one,
            one,
            np.ones(10, bool),
            np.ones(10, bool),
            bars_per_session=1,
            warmup_sessions=1,
            memory_sessions=memory,
            min_history_sessions=floor,
        )


def test_timing_test_record():
    rng = np.random.default_rng(5)
    n, m = 800, 10
    signal = rng.normal(size=(n, m))
    fwd = 0.1 * signal + rng.normal(0, 1, (n, m))  # the book times returns (t about 8)
    rec = timing_test(
        signal,
        fwd,
        np.ones(n, bool),
        np.ones(n, bool),
        bars_per_session=1,
        warmup_sessions=50,
        memory_sessions=3,
    )
    # Tested from session 63: 50 warmup, and sessions 0 .. s - 4 number at least 60.
    assert rec.hac.n == n - 63 and rec.hac.t > 3 and rec.hac.p < 0.01
    assert rec.annualized_sharpe > 0
    assert (rec.memory_sessions, rec.min_history_sessions) == (3, MIN_HISTORY_SESSIONS)


def test_e17_memory_adds_a_daily_targets_cross_session_reach():
    from src.intelligence.research.timing import e17_memory

    assert e17_memory(5, 5, 1, 1) == 10
    assert e17_memory(20, 1, 1, 1) == 21  # open[r+2] is the overnight move into the exit session
    assert e17_memory(20, 26, 26, 1) == 20  # intraday targets end inside their entry session


def test_e17_memory_covers_the_weights_vol_window_when_it_is_longer():
    """The weights read the vol window as well as the signal window (E17 amendment 2026-11-18):
    L is the longer of the two plus the target's reach, and a shorter vol window changes nothing."""
    from src.intelligence.research.timing import e17_memory

    assert e17_memory(5, 5, 1, 60) == 65  # 5-session reversal under a 60-session vol window
    assert e17_memory(21, 5, 1, 60) == 65
    assert e17_memory(257, 5, 1, 60) == 262  # momentum: the signal window already covers it
    assert e17_memory(1, 26, 26, 20) == 20  # intraday: reach 0, vol window in sessions


def test_fbar_never_reads_a_target_that_overlaps_the_signals_inputs():
    """The guarantee itself, on price intervals: fbar_L at session s reads rows r <= s - L - 1
    (timing_series' `below`); row r's daily target spans open[r+1] .. open[r+1+h], and a signal
    of memory m at s reads closes from close[s-m] on. With L = e17_memory the target's exit
    open comes no later than close[s-m]'s session open, so no price move is shared."""
    from src.intelligence.research.timing import e17_memory

    for m in (1, 5, 6, 21, 252):
        for h in (1, 5, 21):
            lag = e17_memory(m, h, 1, 1)
            s = 1000
            r = s - lag - 1  # the newest row fbar_L reads
            exit_open_session = r + 1 + h
            first_input_close_session = s - m  # e[s-m+1] = close[s-m] -> close[s-m+1]
            # open[k] precedes close[k]; sharing needs the exit open after close[s-m]'s session.
            assert exit_open_session <= first_input_close_session


def _daily_case(seed=3, s_n=700, m=12):
    rng = np.random.default_rng(seed)
    weights = rng.normal(size=(s_n, m)) + 0.5  # persistent weights, as a long-memory signal gives
    fwd = rng.normal(0.0005, 0.01, (s_n, m))
    fwd[rng.random((s_n, m)) < 0.05] = np.nan
    fwd[:200, 0] = np.nan
    has = rng.random(s_n) > 0.1
    trade = np.ones(s_n, dtype=bool)
    trade[:30] = False
    trade[min(400, s_n - 1)] = False
    return weights, fwd, has, trade


def test_influence_series_sums_to_the_tested_series():
    from src.intelligence.research.timing import timing_influence

    weights, fwd, has, trade = _daily_case()
    kw = dict(warmup_sessions=60, memory_sessions=21, min_history_sessions=30)
    series = timing_series(weights, fwd, has, trade, bars_per_session=1, **kw)
    psi, total, tested = timing_influence(weights, fwd, has, trade, **kw)
    assert tested == int(np.isfinite(series).sum())
    assert total == pytest.approx(float(np.nansum(series)), rel=1e-10)
    assert float(psi.sum()) == pytest.approx(total, rel=1e-9, abs=1e-12)


def test_daily_statistic_keeps_mean_and_sharpe_and_default_is_unchanged():
    weights, fwd, has, trade = _daily_case()
    kw = dict(bars_per_session=1, warmup_sessions=60, memory_sessions=21, min_history_sessions=30)
    legacy = timing_test(weights, fwd, has, trade, **kw)
    daily = timing_test(weights, fwd, has, trade, overlap_sessions=4, **kw)
    assert daily.hac.mean == pytest.approx(legacy.hac.mean, rel=1e-10)
    assert daily.annualized_sharpe == legacy.annualized_sharpe
    np.testing.assert_array_equal(daily.series, legacy.series)
    assert daily.hac.t != legacy.hac.t  # only the standard error moved
    assert legacy.hac.lag == timing_test(weights, fwd, has, trade, **kw).hac.lag


def test_daily_statistic_needs_one_bar_per_session():
    weights, fwd, has, trade = _daily_case(s_n=400)

    def rep(a):
        return np.repeat(a, 2, axis=0)

    with pytest.raises(ValueError, match="bars_per_session must be 1"):
        timing_test(
            rep(weights),
            rep(fwd),
            np.repeat(has, 2),
            np.repeat(trade, 2),
            bars_per_session=2,
            warmup_sessions=60,
            memory_sessions=21,
            min_history_sessions=30,
            overlap_sessions=4,
        )
