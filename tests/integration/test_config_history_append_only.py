"""Integration test: config_history is the append-only APR record (migration 633, todo 699).

An insert must take a version above every version of its key; UPDATE, DELETE and TRUNCATE are
refused unless the transaction sets the migration-scoped bypass; compressing and decompressing a
chunk does not trip the guard. Every case runs in a transaction that is rolled back.

Runs against indicagent_test (migrations replayed by tests/integration/conftest.py).
Run: pytest tests/integration/test_config_history_append_only.py -m integration
"""

from __future__ import annotations

import psycopg
import pytest

from tests.integration.conftest import connect

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

_KEY = "zz.history.case"


def _insert(cur: psycopg.Cursor, version: int, value: str = "1") -> None:
    cur.execute(
        "INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, "
        "reason) VALUES (clock_timestamp(), %s, %s, %s, 'history test', 'test')",
        (_KEY, version, value),
    )


def test_a_version_at_or_below_the_newest_is_refused() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _insert(cur, 1)
        _insert(cur, 2)
        for version in (2, 1):
            cur.execute("SAVEPOINT s")
            with pytest.raises(psycopg.errors.CheckViolation, match="not above the key's newest"):
                _insert(cur, version, "other")
            cur.execute("ROLLBACK TO SAVEPOINT s")
        _insert(cur, 3)
        conn.rollback()


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE config_history SET config_value = '2' WHERE config_key = 'zz.history.case'",
        "DELETE FROM config_history WHERE config_key = 'zz.history.case'",
        "TRUNCATE config_history",
    ],
)
def test_rewriting_history_is_refused(statement: str) -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _insert(cur, 1)
        with pytest.raises(psycopg.errors.CheckViolation, match="append-only APR record"):
            cur.execute(statement)
        conn.rollback()


def test_a_correction_migration_rewrites_under_the_bypass_for_its_transaction_only() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _insert(cur, 1)
        cur.execute("SET LOCAL indicagent.config_history_rewrite = '699'")
        cur.execute("DELETE FROM config_history WHERE config_key = %s", (_KEY,))
        conn.rollback()
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _insert(cur, 1)
        with pytest.raises(psycopg.errors.CheckViolation, match="append-only APR record"):
            cur.execute("DELETE FROM config_history WHERE config_key = %s", (_KEY,))
        conn.rollback()


def test_compressing_and_decompressing_a_chunk_passes_the_guard() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _insert(cur, 1)
        cur.execute(
            "SELECT tableoid::regclass::text FROM config_history WHERE config_key = %s", (_KEY,)
        )
        chunk = cur.fetchone()[0]  # the chunk holding this row
        cur.execute("SELECT compress_chunk(%s::regclass, if_not_compressed => true)", (chunk,))
        cur.execute("SELECT decompress_chunk(%s::regclass, if_compressed => true)", (chunk,))
        cur.execute("SELECT compress_chunk(%s::regclass, if_not_compressed => true)", (chunk,))
        cur.execute("SELECT count(*) FROM config_history WHERE config_key = %s", (_KEY,))
        assert cur.fetchone()[0] == 1
        conn.rollback()


def test_every_key_has_one_row_per_version_rising_with_time() -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT config_key FROM (SELECT config_key, version, lag(version) OVER "
            "(PARTITION BY config_key ORDER BY timestamp, version) AS previous "
            "FROM config_history) x WHERE version <= previous ORDER BY 1"
        )
        broken = [row[0] for row in cur.fetchall()]
    assert broken == [], f"config_history keys whose versions repeat or fall back: {broken}"


def test_a_second_writer_of_a_key_waits_for_the_first() -> None:
    """Two first writes of a key (no config_state row to lock) are serialized by the trigger's
    advisory lock, so they cannot both pass with version 1."""
    with connect(autocommit=False) as first, connect(autocommit=False) as second:
        _insert(first.cursor(), 1)
        cur = second.cursor()
        cur.execute("SET LOCAL lock_timeout = '500ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            _insert(cur, 1, "other")
        second.rollback()
        first.rollback()
