"""The feature_vectors row contract (186-25): registry-derived columns pinned to the 186-24
migration, every FeatureVector field a column, and the row builder's NaN policy."""

from __future__ import annotations

import dataclasses
import math
from datetime import UTC, datetime

import pytest

from src.intelligence.features import feature_vector_persistence as persistence
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.features.feature_vector import FeatureVector
from src.intelligence.features.feature_vector_persistence import (
    FEATURE_VECTORS_COLUMNS,
    feature_vector_row_values,
    feature_vectors_columns,
    feature_vectors_numeric_columns,
)
from tests.unit.intelligence.test_feature_vectors_schema import (
    DROPPED_COLUMNS,
    METADATA_DROPPED,
    RETIRED_COLUMNS,
    added_columns,
    created_columns,
    expected_columns,
    parsed_columns,
)

_DROPPED_METADATA = (
    "feature_vector_id",
    "pipeline_version",
    "feature_factory_version",
    "bar_close_ts",
    "regime_label_source",
)


def test_column_count_and_order_match_the_migration() -> None:
    assert len(FEATURE_VECTORS_COLUMNS) == 311
    assert FEATURE_VECTORS_COLUMNS[:5] == (
        "symbol",
        "tf",
        "bar_ts",
        "regime",
        "regime_volatility",
    )
    # Migration 425's columns keep their DDL order; migrations 526 and 559 appended the later columns.
    # The writer COPYs with an explicit column list, so the physical order of the appended
    # columns does not need to match the registry order.
    assert added_columns() == [
        "high_low_spread",
        "roll_spread",
        # migration 559 (todo 584 item 8): the add-list
        "market_residual_return",
        "idiosyncratic_volatility",
        "market_residual_z",
        "market_residual_lag1_acf",
        "residual_beta_stability",
        "max_daily_return",
        "max_drawdown",
        "downside_deviation",
        "size_proxy",
        "dividend_yield",
        # migration 656 (todo 601): the trailing-window sibling of flight_quality
        "flight_quality_trailing",
    ]
    live_created = [c for c in created_columns() if c not in RETIRED_COLUMNS]
    assert [c for c in FEATURE_VECTORS_COLUMNS if c not in added_columns()] == live_created
    assert sorted(FEATURE_VECTORS_COLUMNS) == sorted(
        c for c in parsed_columns() if c not in RETIRED_COLUMNS
    )
    assert set(FEATURE_VECTORS_COLUMNS) == expected_columns()


def test_numeric_columns_are_the_registry_derivation_never_typed() -> None:
    registry = default_registry()
    numeric = feature_vectors_numeric_columns()
    assert len(numeric) == 306
    assert list(numeric) == [
        c for c in registry.feature_columns() if c not in {"regime", "regime_volatility"}
    ]
    assert feature_vectors_columns() == FEATURE_VECTORS_COLUMNS


def test_dropped_columns_absent() -> None:
    columns = set(FEATURE_VECTORS_COLUMNS)
    assert not columns & set(DROPPED_COLUMNS)
    assert not columns & set(_DROPPED_METADATA)
    assert not columns & set(RETIRED_COLUMNS)
    assert set(_DROPPED_METADATA) == set(METADATA_DROPPED)
    assert not {"asian_session_high_dist_atr", "asian_session_low_dist_atr"} & set(
        columns
    )  # retired, todo 584 item 6


def test_every_featurevector_field_is_a_feature_vectors_column() -> None:
    """No FeatureVector field is computed and then dropped by the writer (todo 710): every field is
    a table column, with no exclusions. A field the table cannot hold would leave the IC measure's
    feature_names_missing warning firing on every run."""
    fields = {f.name for f in dataclasses.fields(FeatureVector)}
    assert fields <= set(FEATURE_VECTORS_COLUMNS), sorted(fields - set(FEATURE_VECTORS_COLUMNS))


def test_lazy_attribute_rejects_unknown_names() -> None:
    with pytest.raises(AttributeError):
        persistence.NO_SUCH_COLUMNS  # noqa: B018


def _numeric(fill: float) -> list[float]:
    return [fill] * len(feature_vectors_numeric_columns())


def test_row_values_put_keys_and_regime_first_and_match_the_column_count() -> None:
    ts = datetime(2020, 1, 2, 14, 30, tzinfo=UTC)
    row = feature_vector_row_values("SPY", "5m", ts, "bull", None, _numeric(1.5))
    assert row[:5] == ("SPY", "5m", ts, "bull", None)
    assert len(row) == len(FEATURE_VECTORS_COLUMNS)
    assert all(v == 1.5 for v in row[5:])


def test_nan_is_missing_so_none_and_never_zero_or_nan_text() -> None:
    numeric = _numeric(2.0)
    nan_at = (0, 17, len(numeric) - 1)
    for i in nan_at:
        numeric[i] = math.nan
    numeric[3] = 0.0
    numeric[4] = math.inf
    row = feature_vector_row_values(
        "SPY", "1d", datetime(2020, 1, 2, tzinfo=UTC), None, None, numeric
    )
    values = row[5:]
    for i in nan_at:
        assert values[i] is None
    assert values[3] == 0.0 and values[3] is not None  # a real zero stays a zero
    assert values[4] == math.inf  # infinity is kept, it is a loud value not a missing one
    assert sum(v is None for v in values) == len(nan_at)


def test_wrong_numeric_length_raises() -> None:
    with pytest.raises(ValueError, match="numeric values"):
        feature_vector_row_values("SPY", "1d", datetime(2020, 1, 2, tzinfo=UTC), None, None, [1.0])
