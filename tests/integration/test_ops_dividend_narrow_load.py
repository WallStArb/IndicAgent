"""The narrow dividend load against a real schema: save, apply, second pass, restore (todo 846)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import date
from pathlib import Path

import psycopg
import pytest

from scripts.ops import ops_dividend_narrow_load as load
from tests.integration.db import TEST_DB_NAME, TEST_DB_URL

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]


def _save(conn, work: Path) -> None:
    for table in load.TABLES:
        sql = (
            f"COPY (SELECT * FROM {table} WHERE source = 'massive') TO STDOUT (FORMAT csv, HEADER)"
        )
        with conn.cursor().copy(sql) as copy:
            (work / f"{table}.massive.csv").write_bytes(b"".join(bytes(c) for c in copy))
    (work / "massive_rows.sha256").write_text(
        "".join(
            f"{hashlib.sha256((work / name).read_bytes()).hexdigest()}  {name}\n"
            for name in (f"{t}.massive.csv" for t in load.TABLES)
        )
    )


def test_apply_then_restore(tmp_path):
    conn = psycopg.connect(TEST_DB_URL)
    try:
        assert conn.execute("SELECT current_database()").fetchone()[0] == TEST_DB_NAME
        symbol = f"ZZDIV{uuid.uuid4().hex[:6].upper()}"
        conn.execute(
            "INSERT INTO instruments (symbol, base, is_active, contract_details) "
            'VALUES (%s, %s, false, \'{"asset_class": "equity"}\'::jsonb)',
            (symbol, symbol),
        )
        first, last, later = date(2020, 1, 1), date(2020, 3, 1), date(2020, 6, 1)
        raw = uuid.uuid4()
        conn.execute(
            "INSERT INTO dividend_events (symbol, ex_date, source, amount, prev_close, "
            "compute_version, vendor_record_ids, reference_raw_ids) "
            "VALUES (%s, %s, 'massive', 1, 10, 'v1', '{a}', %s)",
            (symbol, date(2020, 2, 1), [raw]),
        )
        conn.execute(
            "INSERT INTO dividend_event_coverage (symbol, source, covered_from, covered_to, "
            "checked_at, reference_capture, rule_id) "
            "VALUES (%s, 'massive', %s, %s, now(), 'm', 'massive-dividend-coverage-v1')",
            (symbol, first, last),
        )
        _save(conn, tmp_path)
        planned = {(symbol, later): load.Event(1.0, 10.0, None, ("b",))}
        stored, claims = load.read_stored(conn)
        plan = load.plan_narrow(stored, planned, set(), claims, {symbol: (first, later, ())})
        assert not any(load.differences_from_saved(conn, tmp_path).values())
        load.write(conn, plan, planned, "m", {"b": raw})
        stored, claims = load.read_stored(conn)
        assert (symbol, later) in stored
        again = load.plan_narrow(stored, planned, set(), claims, {symbol: (first, later, ())})
        assert (again.insert, again.claims) == ([], {})
        assert any(load.differences_from_saved(conn, tmp_path).values())
        saved = (tmp_path / "dividend_events.massive.csv").read_bytes()
        (tmp_path / "dividend_events.massive.csv").write_bytes(saved.splitlines(keepends=True)[0])
        with pytest.raises(RuntimeError, match="sha256"):
            load.restore(conn, tmp_path)
        (tmp_path / "dividend_events.massive.csv").write_bytes(saved)
        load.restore(conn, tmp_path)
        stored, claims = load.read_stored(conn)
        assert (symbol, later) not in stored and claims[symbol] == (first, last, ())
    finally:
        conn.rollback()
        conn.close()
