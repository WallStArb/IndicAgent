"""Fake config_state rows in the shape src/config/apr_read.py selects (todo 700).

A fake APR is a {key: value} dict. `apr_rows` turns it into (config_key, config_value,
value_type) tuples for a psycopg cursor fake and `apr_records` into dicts for an asyncpg fake.
Each value is stored as `encode_value` would store it under the key's schema type (or, for a key
no migration seeds, the type its form implies), so a fake can never hold text the real decoder
would refuse.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from src.config.config_schema import encode_value
from tests.unit._apr_value_types import migration_value_types


def apr_value_type(value: Any) -> str:
    """The schema type a fake value implies: a Python value by its class, a string by its form
    ('true'/'false' a bool, an integer an int, a number a float, a JSON array or object json)."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, (list, dict)):
        return "json"
    text = str(value).strip()
    if text.lower() in ("true", "false"):
        return "bool"
    for value_type, parse in (("int", int), ("float", float)):
        try:
            parse(text)
        except ValueError:
            continue
        return value_type
    if text[:1] in ("[", "{"):
        try:
            json.loads(text)
        except ValueError:
            return "str"
        return "json"
    return "str"


def apr_rows(apr: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(config_key, config_value, value_type) per key, the psycopg row shape. A key the
    migrations seed takes its real schema type, so a fake serves what the database would; only
    a key no migration seeds falls back to the type its value's form implies."""
    schema = migration_value_types()
    rows = []
    for key, value in apr.items():
        value_type = schema.get(key) or apr_value_type(value)
        rows.append((key, encode_value(value, value_type), value_type))
    return rows


def apr_records(apr: Mapping[str, Any]) -> list[dict[str, str]]:
    """The same rows as asyncpg-style records (dicts keyed by column name)."""
    return [
        {"config_key": key, "config_value": text, "value_type": value_type}
        for key, text, value_type in apr_rows(apr)
    ]
