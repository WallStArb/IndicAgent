#!/usr/bin/env python3
"""Audit of the APR writer guard (migration 689, todo 812): a migration label must name a real migration.

`changed_by` is free text, so the trigger on config_history accepts the string `migration_999` from
anyone. This audit closes that after the fact: for every guarded key (config_guarded_key), each
config_history row written after the guard (from the earliest config_guarded_key.created_at; older rows
predate the trigger and many name migration files that no longer exist) must carry a migration label, and that label (migration_NNN, migration:NNN, migration-NNN)
must match a committed file production/migrations/NNN_*.sql that mentions the key. A history_backfill_NNN
label must match the committed migration NNN. A bare `migration` label cannot be checked and is listed.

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

_LABEL = re.compile(r"^(migration|history_backfill)[_:-]?([0-9]+)?")

_ROWS_SQL = (
    "SELECT h.config_key, h.version, h.changed_by FROM config_history h "
    "JOIN config_guarded_key k USING (config_key) "
    "WHERE h.timestamp >= (SELECT min(created_at) FROM config_guarded_key) "
    "ORDER BY h.config_key, h.version"
)


# Rows written before the guard: not judged, but their unexplained count is always printed (129 of 244 on
# 2026-12-19: deleted migration files, and keys built in a loop inside a migration).
_LEGACY_SQL = (
    "SELECT h.config_key, h.version, h.changed_by FROM config_history h "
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
        kind, number = m.group(1), m.group(2)
        if number is None:
            findings.append(Finding(key, version, changed_by, "bare label, no migration number"))
            continue
        candidates = files.get(number.zfill(3)) or files.get(number) or []
        if not candidates:
            findings.append(Finding(key, version, changed_by, f"no committed migration {number}"))
        elif kind == "migration" and not any(
            key in p.read_text(encoding="utf-8", errors="ignore") for p in candidates
        ):
            findings.append(
                Finding(key, version, changed_by, f"migration {number} does not mention the key")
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
            legacy = [(k, int(v), by) for k, v, by in conn.execute(_LEGACY_SQL)]
    except (
        Exception
    ) as exc:  # noqa: BLE001 (any import or database failure is an environment failure)
        print(f"environment failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3
    findings = audit(rows, migration_files())
    legacy_unexplained = len(audit(legacy, migration_files()))
    if args.list:
        for f in findings:
            print(f"{f.key} v{f.version} {f.changed_by}: {f.problem}")
    print(
        f"{len(rows)} history rows on guarded keys since the guard; {len(findings)} not explained"
    )
    print(
        f"disclosure: {legacy_unexplained} of {len(legacy)} legacy migration-labelled rows on guarded keys "
        "(written before the guard, not judged) name no committed migration that mentions the key"
    )
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
