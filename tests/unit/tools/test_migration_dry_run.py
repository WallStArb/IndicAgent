"""tools/migration_dry_run.py: a dry run rolls back for real, and no wrapper dry run is written down.

The wrapper (`BEGIN; <migration with its own COMMIT>; ROLLBACK;`) commits: the inner COMMIT ends the
outer transaction (2026-12-02, migration 647). The last test fails on that shape anywhere in the
repo's docs, scripts, tools and planning, so the procedure cannot be copied again.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools import migration_dry_run as dry  # noqa: E402

ARGS = ([], "5s", "10min")


def _kinds(sql: str) -> list[str]:
    return [s.kind for s in dry.lex(sql).statements]


@pytest.mark.parametrize(
    ("sql", "kinds"),
    [
        ("BEGIN;\nSELECT 1;\nCOMMIT;\n", ["begin", "other", "commit"]),
        ("SELECT 1; COMMIT; START TRANSACTION;", ["other", "commit", "begin"]),
        (
            "END;\nEND WORK;\nCOMMIT AND CHAIN;\nCOMMIT PREPARED 'x';",
            ["commit", "commit", "control", "control"],
        ),
        ("SELECT '-- not a comment; COMMIT;';", ["other"]),
        ("SELECT E'it\\'s; COMMIT;';", ["other"]),
        ("SELECT 'it''s; COMMIT;';", ["other"]),
        ('SELECT 1 AS "a;b";', ["other"]),
        ("DO $$ BEGIN RAISE NOTICE '-- x'; END $$;\nCOMMIT;", ["other", "commit"]),
        ("DO $fn$ BEGIN COMMIT; END $fn$; SELECT '$$';", ["other", "other"]),
        ("-- see src/*\nCOMMIT;\n/* a /* nested */ COMMIT; */ SELECT 1;", ["commit", "other"]),
        ("SELECT a$b$c, x$$b$ FROM t; COMMIT;", ["other", "commit"]),
        ("SELECT 1 AS ×$b$; COMMIT;", ["other", "commit"]),
        ("SELECT 1 -- trailing, no semicolon", ["other"]),
    ],
)
def test_lexer_finds_top_level_statements_only(sql, kinds):
    assert _kinds(sql) == kinds


def test_own_commit_becomes_guard_checks_readbacks_and_rollback():
    sql = "-- note: COMMIT; in a comment\nSET lock_timeout = '30s';\nBEGIN;\nINSERT INTO t VALUES (1);\nCOMMIT;\n"
    assert dry.refusals(sql) == []
    out = dry.rewrite(sql, ["SELECT count(*) FROM t;"], "5s", "10min")
    order = [
        "BEGIN;",
        "SET LOCAL lock_timeout = '5s'",
        "SET LOCAL statement_timeout = '10min'",
        "AS migration_dry_run_xid \\gset",
        "INSERT",
        "SET CONSTRAINTS ALL IMMEDIATE;",
        "SELECT count(*) FROM t;",
        "= :'migration_dry_run_xid'::xid8",
        dry._SPLIT_MARKER,
        "ROLLBACK;",
    ]
    assert [out.index(s) for s in order] == sorted(out.index(s) for s in order)
    assert "COMMIT;\n" not in out.replace("-- note: COMMIT; in a comment", "")
    assert [s.kind for s in dry.lex(out).statements][-1] == "control"


def test_a_file_without_transaction_control_is_wrapped():
    sql = "CREATE TABLE t (x int);\n"
    assert dry.refusals(sql) == []
    out = dry.rewrite(sql, *ARGS)
    assert out.index("BEGIN;") < out.index("CREATE TABLE") < out.index("ROLLBACK;")


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        # review findings 2026-12-03: each of these committed under the first, regex version
        (
            "CREATE TABLE a (x int);\nBEGIN;\nCREATE TABLE b (x int);\nCOMMIT;\n",
            "precede the BEGIN",
        ),
        (
            "BEGIN;\nCREATE TABLE a (x int); COMMIT; BEGIN;\nCREATE TABLE b (x int);\nCOMMIT;\n",
            "one BEGIN",
        ),
        ("CREATE TABLE a (x int); COMMIT;\nSTART TRANSACTION;\nSELECT 1;\n", "statements follow"),
        ("CREATE TABLE a (x int);\nEND;\nCREATE TABLE b (x int);\n", "one BEGIN"),
        (
            "BEGIN;\nDO $$ BEGIN RAISE NOTICE '-- x'; END $$;\nCOMMIT;\nBEGIN;\nDO $$ BEGIN NULL; END $$;\nCOMMIT;\n",
            "one BEGIN",
        ),
        (
            "BEGIN;\nINSERT INTO t VALUES ('$$');\nCOMMIT;\nBEGIN;\nINSERT INTO t VALUES ('$$');\nCOMMIT;\n",
            "one BEGIN",
        ),
        ("BEGIN;\n-- see src/*\nCOMMIT; BEGIN;\n/* */ SELECT 1;\nCOMMIT;\n", "one BEGIN"),
        # statements that cannot roll back or commit by themselves
        ("BEGIN;\nSELECT 1;\nCOMMIT;\nSELECT 2;\n", "statements follow"),
        ("BEGIN;\nSELECT 1;\n", "one BEGIN"),
        ("BEGIN;\nSAVEPOINT a;\nCOMMIT;\n", "SAVEPOINT"),
        ("SELECT 1;\nROLLBACK;\n", "ROLLBACK"),
        ("BEGIN;\nSELECT 1;\nCOMMIT AND CHAIN;\nSELECT 2;\nCOMMIT;\n", "ROLLBACK, ABORT"),
        ("BEGIN;\nCOMMIT;\nVACUUM t;\n", "VACUUM"),
        ("CREATE INDEX CONCURRENTLY i ON t (x);\n", "CONCURRENTLY"),
        ("CALL refresh_continuous_aggregate('c', NULL, NULL);\n", "CALL"),
        ("ALTER SYSTEM SET work_mem = '1GB';\n", "ALTER SYSTEM"),
        ("SELECT dblink_exec('x', 'CREATE TABLE a ()');\n", "dblink"),
        ("BEGIN;\n\\i other.sql\nCOMMIT;\n", "meta-command"),
        ("SELECT 'unterminated;\n", "cannot be lexed"),
        # second review 2026-12-03: psql and the lexer would split these differently
        (
            "BEGIN;\nCREATE TABLE a(x int);\nSELECT 1 AS x$$b$; COMMIT; SELECT length($q$ y$b$;\n"
            "COMMIT;\n-- $q$)\n;\n",
            "follow the COMMIT",
        ),
        (
            "SET standard_conforming_strings = off;\nBEGIN;\nSELECT 'p\\' AS c, ' ; COMMIT; "
            "SELECT length($q$ ' AS d;\nCOMMIT;\n",
            "string-lexing settings",
        ),
        ("SELECT $1;\n", "opens no dollar quote"),
        ("BEGIN;\n--\rCOMMIT;\nSELECT 1;\nCOMMIT;\n", "carriage return"),
        ("SELECT :'migration_dry_run_nonce';\n", "psql variables"),
        (
            "BEGIN;\nCREATE TABLE a(x int);\nSELECT 1 AS \u00d7$b$; COMMIT; SELECT length($q$ \u00d7$b$;\n"
            "COMMIT;\n-- $q$)\n;\n",
            "follow the COMMIT",
        ),
        ("COPY (SELECT 1) TO PROGRAM 'true';\n", "COPY PROGRAM"),
    ],
)
def test_files_that_cannot_roll_back_whole_are_refused(sql, reason):
    assert any(reason in r for r in dry.refusals(sql)), dry.refusals(sql)


def test_a_forbidden_word_inside_a_string_literal_does_not_refuse():
    assert dry.refusals("INSERT INTO d VALUES ('run VACUUM after; CONCURRENTLY');\n") == []


@pytest.mark.parametrize(
    "query", ["SELECT 1; COMMIT", "DELETE FROM t", "\\! rm x", "SELECT dblink('x', 'y')"]
)
def test_readbacks_that_could_commit_or_write_are_refused(query):
    assert dry.readback_refusals(query)


def test_a_plain_readback_is_accepted():
    assert dry.readback_refusals("WITH x AS (SELECT 1) SELECT count(*) FROM x;") == []


def test_every_accepted_migration_rewrites_to_one_transaction_ending_in_rollback():
    accepted = 0
    for path in sorted((ROOT / "production/migrations").glob("*.sql")):
        sql = path.read_text()
        if dry.refusals(sql):
            continue
        accepted += 1
        kinds = _kinds(dry.rewrite(sql, *ARGS))
        assert kinds.count("begin") == 1 and "commit" not in kinds, path.name
        assert kinds.count("control") == 1 and kinds[-1] == "control", path.name
        assert set(kinds[: kinds.index("begin")]) <= {"set"}, path.name
    assert accepted > 300


def test_main_refuses_with_exit_2_before_touching_the_database(tmp_path, monkeypatch):
    path = tmp_path / "m.sql"
    path.write_text("VACUUM t;\n")
    monkeypatch.setattr(dry, "_psql", lambda text, nonce: pytest.fail("psql must not run"))
    assert dry.main([str(path)]) == 2
    path.write_text("SELECT 1;\n")
    assert dry.main([str(path), "--readback", "SELECT 1; COMMIT"]) == 2
    assert dry.main([str(tmp_path / "missing.sql")]) == 2


NONCE = "0123abcd0123abcd"
_PROOF = f"MIGRATION_DRY_RUN_SAME {NONCE} 7781\nMIGRATION_DRY_RUN_ROLLED_BACK {NONCE}\n"


@pytest.mark.parametrize(
    ("stdout", "stderr", "code", "expected"),
    [
        ("ROLLBACK\n", _PROOF, 0, 0),
        # no proof the tail ran: psql read a quote differently and swallowed it (review 2026-12-03)
        ("ROLLBACK\n", "", 0, 1),
        ("", _PROOF.replace("7781", ":migration_dry_run_xid"), 0, 1),
        ("", _PROOF.splitlines()[0] + "\n", 0, 1),
        # forged proof: query output on stdout, or another run's nonce, proves nothing
        (_PROOF, "", 0, 1),
        ("", _PROOF.replace(NONCE, "ffffffffffffffff"), 0, 1),
        ("", "psql:/tmp/x.sql:3: NOTICE:  " + _PROOF, 0, 1),
        ("", "ERROR:  division by zero\n", 3, 1),
        ("", "psql: error: connection refused\n", 2, 1),
        ("", "WARNING:  there is no transaction in progress\n" + _PROOF, 0, 1),
        ("", f"{dry._SPLIT_MARKER}\n" + _PROOF, 0, 1),
    ],
)
def test_main_exit_codes(tmp_path, monkeypatch, stdout, stderr, code, expected):
    path = tmp_path / "m.sql"
    path.write_text("BEGIN;\nSELECT 1;\nCOMMIT;\n")
    monkeypatch.setattr(dry.secrets, "token_hex", lambda n: NONCE)
    monkeypatch.setattr(
        dry, "_psql", lambda text, nonce: subprocess.CompletedProcess([], code, stdout, stderr)
    )
    assert dry.main([str(path)]) == expected


_MIGRATION = re.compile(r"migrations/\d+\w*\.sql")
_WRAPPER = re.compile(r"\bROLLBACK\b|\\i(?:r|nclude(?:_relative)?)?\s+\S*migrations/")
_SCANNED = ("docs", "scripts", "tools", ".planning", "production")
_ARCHIVE = (".planning/milestones/", "docs/plans/archive/")


def test_no_wrapper_dry_run_of_a_migration_is_written_down():
    """A line naming a migration together with an upper-case ROLLBACK, or a psql include of one, is
    the wrapper shape that committed 647. Use tools/migration_dry_run.py instead. (A multi-line
    shell wrapper is not caught here; the runtime guard in the tool is the backstop.)"""
    listed = subprocess.run(
        ["git", "-C", str(ROOT), "grep", "-nIE", r"migrations/[0-9]+\w*\.sql", "--", *_SCANNED],
        capture_output=True,
        text=True,
    )
    assert listed.returncode in (0, 1), listed.stderr
    hits = [
        line
        for line in listed.stdout.splitlines()
        if not line.startswith(_ARCHIVE)
        and _MIGRATION.search(line)
        and _WRAPPER.search(line)
        and "migration_dry_run" not in line
    ]
    assert hits == [], "wrapper dry runs commit; use tools/migration_dry_run.py:\n" + "\n".join(
        hits
    )
