"""The Data page's integrity query on a real table: a deleted check leaves the page, a check that
is only late stays, and a monitor that stopped altogether still shows its last run (todo 650)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import asyncpg
import pytest

from src.api.routes.data import _INTEGRITY_SQL
from tests.integration.db import TEST_DB_URL

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

_NOW = datetime(2026, 12, 24, 22, tzinfo=UTC)


@pytest.mark.asyncio
async def test_only_a_check_its_monitor_outlived_by_the_bound_is_dropped():
    rows = [  # (monitor, check, subject, passed, age)
        ("audit", "live", "A", False, timedelta(0)),
        ("audit", "live", "B", True, timedelta(hours=1)),
        ("audit", "late", "A", False, timedelta(days=7)),  # at the bound, not past it
        ("audit", "deleted", "A", False, timedelta(days=7, seconds=1)),
        ("stopped", "last_run", "A", False, timedelta(days=60)),  # its monitor's newest row
    ]
    conn = await asyncpg.connect(TEST_DB_URL)
    transaction = conn.transaction()
    await transaction.start()
    try:
        await conn.execute("DELETE FROM integrity_monitor")
        await conn.executemany(
            "INSERT INTO integrity_monitor (monitor_type, metric_name, subject, passed, "
            "evaluated_at) VALUES ($1, $2, $3, $4, $5)",
            [(m, c, s, p, _NOW - age) for m, c, s, p, age in rows],
        )
        shown = await conn.fetch(_INTEGRITY_SQL, 12, 7)
    finally:
        await transaction.rollback()
        await conn.close()
    assert {(r["metric_name"], r["failed"], r["evaluated"]) for r in shown} == {
        ("live", 1, 2),
        ("late", 1, 1),
        ("last_run", 1, 1),
    }
