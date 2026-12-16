"""Integration: the ticker-span read of ops_bar_nightly on the test cluster (todo 790): the row
shape, the date types, and the vendor and retired_at filters. A temp table shadows the
`ticker_event_current` view (its real rows need security and reference-raw parents), so the
query's own SQL runs unchanged over rows the test controls."""

from __future__ import annotations

from datetime import date

import psycopg
import pytest

from scripts.ops.bars.ops_bar_nightly import load_ticker_spans
from tests.integration.db import TEST_DB_URL

pytestmark = pytest.mark.integration


def test_the_span_read_returns_current_massive_spans_in_order_with_date_types():
    with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
        conn.execute(
            "CREATE TEMP TABLE ticker_event_current (symbol text, ticker text, valid_from date, "
            "valid_to date, vendor text, retired_at timestamptz)"
        )
        conn.execute(
            "INSERT INTO ticker_event_current VALUES "
            "('ZZ790~A', 'NEW', '2026-11-09', NULL, 'massive', NULL), "
            "('ZZ790~A', 'OLD', '2023-06-30', '2026-11-03', 'massive', NULL), "
            "('ZZ790~A', 'RET', '2020-01-01', '2021-01-01', 'massive', now()), "
            "('ZZ790~A', 'OTH', '2020-01-01', NULL, 'other', NULL), "
            "('ZZ790~B', 'BBB', '2020-01-01', NULL, 'massive', NULL)"
        )
        spans = load_ticker_spans(conn, ["ZZ790~A", "ZZ790~NONE"])
    assert spans == {
        "ZZ790~A": [
            ("OLD", date(2023, 6, 30), date(2026, 11, 3)),
            ("NEW", date(2026, 11, 9), None),
        ]
    }
