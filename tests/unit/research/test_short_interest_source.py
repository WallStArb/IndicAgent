"""Short interest reader: shaping, order, empty names, and the chunked read."""

import asyncio
from datetime import UTC, date, datetime

import numpy as np
import pytest

from src.intelligence.research import short_interest_source as src
from src.intelligence.research.families.short_interest import short_interest_panel


def _row(sym, settle, avail, v):
    return (sym, settle, avail, v)


def test_rows_shape_into_versions_and_feed_the_kernel():
    a1 = datetime(2024, 1, 25, 5, 0, tzinfo=UTC)
    a2 = datetime(2024, 2, 10, 5, 0, tzinfo=UTC)
    rows = [
        _row("AAA", date(2024, 1, 15), a1, 2.0),
        _row("AAA", date(2024, 1, 31), a2, 3.0),
    ]
    out = src.versions_from_rows(rows, ["AAA", "ZZZ"])
    assert out[0][0].dtype == np.dtype("datetime64[D]") and len(out[0][2]) == 2
    assert len(out[1][2]) == 0  # no row: empty, not dropped
    decision = np.array([np.datetime64("2024-02-12T14:30")], dtype="datetime64[s]")
    level, change = short_interest_panel(decision, out, max_age_days=45)
    assert level[0, 0] == 3.0 and np.isclose(change[0, 0], 0.5) and np.isnan(level[0, 1])


def test_available_at_is_naive_utc_seconds():
    a = datetime(2024, 1, 25, 5, 0, tzinfo=UTC)
    v = src.versions_from_rows([_row("AAA", date(2024, 1, 15), a, 1.0)], ["AAA"])[0]
    assert v[1][0] == np.datetime64("2024-01-25T05:00:00")


class _Conn:
    def __init__(self):
        self.calls = []

    async def fetch(self, sql, names, up_to):
        self.calls.append((list(names), up_to))
        return []


def test_read_chunks_symbols_and_requires_aware_cap():
    conn = _Conn()
    names = [f"S{i}" for i in range(src.CHUNK * 2 + 1)]
    cap = datetime(2026, 10, 1, tzinfo=UTC)
    out = asyncio.run(src.read_versions(conn, names, cap))
    assert len(out) == len(names) and [len(c[0]) for c in conn.calls] == [src.CHUNK, src.CHUNK, 1]
    assert all(c[1] == cap for c in conn.calls)
    with pytest.raises(ValueError):
        asyncio.run(src.read_versions(conn, names, datetime(2026, 10, 1)))


def test_two_captures_available_at_the_same_instant_order_by_capture():
    # the as-of kernel sorts stably on available_at, so the query's tie order decides the value
    order = src._SQL.split("ORDER BY")[1].split()
    assert order == ["te.symbol,", "s.settlement_date,", "s.available_at,", "s.capture_id"]


def test_the_read_computes_days_to_cover_and_a_missing_value_is_nan():
    select = " ".join(src._SQL.split("FROM")[0].split())
    assert "s.short_interest::double precision / NULLIF(s.avg_daily_volume, 0)" in select
    assert "s.days_to_cover" not in src._SQL
    a = datetime(2024, 1, 25, 5, tzinfo=UTC)
    v = src.versions_from_rows([_row("AAA", date(2024, 1, 15), a, None)], ["AAA"])[0]
    assert np.isnan(v[2]).all()
