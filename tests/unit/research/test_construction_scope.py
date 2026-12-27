"""The book's position scope (442 universe proposal page 1): names the statistic does not yet
score get no weight, and ranked names' residual volatility is floored at a cross-section
quantile."""

import json

import numpy as np
import pytest
from pydantic import ValidationError

from src.intelligence.research.construction import RankVolNeutral, floored_vol, scored_name_vol
from src.intelligence.research.spec import (
    ConstructionSpec,
    FamilySpec,
    _book_dump,
    load_spec_from_file,
)
from src.intelligence.research.timing import timing_series

N, M, L, MIN_HISTORY = 40, 6, 5, 3


def _panel(seed=0):
    rng = np.random.default_rng(seed)
    fwd = rng.normal(size=(N, M))
    fwd[:20, 0] = np.nan  # a late listing
    fwd[::7, 1] = np.nan
    trade = np.ones(N, dtype=bool)
    return rng, fwd, trade


def _masked(fwd, trade, vol=None):
    return scored_name_vol(
        np.ones((N, M)) if vol is None else vol,
        fwd,
        trade,
        memory_sessions=L,
        bars_per_session=1,
        min_history_sessions=MIN_HISTORY,
    )


def test_an_unscored_name_has_no_vol_and_the_statistic_does_not_change():
    rng, fwd, trade = _panel()
    scored = np.isfinite(_masked(fwd, trade))
    assert not scored[: L + 1 + MIN_HISTORY - 1].any()  # nobody has history yet
    assert not scored[:20, 0].any() and scored[-1, 0]  # the late listing earns its way in
    weights = rng.normal(size=(N, M))
    args = dict(bars_per_session=1, warmup_sessions=1, memory_sessions=L)
    has = np.ones(N, dtype=bool)
    full = timing_series(weights, fwd, has, trade, min_history_sessions=MIN_HISTORY, **args)
    kept = timing_series(
        np.where(scored, weights, 0.0), fwd, has, trade, min_history_sessions=MIN_HISTORY, **args
    )
    assert np.isfinite(full).any()
    np.testing.assert_allclose(kept, full)


def test_the_scored_mask_reads_no_target_newer_than_the_memory():
    _, fwd, trade = _panel()
    base = _masked(fwd, trade)
    s = 25
    changed = fwd.copy()
    changed[s - L :] = np.nan
    np.testing.assert_array_equal(_masked(changed, trade)[s], base[s])


def test_the_floor_is_the_quantile_of_the_ranked_names_only():
    forecast = np.array([[1.0, 2.0, 3.0, 4.0, np.nan]])
    vol = np.array([[0.01, 0.2, 0.3, 0.4, 0.001]])
    got = floored_vol(forecast, vol, 0.5)
    np.testing.assert_allclose(got[0], [0.25, 0.25, 0.3, 0.4, 0.001])
    np.testing.assert_array_equal(vol[0, 0], 0.01)  # the caller's array is not edited


def test_a_row_with_nothing_to_rank_is_left_alone():
    forecast = np.full((1, 3), np.nan)
    vol = np.array([[0.1, np.nan, 0.3]])
    np.testing.assert_array_equal(floored_vol(forecast, vol, 0.1), vol)


def test_the_rules_weights_and_returns_use_the_same_floor():
    rng = np.random.default_rng(1)
    forecast, fwd = rng.normal(size=(8, 30)), rng.normal(size=(8, 30))
    vol = rng.lognormal(sigma=1.5, size=(8, 30))
    rule = RankVolNeutral(1.0, 20, vol_floor_quantile=0.1)
    weights, has = rule.weights(forecast, vol=vol, fwd=None, plan=None)
    plain, _ = RankVolNeutral(1.0, 20).weights(forecast, vol=vol, fwd=None, plan=None)
    assert has.all() and np.abs(weights).max() < np.abs(plain).max()
    got = rule.returns(forecast, fwd, None, vol=vol)["rank_vol_neutral"]
    np.testing.assert_allclose(got, (weights * fwd).sum(axis=1))


@pytest.mark.parametrize(
    "bad", [{"vol_floor_quantile": 0.0}, {"vol_floor_quantile": 1.0}, {"scored_names_only": False}]
)
def test_scope_values_are_validated(bad):
    base = dict(
        name="rank_vol_neutral",
        direction=1,
        coverage_floor=20,
        vol_window_sessions=60,
        vol_min_finite_fraction=0.5,
    )
    with pytest.raises(ValidationError):
        ConstructionSpec.model_validate(base | bad)


def test_a_family_spec_refuses_the_book_scope_and_a_book_without_it_keeps_its_hash():
    spec = load_spec_from_file("research/specs/combined_features_h5.yaml").model
    data = spec.model_dump(mode="json")
    data["construction"]["vol_floor_quantile"] = 0.1
    with pytest.raises(ValidationError, match="book"):
        FamilySpec.model_validate(data)
    book = load_spec_from_file("research/specs/combined_features_book_h5.yaml")
    scoped = book.model.model_copy(
        update={
            "construction": book.model.construction.model_copy(
                update={"scored_names_only": True, "vol_floor_quantile": 0.1}
            )
        }
    )
    assert "scored_names_only" not in json.dumps(_book_dump(book.model))
    assert _book_dump(scoped)["construction"]["vol_floor_quantile"] == 0.1
