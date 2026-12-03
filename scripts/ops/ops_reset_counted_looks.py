"""Reset the counted looks: archive, prove the archive, then delete (owner ruling 2026-12-03).

The owner ruled to delete the counted rows and start the research ledger fresh on the rebuilt
corpus; the lead's rulings fix the scope (ledger entry written by the lead before `--apply`):

    research_run_series, research_run   the S6 ledger rows (24 and 16 on 2026-12-03)
    feature_ic_scores                   the abandoned run 903dd334's measure output, a rebuildable cache

Kept: the concept layer and its writers, the corpus run control tables, `alpha.validation.oos_start`
and `alpha.validation.forward_span_guard.tables` (both asserted unchanged), the frozen verdict
artifacts `repro_frozen` reads, the null-battery records, the forward-span look log.

Modes, each a strict superset of the one before:

    (default, --check)   read only: counts, fingerprints, the plan; no file, no scratch database
    --archive-only       step 1 and 2: archive to <archive-root>/<label>/, restore it into a
                         scratch database, compare counts and md5 fingerprints, drop the scratch
    --apply              step 1 to 3: the above, then delete in ONE transaction with the guard
                         triggers disabled and re-enabled inside it (migration 544's mechanism),
                         then print the counts before and after

Step 1 archive: `pg_dump -Fc` and `--inserts` of the plain tables (research_run, research_run_series),
`COPY ... CSV` of feature_ic_scores (a hypertable: never pg_dump a hypertable), and `manifest.json`
with the counts, the fingerprints and the file sha256. Step 2 restores the dump (pre-data and data
sections: no trigger, no FK to a parent that is absent) and the CSV (typed from the source catalog)
into a scratch database and compares every table's count and md5 over its rows' text, ordered by
that text. Step 3 takes the ledger advisory lock (the S6 writer's), locks the three tables, refuses
unless the live counts and fingerprints equal the manifest and no run is `started`, deletes, asserts
the five triggers are enabled again, the tables empty and the two pinned APR keys byte-identical
(value, version, updated_at, and their history row counts), and only then commits. Any failed
assertion rolls everything back. Idempotent: with the three tables empty it reports nothing to do
and exits 0.

The writer rule (`tests/unit/research/test_ledger_sole_writer.py`) lists this file as the one-time
exception, as it lists migration 544; this is never a code path of a service.

Exit codes: 0 done (or the check passed), 1 refused or a verification failed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root))

import psycopg  # noqa: E402
import structlog  # noqa: E402
from psycopg import sql  # noqa: E402
from psycopg.conninfo import conninfo_to_dict  # noqa: E402

from scripts.ops._common import file_sha256  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.service_utils import setup_service_logging  # noqa: E402

log = structlog.get_logger("ops_reset_counted_looks")

_LOG_FILE = "logs/ops_reset_counted_looks.log"
DEFAULT_LABEL = "reset-2026-12-03"
DEFAULT_ARCHIVE_ROOT = project_root / "logs" / "archive"
_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")

# The fixed ledger advisory-lock key of src/intelligence/research/ledger.py (LEDGER_LOCK_KEY): the
# S6 writer takes it first, so holding it keeps a run from being recorded mid-delete. Repeated here
# so this one-time tool imports no research code.
LEDGER_LOCK_KEY = 183366

# Plain tables dumped with pg_dump; deleted children first (research_run_series references research_run).
PLAIN_TABLES = ("research_run_series", "research_run")
HYPERTABLE = "feature_ic_scores"
ALL_TABLES = (*PLAIN_TABLES, HYPERTABLE)

# Literal statements, in delete order, so the sole-writer test sees this file as a ledger writer
# (and its one-time allow-list entry stays honest) instead of a table name built at run time.
DELETE_SQL = {
    "research_run_series": "DELETE FROM research_run_series",
    "research_run": "DELETE FROM research_run",
    "feature_ic_scores": "DELETE FROM feature_ic_scores",
}

# Migration 544's three: the insert/update guard and the no-delete row trigger of research_run, and
# the series guard. The two no_truncate triggers are never touched (DELETE does not fire them).
DISABLED_TRIGGERS = (
    ("research_run", "trg_research_run_guard"),
    ("research_run", "trg_research_run_no_delete"),
    ("research_run_series", "trg_research_run_series_guard"),
)
ALL_TRIGGERS = (
    *DISABLED_TRIGGERS,
    ("research_run", "trg_research_run_no_truncate"),
    ("research_run_series", "trg_research_run_series_no_truncate"),
)

PINNED_KEYS = (
    "alpha.validation.oos_start",
    "alpha.validation.forward_span_guard.tables",
)

_DUMP_FILE = "research_run_and_series.dump"
_INSERTS_FILE = "research_run_and_series.sql"
_CSV_FILE = f"{HYPERTABLE}.csv"
_LOCK_TIMEOUT_SQL = "SET LOCAL lock_timeout = '60s'"


@dataclass(frozen=True)
class Fingerprint:
    """A table's row count and md5 over its rows' text, ordered by that text."""

    rows: int
    md5: str


@dataclass
class Plan:
    """What `judge` decides: nothing to do, refuse with reasons, or proceed."""

    action: str  # "nothing" | "refuse" | "proceed"
    reasons: list[str] = field(default_factory=list)


def judge(live: dict[str, Fingerprint], started_runs: int, manifest: dict[str, Any] | None) -> Plan:
    """Decide from live state and an existing archive manifest (pure).

    Empty tables are idempotent success. A started run is a live writer: refuse. An existing
    manifest must describe exactly the live rows, or the archive is of another state: refuse.
    """
    if all(fingerprint.rows == 0 for fingerprint in live.values()):
        return Plan("nothing")
    reasons: list[str] = []
    if started_runs:
        reasons.append(f"{started_runs} research_run row(s) are 'started': a run is live")
    if manifest is not None:
        archived = manifest.get("fingerprints", {})
        for table in ALL_TABLES:
            want = archived.get(table)
            got = live[table]
            if want is None or (want["rows"], want["md5"]) != (got.rows, got.md5):
                reasons.append(
                    f"{table}: live rows ({got.rows}, {got.md5[:8]}) differ from the archive "
                    f"manifest ({want and want['rows']}, {want and want['md5'][:8]}); "
                    "archive again under a new --label"
                )
    return Plan("refuse", reasons) if reasons else Plan("proceed")


def libpq_env(dsn: str, dbname: str | None = None) -> dict[str, str]:
    """The PG* environment for pg_dump and pg_restore (never the password on a command line)."""
    params = conninfo_to_dict(dsn)
    env = dict(os.environ)
    for key, name in (
        ("host", "PGHOST"),
        ("port", "PGPORT"),
        ("user", "PGUSER"),
        ("password", "PGPASSWORD"),
        ("dbname", "PGDATABASE"),
    ):
        if params.get(key) is not None:
            env[name] = str(params[key])
    if dbname is not None:
        env["PGDATABASE"] = dbname
    return env


def fingerprint_sql(table: str) -> sql.Composed:
    """Count and md5 of the table's rows as text, ordered by that text (stable across databases)."""
    return sql.SQL(
        "SELECT count(*), coalesce(md5(string_agg(t::text, E'\\n' ORDER BY t::text)), md5('')) "
        "FROM {} AS t"
    ).format(sql.Identifier(table))


def fingerprints(conn: psycopg.Connection[Any]) -> dict[str, Fingerprint]:
    out: dict[str, Fingerprint] = {}
    with conn.cursor() as cur:
        cur.execute("SET TimeZone = 'UTC'")
        for table in ALL_TABLES:
            cur.execute(fingerprint_sql(table))
            row = cur.fetchone()
            assert row is not None
            out[table] = Fingerprint(int(row[0]), str(row[1]))
    return out


def create_table_ddl(conn: psycopg.Connection[Any], table: str) -> str:
    """CREATE TABLE text from the source catalog (columns and builtin types only, for the scratch)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute "
            "WHERE attrelid = %s::regclass AND attnum > 0 AND NOT attisdropped ORDER BY attnum",
            (table,),
        )
        columns = cur.fetchall()
    body = ", ".join(f"{sql.Identifier(name).as_string()} {kind}" for name, kind in columns)
    return f"CREATE TABLE {table} ({body})"


def pinned_snapshot(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """The two write-once validation keys: the md5 of each state row (the value is never read here) and their history row counts."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT c.config_key, md5(c::text), c.version, c.updated_at FROM config_state c "
            "WHERE c.config_key = ANY(%s) ORDER BY c.config_key",
            (list(PINNED_KEYS),),
        )
        state = [list(map(str, row)) for row in cur.fetchall()]
        cur.execute(
            "SELECT config_key, count(*) FROM config_history WHERE config_key = ANY(%s) "
            "GROUP BY 1 ORDER BY 1",
            (list(PINNED_KEYS),),
        )
        history = [list(map(str, row)) for row in cur.fetchall()]
    return {"state": state, "history": history}


def started_run_count(conn: psycopg.Connection[Any]) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM research_run WHERE status = 'started'")
        row = cur.fetchone()
        assert row is not None
        return int(row[0])


def _run(cmd: list[str], env: dict[str, str]) -> None:
    subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)  # noqa: S603


def archive(
    dsn: str, conn: psycopg.Connection[Any], out_dir: Path, live: dict[str, Fingerprint]
) -> dict[str, Any]:
    """Step 1: write the three files and the manifest. Refuses an existing directory."""
    out_dir.mkdir(parents=True, exist_ok=False)
    env = libpq_env(dsn)
    tables = [arg for table in PLAIN_TABLES for arg in ("-t", table)]
    _run(["pg_dump", "-Fc", *tables, "-f", str(out_dir / _DUMP_FILE)], env)
    _run(["pg_dump", "--inserts", *tables, "-f", str(out_dir / _INSERTS_FILE)], env)
    with (
        conn.cursor() as cur,
        (out_dir / _CSV_FILE).open("wb") as handle,
        cur.copy(
            sql.SQL(
                "COPY (SELECT * FROM {} ORDER BY 1) TO STDOUT WITH (FORMAT csv, HEADER)"
            ).format(sql.Identifier(HYPERTABLE))
        ) as copy,
    ):
        for block in copy:
            handle.write(bytes(block))
    manifest = {
        "label": out_dir.name,
        "created_at": datetime.now(UTC).isoformat(),
        "server_version": conn.info.server_version,
        "fingerprints": {t: {"rows": f.rows, "md5": f.md5} for t, f in live.items()},
        "files": {
            name: file_sha256(out_dir / name) for name in (_DUMP_FILE, _INSERTS_FILE, _CSV_FILE)
        },
        "verified": False,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def verify_restore(dsn: str, out_dir: Path, source: psycopg.Connection[Any]) -> list[str]:
    """Step 2: restore into a scratch database, compare every table; drop the scratch always."""
    manifest = json.loads((out_dir / "manifest.json").read_text())
    scratch = f"indicagent_{out_dir.name.replace('-', '_')}_scratch"
    base = conninfo_to_dict(dsn)
    admin = psycopg.connect(**{**base, "dbname": "postgres"}, autocommit=True)
    problems: list[str] = []
    try:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(scratch)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(scratch)))
        env = libpq_env(dsn, scratch)
        _run(
            [
                "pg_restore",
                "--no-owner",
                "--section=pre-data",
                "--section=data",
                "-d",
                scratch,
                str(out_dir / _DUMP_FILE),
            ],
            env,
        )
        ddl = create_table_ddl(source, HYPERTABLE)
        with psycopg.connect(**{**base, "dbname": scratch}, autocommit=True) as target:
            target.execute(ddl)
            with (
                target.cursor() as cur,
                cur.copy(
                    sql.SQL("COPY {} FROM STDIN WITH (FORMAT csv, HEADER)").format(
                        sql.Identifier(HYPERTABLE)
                    )
                ) as copy,
                (out_dir / _CSV_FILE).open("rb") as handle,
            ):
                while block := handle.read(1 << 20):
                    copy.write(block)
            restored = fingerprints(target)
        for table, want in manifest["fingerprints"].items():
            got = restored[table]
            if (got.rows, got.md5) != (want["rows"], want["md5"]):
                problems.append(f"{table}: restored ({got.rows}, {got.md5}) != archived {want}")
        for name, digest in manifest["files"].items():
            if file_sha256(out_dir / name) != digest:
                problems.append(f"{name}: sha256 changed since the archive")
    finally:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(scratch)))
        admin.close()
    if not problems:
        manifest["verified"] = True
        (out_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        )
    return problems


def check_archive_files(manifest: dict[str, Any], out_dir: Path) -> list[str]:
    """Problems with the archive files since step 2: a file missing or its sha256 changed."""
    problems: list[str] = []
    files = manifest.get("files", {})
    for name in (_DUMP_FILE, _INSERTS_FILE, _CSV_FILE):
        path = out_dir / name
        if name not in files:
            problems.append(f"{name}: not in the manifest")
        elif not path.is_file():
            problems.append(f"{name}: missing from {out_dir}")
        elif file_sha256(path) != files[name]:
            problems.append(f"{name}: sha256 differs from the manifest")
    return problems


def delete_counted_looks(
    conn: psycopg.Connection[Any], manifest: dict[str, Any], out_dir: Path
) -> dict[str, int]:
    """Step 3: one transaction. Returns the row counts deleted per table; raises on any mismatch.

    The archive files are rechecked first: an apply days after step 2 must not delete against a
    dump or CSV that has since gone or changed.
    """
    if problems := check_archive_files(manifest, out_dir):
        raise RuntimeError("archive files no longer match the manifest: " + "; ".join(problems))
    deleted: dict[str, int] = {}
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(_LOCK_TIMEOUT_SQL)
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (LEDGER_LOCK_KEY,))
        for table in ALL_TABLES:
            cur.execute(
                sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(sql.Identifier(table))
            )
        live = fingerprints(conn)
        plan = judge(live, started_run_count(conn), manifest)
        if plan.action != "proceed":
            raise RuntimeError(f"refused inside the transaction: {plan.action} {plan.reasons}")
        if not manifest.get("verified"):
            raise RuntimeError("the archive manifest is not verified (step 2 did not pass)")
        pinned_before = pinned_snapshot(conn)
        for table, trigger in DISABLED_TRIGGERS:
            cur.execute(
                sql.SQL("ALTER TABLE {} DISABLE TRIGGER {}").format(
                    sql.Identifier(table), sql.Identifier(trigger)
                )
            )
        for table in ALL_TABLES:
            cur.execute(DELETE_SQL[table])
            deleted[table] = cur.rowcount
        for table, trigger in DISABLED_TRIGGERS:
            cur.execute(
                sql.SQL("ALTER TABLE {} ENABLE TRIGGER {}").format(
                    sql.Identifier(table), sql.Identifier(trigger)
                )
            )
        cur.execute(
            "SELECT t.tgname, t.tgenabled FROM pg_trigger t "
            "WHERE t.tgname = ANY(%s) AND t.tgrelid = ANY(%s::regclass[])",
            ([name for _, name in ALL_TRIGGERS], list(PLAIN_TABLES)),
        )
        states = dict(cur.fetchall())
        wrong = {name: states.get(name) for _, name in ALL_TRIGGERS if states.get(name) != "O"}
        if wrong:
            raise RuntimeError(f"triggers not enabled after the delete: {wrong}")
        after = fingerprints(conn)
        if any(fingerprint.rows for fingerprint in after.values()):
            raise RuntimeError(f"tables not empty after the delete: {after}")
        if pinned_snapshot(conn) != pinned_before:
            raise RuntimeError("a pinned alpha.validation key changed during the reset")
    return deleted


def _print_counts(title: str, live: dict[str, Fingerprint]) -> None:
    print(title)
    for table in ALL_TABLES:
        print(f"  {table:22} {live[table].rows:>8} rows  md5 {live[table].md5}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    parser.add_argument("--label", default=DEFAULT_LABEL)
    parser.add_argument("--archive-root", type=Path, default=DEFAULT_ARCHIVE_ROOT)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--archive-only", action="store_true", help="steps 1 and 2 only")
    group.add_argument("--apply", action="store_true", help="steps 1 to 3: delete after proof")
    args = parser.parse_args(argv)
    setup_service_logging(_LOG_FILE)
    dsn = Settings().database_url
    if not _LABEL_RE.match(args.label):
        parser.error(f"--label must match {_LABEL_RE.pattern}")
    out_dir = args.archive_root / args.label
    with psycopg.connect(dsn, autocommit=True) as conn:
        live = fingerprints(conn)
        manifest_path = out_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
        plan = judge(live, started_run_count(conn), manifest)
        _print_counts("before:", live)
        print(f"plan: {plan.action} {'; '.join(plan.reasons)}")
        if plan.action == "nothing":
            return 0
        if plan.action == "refuse":
            return 1
        if not (args.archive_only or args.apply):
            print("check only: no file written; --archive-only or --apply to continue")
            return 0
        if manifest is None:
            manifest = archive(dsn, conn, out_dir, live)
        if not manifest.get("verified"):
            problems = verify_restore(dsn, out_dir, conn)
            if problems:
                print("restore verification FAILED:\n  " + "\n  ".join(problems))
                return 1
            manifest = json.loads(manifest_path.read_text())
        print(f"archive {out_dir} verified")
        if not args.apply:
            return 0
    with psycopg.connect(dsn) as conn:
        deleted = delete_counted_looks(conn, manifest, out_dir)
    with psycopg.connect(dsn, autocommit=True) as conn:
        _print_counts("after:", fingerprints(conn))
    print(f"deleted: {deleted}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
