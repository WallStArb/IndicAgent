#!/usr/bin/env python3
"""Audit of the APR writer guard (migration 689, todo 812): a migration label must name a real migration.

`changed_by` is free text, so the trigger on config_history accepts the string `migration_999` from
anyone. This audit closes that after the fact: for every guarded key (config_guarded_key), each
config_history row written after the guard (from the earliest config_guarded_key.created_at; older rows
predate the trigger and many name migration files that no longer exist) must carry a migration label, and that label (migration_NNN, migration:NNN, migration-NNN)
must match a committed file production/migrations/NNN_*.sql with a statement that WRITES the key (a write to
config_history or config_state naming it); a file that only lists the key, as 689's guard seed lists all of them,
does not explain a row. A row after the guard must also name a migration at or above 689 (the guard's own number), carry a value that is exactly a string literal
of the writing statement, whose key literal is also exact (comments and dollar bodies are scanned, a reason text never counts), and not repeat a (key, label) pair; a history_backfill label is always a finding there (the
one backfill ran in 632, before the guard). The label must be exactly the label and the number, with nothing after it
(the trigger accepts trailing text; the audit does not). A bare `migration` label cannot be checked and is listed.
Known limits (tripwire, todo 818): the audit window is a timestamp the caller supplies and config_guarded_key.created_at
is editable, so a backdated row or a moved window escapes judgment (judge by version, guard_version, is open); the value
and key match any exact literal of the writing statement, not the row's own tuple; a computed value, a loop-built key
name, a temp-table seed or a backslash-escaped E string fail loud.
The audit also exits 1 when a key the migrations leave guarded (the ordered fold of every guard insert and delete from 689 on,
`guard_fold`) is missing from config_guarded_key, and exits 3 when a migration writes the guard table in a shape the fold cannot read.

    python tools/check_apr_guard.py --live        # read only; exit 1 on a row with no matching file
    python tools/check_apr_guard.py --live --list # print every finding

Exit codes: 0 clean, 1 a row no committed migration explains, 3 environment failure.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = REPO_ROOT / "production" / "migrations"

_LABEL = re.compile(r"^(migration|history_backfill)(?:[_:-]?([0-9]+))?(.*)$", re.S)
_WRITES = re.compile(r"\b(?:INSERT\s+INTO|UPDATE)\s+(?:public\.)?config_(?:history|state)\b", re.I)
_WRITES_HISTORY = re.compile(r"\bINSERT\s+INTO\s+(?:public\.)?config_history\b", re.I)

GUARD_MIGRATION = 689
# The one real backfill: 632 wrote history_backfill_696 rows on 2026-11-28 (no file 696 exists), before the guard.
LEGACY_BACKFILL = {"696": "632"}


def _scan(text: str, split: bool = True) -> list[tuple[str, list[str]]]:
    """(statement text without comments, its string literals unescaped) per top-level statement.

    Comments are dropped everywhere, including inside dollar-quoted bodies (scanned recursively, never split).
    """
    out: list[tuple[str, list[str]]] = []
    cur: list[str] = []
    lits: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("--", i):
            i = text.find("\n", i)
            i = n if i < 0 else i
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            cur.append(" ")  # DELETE/**/FROM is two words
        elif c == "'":
            j = i + 1
            while j < n:
                if text[j] == "'":
                    if text.startswith("''", j):
                        j += 2
                        continue
                    break
                j += 1
            cur.append(text[i : j + 1])
            lits.append(text[i + 1 : j].replace("''", "'"))
            i = j + 1
        elif c == "$" and (m := re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", text[i:])):
            tag = m.group(0)
            j = text.find(tag, i + len(tag))
            end = n if j < 0 else j
            ((body, body_lits),) = _scan(text[i + len(tag) : end], split=False)
            cur.append(tag + body + tag)
            lits.extend(body_lits)
            i = n if j < 0 else j + len(tag)
        elif c == ";" and split:
            out.append(("".join(cur), lits))
            cur, lits = [], []
            i += 1
        else:
            cur.append(c)
            i += 1
    out.append(("".join(cur), lits))
    return out


def _writes_key(text: str, key: str, value: str | None = None) -> bool:
    """A statement that writes config_history or config_state with the key and (if given) the value as exact literals."""
    return any(
        _WRITES.search(st) and key in lits and (value is None or value in lits)
        for st, lits in _scan(text)
    )


def _rows_sql(by_version: bool) -> str:
    """Post-guard history rows: above the key's guard_version (migration 692), else from the earliest guard timestamp."""
    window = (
        "h.version > k.guard_version"
        if by_version
        else "h.timestamp >= (SELECT min(created_at) FROM config_guarded_key)"
    )
    return (
        "SELECT h.config_key, h.version, h.changed_by, h.config_value FROM config_history h "
        f"JOIN config_guarded_key k USING (config_key) WHERE {window} ORDER BY h.config_key, h.version"
    )


# Rows written before the guard: not judged, but their unexplained count is always printed (129 of 244 migration-labelled on
# 2026-12-19: deleted migration files, and keys built in a loop inside a migration).
def _legacy_sql(by_version: bool) -> str:
    window = (
        "h.version <= k.guard_version"
        if by_version
        else "h.timestamp < (SELECT min(created_at) FROM config_guarded_key)"
    )
    return (
        "SELECT h.config_key, h.version, h.changed_by, "
        "h.version = (SELECT max(c.version) FROM config_history c WHERE c.config_key = h.config_key) "
        f"FROM config_history h JOIN config_guarded_key k USING (config_key) WHERE {window} "
        "ORDER BY h.config_key, h.version"
    )


_HAS_GUARD_VERSION_SQL = (
    "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
    "AND table_name = 'config_guarded_key' AND column_name = 'guard_version')"
)

VALUES_FILE = REPO_ROOT / "research" / "apr_guarded_values.json"


def load_committed_values(path: Path = VALUES_FILE) -> dict[str, str] | None:
    """The committed guarded values (key -> config_state value), None when the file is absent."""
    if not path.exists():
        return None
    return {
        str(k): str(v) for k, v in json.loads(path.read_text(encoding="utf-8"))["values"].items()
    }


def write_committed_values(values: Mapping[str, str], path: Path = VALUES_FILE) -> None:
    doc = {"schema": 1, "values": dict(sorted(values.items()))}
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def compare_values(
    live: Mapping[str, str],
    committed: Mapping[str, str],
    expected: Iterable[str],
    directory: Path = MIGRATIONS,
) -> list[Finding]:
    """Guarded keys whose current config_state value is not the committed one and that no committed migration from the guard on
    writes with that exact value (todo 818 item 3). A migration explains a change; a hand edit, an ALTER-level bypass and a
    stale committed file do not. A key with no state row and no committed value is fine (readers use the schema default).
    """
    texts = [
        _text(p)
        for number, paths in migration_files(directory).items()
        if number.isdigit() and int(number) >= GUARD_MIGRATION
        for p in paths
    ]
    out: list[Finding] = []
    for key in sorted(set(expected)):
        value, recorded = live.get(key), committed.get(key)
        if value == recorded:
            continue
        if value is not None and any(_writes_key(t, key, value) for t in texts):
            continue
        out.append(
            Finding(
                key,
                0,
                "config_state",
                (
                    "value differs from research/apr_guarded_values.json and no committed migration writes it"
                    if recorded is not None
                    else "guarded key missing from research/apr_guarded_values.json and no committed migration writes its value"
                ),
            )
        )
    return out


@dataclass(frozen=True)
class Finding:
    key: str
    version: int
    changed_by: str
    problem: str


def migration_files(directory: Path = MIGRATIONS) -> dict[str, list[Path]]:
    """number -> the committed migration files with that number."""
    out: dict[str, list[Path]] = {}
    for path in sorted(directory.glob("*.sql")):
        number = path.name.split("_", 1)[0]
        out.setdefault(number, []).append(path)
    return out


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


# The APR key namespaces (config_schema prefixes; a test pins equality with ConfigService.OPS_PREFIXES); tests that scan source for key literals share this constant.
APR_NAMESPACES = (
    "threshold",
    "weights",
    "feature",
    "regime",
    "roll",
    "ui",
    "alpha",
    "infra",
    "alert",
    "cross_asset",
    "macro",
)

_GUARD_TABLE = r"(?:public\.)?config_guarded_key"
_GUARD_WORD = re.compile(r"\bconfig_guarded_key\b", re.I)
# A write that targets the guard table, wherever it sits in a statement: the table may follow ONLY or be one of a
# comma list (TRUNCATE a, config_guarded_key; DROP TABLE a, config_guarded_key).
_GUARD_WRITE_TARGET = re.compile(
    rf"\b(?:INSERT\s+INTO|DELETE\s+FROM|UPDATE|MERGE\s+INTO|COPY|ALTER\s+TABLE(?:\s+IF\s+EXISTS)?)\s+(?:ONLY\s+)?{_GUARD_TABLE}\b"
    rf"|\b(?:TRUNCATE(?:\s+TABLE)?|DROP\s+TABLE(?:\s+IF\s+EXISTS)?)\s+(?:[^,;]+?,\s*)*(?:ONLY\s+)?{_GUARD_TABLE}\b",
    re.I,
)
# A write to any table (the temp-table seeds): its target name.
_ANY_WRITE_TARGET = re.compile(
    r"\b(INSERT\s+INTO|DELETE\s+FROM|UPDATE|MERGE\s+INTO|COPY|TRUNCATE(?:\s+TABLE)?)\s+(?:ONLY\s+)?([A-Za-z_][A-Za-z_0-9]*)\b",
    re.I,
)
# An inner JOIN only filters the seed rows (migration 689 joins config_schema); the others can add keys.
_SET_OPERATION = re.compile(
    r"\b(?:UNION|INTERSECT|EXCEPT|LATERAL|(?:LEFT|RIGHT|FULL|CROSS|NATURAL)\s+(?:OUTER\s+)?JOIN)\b",
    re.I,
)
_DO_UPDATE = re.compile(r"\bDO\s+UPDATE\b", re.I)
_VALUES_TAIL = re.compile(
    r"^\s*(?:ON\s+CONFLICT\b[^;]*?\bDO\s+NOTHING)?\s*(?:RETURNING\b.*)?$", re.I | re.S
)
# Statements that name the table and move no key: DDL on the table's own shape, never its rows.
_GUARD_HARMLESS_DDL = re.compile(
    rf"^(?:CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?{_GUARD_TABLE}\b"
    r"|COMMENT\s+ON\s+(?:TABLE|COLUMN)\b"
    r"|CREATE\s+(?:UNIQUE\s+)?INDEX\b|DROP\s+(?:TRIGGER|INDEX)\b"
    rf"|ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?{_GUARD_TABLE}\s+(?:ADD\s+COLUMN\b"
    r"|ALTER\s+COLUMN\s+\w+\s+SET\s+NOT\s+NULL\s*$"
    r"|DROP\s+COLUMN\s+(?:IF\s+EXISTS\s+)?guard_version\s*$))",
    re.I,
)
# A block or function body is never read for writes: one that writes the guard table raises.
_GUARD_BODY = re.compile(
    r"^(?:DO\b|CREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|PROCEDURE|TRIGGER)\b)", re.I
)
_GUARD_INSERT = re.compile(rf"^INSERT\s+INTO\s+{_GUARD_TABLE}\b", re.I)
_GUARD_INSERT_FROM = re.compile(r"\bSELECT\b.*?\bFROM\s+([A-Za-z_][A-Za-z_0-9]*)", re.I | re.S)
_GUARD_DELETE_IN = re.compile(
    rf"^DELETE\s+FROM\s+{_GUARD_TABLE}\s+WHERE\s+config_key\s+IN\s*\(([^()]*)\)\s*$", re.I
)
_VALUES_INSERT = re.compile(
    r"\bINSERT\s+INTO\s+([A-Za-z_][A-Za-z_0-9]*)\b[^;]*?\bVALUES\b", re.I | re.S
)
_VALUES_ROW = re.compile(
    r"\(\s*'([a-z0-9_.]+)'\s*,\s*'([a-z0-9_]+)'\s*(?:,\s*'(?:[^']|'')*'\s*)?\)"
)
_KEY_LITERAL = re.compile(r"'([a-z0-9_.]+)'")


_GUARD_VERSION_UPDATE = re.compile(
    rf"^UPDATE\s+{_GUARD_TABLE}(?:\s+[A-Za-z_]\w*)?\s+SET\s+guard_version\s*=", re.I
)
_KEY_ASSIGN = re.compile(r",\s*(?:\w+\.)?(?:config_key|group_name)\s*=", re.I)


def _top_level_comma(st: str) -> bool:
    """A comma outside parentheses and string literals (a multi-action ALTER TABLE, a column list)."""
    depth, i, n = 0, 0, len(st)
    while i < n:
        c = st[i]
        if c == "'":
            i += 1
            while i < n and not (st[i] == "'" and st[i : i + 2] != "''"):
                i += 2 if st[i : i + 2] == "''" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "," and depth == 0:
            return True
        i += 1
    return False


def _harmless_ddl(st: str) -> bool:
    """DDL on the guard table's shape that moves no key; an ALTER with two actions is never harmless."""
    return bool(_GUARD_HARMLESS_DDL.match(st)) and not (
        st[:5].upper() == "ALTER" and _top_level_comma(st)
    )


def unfolded_guarded(live_keys: Iterable[str], fold: GuardFold) -> list[str]:
    """Live guarded keys the fold does not know (neither guarded nor retired): an under-read of any SQL shape.
    The keys a migration retires but has not yet been applied are exempt (the fold lists them as retired).
    """
    return sorted(set(live_keys) - set(fold.guarded) - set(fold.retired))


class GuardFoldError(ValueError):
    """A migration writes config_guarded_key in a shape the fold cannot read (loud, never a silent miss)."""


@dataclass(frozen=True)
class GuardFold:
    guarded: dict[str, str]  # key -> group, the guarded set after every migration from the guard on
    retired: frozenset[str]  # keys a migration deleted and no later migration re-inserted


def _guard_files(directory: Path) -> list[tuple[str, str]]:
    """(file name, text) of every migration from the guard on that names config_guarded_key, in number then name order."""
    found = []
    for path in directory.glob("*.sql"):
        number = path.name.split("_", 1)[0]
        if number.isdigit() and int(number) >= GUARD_MIGRATION:
            text = _text(path)
            if _GUARD_WORD.search(text):
                found.append((int(number), path.name, text))
    return [(name, text) for _, name, text in sorted(found)]


def _tuple_count(after_values: str) -> tuple[int, int]:
    """(count of top-level (...) row tuples after VALUES, where they end); string literals skipped."""
    depth = count = i = 0
    n = len(after_values)
    while i < n:
        c = after_values[i]
        if c == "'":
            i += 1
            while i < n and not (after_values[i] == "'" and after_values[i : i + 2] != "''"):
                i += 2 if after_values[i : i + 2] == "''" else 1
        elif c == "(":
            count += depth == 0
            depth += 1
        elif c == ")":
            depth -= 1
        elif depth == 0 and c.isalpha():
            break
        i += 1
    return count, i


def _values_rows(st: str, m: re.Match[str], name: str) -> dict[str, str]:
    """The ('key', 'group'[, 'reason']) rows after VALUES; a tuple the reader does not parse raises (never a partial read)."""
    after = st[m.end() :]
    rows = _VALUES_ROW.findall(after)
    count, end = _tuple_count(after)
    if count != len(rows):
        raise GuardFoldError(
            f"{name}: a VALUES list with {count} rows of which {len(rows)} read: {st[:120]!r}"
        )
    if not _VALUES_TAIL.match(after[end:]):
        raise GuardFoldError(f"{name}: text after a VALUES list the fold cannot read: {st[:120]!r}")
    return dict(rows)


def guard_fold(files: Iterable[tuple[str, str]] | None = None) -> GuardFold:
    """Fold the guard inserts and deletes of every migration from 689 on, in file order, statement by statement.

    Reads the comment-free statements of `_scan` (a commented-out delete retires nothing). Understood shapes:
    a temp-table seed (a VALUES insert of ('key', 'group') rows into a temp table, then an insert into the guard table
    that selects from it), a direct VALUES insert of ('key', 'group', 'reason') rows, and a delete from the guard table
    with `WHERE config_key IN ('key', ...)`. Fail closed by construction: any other statement that names the table
    (quotes and spaces around a dot ignored, any case) raises GuardFoldError unless it is a read, DDL that moves no
    key (`_GUARD_HARMLESS_DDL`, which includes dropping the guard_version column) or an update of guard_version alone
    (migration 692). A VALUES list with a row the reader does not parse, a delete of a key not guarded at that point,
    an insert that yields no key and any write inside a DO block or a function body raise too.
    A later insert of a deleted key clears its retirement. Not read: dynamic SQL and psql includes (the guard is a tripwire).
    """
    guarded: dict[str, str] = {}
    retired: set[str] = set()
    for name, text in _guard_files(MIGRATIONS) if files is None else files:
        stash: dict[str, dict[str, str] | GuardFoldError] = {}
        for statement, _ in _scan(text):
            st = re.sub(r"\s*\.\s*", ".", statement.replace('"', "")).strip()
            if not st:
                continue
            if not _GUARD_WORD.search(st):
                vals = _VALUES_INSERT.search(st)
                for w in _ANY_WRITE_TARGET.finditer(
                    st
                ):  # a seed table written any way but a parsed VALUES insert
                    t = w.group(2).lower()
                    if not (
                        vals
                        and t == vals.group(1).lower()
                        and w.group(1).upper().startswith("INSERT")
                    ):
                        stash[t] = GuardFoldError(
                            f"{name}: seed table {t} is written by a shape the fold cannot read: {st[:120]!r}"
                        )
                if vals:
                    t = vals.group(1).lower()
                    try:
                        seed: dict[str, str] | GuardFoldError = _values_rows(st, vals, name)
                    except GuardFoldError as exc:
                        seed = exc  # raised only if a guard insert selects from this table
                    prior = stash.get(t)
                    if isinstance(prior, GuardFoldError):
                        pass
                    elif isinstance(seed, dict) and isinstance(prior, dict):
                        prior.update(seed)
                    else:
                        stash[t] = seed
                continue
            if _GUARD_INSERT.match(st):
                if _SET_OPERATION.search(st) or _DO_UPDATE.search(st):
                    raise GuardFoldError(
                        f"{name}: an insert into config_guarded_key with a set operation, an outer join or DO UPDATE: {st[:120]!r}"
                    )
                if (m := _VALUES_INSERT.search(st)) and m.group(1).lower() == "config_guarded_key":
                    rows = _values_rows(st, m, name)
                elif (f := _GUARD_INSERT_FROM.search(st)) and f.group(1).lower() in stash:
                    rows = stash[f.group(1).lower()]
                    if isinstance(rows, GuardFoldError):
                        raise rows
                else:
                    raise GuardFoldError(
                        f"{name}: an insert into config_guarded_key the fold cannot read: {st[:120]!r}"
                    )
                if not rows:
                    raise GuardFoldError(
                        f"{name}: an insert into config_guarded_key that names no key"
                    )
                for key, group in rows.items():
                    guarded.setdefault(key, group)
                    retired.discard(key)
            elif _GUARD_VERSION_UPDATE.match(st) and not _KEY_ASSIGN.search(st):
                continue  # migration 692's backfill of guard_version moves no key in or out of the set
            elif m := _GUARD_DELETE_IN.match(st):
                keys = _KEY_LITERAL.findall(m.group(1))
                if not keys:
                    raise GuardFoldError(
                        f"{name}: a delete from config_guarded_key with an empty IN list"
                    )
                for key in keys:
                    if key not in guarded:
                        raise GuardFoldError(
                            f"{name}: deletes {key}, which is not guarded at that point"
                        )
                    del guarded[key]
                    retired.add(key)
            elif _GUARD_BODY.match(st):
                if _GUARD_WRITE_TARGET.search(
                    st
                ):  # a block or function that writes the table is never read
                    raise GuardFoldError(
                        f"{name}: a block or function writes config_guarded_key: {st[:120]!r}"
                    )
            elif not (_harmless_ddl(st) or st[:6].upper() == "SELECT"):
                raise GuardFoldError(
                    f"{name}: a statement naming config_guarded_key the fold cannot classify: {st[:120]!r}"
                )
    return GuardFold(guarded, frozenset(retired))


def retired_guarded() -> set[str]:
    """Keys a migration after the guard deletes from config_guarded_key and none re-inserts (todo 813)."""
    return set(guard_fold().retired)


def missing_guarded(live_keys: Iterable[str], expected: Iterable[str] | None = None) -> list[str]:
    """Keys the migrations leave guarded (the fold) that config_guarded_key no longer holds (a deleted or emptied table)."""
    want = guard_fold().guarded if expected is None else set(expected)
    return sorted(set(want) - set(live_keys))


def audit(
    rows: Iterable[tuple[str, int, str, str]],
    files: Mapping[str, list[Path]],
    *,
    post_guard: bool = True,
) -> list[Finding]:
    """Findings for (key, version, changed_by, value) rows; post_guard False is the lenient legacy disclosure."""
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()

    def add(key: str, version: int, by: str, problem: str) -> None:
        findings.append(Finding(key, version, by, problem))

    for key, version, changed_by, value in rows:
        m = _LABEL.match(changed_by)
        if m is None:
            add(
                key,
                version,
                changed_by,
                "not a migration label (a guard bypass, or written before the trigger)",
            )
            continue
        kind, number, tail = m.group(1), m.group(2), m.group(3)
        if number is not None and tail:
            add(key, version, changed_by, "label has text after the migration number")
            continue
        if number is None:
            add(key, version, changed_by, "bare label, no migration number")
            continue
        n = number.lstrip("0") or "0"
        if kind == "history_backfill":
            real = LEGACY_BACKFILL.get(n)
            if post_guard:
                add(
                    key,
                    version,
                    changed_by,
                    "a backfill label after the guard (the backfill ran once, in 632)",
                )
            elif real is None or not any(
                _WRITES_HISTORY.search(_text(p)) for p in files.get(real, [])
            ):
                add(key, version, changed_by, f"no known backfill {number}")
            continue
        if post_guard:
            if int(n) < GUARD_MIGRATION:
                add(
                    key,
                    version,
                    changed_by,
                    f"migration {number} predates the guard ({GUARD_MIGRATION})",
                )
                continue
            if (key, n) in seen:
                add(key, version, changed_by, "the same (key, label) pair twice")
                continue
            seen.add((key, n))
        candidates = files.get(number.zfill(3)) or files.get(number) or []
        if not candidates:
            add(key, version, changed_by, f"no committed migration {number}")
        elif not any(_writes_key(_text(p), key, value if post_guard else None) for p in candidates):
            add(key, version, changed_by, f"migration {number} does not write the key and value")
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--live", action="store_true", required=True, help="read config_history from the database"
    )
    ap.add_argument("--list", action="store_true", help="print every finding")
    ap.add_argument(
        "--write-values",
        action="store_true",
        help="write research/apr_guarded_values.json from the live config_state (read only on the database); use it only to reconcile a migration already applied, never to clear a refusal caused by a hand edit; review the diff, then commit",
    )
    args = ap.parse_args(argv)
    if args.write_values:
        return write_values_live()
    return audit_live(list_findings=args.list)


def _connect(dsn: str | None):
    import psycopg  # noqa: PLC0415

    sys.path.insert(0, str(REPO_ROOT))
    from src.config.settings import Settings  # noqa: PLC0415

    return psycopg.connect(
        dsn or Settings().database_url, options="-c default_transaction_read_only=on"
    )


def _state_values(conn, keys: Iterable[str]) -> dict[str, str]:
    cur = conn.execute(
        "SELECT config_key, config_value FROM config_state WHERE config_key = ANY(%s)",
        (sorted(keys),),
    )
    return {k: v for k, v in cur}


def write_values_live(dsn: str | None = None) -> int:
    """Write the committed guarded values from the live config_state for every key the migrations leave guarded."""
    try:
        expected = guard_fold().guarded
        with _connect(dsn) as conn:
            values = _state_values(conn, expected)
    except (
        Exception
    ) as exc:  # noqa: BLE001 (any import, fold or database failure is an environment failure)
        print(f"environment failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3
    write_committed_values(values)
    print(f"wrote {len(values)} guarded values of {len(expected)} keys to {VALUES_FILE}")
    return 0


def require_clean_guard(dsn: str | None = None) -> None:
    """Refuse a counted run's start unless the live audit is clean (todo 818 item 1b): an unexplained
    row on a guarded key, a missing guarded key and an unreachable database all stop it."""
    code = audit_live(list_findings=True, out=sys.stderr, dsn=dsn)
    if code != 0:
        raise SystemExit(
            f"the APR guard audit failed (exit {code}): a counted run starts only on a clean "
            "`tools/check_apr_guard.py --live`"
        )


def audit_live(*, list_findings: bool = False, out=None, dsn: str | None = None) -> int:
    """The live audit (read only): 0 clean, 1 an unexplained row or a missing guarded key, 3 an
    environment failure. A counted run's launcher calls it at start and refuses on any non-zero
    exit (todo 818 item 1b); its lines go to `out` (default stdout). It also compares each guarded key's config_state value
    with research/apr_guarded_values.json (todo 818 item 3) and judges history rows by guard_version once migration 692
    is applied. `dsn` is the database the run
    will use (default: Settings). The migration files judged are this tree's: a tree older than a
    migration that writes or retires a guarded key refuses until it is rebased."""
    out = out if out is not None else sys.stdout
    try:
        fold = guard_fold()
        expected = fold.guarded
        with _connect(dsn) as conn:
            flag = conn.execute(_HAS_GUARD_VERSION_SQL).fetchone()
            by_version = bool(flag and flag[0])
            guarded = [r[0] for r in conn.execute("SELECT config_key FROM config_guarded_key")]
            rows = [(k, int(v), by, val) for k, v, by, val in conn.execute(_rows_sql(by_version))]
            legacy_all = [
                (k, int(v), by, bool(cur))
                for k, v, by, cur in conn.execute(_legacy_sql(by_version))
            ]
            state = _state_values(conn, expected)
    except (
        Exception
    ) as exc:  # noqa: BLE001 (any import or database failure is an environment failure)
        print(f"environment failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3
    missing = missing_guarded(guarded, expected)
    unfolded = unfolded_guarded(guarded, fold)
    files = migration_files()
    findings = audit(rows, files)
    committed = load_committed_values()
    if committed is None:
        findings.append(
            Finding(str(VALUES_FILE.name), 0, "", "committed guarded values file is missing")
        )
        diffs: list[Finding] = []
    else:
        diffs = compare_values(state, committed, expected)
        findings += diffs
    legacy = [(k, v, by, "") for k, v, by, _ in legacy_all]
    current = {(k, v) for k, v, _, cur in legacy_all if cur}
    labelled = [r for r in legacy if _LABEL.match(r[2])]
    labelled_bad = audit(labelled, files, post_guard=False)
    current_bad = [
        f for f in audit(legacy, files, post_guard=False) if (f.key, f.version) in current
    ]
    if list_findings:
        for f in findings:
            print(f"{f.key} v{f.version} {f.changed_by}: {f.problem}", file=out)
        for key in missing:
            print(f"{key}: missing from config_guarded_key", file=out)
        for key in unfolded:
            print(f"{key}: guarded live but unknown to the migrations' fold", file=out)
    print(
        f"{len(rows)} history rows on guarded keys since the guard; {len(findings)} not explained",
        file=out,
    )
    print(
        f"{len(diffs)} guarded keys whose current value is neither the committed one nor written by a committed migration "
        f"(judged by {'guard_version' if by_version else 'the guard timestamp window'})",
        file=out,
    )
    print(
        f"{len(missing)} keys the migrations leave guarded (migration {GUARD_MIGRATION} on) missing from config_guarded_key",
        file=out,
    )
    print(
        f"{len(unfolded)} live guarded keys neither guarded nor retired by the migrations' fold (an under-read)",
        file=out,
    )
    print(
        f"disclosure: {len(labelled_bad)} of {len(labelled)} legacy migration-labelled rows on guarded keys "
        "(written before the guard, not judged) name no committed migration that writes the key",
        file=out,
    )
    print(
        f"disclosure: {len(current_bad)} of {len(current)} current values (the rows that feed a run today) "
        "are unexplained, whatever their label",
        file=out,
    )
    return 1 if findings or missing or unfolded else 0


if __name__ == "__main__":
    raise SystemExit(main())
