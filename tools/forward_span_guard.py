#!/usr/bin/env python3
"""Forward-span read guard (todo 536, lead ruling 2026-11-29): a Claude Code PreToolUse hook on Bash.

A tripwire against careless reads by agent sessions: a command whose text names a signal-side
table is refused unless every such mention is accounted for by SQL the Postgres parser (pglast)
approves, or the command carries `-- forward_look: <reason>`, which runs and leaves one row in
`forward_span_look` (this tool is its sole writer; no row written, no run). SQL is approved when
each listed table it reads is bounded in the same SELECT's WHERE by a literal on the table's
data-time column below `alpha.validation.oos_start`.

The listed tables are APR `alpha.validation.forward_span_guard.tables` (table -> data-time column,
or null: every read needs a reason) plus every view over them, from `pg_depend`. The gate is a
pair of regex scans of the raw command text (a listed name, case-insensitive, and a way to reach
the database), so no parsing can move a command that names a listed table and can reach the
database onto the allowed path; the shell reading below only finds SQL to approve, and SQL it
cannot find or approve leaves a mention unaccounted, which refuses.

Out of scope, disclosed (ledger 2026-11-29a), not chased: deliberate evasion (names built at run
time, script files and psql -f files run by path, values spliced into approved SQL, alias and
operator tricks); todo 654's pgaudit object audit records those reads.

    hook:   .venv/bin/python tools/forward_span_guard.py      (stdin: the hook JSON)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any

TABLES_KEY = "alpha.validation.forward_span_guard.tables"
OOS_START_KEY = "alpha.validation.oos_start"
MIN_REASON_CHARS = 10
CACHE_PATH = Path.home() / ".cache" / "indicagent" / "forward_span_guard.json"
CACHE_SECONDS = 600  # a table list change reaches the hook within ten minutes

_LOOK_MARKER = re.compile(r"--\s*forward_look:\s*(?P<reason>[^\n]*?)\s*$", re.M)
_SHELL_EXPANSION = re.compile(r"\$(?:\{[^}]*\}|\([^)]*\)|[A-Za-z_]\w*|\d)|`[^`]*`")
_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_]\w*)\1")
_DRIVER_PARAMS = re.compile(r"%\(\w+\)\w|%\w|\{[^{}]*\}")
_PLACEHOLDER = "zz_dynamic_value"
_NAIVE_SLACK = timedelta(hours=12)  # a zone-less literal read in the furthest-west zone (UTC-12)
_PSQL_DESCRIBE = re.compile(r"\\d\w*\+?\s")  # describe meta-commands read the catalog, not rows
_PSQL_VALUE_SHORT = set("cdfhpUvoLPFRT")  # psql short options that take a value
# a way the command's own text can reach the database: a client, a driver, a DSN, a project
# module (any may connect) or a program held in a variable; without one, a mention (a grep, an
# edit) cannot be a read by this command, and script files run by path are out of scope
DB_REACH = re.compile(
    r"psql|pg_dump|pgcli|psycopg|asyncpg|sqlalchemy|PGPASSWORD|DATABASE_URL|database_url"
    r"|postgres(?:ql)?://|get_settings|Settings\(|DatabaseManager|docker\s+exec"
    r"|\b(?:from|import)\s+(?:src|services|scripts|tools)\b|(?:^|[;&|(`\n]\s*)\$\{?\w"
)
# functions that read a relation's size or metadata by name, never its rows
_SIZE_FUNCTIONS = {
    "pg_total_relation_size",
    "pg_relation_size",
    "pg_table_size",
    "pg_indexes_size",
    "hypertable_size",
    "hypertable_detailed_size",
    "chunks_detailed_size",
    "to_regclass",
}
_CATALOG_SCHEMAS = {"pg_catalog", "information_schema", "timescaledb_information"}
_VARIABLE_PROGRAM = re.compile(r"\$\{?\w+\}?")
_PYTHON = re.compile(r"python[\d.]*")

FIX = {
    "bound": "add `WHERE <alias>.{column} < '<date before {oos}>'` to the same SELECT",
    "reason": "declare the look by adding `-- forward_look: <reason, ledger id>` to the command",
    "split": "write the SQL inline (psql -c, a quoted heredoc, or a string passed straight to "
    "execute) and move other mentions of the table (grep, echo, comments) to their own command",
}


class Refusal(Exception):
    """A command the guard will not let run; `fix` is the one-line remedy."""

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.fix = fix


class Rules:
    """The listed tables (views included) with their data-time columns, and oos_start."""

    __slots__ = ("tables", "oos", "names")

    def __init__(self, tables: dict[str, tuple[str, bool] | None], oos: datetime) -> None:
        self.tables = tables  # table -> (data-time column, the column is an exclusive end) or None
        self.oos = oos
        # Postgres folds unquoted identifiers to lower case, so a mention in any case counts
        self.names = re.compile(r"\b(" + "|".join(map(re.escape, sorted(tables))) + r")\b", re.I)


class Verdict:
    __slots__ = ("allowed", "message", "look_reason")

    def __init__(self, allowed: bool, message: str = "", look_reason: str | None = None) -> None:
        self.allowed = allowed
        self.message = message
        self.look_reason = look_reason  # set when an allowed command is a recorded look


# ---------------------------------------------------------------------------------------------
# entry points


def judge(command: str, rules: Rules) -> Verdict:
    """Allow, refuse, or allow as a recorded look. Pure: no database, no files."""
    if not (rules.names.search(command) and DB_REACH.search(command)):
        return Verdict(True)
    try:
        _check_command(command, rules)
    except Refusal as refusal:
        marker = _LOOK_MARKER.search(command)
        reason = marker.group("reason").strip() if marker else ""
        if len(reason) >= MIN_REASON_CHARS:
            return Verdict(True, look_reason=reason)
        fix = (
            f"give the forward_look reason {MIN_REASON_CHARS}+ characters"
            if marker
            else refusal.fix
        )
        return Verdict(False, f"forward-span guard (todo 536): {refusal}. Fix: {fix}.")
    return Verdict(True)


def main() -> int:
    try:
        event = json.loads(sys.stdin.read())
        command = str(event.get("tool_input", {}).get("command", ""))
        if not DB_REACH.search(command):
            return (
                0  # cannot be a read by this command: no rules, no database, even when it is down
            )
        rules = _cached_rules(max_age=CACHE_SECONDS)
        if rules is None:
            try:
                with _connect() as conn:
                    rules = _load_rules(conn)
                _write_cache(rules)
            except Exception:
                rules = _cached_rules(max_age=None)  # the database is down: judge on the last list
                if rules is None:
                    raise
        if not rules.names.search(command):
            return 0
        verdict = judge(command, rules)
        if verdict.look_reason is not None:
            with _connect() as conn:
                _record(conn, event, command, verdict.look_reason, rules.oos)
    except Exception as error:  # a guard that cannot judge lets no read through
        print(
            f"forward-span guard (todo 536) could not judge this command: {error!r}",
            file=sys.stderr,
        )
        return 2
    if not verdict.allowed:
        print(verdict.message, file=sys.stderr)
        return 2
    return 0


# ---------------------------------------------------------------------------------------------
# database and cache edge


def _connect() -> Any:
    import psycopg

    repo = Path(__file__).resolve().parent.parent
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    from src.config.settings import get_settings

    # a direct connect for its timeout: the shared helpers take none, and a hook must not hang
    # and statement and lock timeouts, so two connects (3 s each) and the three queries (the APR
    # read, the view expansion, the record insert; 3 s each) finish inside the hook's 15 s budget
    # instead of timing out into an unguarded run
    return psycopg.connect(
        get_settings().database_url,
        connect_timeout=3,
        options="-c statement_timeout=3000 -c lock_timeout=2000",
    )


# Every view over the listed tables (pg_depend); the list itself is read through src/config/apr_read.
_VIEWS_SQL = """
WITH RECURSIVE dependent(name) AS (
    SELECT unnest(%(tables)s::text[])
    UNION
    SELECT v.relname::text COLLATE "default"
      FROM dependent d
      JOIN pg_class t ON t.relname = d.name AND t.relnamespace = 'public'::regnamespace
      JOIN pg_depend p ON p.refobjid = t.oid AND p.classid = 'pg_rewrite'::regclass
      JOIN pg_rewrite r ON r.oid = p.objid
      JOIN pg_class v ON v.oid = r.ev_class AND v.oid <> t.oid
)
SELECT name FROM dependent
"""


def _load_rules(conn: Any) -> Rules:
    """The APR list decoded by its schema type, every view over it (column null: a view's reads
    need a reason), and oos_start parsed as the research snapshot parses it since todo 700 (ISO
    text in Python, normalized to UTC)."""
    from src.config.apr_read import read_apr  # the database path only: the no-DB path stays lean

    with conn.cursor() as cur:
        apr = read_apr(cur, [TABLES_KEY, OOS_START_KEY])
        listed, oos_text = apr.get(TABLES_KEY), apr.get(OOS_START_KEY)
        if not isinstance(listed, dict) or not listed or not isinstance(oos_text, str):
            raise RuntimeError(f"{TABLES_KEY} (json) or {OOS_START_KEY} is not seeded")
        cur.execute(_VIEWS_SQL, {"tables": list(listed)})
        names = [name for (name,) in cur.fetchall()]
    oos = datetime.fromisoformat(oos_text)
    oos = (oos if oos.tzinfo else oos.replace(tzinfo=UTC)).astimezone(UTC)
    return Rules({name: _table_spec(listed.get(name)) for name in names}, oos)


def _table_spec(entry: Any) -> tuple[str, bool] | None:
    """A listed table's (data-time column, end exclusive); None when every read needs a reason
    (a null entry, or a view, which the list does not name)."""
    column, exclusive = (
        (entry.get("column"), entry.get("end_exclusive", False))
        if isinstance(entry, dict)
        else (entry, False)
    )
    if not column:  # null or empty: every read needs a reason, as the SQL read had it
        return None
    if not isinstance(column, str) or not isinstance(exclusive, bool):
        raise RuntimeError(f"{TABLES_KEY}: malformed entry {entry!r}")
    return column, exclusive


def _cached_rules(max_age: float | None) -> Rules | None:
    """The cached list; max_age None takes it at any age (the database is down)."""
    try:
        cached = json.loads(CACHE_PATH.read_text())
        if max_age is not None and abs(time.time() - float(cached["written"])) > max_age:
            return None  # abs: a clock stepped back must not keep a cache forever
        tables = {
            n: (spec[0], bool(spec[1])) if spec else None for n, spec in cached["tables"].items()
        }
        return Rules(tables, datetime.fromisoformat(cached["oos"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_cache(rules: Rules) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    scratch = CACHE_PATH.with_suffix(f".{os.getpid()}.tmp")  # concurrent hooks never share it
    scratch.write_text(
        json.dumps({"written": time.time(), "tables": rules.tables, "oos": rules.oos.isoformat()})
    )
    scratch.replace(CACHE_PATH)


def _record(conn: Any, event: dict, command: str, reason: str, oos: datetime) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO forward_span_look (session_id, cwd, command, reason, oos_start) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                str(event.get("session_id") or "unknown"),
                str(event.get("cwd") or ""),
                command,
                reason,
                oos,
            ),
        )
    conn.commit()


# ---------------------------------------------------------------------------------------------
# the accounting: every mention in the text must be a bounded read in approved SQL


def _check_command(command: str, rules: Rules) -> None:
    accounted = sum(_approve(sql, kind, rules) for sql, kind in _find_sql(command))
    unaccounted = len(rules.names.findall(command)) - accounted
    if unaccounted > 0:
        raise Refusal(
            f"{unaccounted} mention(s) of a signal-side table are not a bounded read it can see",
            FIX["split"],
        )


def _find_sql(command: str) -> list[tuple[str, str]]:
    """Best effort: the SQL a command passes to psql (-c values, heredoc bodies) and the Python it
    runs inline (-c, heredoc). Kind: psql, psql_expanded (the shell may expand it) or python."""
    import shlex

    found: list[tuple[str, str]] = []
    for line, body, expands in _heredocs(command):
        programs = {_program_name(w) for w in line.split()}
        if "psql" in programs:
            found.append((body, "psql_expanded" if expands else "psql"))
        elif any(_PYTHON.fullmatch(p) for p in programs):
            found.append((body, "python"))
    lexer = shlex.shlex(_strip_heredoc_bodies(command), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, "#"
    try:
        words = list(lexer)
    except ValueError:
        return found  # unbalanced quotes: nothing more is found, so mentions stay unaccounted
    # The last program seen owns a -c; no separator resets it, since a quoted `|` reads like
    # one. A misread can only refuse: text taken for SQL must still pass the bound check.
    program = ""
    for word, value in zip(words, [*words[1:], ""], strict=True):
        name = _program_name(word)
        if name == "psql" or _PYTHON.fullmatch(name):
            program = name
        elif _VARIABLE_PROGRAM.fullmatch(word):  # P="psql ..."; $P -c ...
            program = "psql"
        elif program == "psql" and (word in ("-c", "--command") or _bundled_c(word)):
            found.append((value, "psql_expanded"))
        elif program == "psql" and word.startswith("--command="):
            found.append((word.split("=", 1)[1], "psql_expanded"))
        elif program and _PYTHON.fullmatch(program) and word == "-c":
            found.append((value, "python"))
    return found


def _program_name(word: str) -> str:
    return Path(word.lstrip("$(`<")).name


def _heredocs(command: str) -> list[tuple[str, str, bool]]:
    """(the operator's line, the body, expanded by the shell) for each heredoc."""
    out = []
    for match in _HEREDOC.finditer(command):
        line_start = command.rfind("\n", 0, match.start()) + 1
        line_end = command.find("\n", match.end())
        end = re.compile(rf"^\t*{re.escape(match.group(2))}[ \t]*$", re.M).search(
            command, line_end + 1
        )
        if line_end >= 0 and end is not None:
            out.append(
                (
                    command[line_start:line_end],
                    command[line_end + 1 : end.start()],
                    match.group(1) == "",
                )
            )
    return out


def _strip_heredoc_bodies(command: str) -> str:
    for _line, body, _expands in _heredocs(command):
        command = command.replace(body, "\n", 1)
    return command


def _bundled_c(word: str) -> bool:
    """-Atc and the like: short flags ending in c, whose value is the next word."""
    if not re.fullmatch(r"-[A-Za-z0-9]+c", word):
        return False
    return not any(letter in _PSQL_VALUE_SHORT for letter in word[1:-1])


def _approve(text: str, kind: str, rules: Rules) -> int:
    """The listed-table mentions this text accounts for (bounded reads); refuses an unbounded
    read of a listed table. Text the parser cannot read accounts for nothing."""
    if kind == "python":
        return sum(
            _approve(_DRIVER_PARAMS.sub(_PLACEHOLDER, sql), "psql", rules)
            for sql in _python_sql(text, rules)
        )
    accounted, body = 0, []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("\\"):
            if _PSQL_DESCRIBE.match(stripped + " ") and not any(
                c in stripped for c in ("`", "|", "\\\\")
            ):
                accounted += len(rules.names.findall(stripped))
            continue
        body.append(line)
    sql = "\n".join(body)
    if kind == "psql_expanded":
        sql = _SHELL_EXPANSION.sub(_PLACEHOLDER, sql)
    statements = _parse_sql(sql)
    return accounted if statements is None else accounted + _walk_statements(statements, rules)


def _python_sql(code: str, rules: Rules) -> list[str]:
    """Strings that name a listed table and are passed straight as a call's first argument."""
    import ast

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    return [
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
        and rules.names.search(node.args[0].value)
    ]


# ---------------------------------------------------------------------------------------------
# SQL layer (pglast: the Postgres parser itself)


def _parse_sql(text: str) -> Any:
    from pglast import parse_sql
    from pglast.parser import ParseError

    try:
        return parse_sql(text)
    except ParseError:
        return None


def _walk_statements(statements: Any, rules: Rules) -> int:
    """Count each listed table read in a SELECT's FROM (and its qualified column references),
    refusing one that is not bounded. A name anywhere else (a string literal, a write target)
    is not counted, so it stays unaccounted."""
    from pglast import ast as pg

    count = 0

    def walk(node: Any, found: list[tuple[str, str]] | None, catalog: bool = False) -> None:
        """found: the FROM list of the SELECT being walked; catalog: a name in a string here is a
        catalog lookup (a SELECT of catalog relations only, a size function's argument, a
        regclass cast), not a read of the table."""
        nonlocal count
        if isinstance(node, (list, tuple)):
            for child in node:
                walk(child, found, catalog)
            return
        if not isinstance(node, pg.Node):
            return
        item: Any = (
            node  # pglast's stubs type every slot as optional; the parser fills what is used
        )
        if isinstance(node, pg.RangeVar):
            if (
                found is not None
                and item.relname in rules.tables
                and item.schemaname in (None, "public")
            ):
                found.append((item.relname, item.alias.aliasname if item.alias else item.relname))
                count += 1
            return
        if isinstance(node, pg.A_Const) and catalog and isinstance(item.val, pg.String):
            count += len(rules.names.findall(item.val.sval or ""))
            return
        if isinstance(node, pg.FuncCall) and _name(item.funcname) in _SIZE_FUNCTIONS:
            walk(item.args, found, True)
            return
        if isinstance(node, pg.TypeCast) and _name(item.typeName.names) == "regclass":
            walk(item.arg, found, True)
            return
        if isinstance(node, pg.ColumnRef):
            count += sum(
                1 for f in (item.fields or ())[:-1] if getattr(f, "sval", None) in rules.tables
            )
            return
        if isinstance(node, pg.SelectStmt):
            tables: list[tuple[str, str]] = []  # joins included; subqueries open their own
            sources = list(item.fromClause or ())
            reads_catalog = bool(sources) and all(
                isinstance(r, pg.RangeVar) and _is_catalog(r) for r in sources
            )
            for slot in item.__slots__:
                child = getattr(item, slot, None)
                walk(child, tables if slot == "fromClause" else None, reads_catalog)
            _require_bounds(item.whereClause, tables, rules)
            return
        for slot in item.__slots__:
            walk(getattr(item, slot, None), found, catalog)

    for raw in statements:
        walk(raw.stmt, None)
    return count


def _name(nodes: Any) -> str:
    return str(getattr((nodes or (None,))[-1], "sval", "") or "")


def _is_catalog(relation: Any) -> bool:
    schema = relation.schemaname
    return schema in _CATALOG_SCHEMAS or (
        schema is None and str(relation.relname).startswith("pg_")
    )


def _require_bounds(where: Any, tables: list[tuple[str, str]], rules: Rules) -> None:
    conjuncts = _conjuncts(where)
    for table, alias in tables:
        spec = rules.tables[table]
        if spec is None:
            raise Refusal(f"`{table}` has no data-time column to bound", FIX["reason"])
        column, end_exclusive = spec
        if not any(_bounds(c, column, alias, rules.oos, end_exclusive) for c in conjuncts):
            raise Refusal(
                f"`{table}` is read with no literal bound on `{alias}.{column}` below oos_start",
                FIX["bound"].format(column=column, oos=rules.oos.date()),
            )


def _conjuncts(where: Any) -> list[Any]:
    from pglast import ast as pg
    from pglast.enums import BoolExprType

    if where is None:
        return []
    if isinstance(where, pg.BoolExpr) and where.boolop == BoolExprType.AND_EXPR:
        return [c for arg in where.args or () for c in _conjuncts(arg)]
    return [where]


def _bounds(expr: Any, column: str, alias: str, oos: datetime, end_exclusive: bool = False) -> bool:
    """A literal upper bound below oos_start; on an exclusive-end column (a window that stops
    at its value) the bound may also equal it."""
    from pglast import ast as pg
    from pglast.enums import A_Expr_Kind

    if not isinstance(expr, pg.A_Expr):
        return False
    item: Any = expr
    op = item.name[-1].sval if item.name else ""
    if item.kind == A_Expr_Kind.AEXPR_BETWEEN and _is_column(item.lexpr, column, alias):
        upper = _literal_time(item.rexpr[1]) if len(item.rexpr or ()) == 2 else None
        return upper is not None and (upper <= oos if end_exclusive else upper < oos)
    if item.kind != A_Expr_Kind.AEXPR_OP:
        return False
    if op in ("<", "<=") and _is_column(item.lexpr, column, alias):
        bound, strict = _literal_time(item.rexpr), op == "<"
    elif op in (">", ">=") and _is_column(item.rexpr, column, alias):
        bound, strict = _literal_time(item.lexpr), op == ">"
    else:
        return False
    return bound is not None and (bound <= oos if strict or end_exclusive else bound < oos)


def _is_column(node: Any, column: str, alias: str) -> bool:
    from pglast import ast as pg

    if not isinstance(node, pg.ColumnRef):
        return False
    fields = [getattr(f, "sval", None) for f in node.fields or ()]
    return fields in ([column], [alias, column])


def _literal_time(node: Any) -> datetime | None:
    from pglast import ast as pg

    if isinstance(node, pg.TypeCast):
        node = node.arg
    item: Any = node
    if not isinstance(node, pg.A_Const) or item.isnull or not isinstance(item.val, pg.String):
        return None
    try:
        parsed = datetime.fromisoformat(str(item.val.sval).strip().replace("Z", "+00:00"))
    except ValueError:
        return None  # 'yesterday', 'now' and the like are expressions, not literals
    if parsed.tzinfo is None:  # the session zone reads it, and a session can SET any zone
        return parsed.replace(tzinfo=UTC) + _NAIVE_SLACK
    return parsed.astimezone(UTC)


if __name__ == "__main__":
    sys.exit(main())
