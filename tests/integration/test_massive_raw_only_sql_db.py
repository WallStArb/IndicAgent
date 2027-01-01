"""The nightly's raw-only symbol query (todo 857) against a throwaway Postgres database on minimal
stand-ins; the live ``indicagent`` database is never opened. Skips when no local Postgres answers.

    .venv/bin/pytest tests/integration/test_massive_raw_only_sql_db.py -m integration --noconftest -q
"""

import os
from types import SimpleNamespace

import psycopg
import pytest

from scripts.ops.bars import ops_massive_nightly as nightly
from tests.integration.db import MAINTENANCE_URL, url_for

pytestmark = pytest.mark.integration

DB_NAME = f"massive_raw_only_test_{os.getpid()}"

SEED = """
CREATE TABLE ticker_event (symbol text, vendor text, valid_from date, valid_to date,
    retired_at timestamptz);
CREATE TABLE universe_membership (symbol text, tier_5m boolean);
INSERT INTO ticker_event VALUES
    ('LIVE', 'massive', '2003-09-10', NULL, NULL),
    ('TIER', 'massive', '2003-09-10', NULL, NULL),
    ('ENDS_ON_FIRST', 'massive', '2003-09-10', '2026-12-01', NULL),
    ('ENDS_INSIDE', 'massive', '2003-09-10', '2026-12-02', NULL),
    ('STARTS_LAST', 'massive', '2026-12-31', NULL, NULL),
    ('STARTS_AFTER', 'massive', '2027-01-01', NULL, NULL),
    ('RETIRED', 'massive', '2003-09-10', NULL, now()),
    ('OTHER', 'ibkr', '2003-09-10', NULL, NULL);
INSERT INTO universe_membership VALUES ('TIER', true), ('LIVE', false);
"""


@pytest.fixture
def dsn():
    try:
        admin = psycopg.connect(MAINTENANCE_URL, autocommit=True)
    except psycopg.OperationalError as error:
        pytest.skip(f"no local Postgres: {error}")
    with admin:
        admin.execute(f"CREATE DATABASE {DB_NAME}")
        try:
            with psycopg.connect(url_for(DB_NAME), autocommit=True) as conn:
                conn.execute(SEED)
            yield url_for(DB_NAME)
        finally:
            admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")


def test_the_symbols_are_the_spans_of_the_month_outside_the_tier(dsn, monkeypatch, tmp_path):
    monkeypatch.setattr(nightly, "get_settings", lambda: SimpleNamespace(database_url=dsn))
    path, count = nightly.write_raw_only_symbols(tmp_path, 2026, 12)
    assert path.read_text().split() == ["ENDS_INSIDE", "LIVE", "STARTS_LAST"]
    assert count == 3
