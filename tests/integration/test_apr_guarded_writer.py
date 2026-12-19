"""Integration test: a result-moving APR key is written only by a migration (migration 689, todo 812).

Seeds its own guarded key (the CI replay of the schema baseline does not hold the live key set) and
rolls every case back.

Run: pytest tests/integration/test_apr_guarded_writer.py -m integration
"""

from __future__ import annotations

import psycopg
import pytest

from tests.integration.db import connect

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

_GUARDED = "zz.guard.case"
_OPEN = "zz.guard.open"


def _seed(cur: psycopg.Cursor) -> None:
    for key in (_GUARDED, _OPEN):
        cur.execute(
            "INSERT INTO config_schema (config_key, value_type, default_value, description) "
            "VALUES (%s, 'int', '1', 'guard test') ON CONFLICT (config_key) DO NOTHING",
            (key,),
        )
    cur.execute(
        "INSERT INTO config_guarded_key (config_key, group_name, reason) "
        "VALUES (%s, 'research_statistics', 'guard test') ON CONFLICT (config_key) DO NOTHING",
        (_GUARDED,),
    )


def _history(cur: psycopg.Cursor, key: str, version: int, changed_by, reason) -> None:
    cur.execute(
        "INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, "
        "reason) VALUES (clock_timestamp(), %s, %s, '1', %s, %s)",
        (key, version, changed_by, reason),
    )


@pytest.mark.parametrize("changed_by", ["brandon", "claude_session", "integration-test", None, ""])
def test_a_non_migration_writer_is_refused_for_a_guarded_key(changed_by) -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        with pytest.raises(
            psycopg.errors.CheckViolation, match="may be written only by a migration"
        ):
            _history(cur, _GUARDED, 1, changed_by, "a reason")
        conn.rollback()


@pytest.mark.parametrize(
    "changed_by", ["migration_689", "migration:658", "migration-256", "history_backfill_696"]
)
def test_a_migration_label_with_a_reason_is_accepted(changed_by) -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        _history(cur, _GUARDED, 1, changed_by, "seeded by the migration")
        conn.rollback()


@pytest.mark.parametrize("reason", ["", "   ", None])
def test_a_blank_reason_is_refused_for_a_guarded_key(reason) -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        with pytest.raises(psycopg.errors.CheckViolation, match="needs a reason"):
            _history(cur, _GUARDED, 1, "migration_689", reason)
        conn.rollback()


def test_an_unguarded_key_accepts_any_writer() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        _history(cur, _OPEN, 1, "brandon", None)
        conn.rollback()


def test_the_rewrite_bypass_passes_for_its_transaction_only() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        cur.execute("SET LOCAL indicagent.config_history_rewrite = '812'")
        _history(cur, _GUARDED, 1, "integration-test", "test fixture")
        conn.rollback()
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        with pytest.raises(
            psycopg.errors.CheckViolation, match="may be written only by a migration"
        ):
            _history(cur, _GUARDED, 1, "integration-test", "test fixture")
        conn.rollback()


def test_a_guarded_key_cannot_lose_its_schema_row() -> None:
    """Deleting the schema row would make readers fall back silently to code defaults: the FK refuses it."""
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _seed(cur)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            cur.execute("DELETE FROM config_schema WHERE config_key = %s", (_GUARDED,))
        conn.rollback()
