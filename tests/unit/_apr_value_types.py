"""Each APR key's config_schema.value_type as the migrations leave it (todo 700).

CI-clean: parses production/migrations in order, no database. Every config_schema INSERT names
(config_key, value_type, ...) first, so each VALUES tuple opens with the two literals; a later
INSERT (an ON CONFLICT upsert) or an UPDATE ... SET value_type overrides an earlier one (a
`WHERE value_type = ...` rename applies to the keys it names, or to every key when it names none),
and a `SET config_key` rename carries the type to the new name. Only keys _migration_catalog
counts as standing are returned, so a retired or renamed-away key is absent, never "seeded". Keys
a migration builds by string concatenation are invisible here, as in _migration_catalog.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from tests.unit._migration_catalog import (
    MIGRATIONS_DIR,
    catalog,
    migration_files,
    strip_sql_comments,
)

# A statement runs to the next `;` outside a string literal ('' is an escaped quote).
_STATEMENT = re.compile(r"(?:[^;']|'(?:[^']|'')*')+;?", re.S)
_INSERT = re.compile(r"INSERT\s+INTO\s+config_schema\s*\(\s*config_key\s*,\s*value_type\b", re.I)
_TUPLE = re.compile(r"\(\s*'([^']+)'\s*,\s*'([A-Za-z]+)'")
_SET_TYPE = re.compile(r"UPDATE\s+config_schema\s+SET\s+value_type\s*=\s*'([A-Za-z]+)'", re.I)
_WHERE_KEY = re.compile(r"WHERE\s+config_key\s*=\s*'([^']+)'", re.I)
_WHERE_KEYS_IN = re.compile(r"WHERE\s+config_key\s+IN\s*\(([^)]*)\)", re.I)
_WHERE_TYPE = re.compile(r"WHERE\s+value_type\s*=\s*'([A-Za-z]+)'", re.I)
_DELETE = re.compile(r"DELETE\s+FROM\s+config_schema\b", re.I)
_RENAME = re.compile(
    r"UPDATE\s+config_schema\s+SET\s+config_key\s*=\s*'([^']+)'\s+WHERE\s+config_key\s*=\s*'([^']+)'",
    re.I,
)


@functools.cache
def migration_value_types(migrations_dir: Path = MIGRATIONS_DIR) -> dict[str, str]:
    """{config_key: value_type} after every migration, in migration order."""
    types: dict[str, str] = {}
    files = migration_files(migrations_dir)
    for path in files:
        sql = strip_sql_comments(path.read_text())
        for match in _STATEMENT.finditer(sql):
            statement = match.group(0)
            if _INSERT.search(statement):
                for key, value_type in _TUPLE.findall(statement):
                    types[key] = value_type.lower()
            elif rename := _RENAME.search(statement):
                new_key, old_key = rename.groups()
                if old_key in types:
                    types[new_key] = types.pop(old_key)
            elif set_type := _SET_TYPE.search(statement):
                new = set_type.group(1).lower()
                named = [key for key in _keys_named(statement) if key in types]
                if where_type := _WHERE_TYPE.search(statement):
                    old = where_type.group(1).lower()
                    scope = named or list(types)
                    types.update({k: new for k in scope if types[k] == old})
                else:
                    types.update({k: new for k in named})
            elif _DELETE.search(statement):
                for key in _keys_named(statement):
                    types.pop(key, None)
    standing = catalog(files)[1]
    return {key: value_type for key, value_type in types.items() if key in standing}


def _keys_named(statement: str) -> list[str]:
    keys = _WHERE_KEY.findall(statement)
    for group in _WHERE_KEYS_IN.findall(statement):
        keys.extend(re.findall(r"'([^']+)'", group))
    return keys
