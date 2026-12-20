#!/usr/bin/env python3
"""Audit of the APR writer guard (migration 689, todo 812): a migration label must name a real migration.

`changed_by` is free text, so the trigger on config_history accepts the string `migration_999` from
anyone. This audit closes that after the fact: for every guarded key (config_guarded_key), each
config_history row written after the guard (from the earliest config_guarded_key.created_at; older rows
predate the trigger and many name migration files that no longer exist) must carry a migration label, and that label (migration_NNN, migration:NNN, migration-NNN)
must match a committed file production/migrations/NNN_*.sql with a statement that WRITES the key (a write to
config_history or config_state naming it); a file that only lists the key, as 689's guard seed lists all of them,
does not explain a row. A history_backfill_NNN label must match a committed migration NNN that writes history.
The label must be exactly the label and the number, with nothing after it (the trigger accepts trailing text; the
audit does not). A bare `migration` label cannot be checked and is listed.

    python tools/check_apr_guard.py --live        # read only; exit 1 on a row with no matching file
    python tools/check_apr_guard.py --live --list # print every finding

Exit codes: 0 clean, 1 a row no committed migration explains, 3 environment failure.
"""

from __future__ import annotations

import argparse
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


def _writes_key(text: str, key: str) -> bool:
    """A statement of the migration that writes config_history or config_state and names the key."""
    return any(_WRITES.search(st) and key in st for st in text.split(";"))


_ROWS_SQL = (
    "SELECT h.config_key, h.version, h.changed_by FROM config_history h "
    "JOIN config_guarded_key k USING (config_key) "
    "WHERE h.timestamp >= (SELECT min(created_at) FROM config_guarded_key) "
    "ORDER BY h.config_key, h.version"
)


# Rows written before the guard: not judged, but their unexplained count is always printed (129 of 244 on
# 2026-12-19: deleted migration files, and keys built in a loop inside a migration).
_LEGACY_SQL = (
    "SELECT h.config_key, h.version, h.changed_by, "
    "h.version = (SELECT max(c.version) FROM config_history c WHERE c.config_key = h.config_key) "
    "FROM config_history h "
    "JOIN config_guarded_key k USING (config_key) "
    "WHERE h.changed_by ~ '^(migration|history_backfill)' "
    "AND h.timestamp < (SELECT min(created_at) FROM config_guarded_key) "
    "ORDER BY h.config_key, h.version"
)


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


def audit(rows: Iterable[tuple[str, int, str]], files: Mapping[str, list[Path]]) -> list[Finding]:
    findings = []
    for key, version, changed_by in rows:
        m = _LABEL.match(changed_by)
        if m is None:
            findings.append(
                Finding(
                    key,
                    version,
                    changed_by,
                    "not a migration label (a guard bypass, or written before the trigger)",
                )
            )
            continue
        kind, number, tail = m.group(1), m.group(2), m.group(3)
        if number is not None and tail:
            findings.append(
                Finding(key, version, changed_by, "label has text after the migration number")
            )
            continue
        if number is None:
            findings.append(Finding(key, version, changed_by, "bare label, no migration number"))
            continue
        candidates = files.get(number.zfill(3)) or files.get(number) or []
        if not candidates:
            findings.append(Finding(key, version, changed_by, f"no committed migration {number}"))
        elif kind == "migration" and not any(
            _writes_key(p.read_text(encoding="utf-8", errors="ignore"), key) for p in candidates
        ):
            findings.append(
                Finding(key, version, changed_by, f"migration {number} does not write the key")
            )
        elif kind == "history_backfill" and not any(
            _WRITES_HISTORY.search(p.read_text(encoding="utf-8", errors="ignore"))
            for p in candidates
        ):
            findings.append(
                Finding(key, version, changed_by, f"migration {number} writes no history")
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--live", action="store_true", required=True, help="read config_history from the database"
    )
    ap.add_argument("--list", action="store_true", help="print every finding")
    args = ap.parse_args(argv)
    try:
        import psycopg  # noqa: PLC0415

        sys.path.insert(0, str(REPO_ROOT))
        from src.config.settings import Settings  # noqa: PLC0415

        with psycopg.connect(
            Settings().database_url, options="-c default_transaction_read_only=on"
        ) as conn:
            rows = [(k, int(v), by) for k, v, by in conn.execute(_ROWS_SQL)]
            legacy_all = [(k, int(v), by, bool(cur)) for k, v, by, cur in conn.execute(_LEGACY_SQL)]
            legacy = [row[:3] for row in legacy_all]
            current = {(k, v) for k, v, _, cur in legacy_all if cur}
    except (
        Exception
    ) as exc:  # noqa: BLE001 (any import or database failure is an environment failure)
        print(f"environment failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3
    findings = audit(rows, migration_files())
    legacy_findings = audit(legacy, migration_files())
    legacy_unexplained = len(legacy_findings)
    legacy_current = sum(1 for f in legacy_findings if (f.key, f.version) in current)
    if args.list:
        for f in findings:
            print(f"{f.key} v{f.version} {f.changed_by}: {f.problem}")
    print(
        f"{len(rows)} history rows on guarded keys since the guard; {len(findings)} not explained"
    )
    print(
        f"disclosure: {legacy_unexplained} of {len(legacy)} legacy migration-labelled rows on guarded keys "
        "(written before the guard, not judged) name no committed migration that writes the key"
    )
    print(
        f"disclosure: {legacy_current} of those are the key's current value (the rows that feed a run today)"
    )
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
