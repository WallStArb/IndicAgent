"""Integration test: the APR guard of migration 632 (todo 696) refuses each defect class.

On config_state, the validate triggers refuse a key without a schema row, a value that does not
parse as its value_type, a number outside [min_value, max_value] and a value outside
allowed_values; the deferred history trigger refuses, at commit, a write that is not the newest
config_history row of its key. The deferred consistency triggers refuse a schema row without a state
row (also one left by a deleted or renamed state row), bounds the current value breaks, and a schema
deletion or rename that leaves a state row.
One table of cases fixes what the trigger accepts as stored text. Every case runs in a transaction
that is rolled back.

Runs against indicagent_test (migrations replayed by tests/integration/conftest.py).
Run: pytest tests/integration/test_config_state_guard.py -m integration
"""

from __future__ import annotations

import psycopg
import pytest

from tests.integration.conftest import connect

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

_HISTORY = "trg_config_state_history_required"
_SCHEMA = "trg_config_schema_consistent"
_STATE_REMOVED = "trg_config_state_removed"


def _schema(cur: psycopg.Cursor, key: str, value_type: str, low=None, high=None, allowed=None):
    cur.execute(
        "INSERT INTO config_schema (config_key, value_type, min_value, max_value, allowed_values, "
        "description) VALUES (%s, %s, %s, %s, %s, 'guard test')",
        (key, value_type, low, high, allowed),
    )


def _recorded(cur: psycopg.Cursor, key: str, value: str, version: int = 1) -> None:
    """History then state, as ConfigService.set writes them."""
    cur.execute(
        "INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, "
        "reason) VALUES (clock_timestamp(), %s, %s, %s, 'guard test', 'test')",
        (key, version, value),
    )
    cur.execute(
        "INSERT INTO config_state (config_key, config_value, version) VALUES (%s, %s, %s) "
        "ON CONFLICT (config_key) DO UPDATE SET config_value = EXCLUDED.config_value, "
        "version = EXCLUDED.version",
        (key, value, version),
    )


# (value_type, min, max, allowed, stored text, accepted by the trigger)
_CASES = [
    ("int", 0.0, 10.0, None, "5", True),
    ("int", 0.0, 10.0, None, "-1", False),
    ("int", 0.0, 10.0, None, "11", False),
    ("int", None, None, None, "x", False),
    ("int", None, None, None, "+5", False),
    ("int", None, None, None, " 5", False),
    ("int", None, None, None, "1_000", False),
    ("float", None, None, None, "0.25", True),
    ("float", None, None, None, "abc", False),
    ("float", None, None, None, "NaN", False),
    ("float", None, None, None, "-Infinity", False),
    ("bool", None, None, None, "true", True),
    ("bool", None, None, None, "0", True),
    ("bool", None, None, None, "yes", False),
    ("json", None, None, None, '{"a": 1}', True),
    ("json", None, None, None, "{bad", False),
    ("str", None, None, ["a", "b"], "A", True),
    ("str", None, None, ["a", "b"], "c", False),
    ("str", None, None, None, "anything", True),
]


@pytest.mark.parametrize(("value_type", "low", "high", "allowed", "value", "accepted"), _CASES)
def test_the_trigger_judges_each_stored_text(value_type, low, high, allowed, value, accepted):
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.case", value_type, low, high, allowed)
        cur.execute("SELECT fn_config_value_problem('zz.guard.case', %s)", (value,))
        assert (cur.fetchone()[0] is None) is accepted
        conn.rollback()


def test_a_state_row_without_schema_is_refused() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        with pytest.raises(psycopg.errors.CheckViolation, match="no config_schema row"):
            cur.execute("INSERT INTO config_state VALUES ('zz.guard.none', '1', 1)")
        conn.rollback()


def test_an_out_of_bounds_update_is_refused() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int", 0.0, 10.0)
        _recorded(cur, "zz.guard.int", "5")
        with pytest.raises(psycopg.errors.CheckViolation, match="is outside"):
            cur.execute(
                "UPDATE config_state SET config_value = '11' WHERE config_key = 'zz.guard.int'"
            )
        conn.rollback()


def test_a_recorded_write_passes_every_check() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int", 0.0, 10.0)
        _recorded(cur, "zz.guard.int", "5")
        _recorded(cur, "zz.guard.int", "6", version=2)
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        conn.rollback()


def test_a_write_without_history_is_refused_at_commit() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        cur.execute("INSERT INTO config_state VALUES ('zz.guard.int', '5', 1)")
        with pytest.raises(psycopg.errors.CheckViolation, match="not the newest config_history"):
            cur.execute(f"SET CONSTRAINTS {_HISTORY} IMMEDIATE")
        conn.rollback()


def test_going_back_to_an_old_version_is_refused_at_commit() -> None:
    """A then B recorded; setting A at version 1 again finds A's old history row but not as the
    newest write of the key."""
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        _recorded(cur, "zz.guard.int", "5")
        _recorded(cur, "zz.guard.int", "6", version=2)
        cur.execute(
            "UPDATE config_state SET config_value = '5', version = 1 WHERE config_key = 'zz.guard.int'"
        )
        with pytest.raises(psycopg.errors.CheckViolation, match="not the newest config_history"):
            cur.execute(f"SET CONSTRAINTS {_HISTORY} IMMEDIATE")
        conn.rollback()


def test_a_schema_row_without_state_is_refused_at_commit() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        with pytest.raises(
            psycopg.errors.CheckViolation, match="config_schema row without its config_state row"
        ):
            cur.execute(f"SET CONSTRAINTS {_SCHEMA} IMMEDIATE")
        conn.rollback()


def test_narrowing_bounds_below_the_value_is_refused_at_commit() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int", 0.0, 10.0)
        _recorded(cur, "zz.guard.int", "5")
        cur.execute("UPDATE config_schema SET max_value = 3 WHERE config_key = 'zz.guard.int'")
        with pytest.raises(psycopg.errors.CheckViolation, match="breaks the schema"):
            cur.execute(f"SET CONSTRAINTS {_SCHEMA} IMMEDIATE")
        conn.rollback()


def test_deleting_a_schema_row_under_a_state_row_is_refused_at_commit() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        _recorded(cur, "zz.guard.int", "5")
        cur.execute("DELETE FROM config_schema WHERE config_key = 'zz.guard.int'")
        with pytest.raises(
            psycopg.errors.CheckViolation, match="config_state row without its config_schema row"
        ):
            cur.execute(f"SET CONSTRAINTS {_SCHEMA} IMMEDIATE")
        conn.rollback()


def test_deleting_a_state_row_under_its_schema_row_is_refused_at_commit() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        _recorded(cur, "zz.guard.int", "5")
        cur.execute(f"SET CONSTRAINTS {_SCHEMA} IMMEDIATE")
        cur.execute("DELETE FROM config_state WHERE config_key = 'zz.guard.int'")
        with pytest.raises(psycopg.errors.CheckViolation, match="without its config_state row"):
            cur.execute(f"SET CONSTRAINTS {_STATE_REMOVED} IMMEDIATE")
        conn.rollback()


def test_renaming_a_schema_row_under_a_state_row_is_refused_at_commit() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        _recorded(cur, "zz.guard.int", "5")
        cur.execute(
            "UPDATE config_schema SET config_key = 'zz.guard.moved' WHERE config_key = 'zz.guard.int'"
        )
        with pytest.raises(psycopg.errors.CheckViolation, match="without its config_"):
            cur.execute(f"SET CONSTRAINTS {_SCHEMA} IMMEDIATE")
        conn.rollback()


def test_retiring_a_key_keeps_its_history_and_passes_every_check() -> None:
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        _schema(cur, "zz.guard.int", "int")
        _recorded(cur, "zz.guard.int", "5")
        cur.execute(f"SET CONSTRAINTS {_SCHEMA} IMMEDIATE")
        cur.execute("DELETE FROM config_state WHERE config_key = 'zz.guard.int'")
        cur.execute("DELETE FROM config_schema WHERE config_key = 'zz.guard.int'")
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        conn.rollback()


def test_every_state_row_is_the_newest_write_of_its_key() -> None:
    """The backfill left no current value without its history row as the newest of its key."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT s.config_key FROM config_state s WHERE NOT EXISTS ("
            "SELECT 1 FROM config_history h WHERE h.config_key = s.config_key "
            "AND h.version = s.version AND h.config_value = s.config_value) "
            "OR s.version < (SELECT max(version) FROM config_history h "
            "WHERE h.config_key = s.config_key) ORDER BY 1"
        )
        missing = [row[0] for row in cur.fetchall()]
    assert missing == [], f"config_state rows that are not their key's newest write: {missing}"
