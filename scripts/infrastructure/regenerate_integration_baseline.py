#!/usr/bin/env python3
"""Regenerate the integration-test baseline from production (todo 591).

tests/integration/baseline.py builds the integration template database from a pinned schema-only dump plus seed
data, then replays every migration numbered above _BASELINE_MIGRATION_CUTOFF. This writes the seven
fixture files for one date in one command, so the baseline can be bumped whenever the replay
drifts:

- schema_baseline_<date>.sql: `pg_dump --schema-only` of the database;
- schema_baseline_<date>_hypertables.sql: the chunk and compressed-storage stub cleanup (the
  schema-only restore leaves both as plain tables), then create_hypertable and the compression
  attributes for every public hypertable, read from the TimescaleDB catalog (no policies);
- seed_{classification,config,controlled_vocabulary,instruments,tag_vocabulary}_<date>.sql: data
  dumps of the tables pre-cutoff migrations seed as data, which a schema-only dump leaves empty.
  The classification seed (scheme, nodes, current assignments; todo 655) holds the migration 365,
  370 and 372 results, and its assignments reference the instruments seed, so dump the two on the
  same date.

After running it, point baseline.py at the new date and set the cutoff (and its not-in-baseline
set) by hand: which migrations are applied is an operator fact, not something this reads.

The instruments seed holds only the instruments classification rows point at (_SEED_FILTERED), not the live table.

Usage: .venv/bin/python scripts/infrastructure/regenerate_integration_baseline.py [--date YYYY-MM-DD]
       [--only SEED]   (rewrite one seed file, e.g. classification; the schema files are untouched)
"""

from __future__ import annotations

import argparse
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES = _ROOT / "tests" / "integration" / "fixtures"
_DB = "indicagent"
_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"

_SEEDS: dict[str, tuple[str, ...]] = {
    "classification": (
        "public.classification_scheme",
        "public.classification_node",
        "public.instrument_classification",
    ),
    "config": ("public.config_schema", "public.config_guarded_key", "public.config_state"),
    "controlled_vocabulary": (
        "public.controlled_vocabulary",
        "public.vocabulary_group",
        "public.vocabulary_group_member",
    ),
    "instruments": ("public.instruments",),  # written by query, see _SEED_FILTERED
    "tag_vocabulary": ("public.tag_vocabulary",),
}

# classification_node references itself (parent_code), so a data-only dump can emit a child before
# its parent; --disable-triggers (the restore runs as superuser) lifts the FK check for that seed
# and also skips the 367/368 point-in-time guards, so the dumped history loads as it is.
# config: the migration 632 guard checks history and bounds at commit; the dump is a consistent
# snapshot (history appended, see _SEED_HYPERTABLE_ROWS), so the restore loads it as it is.
_SEED_DUMP_ARGS: dict[str, tuple[str, ...]] = {
    "classification": ("--disable-triggers",),
    "config": ("--disable-triggers",),
}

# Hypertable rows a seed needs. pg_dump -t on a hypertable dumps only its empty parent (the rows
# live in chunks), so these rows are read with a query and appended as INSERTs. config_history:
# the migration 632 guard requires each config_state row's history row.
_SEED_HYPERTABLE_ROWS: dict[str, tuple[str, ...]] = {"config": ("public.config_history",)}

# Seeds written by query with a row filter instead of pg_dump (2026-12-20, todo 816): the live instruments table
# holds 35,379 rows (a 21 MB seed that stays in git history forever and regenerates with every refresh), and the
# integration tests need only the instruments a kept seed table points at. Rule: every instrument whose symbol an
# instrument_classification row references (the only kept table with a foreign key to instruments). A test that needs
# more instruments builds its own rows. A new kept table with an instruments foreign key adds its symbols here.
_SEED_FILTERED: dict[str, tuple[str, str, str]] = {
    "instruments": (
        "public.instruments",
        "symbol IN (SELECT symbol FROM public.instrument_classification)",
        "symbol",
    ),
}

_STUB_CLEANUP = """\
-- Chunk stubs: the schema-only dump restores _timescaledb_internal chunk tables as plain
-- inheritance children of public hypertables, which makes create_hypertable refuse ("already
-- partitioned"). Drop every inheritance child of a public table first (empty after a
-- schema-only restore), then re-register each hypertable with production's chunk interval
-- and compression attributes. Policies are intentionally not re-added.
DO $$ DECLARE r record; BEGIN
  FOR r IN SELECT c.oid::regclass::text AS child
           FROM pg_inherits i
           JOIN pg_class c ON c.oid = i.inhrelid
           JOIN pg_class p ON p.oid = i.inhparent
           WHERE p.relnamespace = 'public'::regnamespace
  LOOP EXECUTE format('DROP TABLE IF EXISTS %s', r.child); END LOOP;
END $$;

-- Compressed-hypertable storage stubs: the dump also restores every
-- _timescaledb_internal._compressed_hypertable_N as an empty heap table, which collides with
-- the N that SET (timescaledb.compress) picks. Drop them first.
DO $$ DECLARE r record; BEGIN
  FOR r IN SELECT c.oid::regclass::text AS tbl
           FROM pg_class c
           WHERE c.relnamespace = '_timescaledb_internal'::regnamespace
             AND c.relname LIKE '\\_compressed\\_hypertable\\_%'
  LOOP EXECUTE format('DROP TABLE IF EXISTS %s', r.tbl); END LOOP;
END $$;
"""

_DIMENSIONS_SQL = """
SELECT h.table_name, d.column_name, d.interval_length
FROM _timescaledb_catalog.hypertable h
JOIN _timescaledb_catalog.dimension d ON d.hypertable_id = h.id
WHERE h.schema_name = 'public' AND d.interval_length IS NOT NULL
  AND h.compression_state <> 2
ORDER BY h.table_name
"""

_COMPRESSION_SQL = """
SELECT c.relname, s.segmentby, s.orderby, s.orderby_desc
FROM _timescaledb_catalog.compression_settings s
JOIN pg_class c ON c.oid = s.relid
WHERE c.relnamespace = 'public'::regnamespace
ORDER BY c.relname
"""


_DATABASE_SETTINGS_SQL = """
SELECT unnest(s.setconfig) FROM pg_db_role_setting s
JOIN pg_database d ON d.oid = s.setdatabase
WHERE d.datname = current_database() AND s.setrole = 0
ORDER BY 1
"""


def database_settings_sql(conn: psycopg.Connection) -> str:
    """The database-level settings (migration 621: TimeZone=UTC, session timeouts); a schema-only dump omits them."""
    lines = [
        "-- Database-level settings (pg_db_role_setting); a schema-only dump does not carry them."
    ]
    for (item,) in conn.execute(_DATABASE_SETTINGS_SQL).fetchall():
        name, _, value = item.partition("=")
        quoted = value.replace("'", "''")
        lines.append(
            f"DO $$ BEGIN EXECUTE format('ALTER DATABASE %I SET {name} = %L', "
            f"current_database(), '{quoted}'); END $$;"
        )
    return "\n".join(lines) + "\n"


def _pg_dump(args: list[str], out: Path) -> None:
    env = {**os.environ, "PGPASSWORD": "postgres"}
    with out.open("w") as handle:
        subprocess.run(
            ["pg_dump", "-U", "postgres", "-h", "localhost", *args, _DB],
            env=env,
            stdout=handle,
            check=True,
        )


def hypertable_rows_sql(
    conn: psycopg.Connection, table: str, where: str | None = None, order: str = "1, 2, 3"
) -> str:
    """Every row of a table (a hypertable, or a filtered seed) as INSERT statements, in a stable order."""
    with conn.cursor() as cur:
        query = sql.SQL("SELECT * FROM {}").format(sql.Identifier(*table.split(".")))
        if where:
            query += sql.SQL(" WHERE ") + sql.SQL(where)
        cur.execute(query + sql.SQL(" ORDER BY ") + sql.SQL(order))
        columns = sql.SQL(", ").join(sql.Identifier(d.name) for d in cur.description)
        target = sql.Identifier(*table.split("."))
        lines = [
            sql.SQL("INSERT INTO {} ({}) VALUES ({});")
            .format(
                target,
                columns,
                sql.SQL(", ").join(
                    sql.Literal(Jsonb(v) if isinstance(v, dict | list) else v) for v in row
                ),
            )
            .as_string(conn)
            for row in cur.fetchall()
        ]
    return "\n".join([f"-- {table}: {len(lines)} rows (read by query)", *lines]) + "\n"


def hypertables_sql(conn: psycopg.Connection) -> str:
    lines = [_STUB_CLEANUP, database_settings_sql(conn)]
    for table, column, interval in conn.execute(_DIMENSIONS_SQL).fetchall():
        lines.append(
            f"SELECT create_hypertable('public.{table}'::regclass, '{column}'::name, "
            f"chunk_time_interval => {interval});"
        )
    lines.append("")
    for table, segmentby, orderby, orderby_desc in conn.execute(_COMPRESSION_SQL).fetchall():
        options = ["timescaledb.compress"]
        if segmentby:
            options.append(f"timescaledb.compress_segmentby = '{','.join(segmentby)}'")
        if orderby:
            terms = [
                f"{name} DESC" if desc else name
                for name, desc in zip(orderby, orderby_desc or [False] * len(orderby), strict=True)
            ]
            options.append(f"timescaledb.compress_orderby = '{','.join(terms)}'")
        lines.append(f"ALTER TABLE public.{table} SET ({', '.join(options)});")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--date", default=datetime.now(UTC).date().isoformat())
    parser.add_argument("--only", choices=sorted(_SEEDS), help="write this seed file alone")
    args = parser.parse_args()
    date = args.date

    seeds = {args.only: _SEEDS[args.only]} if args.only else _SEEDS
    if not args.only:
        _pg_dump(["--schema-only"], _FIXTURES / f"schema_baseline_{date}.sql")
    for name, tables in seeds.items():
        out = _FIXTURES / f"seed_{name}_{date}.sql"
        if name in _SEED_FILTERED:
            table, where, order = _SEED_FILTERED[name]
            with psycopg.connect(_DSN) as conn:
                out.write_text(hypertable_rows_sql(conn, table, where, order))
            continue
        table_args = [arg for table in tables for arg in ("-t", table)]
        _pg_dump(["--data-only", "--inserts", *_SEED_DUMP_ARGS.get(name, ()), *table_args], out)
        if name in _SEED_HYPERTABLE_ROWS:
            with psycopg.connect(_DSN) as conn, out.open("a") as handle:
                # Migration 689's trigger judges these appended INSERTs (legacy rows were written by
                # sessions); the 633 bypass setting lifts it for this restore transaction.
                handle.write("SET indicagent.config_history_rewrite = 'baseline';\n")
                # pg_dump's data header empties search_path; the 633 and 689 trigger functions name
                # their tables unqualified (found by replaying a regenerated baseline, 2026-12-19).
                handle.write("SET search_path = public;\n")
                for table in _SEED_HYPERTABLE_ROWS[name]:
                    handle.write(hypertable_rows_sql(conn, table))
    if args.only:
        print(f"wrote seed_{args.only}_{date}.sql under {_FIXTURES}")
        return
    with psycopg.connect(_DSN) as conn:
        (_FIXTURES / f"schema_baseline_{date}_hypertables.sql").write_text(hypertables_sql(conn))
    print(f"wrote {2 + len(_SEEDS)} fixture files for {date} under {_FIXTURES}")


if __name__ == "__main__":
    main()
