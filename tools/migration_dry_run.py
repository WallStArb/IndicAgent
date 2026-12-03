"""Dry-run a migration so that it really rolls back (retro 2026-12-03 (c)).

A migration that carries its own `BEGIN; ... COMMIT;` commits even when it is wrapped in an outer
`BEGIN` and `ROLLBACK`: its COMMIT ends the outer transaction and the rest runs in autocommit
(2026-12-02, and migration 647 on 2026-12-03). This tool rewrites a copy instead: the file's own
COMMIT becomes `SET CONSTRAINTS ALL IMMEDIATE` (deferred checks are judged, not skipped), the
read-back queries and ROLLBACK; a file with no transaction control of its own is wrapped in BEGIN
and the same tail. `SET LOCAL lock_timeout` and `statement_timeout` follow the BEGIN, so a dry run
never queues behind, or blocks, a live writer for long (a later SET in the file still wins).

    .venv/bin/python tools/migration_dry_run.py production/migrations/650_x.sql \
        [--readback "SELECT count(*) FROM t"] ... [--lock-timeout 5s] [--statement-timeout 10min]
    .venv/bin/python tools/migration_dry_run.py <file> --print     # show the rewritten SQL only

The file is lexed (quotes, E'' escapes, dollar quotes, nested comments) and split into top-level
statements. It is refused, before the database is touched, unless it is either free of transaction
control or exactly: any number of plain SETs, one BEGIN (or START TRANSACTION), then statements with
no transaction control, then one final COMMIT (or END). It is also refused for statements that
cannot be rolled back or commit by themselves (VACUUM, CONCURRENTLY, CALL, ALTER SYSTEM, CREATE or
DROP DATABASE, dblink) and for psql meta-commands. A read-back must be one SELECT, WITH, TABLE,
VALUES or SHOW statement.

Independently of the lexer, the run compares `pg_current_xact_id()` just after the BEGIN with the
one just before the ROLLBACK, and exit 0 requires psql to print both proof lines to stderr with a
nonce drawn per run and passed only on psql's command line (the same xid, then the ROLLBACK done); anything else, including a tail swallowed by a quote that psql reads
differently from the lexer, fails loudly. COPY ... PROGRAM and the string-lexing settings
(standard_conforming_strings, backslash_quote) are refused, and a `$` that opens no dollar quote
outside a name stops the lexer.
Sequence values a dry run draws (nextval, serial inserts) are not rolled back; that is Postgres.

Exit 0: executed and rolled back. 1: the database raised an error (the transaction rolled back),
psql could not run the file, or something committed (LOUD). 2: refused, or a usage error.
"""

from __future__ import annotations

import argparse
import os
import re
import secrets
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

_TAG = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")
_WORD = re.compile(r"[A-Za-z_]+")
_FORBIDDEN = {
    "VACUUM": re.compile(r"\bVACUUM\b", re.I),
    "CONCURRENTLY": re.compile(r"\bCONCURRENTLY\b", re.I),
    "CREATE or DROP DATABASE": re.compile(r"\b(?:CREATE|DROP)\s+DATABASE\b", re.I),
    "ALTER SYSTEM": re.compile(r"\bALTER\s+SYSTEM\b", re.I),
    "dblink": re.compile(r"\bdblink\w*\b", re.I),
    "COPY PROGRAM": re.compile(r"\bPROGRAM\b", re.I),
    # psql lexes strings by these settings; with them changed, psql and `lex` would split differently
    "string-lexing settings": re.compile(
        r"\b(?:standard_conforming_strings|backslash_quote)\b", re.I
    ),
}
_READBACK_HEADS = {"SELECT", "WITH", "TABLE", "VALUES", "SHOW"}
_SPLIT_MARKER = "MIGRATION_DRY_RUN_TRANSACTION_SPLIT"


def proven(stderr: str, nonce: str) -> bool:
    """Both proof lines, with this run's nonce, each a whole line of psql's stderr."""
    same = re.compile(rf"^MIGRATION_DRY_RUN_SAME {re.escape(nonce)} \d+$", re.M)
    rolled_back = re.compile(rf"^MIGRATION_DRY_RUN_ROLLED_BACK {re.escape(nonce)}$", re.M)
    return bool(same.search(stderr) and rolled_back.search(stderr))


_NO_TRANSACTION = "there is no transaction in progress"


@dataclass(frozen=True)
class Statement:
    start: int  # first non-blank character of the statement in the original text
    end: int  # just after its `;`, or the end of the text
    kind: str  # begin, commit, control, call, set or other
    words: tuple[str, ...]


@dataclass(frozen=True)
class Lexed:
    code: str  # comments and quoted strings blanked; dollar bodies kept, so searches stay strict
    statements: list[Statement]
    meta: bool  # a backslash outside any literal: a psql meta-command


def _kind(words: tuple[str, ...]) -> str:
    w0, rest = (words[0], words[1:]) if words else ("", ())
    if w0 == "BEGIN" or (w0 == "START" and rest[:1] == ("TRANSACTION",)):
        return "begin"
    if w0 in {"COMMIT", "END"}:  # COMMIT AND CHAIN and COMMIT PREPARED are other control
        return "commit" if rest in {(), ("TRANSACTION",), ("WORK",)} else "control"
    if w0 in {"ROLLBACK", "ABORT", "SAVEPOINT", "RELEASE"} or (w0, rest[:1]) == (
        "PREPARE",
        ("TRANSACTION",),
    ):
        return "control"
    return {"CALL": "call", "SET": "set"}.get(w0, "other")


def lex(sql: str) -> Lexed:
    """Split `sql` into top-level statements, tracking every way PostgreSQL quotes text."""
    if re.search(r"\r(?!\n)", sql):  # psql ends a `--` comment at a lone CR; refuse, not guess
        raise ValueError("a carriage return not followed by a newline")
    code, bare = list(sql), list(sql)
    n, i, ends, meta = len(sql), 0, [], False

    def blank(buf: list[str], a: int, b: int) -> None:
        for k in range(a, b):
            if buf[k] != "\n":
                buf[k] = " "

    def after_identifier(k: int) -> bool:
        # As psql: `$` and every non-ASCII character are legal in names.
        return k > 0 and (sql[k - 1].isalnum() or sql[k - 1] in "_$" or ord(sql[k - 1]) > 127)

    while i < n:
        c, two = sql[i], sql[i : i + 2]
        if two == "--":
            j = sql.find("\n", i)
            j = n if j < 0 else j
            blank(code, i, j), blank(bare, i, j)
        elif two == "/*":
            depth, j = 1, i + 2
            while depth:
                if j >= n:
                    raise ValueError("unterminated block comment")
                step = sql[j : j + 2]
                depth += {"/*": 1, "*/": -1}.get(step, 0)
                j += 2 if step in ("/*", "*/") else 1
            blank(code, i, j), blank(bare, i, j)
        elif c in "'\"":
            escapes = c == "'" and i > 0 and sql[i - 1] in "eE" and not after_identifier(i - 1)
            j = i + 1
            while True:
                if j >= n:
                    raise ValueError(f"unterminated {c} literal")
                if escapes and sql[j] == "\\":
                    j += 2
                elif sql[j] == c and sql[j + 1 : j + 2] == c:
                    j += 2
                elif sql[j] == c:
                    break
                else:
                    j += 1
            j += 1
            blank(code, i, j), blank(bare, i, j)
        elif c == "$" and not after_identifier(i) and (m := _TAG.match(sql, i)):
            close = sql.find(m.group(0), m.end())
            if close < 0:
                raise ValueError("unterminated dollar quote")
            j = close + len(m.group(0))
            blank(bare, i, j)
        elif c == "$" and not after_identifier(i):
            raise ValueError(f"a '$' at offset {i} that opens no dollar quote")
        elif c == "\\":
            # A psql meta-command runs to the end of the line and ends the statement before it
            # (`\gset` sends the buffer), as psql reads it.
            meta = True
            ends.append(i)
            j = sql.find("\n", i)
            j = n if j < 0 else j
            blank(code, i, j), blank(bare, i, j)
        else:
            if c == ";":
                ends.append(i + 1)
            j = i + 1
        i = j
    bare_text, statements, prev = "".join(bare), [], 0
    for end in [*ends, n]:
        body = bare_text[prev:end]
        if body.strip(" \t\r\n;"):
            words = tuple(w.upper() for w in _WORD.findall(body))
            start = prev + len(body) - len(body.lstrip())
            statements.append(Statement(start, end, _kind(words), words))
        prev = end
    return Lexed("".join(code), statements, meta)


def _own_variables(text: str) -> list[str]:
    """The tool's own psql variable names, searched in the raw text (quotes included): `:'name'`
    interpolation would hand the proof nonce to the server."""
    if re.search(r"migration_dry_run", text, re.I):
        return ["names the tool's psql variables (migration_dry_run_*)"]
    return []


def _forbidden(lexed: Lexed) -> list[str]:
    out = [
        f"contains {name}, which cannot be rolled back"
        for name, rx in _FORBIDDEN.items()
        if rx.search(lexed.code)
    ]
    if any(s.kind == "call" for s in lexed.statements):
        out.append("contains CALL (procedures commit internally)")
    if lexed.meta:
        out.append("contains a psql meta-command (a backslash outside any literal)")
    return out


def plan(sql: str) -> tuple[list[str], Statement | None, Statement | None]:
    """(refusals, the BEGIN, the COMMIT) of `sql`; BEGIN and COMMIT are None when it has neither."""
    try:
        lexed = lex(sql)
    except ValueError as error:
        return [f"cannot be lexed: {error}"], None, None
    out = _forbidden(lexed) + _own_variables(sql)
    stmts = lexed.statements
    kinds = [s.kind for s in stmts]
    if "control" in kinds:
        out.append("contains ROLLBACK, ABORT, SAVEPOINT, RELEASE or two-phase commit")
    begins = [k for k, s in enumerate(stmts) if s.kind == "begin"]
    commits = [k for k, s in enumerate(stmts) if s.kind == "commit"]
    if not begins and not commits:
        return out, None, None
    if len(begins) != 1 or len(commits) != 1:
        out.append(
            f"needs one BEGIN and one COMMIT, or neither; found {len(begins)} and {len(commits)}"
        )
        return out, None, None
    b, c = begins[0], commits[0]
    if c != len(stmts) - 1 or c < b:
        out.append("statements follow the COMMIT; they would run in autocommit")
    if any(s.kind != "set" for s in stmts[:b]):
        out.append("statements other than SET precede the BEGIN; they would run in autocommit")
    return out, stmts[b], stmts[c]


def refusals(sql: str) -> list[str]:
    """Why `sql` cannot be dry-run whole; empty when it can."""
    return plan(sql)[0]


def readback_refusals(query: str) -> list[str]:
    try:
        lexed = lex(query)
    except ValueError as error:
        return [f"cannot be lexed: {error}"]
    out = _forbidden(lexed) + _own_variables(query)
    if len(lexed.statements) != 1 or lexed.statements[0].words[:1] not in {
        (h,) for h in _READBACK_HEADS
    }:
        out.append("must be exactly one SELECT, WITH, TABLE, VALUES or SHOW statement")
    return out


def rewrite(sql: str, readbacks: list[str], lock_timeout: str, statement_timeout: str) -> str:
    """The dry-run text. Its proof lines name the psql variable `migration_dry_run_nonce`, which
    only `_psql` sets. Call `refusals` and `readback_refusals` first."""
    refused, begin, commit = plan(sql)
    if refused:
        raise ValueError(f"refused: {refused}")
    guard = (
        f"\nSET LOCAL lock_timeout = '{lock_timeout}';\n"
        f"SET LOCAL statement_timeout = '{statement_timeout}';\n"
        "SELECT pg_current_xact_id() AS migration_dry_run_xid \\gset\n"
    )
    # Deferred constraints and constraint triggers fire at COMMIT, which never comes; firing them
    # here judges them (migration 632's APR guard is deferred), and the read-backs see the result.
    tail = (
        "SET CONSTRAINTS ALL IMMEDIATE;\n"
        + "".join(f"{q.strip().rstrip(';')};\n" for q in readbacks)
        + "SELECT pg_current_xact_id() = :'migration_dry_run_xid'::xid8 AS migration_dry_run_same \\gset\n"
        + "\\if :migration_dry_run_same\n"
        + "\\warn MIGRATION_DRY_RUN_SAME :migration_dry_run_nonce :migration_dry_run_xid\n"
        + f"\\else\n\\warn {_SPLIT_MARKER}\n\\endif\n"
        + "ROLLBACK;\n\\warn MIGRATION_DRY_RUN_ROLLED_BACK :migration_dry_run_nonce\n"
    )
    # Success is proven, not assumed (reviews 2026-12-03): main() requires both proof lines on
    # stderr carrying a nonce drawn per run. The nonce is never in the file: psql gets it on its
    # command line and substitutes it only when it executes the meta-command itself, so a tail that
    # psql swallowed into a quote (where the server could echo it back) holds only the variable
    # name, and nothing in the server can learn the value.
    head = "\\set ON_ERROR_STOP on\n"
    if begin is None:
        return head + "BEGIN;" + guard + sql.rstrip() + "\n" + tail
    return (
        head + sql[: begin.end] + guard + sql[begin.end : commit.start] + tail + sql[commit.end :]
    )


def _psql(text: str, nonce: str) -> subprocess.CompletedProcess[str]:
    with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as handle:
        handle.write(text)
    try:
        return subprocess.run(
            [
                "psql",
                "-U",
                "postgres",
                "-h",
                "localhost",
                "-d",
                "indicagent",
                "-X",
                "-v",
                f"migration_dry_run_nonce={nonce}",
                "-f",
                handle.name,
            ],
            env={**os.environ, "PGPASSWORD": os.environ.get("PGPASSWORD", "postgres")},
            capture_output=True,
            text=True,
        )
    finally:
        Path(handle.name).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("migration", type=Path)
    parser.add_argument(
        "--readback", action="append", default=[], help="a query run before the ROLLBACK"
    )
    parser.add_argument("--lock-timeout", default="5s")
    parser.add_argument("--statement-timeout", default="10min")
    parser.add_argument("--print", action="store_true", help="print the rewritten SQL and exit")
    args = parser.parse_args(argv)
    try:
        sql = args.migration.read_text()
    except OSError as error:
        print(f"migration_dry_run: {error}", file=sys.stderr)
        return 2
    refused = refusals(sql) + [
        f"--readback {q!r}: {r}" for q in args.readback for r in readback_refusals(q)
    ]
    if refused:
        for r in refused:
            print(f"migration_dry_run: REFUSED {args.migration}: {r}", file=sys.stderr)
        return 2
    text = rewrite(sql, args.readback, args.lock_timeout, args.statement_timeout)
    if args.print:
        print(text)
        return 0
    nonce = secrets.token_hex(8)
    done = _psql(text, nonce)
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    if _SPLIT_MARKER in done.stderr or _NO_TRANSACTION in done.stderr:
        print(
            "migration_dry_run: LOUD: the transaction was split, something COMMITTED",
            file=sys.stderr,
        )
        return 1
    if done.returncode == 3:
        print(
            "migration_dry_run: the database raised an error; the transaction rolled back",
            file=sys.stderr,
        )
        return 1
    if done.returncode != 0:
        print(
            f"migration_dry_run: psql exited {done.returncode}; the file may not have run",
            file=sys.stderr,
        )
        return 1
    if not proven(done.stderr, nonce):
        print(
            "migration_dry_run: LOUD: no proof the guarded tail ran; treat it as COMMITTED and check",
            file=sys.stderr,
        )
        return 1
    print(f"migration_dry_run: {args.migration} executed and rolled back")
    return 0


if __name__ == "__main__":
    sys.exit(main())
