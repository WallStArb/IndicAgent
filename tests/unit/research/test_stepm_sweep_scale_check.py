"""The sweep-scale StepM check (todo 670): the null cells' declared properties and the shipped
StepM running over them. Synthetic only; no database."""

from __future__ import annotations

import numpy as np
import pytest

from scripts.research import stepm_sweep_scale_check as chk
from src.intelligence.statistics.stepm import stepm

S = 4000
# A fixed horizon set so these tests do not move with APR; the run reads the 1d entry of
# alpha.ic_measure.horizons (test_cell_horizons_* below).
H = (1, 2, 5, 10)


def _autocorr(x: np.ndarray, lag: int) -> float:
    x = x[np.isfinite(x)]
    x = x - x.mean()
    return float(x[lag:] @ x[:-lag] / (x @ x))


def test_block_is_mirrored_mean_zero_and_seeded_by_position():
    block = chk.null_block(S, 40, n_eff=8, tail="t5", seed=11, horizons=H)
    assert block.shape == (S, 80)
    np.testing.assert_array_equal(block[:, 40:], -block[:, :40])
    np.testing.assert_array_equal(
        block, chk.null_block(S, 40, n_eff=8, tail="t5", seed=11, horizons=H)
    )
    assert not np.array_equal(block, chk.null_block(S, 40, n_eff=8, tail="t5", seed=12, horizons=H))
    means = np.nanmean(block[:, :40], axis=0)
    sd = np.nanstd(block[:, :40], axis=0)
    assert np.abs(means / sd).max() < 0.25  # mean zero up to sampling noise (autocorrelated)


def test_each_horizon_has_its_overlap_memory():
    block = chk.null_block(20000, 8, n_eff=0, tail="normal", seed=3, horizons=H)
    horizon = np.resize(np.array(H), 8)
    for col, h in enumerate(horizon):
        x = block[:, col]
        if h == 1:
            assert abs(_autocorr(x, 1)) < 0.05
        else:
            assert _autocorr(x, 1) == pytest.approx((h - 1) / h, abs=0.06)
            assert abs(_autocorr(x, h)) < 0.06  # no memory beyond the overlap


def test_group_structure_follows_n_eff():
    grouped = chk.null_block(S, 16, n_eff=4, tail="normal", seed=5, horizons=H)[:, :16]
    warm = grouped[chk.WARMUP_MAX :]
    corr = np.corrcoef(np.nan_to_num(warm).T)
    same = [corr[i, j] for i in range(16) for j in range(i + 1, 16) if i % 4 == j % 4]
    other = [corr[i, j] for i in range(16) for j in range(i + 1, 16) if i % 4 != j % 4]
    assert np.mean(same) > 0.5 and abs(np.mean(other)) < 0.1
    independent = chk.null_block(S, 16, n_eff=0, tail="normal", seed=5, horizons=H)[:, :16]
    corr = np.corrcoef(np.nan_to_num(independent[chk.WARMUP_MAX :]).T)
    assert np.abs(corr[np.triu_indices(16, 1)]).max() < 0.12


def test_warmup_is_missing_and_t_tails_are_heavier():
    block = chk.null_block(S, 30, n_eff=0, tail="t5", seed=2, horizons=H)[:, :30]
    assert np.isnan(block).any() and np.isnan(block[: chk.WARMUP_MAX + 1]).any()
    assert np.isfinite(block[chk.WARMUP_MAX + 1 :]).all()
    t = chk.null_block(60000, 1, n_eff=0, tail="t5", seed=4, horizons=H)[:, 0]
    n = chk.null_block(60000, 1, n_eff=0, tail="normal", seed=4, horizons=H)[:, 0]
    z = lambda x: np.nanmean(((x - np.nanmean(x)) / np.nanstd(x)) ** 4)  # noqa: E731
    assert z(t) > z(n) + 0.1


def test_sweep_scale_check_refusals():
    with pytest.raises(ValueError):
        chk.null_block(S, 5, n_eff=0, tail="cauchy", seed=1, horizons=H)
    with pytest.raises(ValueError):
        chk.null_block(5, 5, n_eff=0, tail="t5", seed=1, horizons=H)


def _recorded(seed=1, k=3):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((1200, k)) * 0.02
    x[:, 0] += 0.012  # a strong planted series
    return x


def _job(**overrides):
    base = {
        "recorded": _recorded(),
        "max_horizon": 5,
        "block_mean": 20.0,
        "reps": 200,
        "fwer": 0.05,
        "stepm_seed": 187,
        "n_cells": 0,
        "n_eff": 0,
        "tail": "normal",
        "null_seed": 9,
        "cell_horizons": H,
    }
    return base | overrides


def test_no_null_cells_reproduces_the_shipped_stepm_exactly():
    job = _job()
    got = chk.run_replicate(job)
    direct = stepm(
        job["recorded"], block_mean=20.0, max_horizon_sessions=5, reps=200, fwer=0.05, seed=187
    )
    assert got["recorded_selected"] == direct.selected.tolist()
    assert got["recorded_adjusted_p"] == direct.adjusted_p.tolist()
    assert got["false_selections"] == 0


def test_a_planted_series_survives_and_a_borderline_one_is_priced_out():
    keep = chk.run_replicate(_job(n_cells=60, n_eff=0))
    assert keep["recorded_selected"][0] is True and keep["false_selections"] == 0
    recorded = _recorded()
    recorded[:, 1] += 0.0025  # borderline
    few = chk.run_replicate(_job(recorded=recorded))
    many = chk.run_replicate(_job(recorded=recorded, n_cells=600, n_eff=0))
    assert many["recorded_adjusted_p"][1] >= few["recorded_adjusted_p"][1]


def test_summary_shares():
    replicates = [
        {
            "recorded_selected": [True, False],
            "recorded_adjusted_p": [0.01, 0.4],
            "false_selections": 0,
        },
        {
            "recorded_selected": [True, True],
            "recorded_adjusted_p": [0.02, 0.04],
            "false_selections": 1,
        },
    ]
    out = chk.summarize(replicates, ["a", "b"])
    assert out["false_selection_replicates"] == 1 and out["false_selections_total"] == 1
    assert [s["share_selected"] for s in out["series"]] == [1.0, 0.5]
    assert out["series"][1]["adjusted_p_min"] == 0.04


def test_the_block_length_covers_the_null_cells_overlap_whatever_the_recorded_horizon():
    # recorded attempts at horizon 1, null cells overlapping by up to 10 sessions: StepM must be
    # given the longer one (it refuses a block mean that does not exceed it).
    out = chk.run_replicate(_job(max_horizon=1, n_cells=20, n_eff=0, block_mean=20.0))
    assert out["false_selections"] >= 0
    with pytest.raises(ValueError, match="block_mean"):
        chk.run_replicate(_job(max_horizon=1, n_cells=20, n_eff=0, block_mean=9.0))


def test_cell_horizons_are_the_1d_entry_of_the_apr_key():
    from services.ic_measure import HORIZONS_KEY

    assert chk.HORIZONS_KEY == HORIZONS_KEY
    configured = {"5m": [6, 12, 39], "1d": [1, 5, 21, 63]}
    assert chk.cell_horizons(configured) == (1, 5, 21, 63)
    for bad in ({"5m": [6]}, {"1d": []}, {"1d": [0, 5]}):
        with pytest.raises(ValueError, match="alpha.ic_measure.horizons"):
            chk.cell_horizons(bad)


def test_null_cells_follow_the_horizons_passed():
    block = chk.null_block(20000, 4, n_eff=0, tail="normal", seed=3, horizons=(1, 5, 21, 63))
    for col, h in enumerate((1, 5, 21, 63)):
        assert _autocorr(block[:, col], 1) == pytest.approx((h - 1) / h, abs=0.06)


def test_a_block_mean_below_the_longest_horizon_is_refused_by_name():
    """The 2026-11-28 horizons reach 63 sessions while alpha.selection.stepm.block_mean_sessions
    is 20: the check names both values before any draw instead of failing inside StepM."""
    chk.check_block_mean(64.0, 5, (1, 5, 21, 63))
    with pytest.raises(ValueError, match=r"block_mean 20.0 .* longest horizon 63"):
        chk.check_block_mean(20.0, 5, (1, 5, 21, 63))
    with pytest.raises(ValueError, match="longest horizon 70"):
        chk.check_block_mean(64.0, 70, (1, 5))


def test_todo_690_the_code_commit_is_head_and_a_dirty_checkout_is_refused(monkeypatch, tmp_path):
    from src.intelligence.research import provenance

    calls = []
    monkeypatch.setattr(provenance, "require_clean", lambda root: calls.append(root))
    monkeypatch.setattr(provenance, "head_commit", lambda root: "a" * 40)
    assert chk.code_commit(tmp_path) == "a" * 40 and calls == [tmp_path]

    def dirty(root):
        raise provenance.ProvenanceRefusal("uncommitted changes")

    monkeypatch.setattr(provenance, "require_clean", dirty)
    with pytest.raises(provenance.ProvenanceRefusal):
        chk.code_commit(tmp_path)


def test_nothing_recorded_runs_the_null_cells_alone_on_the_declared_sessions():
    """After the 2026-12-03b reset the vintage has no series: the check prices the multiplicity of
    the null cells alone (no baseline), and the summary has no recorded series to report."""
    job = _job(recorded=np.empty((300, 0)), max_horizon=0, n_cells=6, n_eff=3, reps=50)
    out = chk.run_replicate(job)
    assert out["recorded_selected"] == [] and out["recorded_adjusted_p"] == []
    assert out["false_selections"] >= 0
    summary = chk.summarize([out, out], [])
    assert summary["series"] == [] and summary["replicates"] == 2


def test_nothing_recorded_needs_the_declared_session_count(monkeypatch):
    import asyncio

    import scripts.research.select_books as sb

    async def fake_load(dsn, vintage):
        return [], [], {"alpha.selection.stepm.block_mean_sessions": 126}, "vintage_1"

    monkeypatch.setattr(sb, "_load", fake_load)
    with pytest.raises(SystemExit, match="--sessions"):
        asyncio.run(chk._recorded("dsn", None))
    matrix, max_horizon, labels, _apr, vintage = asyncio.run(chk._recorded("dsn", None, 500))
    assert matrix.shape == (500, 0) and max_horizon == 0 and labels == [] and vintage == "vintage_1"


def test_null_only_ignores_recorded_series_and_needs_the_session_count(monkeypatch):
    import asyncio

    import scripts.research.select_books as sb

    async def fake_load(dsn, vintage):
        row = {"sessions": [0.1], "concept": "c", "run_id": "r" * 8}
        return [row], [], {"alpha.selection.stepm.block_mean_sessions": 126}, "vintage_1"

    monkeypatch.setattr(sb, "_load", fake_load)
    with pytest.raises(SystemExit, match="--sessions"):
        asyncio.run(chk._recorded("dsn", None, None, True))
    matrix, max_horizon, labels, _apr, _v = asyncio.run(chk._recorded("dsn", None, 500, True))
    assert matrix.shape == (500, 0) and max_horizon == 0 and labels == []


def test_the_pass_band_is_the_declared_binomial_quantile():
    assert [chk.false_selection_band(n, 0.05) for n in (8, 24, 48)] == [2, 4, 6]


def _row(tail, false_replicates, replicates=8):
    return {
        "tail": tail,
        "replicates": replicates,
        "false_selection_replicates": false_replicates,
    }


def test_pooled_verdicts_count_per_tail_and_overall():
    report = [_row("t5", 1)] * 3 + [_row("normal", 0)] * 3
    pooled = {v["pool"]: v for v in chk.pooled_verdicts(report, 0.05)}
    assert pooled["t5"]["false_selection_replicates"] == 3 and pooled["t5"]["within_band"]
    assert pooled["all"]["replicates"] == 48 and pooled["all"]["band"] == 6
    too_many = chk.pooled_verdicts([_row("t5", 3)] * 3, 0.05)
    assert not too_many[0]["within_band"]


def test_each_replicate_has_its_own_bootstrap_seed_and_the_baseline_keeps_the_apr_seed():
    seeds = {
        chk.bootstrap_seed(187, 13_000_000 + 10_000 * k + r) for k in range(6) for r in range(8)
    }
    assert len(seeds) == 48
    assert chk.bootstrap_seed(187, 5) == chk.bootstrap_seed(187, 5)
    recorded = np.random.default_rng(0).standard_normal((300, 3))
    base = chk.run_replicate(_job(recorded=recorded, n_cells=0, reps=50))
    again = chk.run_replicate(_job(recorded=recorded, n_cells=0, reps=50))
    assert base == again
