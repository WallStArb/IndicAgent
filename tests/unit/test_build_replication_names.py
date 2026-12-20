"""The auction-hold replication list draw is deterministic and drawn from the pool only."""

import hashlib

from scripts.research import build_replication_names as build

PINNED_HEAD = ["S0001", "S0002", "S0024"]
PINNED_SHA = "82c329ae29f9ce9c9af389b655a746cd13a8f74792a0e7b87e5bcc90db0a46fc"
POOL = [f"S{i:04d}" for i in range(1269)]


def test_draw_has_the_list_size_and_is_a_subset_of_the_pool():
    names = build.draw_names(POOL)
    assert len(names) == 201 == len(set(names))
    assert set(names) <= set(POOL)
    assert names == sorted(names)


def test_draw_ignores_input_order_and_duplicates():
    assert build.draw_names(list(reversed(POOL)) + POOL[:5]) == build.draw_names(POOL)


def test_draw_is_pinned_for_the_declared_seed():
    names = build.draw_names(POOL)
    assert build.SEED == 20261220
    assert names[:3] == PINNED_HEAD
    assert hashlib.sha256(build.file_text(names).encode()).hexdigest() == PINNED_SHA


def test_a_different_seed_gives_a_different_list():
    assert build.draw_names(POOL, seed=1) != build.draw_names(POOL)


def test_a_pool_no_larger_than_the_size_is_returned_whole():
    assert build.draw_names(POOL[:50]) == POOL[:50]


def test_five_minute_rule_is_declared_and_existence_only():
    assert build.FIVE_MIN_WINDOW == ("2025-12-01", "2025-12-10")
    sql = build._FIVE_MIN_SQL
    assert "market_data_ohlcv_tradeable" in sql and "timeframe = '5m'" in sql
    assert "SELECT DISTINCT symbol" in sql  # no price, volume or return column is read
    assert "compute_eligible_1d AND NOT compute_eligible" in build._POOL_SQL
