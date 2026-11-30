"""Read APR values decoded by their schema type: the one read path outside ConfigService (todo 700).

Every reader of config_state outside src/config goes through these functions, so a stored value
reaches code only after `decode_value` has parsed it as its `config_schema.value_type` (a bool is
a bool, a json key a list or dict, a float a finite float). A value that does not parse raises,
never falls back to the raw text. tests/unit/test_apr_read_boundary.py refuses a new raw reader.

psycopg (sync, a cursor) and asyncpg (async, a connection or pool) each get a function pair:
`read_apr*` returns {key: value} for the keys that exist (missing keys are absent), and
`read_apr_value*` returns one key's value, or `default` when the key is unset (KeyError when no
default is given).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from src.config.config_schema import decode_value

_MISSING: Any = object()

_SELECT = (
    "SELECT s.config_key, s.config_value, c.value_type "
    "FROM config_state s JOIN config_schema c USING (config_key) "
)
APR_BY_KEYS_SQL = _SELECT + "WHERE s.config_key = ANY(%s)"
APR_BY_KEYS_ASYNC_SQL = _SELECT + "WHERE s.config_key = ANY($1::text[])"
APR_BY_PATTERNS_ASYNC_SQL = _SELECT + "WHERE s.config_key LIKE ANY($1::text[])"
APR_BY_PATTERNS_SQL = _SELECT + "WHERE s.config_key LIKE ANY(%s)"


def _decoded(rows: Iterable[Any]) -> dict[str, Any]:
    return {key: decode_value(value, value_type) for key, value, value_type in rows}


def _one(values: dict[str, Any], key: str, default: Any) -> Any:
    if key in values:
        return values[key]
    if default is _MISSING:
        raise KeyError(f"APR key {key!r} is not set in config_state")
    return default


def read_apr(cur: Any, keys: Iterable[str] = (), patterns: Iterable[str] = ()) -> dict[str, Any]:
    """{key: decoded value} for the named keys, or for the keys matching SQL LIKE patterns."""
    keys, patterns = list(keys), list(patterns)
    if bool(keys) == bool(patterns):
        raise ValueError("read_apr takes keys or patterns, exactly one of them")
    cur.execute(APR_BY_KEYS_SQL if keys else APR_BY_PATTERNS_SQL, (keys or patterns,))
    return _decoded(cur.fetchall())


def read_apr_value(cur: Any, key: str, default: Any = _MISSING) -> Any:
    """One key's decoded value; `default` when unset, KeyError when unset and no default."""
    return _one(read_apr(cur, [key]), key, default)


async def read_apr_async(
    conn: Any, keys: Iterable[str] = (), patterns: Iterable[str] = ()
) -> dict[str, Any]:
    """The asyncpg sibling of read_apr (`conn` is a connection or a pool)."""
    keys, patterns = list(keys), list(patterns)
    if bool(keys) == bool(patterns):
        raise ValueError("read_apr_async takes keys or patterns, exactly one of them")
    rows = await conn.fetch(
        APR_BY_KEYS_ASYNC_SQL if keys else APR_BY_PATTERNS_ASYNC_SQL, keys or patterns
    )
    return _decoded((r["config_key"], r["config_value"], r["value_type"]) for r in rows)


def apr_int(value: Any) -> int:
    """An int-typed APR value: a decoded int passes, raw text is decoded as int. A float or a bool
    raises, never truncates (`int(float(x))` would turn a mis-typed 60.5 into 60)."""
    if isinstance(value, str):
        value = decode_value(value, "int")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise TypeError(f"expected an int APR value, got {type(value).__name__} {value!r}")


async def read_apr_value_async(conn: Any, key: str, default: Any = _MISSING) -> Any:
    """The asyncpg sibling of read_apr_value."""
    return _one(await read_apr_async(conn, [key]), key, default)
