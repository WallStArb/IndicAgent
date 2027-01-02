"""The ticker-entity map's --install, --rollback and pit install against a throwaway Postgres database.

The schema is migrations 586 and 598 themselves (ticker_event, its retire-only trigger and the
exclusion constraints, the cik_ticker scheme), on minimal stand-ins for the tables they reference. Each test creates the database
``ticker_install_test``, seeds a small fixture and drops the database afterwards; the live
``indicagent`` database is never opened. Skips when no local Postgres answers (CI has none).

    .venv/bin/pytest tests/integration/test_ticker_entity_map_install_db.py -m integration --noconftest -q
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
from dataclasses import replace
from datetime import date
from pathlib import Path

import asyncpg
import psycopg
import pytest

import services.ticker_entity_map_writer as writer
from services.ticker_entity_map_writer import (
    _DOC_SPANS_SQL,
    _LIVE_SQL,
    _LOCK_SQL,
    _PIT_LOCK_IDENTIFIERS_SQL,
    PIT_KIND,
    DocPlacement,
    InstallRefused,
    PitBuild,
    ReconcileInputs,
    TickerEntityMapInstaller,
    WitnessRegion,
    content_sha256,
    end_span_in_transaction,
    end_spans_in_transaction,
    install_pit_plan,
    live_old_spans,
    open_span_in_transaction,
    plan_documentary_map,
    reconcile_coverage,
    render_documentary_map,
    retract_span_in_transaction,
    rollback_in_transaction,
    write_map_files,
)
from src.core.agent import base_batch
from src.core.database_manager import connect_with_codecs, create_pool
from src.intelligence.bars import ticker_entity_map_pit as pit
from tests.integration.db import MAINTENANCE_URL, url_for

pytestmark = pytest.mark.integration

DB_NAME = f"ticker_install_test_{os.getpid()}"
DSN = url_for(DB_NAME)
_MIGRATIONS = Path(__file__).resolve().parents[2] / "production/migrations"
MIGRATIONS = (
    _MIGRATIONS / "586_massive_admission_schema.sql",
    _MIGRATIONS / "598_security_identifier_cik_ticker_scheme.sql",
)
D = date.fromisoformat

# stand-ins for what migration 586 references and the installer's load-row checks read
PREREQUISITES = """
CREATE TABLE instruments (
    symbol text PRIMARY KEY, base text, contract_details jsonb, is_active boolean,
    compute_eligible boolean, compute_eligible_1d boolean, live_tradeable boolean,
    universe_entry_date date, universe_cohort text);
CREATE TABLE controlled_vocabulary (
    namespace text, code text, label text, description text, sort_order int,
    UNIQUE (namespace, code));
CREATE TABLE corporate_action (inferred_by text);
CREATE TABLE ohlcv_load (
    load_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), symbol text NOT NULL,
    caller text NOT NULL, loaded_at timestamptz NOT NULL DEFAULT now(), detail text);
"""
FIGI = {"LUMN": "BBG000000011", "ZZZ": "BBG000000022", "RGA": "BBG000000033"}
SCLASS_NOF = "BBG000000055"
SPANS = [  # symbol, ticker, valid_from, valid_to
    ("LUMN", "LUMN", "2003-09-10", "2021-01-22"),
    ("LUMN", "LUMN", "2021-01-22", None),
    ("ZZZ", "ZZZ", "2010-01-04", None),
    ("RGA", "RGA", "2003-09-10", "2008-11-26"),
    ("NOF", "NOF", "2012-01-03", None),  # resolves to a share-class FIGI only: no composite_figi
]
REGIONS = [WitnessRegion("LUMN", D("2003-09-10"), D("2020-09-18"), "placed", 4286)]
PLACEMENTS = [
    DocPlacement("LUMN", "CTL", D("2003-09-10"), D("2020-09-18"), 4286, "before_first_event",
                 "cik_and_share_class_figi_same", "agrees", "")  # fmt: skip
]
LOST_1D = b"symbol,session,file_ticker,class\nLUMN,2010-01-04,CTL,map_gap\n"
LOST_5M = b"symbol,session,alt_ticker,class\n"
EXPECTED = {"1d": {"map_gap_rows": 1, "covered": 1}, "5m": {"map_gap_rows": 0, "covered": 0}}


@pytest.fixture
def db():
    with psycopg.connect(MAINTENANCE_URL, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {DB_NAME}")
        try:
            with psycopg.connect(DSN, autocommit=True) as conn:
                conn.execute(PREREQUISITES)
                for migration in MIGRATIONS:
                    conn.execute(migration.read_text())
                _seed(conn)
            yield DSN
        finally:
            admin.execute(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)")


def _seed(conn: psycopg.Connection) -> None:
    symbols = [*FIGI, "NOF"]
    raw, ident = {}, {}
    for line, symbol in enumerate(symbols, 1):
        conn.execute("INSERT INTO instruments VALUES (%s)", (symbol,))
        raw[symbol] = conn.execute(
            """INSERT INTO reference_raw (vendor, endpoint, request_key, page, url, http_status,
                   body, served_at, manifest_path, manifest_line, file_path, file_sha256)
               VALUES ('massive', 'overview', %s, 1, 'u', 200, '{"status": "OK"}', now(), 'm', %s,
                       'f', %s) RETURNING reference_raw_id""",
            (f"{symbol}@active", line, "0" * 64),
        ).fetchone()[0]
        scheme, value = ("share_class_figi", SCLASS_NOF) if symbol == "NOF" else (
            "composite_figi", FIGI[symbol]
        )  # fmt: skip
        ident[symbol] = conn.execute(
            """INSERT INTO security_identifier (symbol, scheme, value, valid_from, reference_raw_id)
               VALUES (%s, %s, %s, '2003-09-10', %s) RETURNING security_identifier_id""",
            (symbol, scheme, value, raw[symbol]),
        ).fetchone()[0]
    for symbol, ticker, start, end in SPANS:
        conn.execute(
            """INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker,
                   valid_from, valid_to, reference_raw_id, evidence)
               VALUES (%s, %s, 'massive', %s, %s, %s, %s, '{"seed": 1}')""",
            (ident[symbol], symbol, ticker, start, end, raw[symbol]),
        )


async def _fetch(sql: str):
    conn = await connect_with_codecs(DSN)
    try:
        return await conn.fetch(sql)
    finally:
        await conn.close()


async def _live_hash() -> str:
    return content_sha256(await _fetch(_LIVE_SQL))


def _exec(sql: str) -> None:
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(sql)


def _count(sql: str) -> int:
    with psycopg.connect(DSN, autocommit=True) as conn:
        return conn.execute(sql).fetchone()[0]


async def _build_map(scratch: Path) -> tuple[Path, str, ReconcileInputs]:
    """The documentary map over the live spans that carry a composite FIGI, as the --documentary run builds it."""
    old = live_old_spans(await _fetch(_DOC_SPANS_SQL))
    result = plan_documentary_map(old, [], REGIONS, PLACEMENTS, "p" * 8)
    reconcile = ReconcileInputs(LOST_1D, LOST_5M, json.dumps(EXPECTED).encode(), ())
    reconciliation = reconcile_coverage(result.spans, reconcile.rows(), EXPECTED)
    name, files = render_documentary_map(
        old, result, {"x": 1, **reconcile.pins()}, reconciliation, "20261114"
    )
    write_map_files(scratch / name, files)
    return scratch / name, writer.manifest_sha256(files), reconcile


class Run:
    """One map built from the seeded database, the installer pointed at scratch roots."""

    def __init__(self, tmp: Path, map_dir: Path, pin: str, reconcile: ReconcileInputs):
        self.tmp, self.map_dir, self.pin, self.reconcile = tmp, map_dir, pin, reconcile
        for name, data in (("lost_1d", reconcile.lost_1d), ("lost_5m", reconcile.lost_5m),
                           ("cov", reconcile.coverage_summary)):  # fmt: skip
            (tmp / name).write_bytes(data)

    def args(self, **extra) -> argparse.Namespace:
        base = dict(
            install=self.map_dir, install_digest=self.map_dir.name.split("_")[1],
            install_spans_sha256=self.pin, untouched="RGA", lost_1d=self.tmp / "lost_1d",
            lost_5m=self.tmp / "lost_5m", coverage_summary=self.tmp / "cov", hidden_1d=[],
            apply=True, rollback=None, accept_loaded_rows=False,
        )  # fmt: skip
        return argparse.Namespace(**(base | extra))

    async def install(self, **extra) -> dict:
        return await self._run(self.args(**extra), "_install")

    async def rollback(self, install_id: str, **extra) -> dict:
        return await self._run(self.args(install=None, rollback=install_id, **extra), "_rollback")

    async def _run(self, args: argparse.Namespace, method: str) -> dict:
        installer = TickerEntityMapInstaller(
            DSN, args, out_root=self.tmp / "out", rolled_back_root=self.tmp / "rolled_back"
        )
        pool = await create_pool(DSN, pool_name="ticker-install-test", min_size=1, max_size=2)
        try:
            return await getattr(installer, method)(pool)
        finally:
            await pool.close()


@pytest.fixture
async def run(db, tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "massive_load_pids", lambda: [])
    return Run(tmp_path, *await _build_map(tmp_path / "scratch"))


async def test_install_apply_then_a_second_install_is_a_no_op(run, tmp_path):
    first = await run.install()
    assert first["outcome"] == "installed"
    assert first["balance"] == {
        "live_before": 4,
        "retire": 1,
        "insert": 2,
        "live_after_expected": 5,
    }
    assert (tmp_path / "out" / run.map_dir.name / "spans.csv").exists()
    # the figi-less NOF span rides along untouched: 5 live before, 1 retired, 2 inserted
    assert _count("SELECT count(*) FROM ticker_event_current") == 6
    again = await run.install()
    assert (again["outcome"], again["status"]) == ("no_op", "already_installed")
    assert _count("SELECT count(*) FROM ticker_event_current") == 6


async def test_a_rehearsal_writes_nothing(run):
    before = _count("SELECT count(*) FROM ticker_event")
    report = await run.install(apply=False)
    assert report["outcome"] == "rolled_back"
    assert _count("SELECT count(*) FROM ticker_event") == before


async def test_drifted_live_spans_are_refused(run):
    _exec("""UPDATE ticker_event SET retired_reason = 'drift'
            WHERE symbol = 'ZZZ' AND retired_at IS NULL""")
    with pytest.raises(InstallRefused, match="table moved since the map was built"):
        await run.install()
    assert _count("SELECT count(*) FROM ticker_event WHERE evidence ? 'map_install'") == 0


async def test_rollback_restores_the_content_hash_and_a_second_rollback_is_refused(run, tmp_path):
    pre = await _live_hash()
    installed = await run.install()
    assert await _live_hash() != pre
    rolled = await run.rollback(installed["install_id"])
    assert rolled["outcome"] == "rolled_back_install"
    assert (rolled["rows_retired"], rolled["rows_restored"]) == (2, 1)
    # the figi-less span is in both hashes: pre-install and post-rollback read the same rows
    assert await _live_hash() == pre
    assert pre == rolled["post_rollback_sha256"] == installed["pre_install_sha256"]
    assert not (tmp_path / "out" / run.map_dir.name).exists()
    assert (tmp_path / "rolled_back" / f"{run.map_dir.name}__{installed['install_id']}").exists()
    with pytest.raises(InstallRefused, match="already rolled back"):
        await run.rollback(installed["install_id"])


async def test_retiring_before_inserting_is_what_satisfies_the_exclusion_constraints(run):
    # the clipped LUMN span [2020-09-18, 2021-01-22) overlaps the old span it replaces
    with psycopg.connect(DSN, autocommit=True) as conn:
        row = conn.execute("""SELECT security_identifier_id, reference_raw_id FROM ticker_event
                WHERE symbol = 'LUMN' AND valid_to = '2021-01-22'""").fetchone()
        with pytest.raises(psycopg.errors.ExclusionViolation):
            conn.execute(
                """INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker,
                       valid_from, valid_to, reference_raw_id, evidence)
                   VALUES (%s, 'LUMN', 'massive', 'LUMN', '2020-09-18', '2021-01-22', %s,
                           '{"x": 1}')""",
                row,
            )
    assert (await run.install())["outcome"] == "installed"


async def test_loads_under_the_retired_spans_are_reported_by_name(run):
    _exec("""INSERT INTO ohlcv_load (symbol, caller, loaded_at, detail)
           SELECT symbol, 'massive-5m-load', now() - interval '3 days',
                  'lineage: {"ticker_events": {"' || ticker_event_id || '": "LUMN"}}'
             FROM ticker_event WHERE symbol = 'LUMN' AND valid_to = '2021-01-22'""")
    report = await run.install(apply=False)
    assert report["loaded_under_retired_spans"] == {"LUMN": 1}


async def test_rollback_is_refused_over_loaded_rows_unless_accepted(run):
    installed = await run.install()
    _exec("""INSERT INTO ohlcv_load (symbol, caller, loaded_at, detail)
           SELECT symbol, 'massive-5m-load', now() - interval '2 hours',
                  'lineage: {"ticker_events": {"' || ticker_event_id || '": "CTL"}}'
             FROM ticker_event WHERE ticker = 'CTL'""")
    with pytest.raises(InstallRefused, match=r"cite spans this install inserted: \{'LUMN': 1\}"):
        await run.rollback(installed["install_id"])
    with pytest.raises(InstallRefused, match="cite spans"):
        await run.rollback(installed["install_id"], apply=False)
    assert (
        _count("SELECT count(*) FROM ticker_event WHERE retired_reason LIKE 'ticker_map_roll%'")
        == 0
    )
    rolled = await run.rollback(installed["install_id"], accept_loaded_rows=True)
    assert rolled["loaded_rows_citing_inserted"] == {"LUMN": 1}
    assert rolled["accepted_loaded_rows"] is True


async def test_the_flag_without_loaded_rows_changes_nothing(run):
    installed = await run.install()
    rolled = await run.rollback(installed["install_id"], accept_loaded_rows=True)
    assert (rolled["loaded_rows_citing_inserted"], rolled["accepted_loaded_rows"]) == ({}, False)


async def test_a_massive_load_in_the_last_half_hour_or_a_visible_loader_refuses(run, monkeypatch):
    _exec("INSERT INTO ohlcv_load (symbol, caller, detail) VALUES ('ZZZ', 'massive-1d-load', 'x')")
    with pytest.raises(InstallRefused, match="last 30 minutes"):
        await run.install()
    _exec("UPDATE ohlcv_load SET loaded_at = now() - interval '31 minutes'")
    monkeypatch.setattr(writer, "massive_load_pids", lambda: [4242])
    with pytest.raises(InstallRefused, match=r"ops_massive_load is running \(pids \[4242\]\)"):
        await run.install()
    monkeypatch.setattr(writer, "massive_load_pids", lambda: [])
    assert (await run.install())["outcome"] == "installed"


async def test_the_map_pin_is_enforced_before_the_database_is_touched(run):
    with pytest.raises(InstallRefused, match="--install-spans-sha256"):
        await run.install(install_spans_sha256=hashlib.sha256(b"other").hexdigest())
    assert _count("SELECT count(*) FROM ticker_event WHERE evidence ? 'map_install'") == 0


def test_the_database_is_dropped_after_the_tests():
    with psycopg.connect(MAINTENANCE_URL, autocommit=True) as admin:
        left = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,)).fetchone()
    assert left is None


# ---------------------------------------------------------------------------------------------
# The pit install and its rollback (retire_install_identifiers), on the real schema
# ---------------------------------------------------------------------------------------------

PIT_FIRST, PIT_LAST = D("2015-01-30"), D("2019-06-28")
PIT_EVIDENCE = '{"pit": 1}'


def _pit_plan(raw: str) -> pit.PitPlan:
    """Two new securities, one keyed by composite FIGI and one by (CIK, ticker), one span each."""
    figi, cik_key = "BBG000000101", "0000000002:PITB"
    securities = tuple(
        pit.PitSecurity(symbol, kind, key, cik, composite, None, symbol, "XNYS", ("CS",),
                        PIT_FIRST, PIT_LAST, (symbol,))
        for symbol, kind, key, cik, composite in (
            ("PITA", pit.COMPOSITE_FIGI, figi, None, figi),
            ("PITB", pit.CIK_TICKER, cik_key, "0000000002", None),
        )
    )  # fmt: skip
    return pit.PitPlan(
        securities,
        tuple(
            pit.PitIdentifier(s.symbol, s.key_kind, s.key_value, PIT_FIRST, None, raw)
            for s in securities
        ),
        tuple(
            pit.PitSpan(s.symbol, s.symbol, PIT_FIRST, D("2019-07-01"), raw, PIT_EVIDENCE)
            for s in securities
        ),
        (), {}, {}, 1, PIT_FIRST, PIT_LAST,
    )  # fmt: skip


async def _state(conn: asyncpg.Connection) -> dict:
    """The live-span hash and the row counts of the four tables an install writes."""
    counts = {
        table: await conn.fetchval(f"SELECT count(*) FROM {table}")
        for table in ("instruments", "security_identifier", "ticker_event")
    }
    counts["identifiers_live"] = await conn.fetchval(
        "SELECT count(*) FROM security_identifier_current"
    )
    return {"live": content_sha256(await conn.fetch(_LIVE_SQL)), **counts}


def _lineage(plan: pit.PitPlan, install_id: str, pre_install_sha256: str) -> dict:
    return {
        "install_id": install_id, "map_digest": "d", "map_dir": "20261116_d",
        "pre_install_sha256": pre_install_sha256, "rows_retired": 0,
        "rows_inserted": len(plan.spans), "kind": PIT_KIND,
    }  # fmt: skip


async def _install(conn: asyncpg.Connection, plan: pit.PitPlan, install_id: str, pre: str) -> dict:
    async with conn.transaction():
        await conn.execute(_LOCK_SQL)
        await conn.execute(_PIT_LOCK_IDENTIFIERS_SQL)
        return await install_pit_plan(
            conn, PitBuild("20261116_d", {}, plan, ()), _lineage(plan, install_id, pre)
        )


@pytest.fixture
async def pit_conn(db, monkeypatch):
    monkeypatch.setattr(writer, "massive_load_pids", lambda: [])
    conn = await connect_with_codecs(DSN)
    try:
        yield conn, _pit_plan(
            str(await conn.fetchval("SELECT reference_raw_id FROM reference_raw"))
        )
    finally:
        await conn.close()


async def test_a_pit_rollback_retires_the_identifiers_the_install_inserted_and_restores_the_rows(
    pit_conn,
):
    conn, plan = pit_conn
    before = await _state(conn)
    written = await _install(conn, plan, "pit-1", before["live"])
    assert written["identifiers_inserted"] == 2 and written["spans_inserted"] == 2
    installed = await _state(conn)
    assert (
        installed["live"] != before["live"]
        and installed["identifiers_live"] == before["identifiers_live"] + 2
    )
    async with conn.transaction():
        report = await rollback_in_transaction(conn, "pit-1", False)
    assert report["identifiers_retired"] == 2 and report["rows_retired"] == 2
    assert report["post_rollback_sha256"] == report["pre_install_sha256"] == before["live"]
    after = await _state(conn)
    assert (
        after["live"] == before["live"] and after["identifiers_live"] == before["identifiers_live"]
    )
    # the inactive instrument rows, the identifiers and the spans stay as retired history
    assert after["instruments"] == before["instruments"] + 2
    assert after["security_identifier"] == before["security_identifier"] + 2
    assert after["ticker_event"] == before["ticker_event"] + 2


async def test_a_pit_rollback_still_works_after_a_span_was_ended_and_reopened(pit_conn, quiet):
    conn, plan = pit_conn
    # the fixture's spans are closed; an end needs an open one, as most live pit spans are
    plan = replace(plan, spans=tuple(replace(span, end=None) for span in plan.spans))
    await conn.execute(_END_SPAN_TABLES)
    before = await _state(conn)
    await _install(conn, plan, "pit-1", before["live"])
    span = await conn.fetchrow(
        "SELECT symbol, ticker FROM ticker_event_current"
        " WHERE evidence->'map_install'->>'install_id' = 'pit-1' AND valid_to IS NULL LIMIT 1"
    )
    for valid_to in (D("2026-12-01"), None):
        async with conn.transaction():
            await end_span_in_transaction(conn, span["symbol"], span["ticker"], valid_to, "r")
    async with conn.transaction():
        report = await rollback_in_transaction(conn, "pit-1", False)
    assert report["identifiers_retired"] == 2
    assert report["post_rollback_sha256"] == before["live"]


async def test_a_rehearsal_that_installs_and_rolls_back_leaves_every_table_as_it_was(pit_conn):
    conn, plan = pit_conn
    before = await _state(conn)

    class Rehearsal(Exception):
        pass

    with pytest.raises(Rehearsal):
        async with conn.transaction():
            await install_pit_plan(
                conn, PitBuild("20261116_d", {}, plan, ()), _lineage(plan, "pit-2", before["live"])
            )
            await rollback_in_transaction(conn, "pit-2", False)
            raise Rehearsal
    assert await _state(conn) == before


@pytest.mark.parametrize(
    ("foreign_span_retired", "error", "message"),
    [
        (True, InstallRefused, "outside the install"),
        (False, asyncpg.exceptions.CheckViolationError, "retire them first"),
    ],
)
async def test_a_pit_rollback_refuses_and_writes_nothing_when_a_retired_identifier_has_a_foreign_span(
    pit_conn, foreign_span_retired, error, message
):
    """The identifier retire matches by symbol. An older identifier of an install symbol (the
    instrument row is a stage 2 row an earlier install left) that a span outside the install
    resolves to must stop the rollback: by the assertion when that span is retired, by the
    identity trigger when it is live. Either way the transaction leaves every table as it was."""
    conn, plan = pit_conn
    raw = plan.identifiers[0].reference_raw_id
    details = {"provider_meta": {"key_kind": pit.CIK_TICKER, "key": "0000000002:PITB"}}
    await conn.execute(
        "INSERT INTO instruments (symbol, universe_cohort, contract_details) "
        "VALUES ('PITB', 'stage2_pit', $1::jsonb)", details,
    )  # fmt: skip
    older = await conn.fetchval(
        "INSERT INTO security_identifier (symbol, scheme, value, valid_from, reference_raw_id) "
        "VALUES ('PITB', 'isin', 'US0000000002', '2010-01-04', $1::uuid) "
        "RETURNING security_identifier_id", raw,
    )  # fmt: skip
    await conn.execute(
        "INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker, valid_from, "
        "valid_to, reference_raw_id, evidence) VALUES ($1, 'PITB', 'massive', 'PITBOLD', "
        "'2010-01-04', '2011-01-03', $2::uuid, '{\"foreign\": 1}')", older, raw,
    )  # fmt: skip
    if foreign_span_retired:
        await conn.execute(
            "UPDATE ticker_event SET retired_reason = 'test' WHERE ticker = 'PITBOLD'"
        )
    before = await _state(conn)
    await _install(conn, plan, "pit-3", before["live"])
    installed = await _state(conn)
    with pytest.raises(error, match=message):
        async with conn.transaction():
            await rollback_in_transaction(conn, "pit-3", False)
    assert await _state(conn) == installed
    assert await conn.fetchval(
        "SELECT retired_at IS NULL FROM security_identifier WHERE security_identifier_id = $1",
        older,
    )  # fmt: skip


# -- --end-span -----------------------------------------------------------------------------------

_END_SPAN_TABLES = """
CREATE TABLE ohlcv_raw (vendor text, symbol text, timeframe text, "timestamp" timestamptz);
CREATE TABLE market_data_ohlcv_tradeable (symbol text, timeframe text, "timestamp" timestamptz)
"""
_ZZZ_SQL = """
SELECT valid_from, valid_to, evidence FROM ticker_event_current
 WHERE vendor = 'massive' AND symbol = 'ZZZ'
"""


async def _end_span(*args):
    conn = await connect_with_codecs(DSN)
    try:
        async with conn.transaction():
            return await end_span_in_transaction(conn, *args)
    finally:
        await conn.close()


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(writer, "massive_load_pids", list)


async def test_end_span_closes_the_open_span_and_reopens_it(db, quiet):
    _exec(_END_SPAN_TABLES)
    _exec(
        "INSERT INTO market_data_ohlcv_tradeable VALUES ('ZZZ', '1d', '2026-12-01');"
        "INSERT INTO ohlcv_raw VALUES ('massive', 'ZZZ', '1d', '2026-11-30'),"
        " ('massive', 'ZZZ', '1d', '2026-12-01'), ('alpaca', 'ZZZ', '1d', '2026-12-02')"
    )
    report = await _end_span("ZZZ", "ZZZ", D("2026-12-01"), "reassigned ticker")
    assert report["raw_from_valid_to"] == [
        ["alpaca", "1d", 1, "2026-12-02", "2026-12-02"],
        ["massive", "1d", 1, "2026-12-01", "2026-12-01"],
    ]
    assert report["canonical_from_valid_to"] == [["1d", 1]]
    (row,) = await _fetch(_ZZZ_SQL)
    assert (row["valid_from"], row["valid_to"]) == (D("2010-01-04"), D("2026-12-01"))
    assert row["evidence"]["seed"] == 1
    assert row["evidence"]["span_close"]["replaces"] == report["replaced_ticker_event_id"]
    assert _count("SELECT count(*) FROM ticker_event WHERE retired_at IS NOT NULL") == 1

    await _end_span("ZZZ", "ZZZ", None, "the ruling was wrong")
    (row,) = await _fetch(_ZZZ_SQL)
    assert row["valid_to"] is None and row["evidence"] == {"seed": 1}


async def _end_spans(rows):
    conn = await connect_with_codecs(DSN)
    try:
        async with conn.transaction():
            return await end_spans_in_transaction(conn, rows)
    finally:
        await conn.close()


async def test_end_spans_ends_every_name_or_none(db, quiet):
    _exec(_END_SPAN_TABLES)
    before = await _live_hash()
    good = ("ZZZ", "ZZZ", D("2026-12-01"), "delisted", "")
    with pytest.raises(InstallRefused, match="0 spans to end"):
        await _end_spans([good, ("NOPE", "NOPE", D("2026-12-01"), "delisted", "")])
    assert await _live_hash() == before
    _exec("INSERT INTO ohlcv_raw VALUES ('alpaca', 'ZZZ', '1d', '2026-12-02')")
    with pytest.raises(InstallRefused, match="bars are stored"):
        await _end_spans([good])
    assert await _live_hash() == before
    _exec("DELETE FROM ohlcv_raw")
    assert (await _end_spans([good]))["ended"] == 1
    (row,) = await _fetch(_ZZZ_SQL)
    assert row["valid_to"] == D("2026-12-01")


def _list_active(ticker: str, figi: str) -> None:
    body = json.dumps({"results": [{"ticker": ticker, "composite_figi": figi}]})
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(
            """INSERT INTO reference_raw (vendor, endpoint, request_key, page, url, http_status,
                   body, served_at, manifest_path, manifest_line, file_path, file_sha256)
               VALUES ('massive', 'tickers_active', 'all', 1, 'https://u', 200, %s, now(),
                       'active', 1, 'f', %s)""",
            (body, "0" * 64),
        )


async def test_a_rename_carries_the_name_to_the_new_ticker_and_a_reopen_undoes_it(db, quiet):
    _exec(_END_SPAN_TABLES)
    before = await _live_hash()
    rename = ("ZZZ", "ZZZ", D("2026-12-01"), "renamed", "NEW")
    with pytest.raises(InstallRefused, match="no loaded tickers_active page"):
        await _end_spans([rename])
    _list_active("NEW", "BBG000000099")  # another security under that ticker
    with pytest.raises(InstallRefused, match="no loaded tickers_active page"):
        await _end_spans([rename])
    _exec(
        "ALTER TABLE reference_raw DISABLE TRIGGER USER; DELETE FROM reference_raw"
        " WHERE endpoint = 'tickers_active'; ALTER TABLE reference_raw ENABLE TRIGGER USER"
    )
    assert await _live_hash() == before
    _list_active("NEW", FIGI["ZZZ"])
    assert (await _end_spans([rename]))["by_reason"] == {"renamed": 1}
    rows = await _fetch(
        "SELECT ticker, valid_from, valid_to, security_identifier_id AS i, evidence"
        " FROM ticker_event_current WHERE symbol = 'ZZZ' ORDER BY valid_from"
    )
    assert [tuple(r)[:3] for r in rows] == [
        ("ZZZ", D("2010-01-04"), D("2026-12-01")),
        ("NEW", D("2026-12-01"), None),
    ]
    assert rows[0]["i"] == rows[1]["i"]
    assert rows[1]["evidence"]["renamed_from"]["ticker"] == "ZZZ"

    _exec("""INSERT INTO ohlcv_load (symbol, caller, loaded_at, detail)
           SELECT 'ZZZ', 'massive-1d-load', now() - interval '2 hours', ticker_event_id::text
             FROM ticker_event WHERE ticker = 'NEW'""")
    with pytest.raises(InstallRefused, match="1 loads used its NEW span"):
        await _end_span("ZZZ", "ZZZ", None, "the ruling was wrong")
    _exec("DELETE FROM ohlcv_load")
    await _end_span("ZZZ", "ZZZ", None, "the ruling was wrong")
    assert await _live_hash() == before


async def test_rollback_refuses_while_a_span_is_ended_and_succeeds_after_the_reopen(run, quiet):
    _exec(_END_SPAN_TABLES)
    install_id = (await run.install())["install_id"]
    await _end_span("LUMN", "LUMN", D("2026-12-01"), "r")
    with pytest.raises(InstallRefused, match="not the rows before the install"):
        await run.rollback(install_id)
    await _end_span("LUMN", "LUMN", None, "r")
    assert (await run.rollback(install_id))["outcome"] == "rolled_back_install"


@pytest.mark.parametrize(
    ("symbol", "valid_to", "message"),
    [
        ("ZZZ", D("2026-11-09"), "after the closed list"),
        ("ZZZ", D("2099-01-01"), "not after today"),
        ("RGA", D("2026-12-01"), "0 spans to end"),
        ("ZZZ", None, "0 spans to reopen"),
    ],
)
async def test_end_span_refuses_and_writes_nothing(db, quiet, symbol, valid_to, message):
    before = await _live_hash()
    with pytest.raises(InstallRefused, match=message):
        await _end_span(symbol, symbol, valid_to, "r")
    assert await _live_hash() == before


# -- --open-span and --retract-span ---------------------------------------------------------------


def _active_page(
    ticker: str, figi: str | None, capture: str = "a", served: str = "2026-11-10", **listed: str
) -> str:
    """A loaded tickers_active capture listing ``ticker``, under ``figi`` when given. A later
    ``capture`` name is a newer capture."""
    entry = {"ticker": ticker, **listed} | ({"composite_figi": figi} if figi else {})
    body = json.dumps({"status": "OK", "results": [entry]})
    with psycopg.connect(DSN, autocommit=True) as conn:
        return str(
            conn.execute(
                """INSERT INTO reference_raw (vendor, endpoint, request_key, page, url, http_status,
                       body, served_at, manifest_path, manifest_line, file_path, file_sha256)
                   VALUES ('massive', 'tickers_active', %s, 1, 'u', 200, %s, %s, %s, 1, 'f', %s)
                   RETURNING reference_raw_id""",
                (f"{ticker}@1", body, f"{served} 11:00+00", capture, "0" * 64),
            ).fetchone()[0]
        )


async def _in_txn(fn, *args, **kwargs):
    conn = await connect_with_codecs(DSN)
    try:
        async with conn.transaction():
            return await fn(conn, *args, **kwargs)
    finally:
        await conn.close()


async def _open(*args, newest_day: date = D("2026-11-10"), **closed):
    return await _in_txn(open_span_in_transaction, *args, newest_day=newest_day, **closed)


def _cite(symbol: str, span_id: str) -> None:
    _exec(
        "INSERT INTO ohlcv_load (symbol, caller, loaded_at, detail)"
        f" VALUES ('{symbol}', 'massive_nightly', now() - interval '1 day', '{{\"ticker_events\": {{\"{span_id}\": \"x\"}}}}')"
    )


async def test_open_span_writes_one_open_span_and_retract_takes_it_back(db, quiet):
    _exec(_END_SPAN_TABLES)
    await _end_span("ZZZ", "ZZZ", D("2026-12-01"), "moved")
    before = await _live_hash()
    page = _active_page("ZZN", FIGI["ZZZ"])

    report = await _open("ZZZ", "ZZN", D("2026-12-02"), "renamed")
    (row,) = await _fetch(
        "SELECT valid_from, valid_to, reference_raw_id::text AS ref, evidence,"
        " ticker_event_id::text AS id FROM ticker_event_current WHERE ticker = 'ZZN'"
    )
    assert (row["valid_from"], row["valid_to"], row["ref"]) == (D("2026-12-02"), None, page)
    assert row["evidence"] == {
        "span_open": {
            "reason": "renamed",
            "matched_on": "composite_figi",
            "identifiers_opened": [],
            "unmatched": {},
            "month_end": {
                "lists_inside": 0,
                "month_ends_in_span": 0,
                "missing_dates": [],
                "unidentified": 0,
                "cik_only": 0,
                "as_of": None,
                "record_differs": {},
                "composite_changed": [],
                "changed_cik": [],
                "holder_before": None,
                "unidentified_before": None,
            },
        }
    }
    assert report["ticker_event_id"] == row["id"]

    await _in_txn(retract_span_in_transaction, "ZZZ", "ZZN", "wrong", False)
    assert await _live_hash() == before


@pytest.mark.parametrize(
    ("ticker", "listed_figi", "start", "message"),
    [
        ("ZZN", FIGI["RGA"], "2026-12-02", "held by RGA"),
        ("ZZN", FIGI["ZZZ"], "2026-12-02", "overlaps"),  # ZZZ's own span is still open
        ("ZZN", FIGI["ZZZ"], "2999-01-01", "after today"),
    ],
)
async def test_open_span_refuses_and_writes_nothing(db, quiet, ticker, listed_figi, start, message):
    _exec(_END_SPAN_TABLES)
    _active_page(ticker, listed_figi)
    before = await _live_hash()
    with pytest.raises(InstallRefused, match=message):
        await _open("ZZZ", ticker, D(start), "r")
    assert await _live_hash() == before


async def test_retract_refuses_a_span_it_did_not_open_and_a_loaded_one_unless_accepted(db, quiet):
    _exec(_END_SPAN_TABLES)
    with pytest.raises(InstallRefused, match="0 hand-opened spans"):
        await _in_txn(retract_span_in_transaction, "ZZZ", "ZZZ", "r", False)
    await _end_span("ZZZ", "ZZZ", D("2026-12-01"), "moved")
    _active_page("ZZN", FIGI["ZZZ"])
    report = await _open("ZZZ", "ZZN", D("2026-12-02"), "renamed")
    _cite("ZZZ", report["ticker_event_id"])
    with pytest.raises(InstallRefused, match="1 loads"):
        await _in_txn(retract_span_in_transaction, "ZZZ", "ZZN", "r", False)
    retracted = await _in_txn(retract_span_in_transaction, "ZZZ", "ZZN", "r", True)
    assert [load["caller"] for load in retracted["loaded_rows"]] == ["massive_nightly"]
    assert _count("SELECT count(*) FROM ticker_event_current WHERE ticker = 'ZZN'") == 0


async def test_a_loaded_rename_reopens_only_when_its_rows_are_accepted(db, quiet):
    _exec(_END_SPAN_TABLES)
    _active_page("ZZN", FIGI["ZZZ"])
    await _end_spans([("ZZZ", "ZZZ", D("2026-12-01"), "renamed", "ZZN")])
    (new,) = await _fetch(
        "SELECT ticker_event_id::text AS id FROM ticker_event_current WHERE ticker = 'ZZN'"
    )
    _cite("ZZZ", new["id"])
    with pytest.raises(InstallRefused, match="1 loads"):
        await _end_span("ZZZ", "ZZZ", None, "wrong")
    report = await _in_txn(end_span_in_transaction, "ZZZ", "ZZZ", None, "wrong", True)
    assert [load["caller"] for load in report["loaded_rows"]] == ["massive_nightly"]
    (row,) = await _fetch(_ZZZ_SQL)
    assert row["valid_to"] is None and row["evidence"] == {"seed": 1}


_IDENTIFIERS_SQL = """
SELECT symbol, scheme, value, valid_from, valid_to FROM security_identifier_current
 ORDER BY symbol, scheme, valid_from
"""


def _closed_name(symbol: str, identifiers: dict[str, str]) -> None:
    """A name whose identifiers and span both ended on 2025-01-02."""
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute("INSERT INTO instruments VALUES (%s)", (symbol,))
        raw = conn.execute("SELECT reference_raw_id FROM reference_raw LIMIT 1").fetchone()[0]
        ids = [
            conn.execute(
                """INSERT INTO security_identifier
                       (symbol, scheme, value, valid_from, valid_to, reference_raw_id)
                   VALUES (%s, %s, %s, '2010-01-04', '2025-01-02', %s)
                   RETURNING security_identifier_id""",
                (symbol, scheme, value, raw),
            ).fetchone()[0]
            for scheme, value in identifiers.items()
        ]
        conn.execute(
            """INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker,
                   valid_from, valid_to, reference_raw_id, evidence)
               VALUES (%s, %s, 'massive', %s, '2010-01-04', '2025-01-02', %s, '{"seed": 1}')""",
            (ids[0], symbol, symbol, raw),
        )


@pytest.mark.parametrize(
    ("identifiers", "figi", "listed", "matched_on"),
    [
        (
            {"composite_figi": "BBG000000044", "share_class_figi": "BBG000000066"},
            "BBG000000044",
            {"share_class_figi": "BBG000000066"},
            "composite_figi",
        ),
        ({"cik_ticker": "0000000044:CLSN"}, None, {"cik": "0000000044"}, "cik_ticker"),
    ],
)
async def test_open_span_reopens_the_identifiers_of_a_closed_name_and_retract_retires_them(
    db, quiet, identifiers, figi, listed, matched_on
):
    _closed_name("CLS", identifiers)
    _active_page("CLSN", figi, **listed)
    spans, before = await _live_hash(), [tuple(r) for r in await _fetch(_IDENTIFIERS_SQL)]

    report = await _open("CLS", "CLSN", D("2026-12-01"), "back")
    opened = await _fetch(
        "SELECT scheme, value, valid_from, valid_to FROM security_identifier_current"
        " WHERE symbol = 'CLS' AND valid_to IS NULL"
    )
    assert {r["scheme"]: r["value"] for r in opened} == identifiers
    assert {r["valid_from"] for r in opened} == {D("2026-12-01")}
    assert report["evidence"]["span_open"]["matched_on"] == matched_on
    assert len(report["evidence"]["span_open"]["identifiers_opened"]) == len(identifiers)

    await _in_txn(retract_span_in_transaction, "CLS", "CLSN", "wrong", False)
    assert await _live_hash() == spans
    assert [tuple(r) for r in await _fetch(_IDENTIFIERS_SQL)] == before


async def test_a_listing_without_identifiers_opens_a_span_only_on_a_written_proof(db, quiet):
    _active_page("RGA", None, cik="0000000033")
    with pytest.raises(InstallRefused, match="--identity-proof"):
        await _open("RGA", "RGA", D("2015-05-15"), "r")
    report = await _open(
        "RGA", "RGA", D("2015-05-15"), "r", "closes match the incumbent", "the same comparison"
    )
    assert report["evidence"]["span_open"]["matched_on"] == "hand_proof"
    assert report["evidence"]["span_open"]["identity_proof"] == "closes match the incumbent"


async def test_a_written_proof_does_not_override_a_listing_under_another_figi(db, quiet):
    _active_page("RGA", FIGI["ZZZ"])
    with pytest.raises(InstallRefused, match="held by ZZZ"):
        await _open("RGA", "RGA", D("2015-05-15"), "r", "proof")


async def test_open_span_refuses_a_ticker_the_newest_capture_no_longer_lists(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000044")
    _active_page("OTHER", "BBG000000077", capture="b", served="2026-11-11")
    with pytest.raises(InstallRefused, match="newest tickers_active capture does not list CLSN"):
        await _open("CLS", "CLSN", D("2026-12-01"), "back")


@pytest.mark.parametrize(
    "listed",
    [{"share_class_figi": "BBG000000088"}, {"cik": "0000000099"}],
)
async def test_one_contradicting_identifier_refuses_though_another_matches(db, quiet, listed):
    _closed_name(
        "CLS",
        {
            "composite_figi": "BBG000000044",
            "share_class_figi": "BBG000000066",
            "cik_ticker": "0000000044:CLS",
        },
    )
    _active_page("CLSN", "BBG000000044", **listed)
    with pytest.raises(InstallRefused, match="another security"):
        await _open("CLS", "CLSN", D("2026-12-01"), "back")


@pytest.mark.parametrize(
    "listed",
    [
        {"figi": "BBG000000099"},  # its own FIGI: a warrant or a second class of the issuer
        {"figi": None},  # no FIGI, but not the ticker the held CIK was keyed with
    ],
)
async def test_a_cik_alone_opens_only_the_ticker_it_was_keyed_with(db, quiet, listed):
    _closed_name("CLS", {"cik_ticker": "0000000044:CLS"})
    _active_page("CLSW", listed["figi"], cik="0000000044")
    with pytest.raises(InstallRefused, match="--identity-proof"):
        await _open("CLS", "CLSW", D("2026-12-01"), "back")
    # a proof of the date is not a proof of identity
    with pytest.raises(InstallRefused, match="--identity-proof"):
        await _open("CLS", "CLSW", D("2026-12-01"), "back", "", "traded since 11-01")
    if listed["figi"]:
        with pytest.raises(InstallRefused, match=listed["figi"]):
            await _open("CLS", "CLSW", D("2026-12-01"), "back")
    with pytest.raises(InstallRefused, match="--start-proof"):
        await _open("CLS", "CLSW", D("2026-12-01"), "back", "read the filing")
    report = await _open("CLS", "CLSW", D("2026-12-01"), "back", "read the filing", "day files")
    unmatched = report["evidence"]["span_open"]["unmatched"]
    assert unmatched.get("composite_figi") == listed["figi"]


async def test_a_listed_figi_another_name_holds_is_refused_even_with_a_proof(db, quiet):
    _closed_name("CLS", {"cik_ticker": "0000000044:CLS"})
    _active_page("CLS", FIGI["ZZZ"], cik="0000000044")
    with pytest.raises(InstallRefused, match="held by ZZZ"):
        await _open("CLS", "CLS", D("2026-12-01"), "back", "proof")


async def test_retract_sees_loads_made_before_the_opened_span_was_ended(db, quiet):
    _exec(_END_SPAN_TABLES)
    await _end_span("ZZZ", "ZZZ", D("2026-11-20"), "moved")
    _active_page("ZZN", FIGI["ZZZ"])
    report = await _open("ZZZ", "ZZN", D("2026-11-20"), "renamed")
    _cite("ZZZ", report["ticker_event_id"])
    await _end_span("ZZZ", "ZZN", D("2026-12-01"), "gone")
    with pytest.raises(InstallRefused, match="1 loads"):
        await _in_txn(retract_span_in_transaction, "ZZZ", "ZZN", "r", False)


async def test_a_rename_reopen_sees_loads_made_before_the_new_span_was_ended(db, quiet):
    _exec(_END_SPAN_TABLES)
    _active_page("ZZN", FIGI["ZZZ"])
    await _end_spans([("ZZZ", "ZZZ", D("2026-11-20"), "renamed", "ZZN")])
    (new,) = await _fetch(
        "SELECT ticker_event_id::text AS id FROM ticker_event_current WHERE ticker = 'ZZN'"
    )
    _cite("ZZZ", new["id"])
    await _end_span("ZZZ", "ZZN", D("2026-12-01"), "gone")
    await _end_span("ZZZ", "ZZN", None, "not gone")
    with pytest.raises(InstallRefused, match="1 loads"):
        await _end_span("ZZZ", "ZZZ", None, "wrong")


async def test_a_start_before_the_first_capture_that_confirms_needs_a_proof(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000044")
    with pytest.raises(InstallRefused, match="--start-proof"):
        await _open("CLS", "CLSN", D("2026-11-09"), "back")
    with pytest.raises(InstallRefused, match="--start-proof"):
        await _open("CLS", "CLSN", D("2026-11-09"), "back", "a proof of identity")
    await _open("CLS", "CLSN", D("2026-11-09"), "back", "", "the delisted record")


async def test_a_capture_older_than_the_newest_day_file_is_refused(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000044")
    with pytest.raises(InstallRefused, match="older than the newest day file"):
        await _open("CLS", "CLSN", D("2026-12-01"), "back", newest_day=D("2026-11-11"))


def _span_args(**over) -> argparse.Namespace:
    args = {
        "open_span": None, "retract_span": None, "ticker": "ZZN", "valid_from": "2026-12-01",
        "reason": "r", "identity_proof": None, "start_proof": None,
        "end_proof": None, "valid_to": None, "apply": False, "accept_loaded_rows": False,
        "data_root": Path("unused"),
    }  # fmt: skip
    return argparse.Namespace(**{**args, **over})


async def _run_span(args: argparse.Namespace) -> None:
    pool = await create_pool(DSN)
    try:
        await writer.TickerEntityMapSpanOpen(DSN, args).execute(pool)
    finally:
        await pool.close()


@pytest.fixture
def span_run(monkeypatch, quiet):
    """The run's reads of the world outside the test database; the returned list is what
    candidates_at_l answers, before then after."""
    answers: list = [{}, {}]

    async def candidates(_conn):
        return answers.pop(0)

    monkeypatch.setattr(writer, "candidates_at_l", candidates)
    monkeypatch.setattr(writer, "candidates_digest", str)
    monkeypatch.setattr(writer, "_newest_day_file", lambda _root: D("2026-11-10"))
    return answers


async def test_the_span_run_rehearses_by_default_and_writes_with_apply(db, span_run):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000044")
    before = await _live_hash()
    await _run_span(_span_args(open_span="CLS", ticker="CLSN"))
    assert await _live_hash() == before
    span_run.extend([{}, {}])
    await _run_span(_span_args(open_span="CLS", ticker="CLSN", apply=True))
    assert await _live_hash() != before


@pytest.mark.parametrize("retract", [False, True])
async def test_the_span_run_refuses_what_moves_the_closed_list(db, span_run, retract):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000044")
    if retract:
        await _open("CLS", "CLSN", D("2026-12-01"), "back")
    before = await _live_hash()
    span_run[:] = [{}, {"CLS": 1}]
    args = _span_args(**{"retract_span" if retract else "open_span": "CLS"}, ticker="CLSN")
    args.apply = True
    with pytest.raises(InstallRefused, match="closed list"):
        await _run_span(args)
    assert await _live_hash() == before


@pytest.mark.parametrize(
    "argv",
    [
        ["--open-span", "A", "--ticker", "B", "--reason", "r"],
        ["--open-span", "A", "--valid-from", "2026-12-01", "--reason", "r"],
        ["--retract-span", "A", "--ticker", "B"],
        ["--open-span", "A", "--retract-span", "A", "--ticker", "B", "--reason", "r",
         "--valid-from", "2026-12-01"],
        ["--retract-span", "A", "--ticker", "B", "--reason", "r", "--identity-proof", "x"],
        ["--retract-span", "A", "--ticker", "B", "--reason", "r", "--start-proof", "x"],
        ["--retract-span", "A", "--ticker", "B", "--reason", "r", "--end-proof", "x"],
        ["--retract-span", "A", "--ticker", "B", "--reason", "r", "--valid-to", "2026-12-01"],
        ["--open-span", "A", "--ticker", "B", "--reason", "r", "--valid-from", "2026-12-01",
         "--valid-to", "open"],
        ["--end-span", "A", "--ticker", "B", "--reason", "r", "--valid-to", "2026-12-01",
         "--accept-loaded-rows"],
        ["--open-span", "A", "--ticker", "B", "--reason", "r", "--valid-from", "2026-12-01",
         "--rollback", "x"],
    ],
)  # fmt: skip
def test_the_span_arguments_are_refused_before_anything_runs(monkeypatch, argv):
    monkeypatch.setattr("sys.argv", ["writer", *argv])
    with pytest.raises(SystemExit) as stop:
        writer.main()
    assert stop.value.code == 2


@pytest.mark.parametrize(("apply", "statuses"), [(False, []), (True, ["failure"])])
def test_a_refused_rehearsal_publishes_no_job_and_a_refused_write_a_failure(
    db, span_run, monkeypatch, apply, statuses
):
    seen: list[str] = []
    monkeypatch.setattr(
        base_batch.JOB_COMPLETED_TOTAL, "add", lambda _n, attrs: seen.append(attrs["status"])
    )
    monkeypatch.setattr(base_batch, "flush_and_shutdown_metrics", lambda: None)
    args = _span_args(open_span="ZZZ", ticker="NOPE", apply=apply, pit_anchor=None,
                      pit_increment=False, documentary=None)  # fmt: skip
    with pytest.raises(InstallRefused):
        writer.run_batch(writer.TickerEntityMapSpanOpen(DSN, args), args)
    assert seen == statuses


async def test_another_holder_in_a_capture_since_the_start_refuses_even_with_proofs(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000077", capture="b", served="2026-11-12")
    _active_page("CLSN", "BBG000000044", capture="a", served="2026-11-10")
    _active_page("CLSN", "BBG000000044", capture="c", served="2026-11-20")
    with pytest.raises(InstallRefused, match="another holder.*2026-11-12"):
        await _open("CLS", "CLSN", D("2026-11-11"), "back", "x", "y", newest_day=D("2026-11-20"))
    await _open("CLS", "CLSN", D("2026-11-13"), "back", "", "y", newest_day=D("2026-11-20"))


def _delisted_page(ticker: str, delisted: str, figi: str, capture: str = "d") -> str:
    entry = {"ticker": ticker, "delisted_utc": f"{delisted}T00:00:00Z", "composite_figi": figi}
    body = json.dumps({"status": "OK", "results": [entry]})
    with psycopg.connect(DSN, autocommit=True) as conn:
        return str(
            conn.execute(
                """INSERT INTO reference_raw (vendor, endpoint, request_key, page, url, http_status,
                       body, served_at, manifest_path, manifest_line, file_path, file_sha256)
                   VALUES ('massive', 'tickers_delisted', %s, 1, 'u', 200, %s, now(), %s, 1, 'f', %s)
                   RETURNING reference_raw_id""",
                (f"{ticker}@{delisted}", body, capture, "0" * 64),
            ).fetchone()[0]
        )


async def _open_closed(symbol, ticker, start, end, identity_proof="", start_proof="", end_proof=""):
    return await _open(
        symbol, ticker, D(start), "gone", identity_proof, start_proof,
        valid_to=D(end), end_proof=end_proof,
    )  # fmt: skip


async def _span(ticker: str):
    (row,) = await _fetch(
        "SELECT valid_from, valid_to, reference_raw_id::text AS ref, evidence,"
        f" security_identifier_id FROM ticker_event_current WHERE ticker = '{ticker}'"
    )
    return row


async def test_a_delisted_record_proves_a_closed_span_and_retract_takes_it_back(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    page = _delisted_page("CLSN", "2026-10-06", "BBG000000044")
    spans, before = await _live_hash(), [tuple(r) for r in await _fetch(_IDENTIFIERS_SQL)]

    report = await _open_closed("CLS", "CLSN", "2025-08-07", "2026-10-06", start_proof="day files")

    row = await _span("CLSN")
    assert (row["valid_from"], row["valid_to"], row["ref"]) == (
        D("2025-08-07"), D("2026-10-06"), page,
    )  # fmt: skip
    assert report["valid_to"] == "2026-10-06"
    (identifier,) = await _fetch(
        "SELECT valid_from, valid_to FROM security_identifier_current WHERE"
        f" security_identifier_id = '{row['security_identifier_id']}'"
    )
    assert (identifier["valid_from"], identifier["valid_to"]) == (D("2025-08-07"), D("2026-10-06"))

    await _in_txn(retract_span_in_transaction, "CLS", "CLSN", "wrong", False)
    assert await _live_hash() == spans
    assert [tuple(r) for r in await _fetch(_IDENTIFIERS_SQL)] == before


async def test_an_end_the_delisted_record_contradicts_refuses_even_with_proofs(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _delisted_page("CLSN", "2026-10-06", "BBG000000044")
    with pytest.raises(InstallRefused, match="2026-10-06"):
        await _open_closed("CLS", "CLSN", "2025-08-07", "2026-11-02", "x", "y", "z")
    _month_end("2025-12-31", "CLSN", composite_figi="BBG000000044")
    with pytest.raises(InstallRefused, match="--end-proof"):
        await _open_closed("CLS", "CLSN", "2025-08-07", "2026-09-01", "x", "y")


async def test_a_dated_capture_proves_the_name_and_its_end_needs_a_written_proof(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    page = _active_page("CLSN", "BBG000000044", served="2026-11-10")
    with pytest.raises(InstallRefused, match="--end-proof"):
        await _open_closed("CLS", "CLSN", "2026-11-10", "2026-12-01")
    await _open_closed("CLS", "CLSN", "2026-11-10", "2026-12-01", end_proof="the notice")
    row = await _span("CLSN")
    assert (row["valid_to"], row["ref"]) == (D("2026-12-01"), page)
    assert row["evidence"]["span_open"]["end_proof"] == "the notice"


async def test_a_closed_span_refuses_without_a_listing_and_under_another_figi(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    with pytest.raises(InstallRefused, match="no delisted record"):
        await _open_closed("CLS", "CLSN", "2025-08-07", "2026-10-06", "x", "y", "z")
    _delisted_page("CLSN", "2026-10-06", "BBG000000077")
    with pytest.raises(InstallRefused, match="another security"):
        await _open_closed("CLS", "CLSN", "2025-08-07", "2026-10-06", "x", "y")


async def test_a_name_holding_no_identifier_gets_them_from_the_record_on_a_written_proof(db, quiet):
    _exec("INSERT INTO instruments VALUES ('BARE')")
    _delisted_page("BARE", "2026-11-03", "BBG000000088")
    with pytest.raises(InstallRefused, match="--identity-proof"):
        await _open_closed("BARE", "BARE", "2023-05-04", "2026-11-03", start_proof="y")
    await _open_closed("BARE", "BARE", "2023-05-04", "2026-11-03", "closes match", "day files")
    (identifier,) = await _fetch(
        "SELECT scheme, value, valid_from, valid_to FROM security_identifier_current"
        " WHERE symbol = 'BARE'"
    )
    assert tuple(identifier) == (
        "composite_figi", "BBG000000088", D("2023-05-04"), D("2026-11-03"),
    )  # fmt: skip


async def test_an_open_span_takes_no_end_proof_and_an_end_must_follow_its_start(db, quiet):
    _active_page("RGA", None, cik="0000000033")
    with pytest.raises(InstallRefused, match="--valid-to"):
        await _open("RGA", "RGA", D("2026-11-10"), "r", "x", "y", end_proof="z")
    with pytest.raises(InstallRefused, match="after --valid-from"):
        await _open_closed("RGA", "RGA", "2026-11-10", "2026-11-10", "x", "y", "z")


async def test_a_closed_span_reports_a_later_listing_of_the_security_and_the_listed_end(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _delisted_page("CLSN", "2026-10-06", "BBG000000044")
    _active_page("CLSX", "BBG000000044", served="2026-11-10")
    report = await _open_closed("CLS", "CLSN", "2025-08-07", "2026-10-06", start_proof="y")
    assert report["listed_end"] == "2026-10-06"
    assert report["listed_after"] == [{"ticker": "CLSX", "first_capture": "2026-11-10"}]


async def test_a_record_of_a_name_holding_nothing_refuses_a_figi_held_elsewhere(db, quiet):
    _exec("INSERT INTO instruments VALUES ('BARE')")
    _delisted_page("BARE", "2026-11-03", FIGI["ZZZ"])
    with pytest.raises(InstallRefused, match="held by ZZZ"):
        await _open_closed("BARE", "BARE", "2023-05-04", "2026-11-03", "x", "y")


async def test_a_closed_span_hangs_on_the_open_identifier_and_leaves_it_open(db, quiet):
    _delisted_page("OLD", "2026-12-10", FIGI["ZZZ"])
    _exec(_END_SPAN_TABLES)
    await _end_span("ZZZ", "ZZZ", D("2026-12-01"), "moved")
    before = [tuple(r) for r in await _fetch(_IDENTIFIERS_SQL)]
    await _open_closed("ZZZ", "OLD", "2026-12-02", "2026-12-10", start_proof="y")
    assert [tuple(r) for r in await _fetch(_IDENTIFIERS_SQL)] == before


def _month_end(as_of: str, ticker: str, **listed: str) -> None:
    """One month-end active list naming ``ticker``."""
    body = json.dumps({"status": "OK", "results": [{"ticker": ticker, **listed}]})
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(
            """INSERT INTO reference_raw (vendor, endpoint, request_key, page, url, http_status,
                   body, served_at, manifest_path, manifest_line, file_path, file_sha256)
               VALUES ('massive', 'pit_snapshots', %s, 1, 'u', 200, %s, now(), %s, 1, 'f', %s)""",
            (f"{as_of}@active", body, f"pit/{as_of}/{ticker}", "0" * 64),
        )


def _bare(figi: str = "BBG000000188", delisted: str = "2026-11-03", **listed: str) -> None:
    _exec("INSERT INTO instruments VALUES ('BARE')")
    entry = {"ticker": "BARE", "delisted_utc": f"{delisted}T00:00:00Z", **listed}
    if figi:
        entry["composite_figi"] = figi
    _page("tickers_delisted", entry, "d")


_PAGE_LINES = itertools.count(1000)


def _page(endpoint: str, entry: dict[str, str], capture: str) -> None:
    line = next(_PAGE_LINES)
    body = json.dumps({"status": "OK", "results": [entry]})
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(
            """INSERT INTO reference_raw (vendor, endpoint, request_key, page, url, http_status,
                   body, served_at, manifest_path, manifest_line, file_path, file_sha256)
               VALUES ('massive', %s, %s, %s, 'u', 200, %s, now(), %s, %s, 'f', %s)""",
            (endpoint, str(entry), line, body, capture, line, "0" * 64),
        )


async def _open_bare(identity_proof="x", start="2023-05-04", end="2026-11-03"):
    return await _open_closed("BARE", "BARE", start, end, identity_proof, "y")


async def test_a_month_end_list_naming_another_holder_inside_the_span_refuses(db, quiet):
    _bare(share_class_figi="BBG000000155", cik="0000000005")
    _month_end("2024-01-31", "BARE", share_class_figi="BBG000000099", cik="0000000009")
    with pytest.raises(InstallRefused, match="2024-01-31.*another security"):
        await _open_bare()


async def test_the_identifiers_come_from_the_last_month_end_and_differences_are_kept(db, quiet):
    _bare(share_class_figi="BBG000000155", cik="0000000005")
    _month_end("2022-12-30", "BARE", share_class_figi="BBG000000099", cik="0000000009")
    _month_end(
        "2026-09-30", "BARE", composite_figi="BBG000000066",
        share_class_figi="BBG000000155", cik="0000000005",
    )  # fmt: skip
    report = await _open_bare()
    values = await _fetch(
        "SELECT scheme, value FROM security_identifier_current WHERE symbol = 'BARE'"
    )
    assert {r["scheme"]: r["value"] for r in values} == {
        "composite_figi": "BBG000000066",
        "share_class_figi": "BBG000000155",
    }
    checked = report["evidence"]["span_open"]["month_end"]
    assert checked["as_of"] == "2026-09-30"
    assert checked["record_differs"] == {
        "composite_figi": {"record": "BBG000000188", "month_end": "BBG000000066"}
    }
    assert checked["holder_before"]["as_of"] == "2022-12-30"


async def test_a_changed_cik_under_one_share_class_passes_only_on_identity_proof(db, quiet):
    _bare(share_class_figi="BBG000000155", cik="0000000005")
    _month_end("2024-01-31", "BARE", share_class_figi="BBG000000155", cik="0000000004")
    with pytest.raises(InstallRefused, match="CIK.*--identity-proof"):
        await _open_bare(identity_proof="")
    report = await _open_bare()
    assert report["evidence"]["span_open"]["month_end"]["changed_cik"] == ["0000000004"]


async def test_an_open_span_refuses_another_holder_in_a_month_end_list(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _active_page("CLSN", "BBG000000044")
    _month_end("2026-10-30", "CLSN", composite_figi="BBG000000077", cik="0000000009")
    with pytest.raises(InstallRefused, match="another security"):
        await _open("CLS", "CLSN", D("2026-10-01"), "back", "", "y")


async def test_a_later_record_counts_only_when_a_month_end_inside_confirms_it(db, quiet):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _delisted_page("CLSN", "2026-12-01", "BBG000000044")
    with pytest.raises(InstallRefused, match="no delisted record"):
        await _open_closed("CLS", "CLSN", "2026-09-01", "2026-11-01", "x", "y", "z")
    _month_end("2026-09-30", "CLSN", composite_figi="BBG000000044")
    await _open_closed("CLS", "CLSN", "2026-09-01", "2026-11-01", "x", "y", "z")


async def test_two_hand_spans_on_one_ticker_are_retracted_by_their_start(db, quiet):
    _bare()
    await _open_bare(start="2023-01-03", end="2026-11-03")
    for day in ("2022-03-01", "2026-11-03"):
        entry = {"ticker": "BARE", "delisted_utc": f"{day}T00:00:00Z"}
        _page("tickers_delisted", {**entry, "composite_figi": "BBG000000188"}, "e")
    await _open_closed("BARE", "BARE", "2021-01-04", "2022-03-01", "x", "y")
    with pytest.raises(InstallRefused, match="--valid-from"):
        await _in_txn(retract_span_in_transaction, "BARE", "BARE", "wrong", False)
    await _in_txn(
        retract_span_in_transaction, "BARE", "BARE", "wrong", False, valid_from=D("2021-01-04")
    )
    (left,) = await _fetch("SELECT valid_from FROM ticker_event_current WHERE symbol = 'BARE'")
    assert left["valid_from"] == D("2023-01-03")


async def test_a_cik_key_held_by_another_symbol_refuses(db, quiet):
    _bare(figi="", cik="0000000033")
    raw = (await _fetch("SELECT reference_raw_id FROM reference_raw LIMIT 1"))[0][0]
    _exec(
        "INSERT INTO security_identifier (symbol, scheme, value, valid_from, reference_raw_id)"
        f" VALUES ('ZZZ', 'cik_ticker', '0000000033:BARE', '2010-01-04', '{raw}')"
    )
    with pytest.raises(InstallRefused, match="held by ZZZ"):
        await _open_bare()


async def test_a_cik_only_name_that_holds_nothing_takes_a_cik_key(db, quiet):
    _bare(figi="", cik="33")
    await _open_bare()
    (row,) = await _fetch(
        "SELECT scheme, value FROM security_identifier_current WHERE symbol = 'BARE'"
    )
    assert tuple(row) == ("cik_ticker", "0000000033:BARE")


@pytest.mark.parametrize("stamp", ["04:00:00Z", "05:00:00Z"])
async def test_a_delisted_stamp_at_new_york_midnight_is_that_date(db, quiet, stamp):
    _exec("INSERT INTO instruments VALUES ('BARE')")
    _page(
        "tickers_delisted",
        {"ticker": "BARE", "delisted_utc": f"2026-11-03T{stamp}", "composite_figi": "BBG000000188"},
        "d",
    )
    report = await _open_bare()
    assert report["listed_end"] == "2026-11-03"


async def test_a_closed_span_refuses_two_records_a_future_end_and_an_overlap(db, quiet):
    _bare()
    _page(
        "tickers_delisted",
        {
            "ticker": "BARE",
            "delisted_utc": "2026-11-03T00:00:00Z",
            "composite_figi": "BBG000000077",
        },
        "d",
    )
    with pytest.raises(InstallRefused, match="two securities"):
        await _open_bare()
    with pytest.raises(InstallRefused, match="not after"):
        await _open_bare(end="2030-01-02")
    _delisted_page("BARE", "2026-11-03", "BBG000000188", capture="e")
    await _open_bare()
    with pytest.raises(InstallRefused, match="overlaps"):
        await _open_bare(start="2024-01-02")


@pytest.mark.parametrize("served", ["2026-11-11", "2026-11-12"])
async def test_only_a_holder_captured_inside_a_closed_span_refuses_it(db, quiet, served):
    _closed_name("CLS", {"composite_figi": "BBG000000044"})
    _delisted_page("CLSN", "2026-11-12", "BBG000000044")
    _active_page("CLSN", "BBG000000077", capture="b", served=served)
    opening = _open_closed("CLS", "CLSN", "2025-08-07", "2026-11-12", "x", "y")
    if served == "2026-11-11":
        with pytest.raises(InstallRefused, match="another holder"):
            await opening
    else:
        await opening


async def test_a_list_dated_on_the_end_is_outside_and_unidentified_ones_are_counted(db, quiet):
    _bare(share_class_figi="BBG000000155")
    _month_end("2022-12-30", "BARE")
    _month_end("2024-01-31", "BARE")
    _month_end("2026-11-03", "BARE", share_class_figi="BBG000000099")
    report = await _open_bare()
    checked = report["evidence"]["span_open"]["month_end"]
    assert (checked["lists_inside"], checked["unidentified"]) == (1, 1)
    assert checked["unidentified_before"]["as_of"] == "2022-12-30"


async def test_a_match_by_cik_alone_needs_the_identity_proof(db, quiet):
    _bare(cik="0000000005")
    _month_end("2024-01-31", "BARE", cik="0000000005")
    with pytest.raises(InstallRefused, match="1 lists matched by CIK alone"):
        await _open_bare(identity_proof="")


async def test_each_identifier_comes_from_the_last_list_that_carries_it(db, quiet):
    _bare(share_class_figi="BBG000000155")
    for day, figi in (("2024-01-31", "BBG000000066"), ("2025-01-31", "BBG000000099")):
        _month_end(day, "BARE", composite_figi=figi, share_class_figi="BBG000000155")
    _month_end("2026-01-30", "BARE", share_class_figi="BBG000000155")
    report = await _open_bare()
    values = await _fetch(
        "SELECT scheme, value FROM security_identifier_current WHERE symbol = 'BARE'"
    )
    assert {r["scheme"]: r["value"] for r in values}["composite_figi"] == "BBG000000099"
    checked = report["evidence"]["span_open"]["month_end"]
    assert checked["composite_changed"] == ["BBG000000066", "BBG000000099"]
    assert checked["record_differs"]["composite_figi"]["month_end"] == "BBG000000099"


async def test_a_cik_key_held_elsewhere_refuses_a_listing_with_a_figi_too(db, quiet):
    _bare(cik="0000000033")
    raw = (await _fetch("SELECT reference_raw_id FROM reference_raw LIMIT 1"))[0][0]
    _exec(
        "INSERT INTO security_identifier (symbol, scheme, value, valid_from, reference_raw_id)"
        f" VALUES ('ZZZ', 'cik_ticker', '0000000033:BARE', '2010-01-04', '{raw}')"
    )
    with pytest.raises(InstallRefused, match="held by ZZZ"):
        await _open_bare()


def _lists_of_old(*shown: str, then: str = "NEW") -> None:
    """OLD under one share class at each of ``shown``, then the security under ``then``."""
    _closed_name("CLS", {"share_class_figi": "BBG000000144"})
    for day in shown:
        _month_end(day, "OLD", share_class_figi="BBG000000144")
    _month_end("2025-12-31", "OTHER")
    _month_end("2026-04-30", then, share_class_figi="BBG000000144")


async def _open_old(start="2026-01-02", end="2026-04-20", start_proof="", end_proof="files"):
    return await _open_closed("CLS", "OLD", start, end, "", start_proof, end_proof)


async def test_month_end_lists_stand_as_the_listing_where_nothing_else_does(db, quiet):
    _lists_of_old("2026-01-30", "2026-02-27")
    with pytest.raises(InstallRefused, match="--end-proof"):
        await _open_old(end_proof="")
    report = await _open_old()
    assert report["evidence"]["span_open"]["listing"] == "month_end_lists"
    assert report["evidence"]["span_open"]["matched_on"] == "share_class_figi"


async def test_month_end_lists_refuse_a_gap_and_a_start_they_do_not_show(db, quiet):
    _lists_of_old("2025-12-31", "2026-01-30")
    _month_end("2026-02-27", "OTHER")
    with pytest.raises(InstallRefused, match="cannot stand"):
        await _open_old()
    with pytest.raises(InstallRefused, match="--start-proof"):
        await _open_old(end="2026-02-20")
    await _open_old(end="2026-02-20", start_proof="day files")


async def test_month_end_lists_refuse_an_end_the_next_list_does_not_show(db, quiet):
    _lists_of_old("2026-01-30", then="OLD")
    with pytest.raises(InstallRefused, match="cannot stand"):
        await _open_old()


async def test_a_retract_counts_only_the_loads_of_spans_before_its_end(db, quiet):
    _bare()
    await _open_bare(start="2023-01-03")
    for day in ("2022-03-01", "2026-11-03"):
        entry = {"ticker": "BARE", "delisted_utc": f"{day}T00:00:00Z"}
        _page("tickers_delisted", {**entry, "composite_figi": "BBG000000188"}, "e")
    await _open_closed("BARE", "BARE", "2021-01-04", "2022-03-01", "x", "y")
    later = await _fetch(
        "SELECT ticker_event_id::text AS id FROM ticker_event_current"
        " WHERE symbol = 'BARE' AND valid_from = '2023-01-03'"
    )
    _cite("BARE", later[0]["id"])
    await _in_txn(
        retract_span_in_transaction, "BARE", "BARE", "wrong", False, valid_from=D("2021-01-04")
    )
