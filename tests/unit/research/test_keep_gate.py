"""keep_gate: weights equal the outside script's gated_weights, the identity resolve, the slot mask,
and no lookahead (todo 457, design 2026-12-22 tests 3, 5 and 7)."""

import numpy as np
import pytest

from scripts.research.family1_conviction_gating import gated_weights
from src.intelligence.research import keep_gate
from src.intelligence.research.construction import RankVolNeutral, resolve_rule
from src.intelligence.research.portfolio import rank_vol_neutral_returns
from src.intelligence.research.spec import FamilySpec, load_spec_from_file
from tests.unit.research.test_spec_hashes_pinned import ROOT

FLOOR = 5


def _panel(seed, n=120, m=14):
    rng = np.random.default_rng(seed)
    alpha = rng.normal(size=(n, m)).round(1)  # ties
    alpha[rng.random((n, m)) < 0.15] = np.nan
    alpha[3] = np.nan  # below the floor
    alpha[4, 2:] = np.nan
    alpha[7] = 1.0  # every rank tied: an empty side
    vol = rng.uniform(0.005, 0.02, (n, m))
    vol[rng.random((n, m)) < 0.05] = np.nan
    return alpha, vol


@pytest.mark.parametrize("keep", [0.1, 0.3])
@pytest.mark.parametrize("direction", [1.0, -1.0])
def test_weights_equal_the_outside_definition(keep, direction):
    for seed in range(4):
        alpha, vol = _panel(seed)
        w, has = keep_gate.keep_gate_weights(
            alpha, vol, keep=keep, coverage_floor=FLOOR, direction=direction
        )
        w0, has0, _ = gated_weights(
            alpha, vol, keep=keep, coverage_floor=FLOOR, direction=direction
        )
        np.testing.assert_array_equal(w, w0)
        np.testing.assert_array_equal(has, has0)


def test_rows_are_dollar_neutral_and_gross_one():
    alpha, vol = _panel(0)
    w, has = keep_gate.keep_gate_weights(alpha, vol, keep=0.2, coverage_floor=FLOOR, direction=1.0)
    assert has.any()
    np.testing.assert_allclose(w[has].sum(axis=1), 0.0, atol=1e-12)
    np.testing.assert_allclose(np.abs(w[has]).sum(axis=1), 1.0)
    assert (w[has] == 0).any()  # the middle names are dropped


def test_empty_side_and_coverage_floor_give_no_position():
    alpha, vol = _panel(1)
    w, has = keep_gate.keep_gate_weights(alpha, vol, keep=0.1, coverage_floor=FLOOR, direction=1.0)
    for t in (3, 4, 7):
        assert not has[t]
        assert not w[t].any()


def test_name_permutation_commutes():
    alpha, vol = _panel(2)
    perm = np.random.default_rng(9).permutation(alpha.shape[1])
    w, has = keep_gate.keep_gate_weights(alpha, vol, keep=0.3, coverage_floor=FLOOR, direction=1.0)
    wp, hasp = keep_gate.keep_gate_weights(
        alpha[:, perm], vol[:, perm], keep=0.3, coverage_floor=FLOOR, direction=1.0
    )
    # Sums run in another order, so weights agree to the last bit or two, not bit for bit.
    np.testing.assert_allclose(wp, w[:, perm], rtol=0, atol=1e-15)
    np.testing.assert_array_equal(hasp, has)


def test_a_keep_of_nearly_half_is_the_rank_arm_on_distinct_alpha():
    rng = np.random.default_rng(3)
    alpha = rng.normal(size=(40, 9))
    vol = rng.uniform(0.005, 0.02, alpha.shape)
    rule = RankVolNeutral(1.0, FLOOR)
    w0, _ = rule.weights(alpha, vol=vol, fwd=None, plan=None)
    w, _ = keep_gate.keep_gate_weights(alpha, vol, keep=0.4999, coverage_floor=FLOOR, direction=1.0)
    np.testing.assert_allclose(w, w0, atol=1e-12)


def test_rule_returns_are_weights_times_targets():
    alpha, vol = _panel(5)
    fwd = np.random.default_rng(6).normal(0, 0.01, alpha.shape)
    fwd[np.random.default_rng(7).random(alpha.shape) < 0.1] = np.nan
    rule = keep_gate.KeepGated(1.0, FLOOR, 0.3)
    assert rule.reads_plan is False and rule.name == "rank_vol_neutral"
    w, has = rule.weights(alpha, vol=vol, fwd=None, plan=None)
    r = rule.returns(alpha, fwd, None, vol=vol)["rank_vol_neutral"]
    expected = np.where(has, np.nansum(w * fwd, axis=1), np.nan)
    np.testing.assert_allclose(r, expected, equal_nan=True)


def test_rule_at_the_ungated_limit_reproduces_the_rank_returns():
    rng = np.random.default_rng(8)
    alpha = rng.normal(size=(40, 9))
    vol = rng.uniform(0.005, 0.02, alpha.shape)
    fwd = rng.normal(0, 0.01, alpha.shape)
    ref = rank_vol_neutral_returns(alpha, fwd, None, vol=vol, direction=1, coverage_floor=FLOOR)
    got = keep_gate.KeepGated(1.0, FLOOR, 0.4999).returns(alpha, fwd, None, vol=vol)
    np.testing.assert_allclose(got["rank_vol_neutral"], ref["rank_vol_neutral"], atol=1e-12)


def test_no_lookahead_noise_after_row_t_leaves_earlier_weights_unchanged():
    alpha, vol = _panel(4)
    t = 60
    alpha2, vol2 = alpha.copy(), vol.copy()
    rng = np.random.default_rng(10)
    alpha2[t + 1 :] = rng.normal(size=alpha2[t + 1 :].shape)
    vol2[t + 1 :] = rng.uniform(0.005, 0.02, vol2[t + 1 :].shape)
    kwargs = dict(keep=0.2, coverage_floor=FLOOR, direction=1.0)
    w, has = keep_gate.keep_gate_weights(alpha, vol, **kwargs)
    w2, has2 = keep_gate.keep_gate_weights(alpha2, vol2, **kwargs)
    np.testing.assert_array_equal(w[: t + 1], w2[: t + 1])
    np.testing.assert_array_equal(has[: t + 1], has2[: t + 1])


def _spec(**construction) -> FamilySpec:
    data = load_spec_from_file(ROOT / "research/specs/family1_h2.yaml", root=ROOT).model
    dump = data.model_dump(mode="json")
    dump["construction"].update(construction)
    return FamilySpec.model_validate(dump)


def test_resolve_is_the_identical_object_when_keep_is_unset():
    spec = _spec()
    calls = []

    def fake(s, bps):
        calls.append((s, bps))
        return sentinel

    sentinel = object()
    orig = keep_gate.resolve_rule
    keep_gate.resolve_rule = fake
    try:
        assert keep_gate.resolve(spec, 26) is sentinel
        assert keep_gate.resolve(_spec(trade_slots=[0]), 26) is sentinel
    finally:
        keep_gate.resolve_rule = orig
    assert len(calls) == 2
    assert keep_gate.resolve(spec, 26) == resolve_rule(spec, 26)


def test_resolve_gives_the_gate_when_keep_is_set():
    spec = _spec(keep=0.1)
    rule = keep_gate.resolve(spec, 26)
    assert isinstance(rule, keep_gate.KeepGated)
    assert (rule.keep, rule.direction, rule.coverage_floor) == (
        0.1,
        float(spec.construction.direction),
        spec.construction.coverage_floor,
    )


def test_slot_rows_on_26_rows_a_session():
    n = 26 * 3
    for slots, expected in (([0], {25}), ([12], {23}), ([0, 12], {25, 23}), ([1], {1})):
        mask = keep_gate.slot_rows(n, 26, tuple(slots))
        assert mask.dtype == bool and mask.shape == (n,)
        assert set(np.flatnonzero(mask)) == {d * 26 + r for d in range(3) for r in expected}


def test_slot_rows_on_8_rows_a_session():
    mask = keep_gate.slot_rows(16, 8, (0, 3))
    assert set(np.flatnonzero(mask)) == {7, 5, 15, 13}
    assert not keep_gate.slot_rows(16, 8, (1,))[[0, 2, 3]].any()
