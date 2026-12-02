"""The forward-span guard's database side (todo 536, migration 635), on a live database.

Every table the guard lists exists with its declared data-time column, so a rename fails here and
not silently in the hook; the guard's loader adds every view over a listed table; the record
`forward_span_look` is append-only. Skips cleanly when no database is reachable (the live-DB
convention, run in the CI DB job). The trigger checks run on a TEMP copy inside a transaction the
test always rolls back, so nothing persists and no permanent relation is written.
"""

from __future__ import annotations

import psycopg
import pytest

from tools import forward_span_guard as guard

pytestmark = pytest.mark.requires_db  # CI's DB tests job runs these (todo 676)

_LIVE_DB_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"


def _connect() -> psycopg.Connection:
    try:
        conn = psycopg.connect(_LIVE_DB_DSN, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("no live database")
    if conn.execute("SELECT to_regclass('public.forward_span_look')").fetchone()[0] is None:
        conn.close()  # the CI DB job replays every migration, so it never takes this branch
        pytest.skip("migration 635 is not applied to this database yet (lead applies it live)")
    return conn


def test_every_listed_table_exists_with_its_data_time_column() -> None:
    with _connect() as conn, conn.cursor() as cur:
        rules = guard._load_rules(conn)
        for table, spec in rules.tables.items():
            column = spec[0] if spec else None
            cur.execute("SELECT to_regclass(%s)", (f"public.{table}",))
            assert cur.fetchone()[0] is not None, f"{table} is listed but does not exist"
            if column is not None:
                cur.execute(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = %s AND column_name = %s",
                    (table, column),
                )
                row = cur.fetchone()
                assert row is not None and row[0].startswith(
                    "timestamp"
                ), f"{table}.{column}: {row}"


def test_the_loader_adds_every_view_over_a_listed_table() -> None:
    with _connect() as conn, conn.cursor() as cur:
        rules = guard._load_rules(conn)
        cur.execute(
            "SELECT DISTINCT v.relname FROM pg_depend d JOIN pg_rewrite r ON r.oid = d.objid "
            "JOIN pg_class v ON v.oid = r.ev_class JOIN pg_class t ON t.oid = d.refobjid "
            "WHERE t.relname = ANY(%s) AND v.oid <> t.oid",
            (list(rules.tables),),
        )
        views = {name for (name,) in cur.fetchall()}
    assert views <= set(rules.tables), sorted(views - set(rules.tables))


def test_the_record_carries_the_append_only_triggers() -> None:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT tgname FROM pg_trigger WHERE tgrelid = 'forward_span_look'::regclass AND NOT tgisinternal"
        )
        triggers = {name for (name,) in cur.fetchall()}
    assert triggers == {"trg_forward_span_look_append_only", "trg_forward_span_look_no_truncate"}


@pytest.mark.live_db
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE look_copy SET reason = 'changed reason'",
        "DELETE FROM look_copy",
        "TRUNCATE look_copy",
    ],
)
def test_the_append_only_function_refuses_update_delete_and_truncate(statement: str) -> None:
    with _connect() as conn, conn.cursor() as cur:
        try:
            cur.execute(
                "CREATE TEMP TABLE look_copy (LIKE forward_span_look INCLUDING ALL EXCLUDING DEFAULTS)"
            )
            cur.execute(
                "CREATE TRIGGER t BEFORE UPDATE OR DELETE ON look_copy FOR EACH ROW "
                "EXECUTE FUNCTION fn_forward_span_look_append_only()"
            )
            cur.execute(
                "CREATE TRIGGER t_truncate BEFORE TRUNCATE ON look_copy FOR EACH STATEMENT "
                "EXECUTE FUNCTION fn_forward_span_look_append_only()"
            )
            cur.execute(
                "INSERT INTO look_copy (look_id, recorded_at, source, session_id, cwd, command, reason, "
                "oos_start) VALUES (1, now(), 'hook', 'test', '.', 'select 1', 'a test reason', now())"
            )
            with pytest.raises(psycopg.errors.CheckViolation, match="append-only"):
                cur.execute(statement)
        finally:
            conn.rollback()


@pytest.mark.live_db
def test_a_short_reason_is_refused() -> None:
    with _connect() as conn, conn.cursor() as cur:
        try:
            cur.execute(
                "CREATE TEMP TABLE look_copy (LIKE forward_span_look INCLUDING ALL EXCLUDING DEFAULTS)"
            )
            with pytest.raises(psycopg.errors.CheckViolation):
                cur.execute(
                    "INSERT INTO look_copy (look_id, recorded_at, source, session_id, cwd, command, "
                    "reason, oos_start) VALUES (1, now(), 'hook', 'test', '.', 'select 1', 'short', now())"
                )
        finally:
            conn.rollback()
