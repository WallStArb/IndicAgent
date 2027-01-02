"""Migration 718, distribution_event, against a throwaway database on the test cluster.

.venv/bin/pytest tests/integration/test_distribution_event_migration_db.py -m integration --noconftest -q
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

from tests.integration.db import MAINTENANCE_URL, url_for

pytestmark = pytest.mark.integration

DB_NAME = f"distribution_event_test_{os.getpid()}"
_MIGRATION = (
    Path(__file__).resolve().parents[2] / "production/migrations/718_distribution_event.sql"
)
_PREREQUISITES = """
CREATE TABLE instruments (symbol text PRIMARY KEY);
INSERT INTO instruments VALUES ('AAA');
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bar_derivation_writer') THEN
        CREATE ROLE bar_derivation_writer NOLOGIN;
    END IF;
END $$;
"""
_INSERT = """
INSERT INTO distribution_event
    (symbol, distributed, event_type, ex_date, child_close, unknown_reason, inferred_by, detail,
     supersedes, ratio, split_factor, parent_prev_close, parent_close)
VALUES ('AAA', 'CHILD', %s, '2019-03-01', %s, %s, 'operator', '{"list": "x"}', %s, 0.5, 1, 100, 80)
RETURNING distribution_id
"""


@pytest.fixture
def conn():
    with psycopg.connect(MAINTENANCE_URL, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {DB_NAME}")
        try:
            with psycopg.connect(url_for(DB_NAME), autocommit=True) as db:
                db.execute(_PREREQUISITES)
                db.execute(_MIGRATION.read_text())
                db.execute(_MIGRATION.read_text())  # applying twice changes nothing
                yield db
        finally:
            admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")


def _current(db) -> int:
    return db.execute("SELECT count(*) FROM distribution_event_current").fetchone()[0]


@pytest.mark.parametrize(
    ("event_type", "value", "reason", "allowed"),
    [
        ("spin_off", 44.0, None, True),
        ("spin_off", None, "sealed span", True),
        ("spin_off", None, None, False),  # unknown is said, never left blank
        ("spin_off", 44.0, "failed the value check", True),  # the parts stay, to recheck
        ("spin_off", 0.0, None, False),  # never zero
        ("spin_off", float("inf"), None, False),
        ("spin_off", float("nan"), None, False),
        ("split", 44.0, None, False),
        ("void", None, None, False),  # a void row must supersede
    ],
)
def test_a_row_has_a_value_or_a_reason(conn, event_type, value, reason, allowed):
    if allowed:
        conn.execute(_INSERT, (event_type, value, reason, None))
        assert _current(conn) == 1
    else:
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(_INSERT, (event_type, value, reason, None))


def test_a_void_row_retracts_and_nothing_is_rewritten(conn):
    (first,) = conn.execute(_INSERT, ("spin_off", 0.22, None, None)).fetchone()
    conn.execute(_INSERT, ("void", None, None, first))
    assert _current(conn) == 0
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(_INSERT, ("void", None, None, first))
    for statement in (
        "UPDATE distribution_event SET child_close = 1",
        "DELETE FROM distribution_event",
        "TRUNCATE distribution_event",
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(statement)


_ROW = """
INSERT INTO distribution_event
    (symbol, distributed, event_type, ex_date, child_close, inferred_by, detail, supersedes, ratio,
     split_factor, parent_prev_close, parent_close)
VALUES ('AAA', %s, 'spin_off', %s, %s, 'operator', '{}', %s, 0.5, 1, 100, 80)
RETURNING distribution_id
"""


def test_one_event_is_recorded_once_and_corrected_through_the_chain(conn):
    (first,) = conn.execute(_ROW, ("CHILD", "2019-03-01", 0.22, None)).fetchone()
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(_ROW, ("CHILD", "2019-03-01", 0.22, None))
    conn.execute(_ROW, ("OTHER", "2019-03-01", 0.05, None))  # two children on one day add
    conn.execute(_ROW, ("CHILD", "2019-03-01", 0.21, first))
    assert _current(conn) == 2


@pytest.mark.parametrize(
    ("distributed", "ex_date"), [("OTHER", "2019-03-01"), ("CHILD", "2019-03-04")]
)
def test_a_superseding_row_keeps_the_event_it_corrects(conn, distributed, ex_date):
    # otherwise a moved row frees nothing and a fresh original at the new key counts twice
    (first,) = conn.execute(_ROW, ("CHILD", "2019-03-01", 0.22, None)).fetchone()
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(_ROW, (distributed, ex_date, 0.22, first))
