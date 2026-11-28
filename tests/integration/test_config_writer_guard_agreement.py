"""Integration test: the Python writer and reader agree with the APR guard of migration 632 (todos 696, 697).

What `validate_value` accepts, it stores as `encoded`, and the trigger's `fn_config_value_problem`
accepts that text (a refusal would surface only at write time). What the trigger accepts as stored
text, `decode_value` reads back (a reader never meets a stored value it cannot parse). The trigger
is stricter on raw text (`+5`, ` 5` and `1_000` are refused as int), and the writer canonicalizes
those, so the two directions are judged separately. Every case runs in a rolled-back transaction.

Runs against indicagent_test (migrations replayed by tests/integration/conftest.py).
Run: pytest tests/integration/test_config_writer_guard_agreement.py -m integration
"""

from __future__ import annotations

from typing import Any

import pytest

from src.config.config_schema import ConfigSchemaEntry, decode_value, validate_value
from tests.integration.conftest import connect

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

_KEY = "zz.guard.agreement"

# (value_type, min, max, allowed, value): a raw input to the writer, and as text a stored value
_CASES: list[tuple[str, float | None, float | None, list[str] | None, Any]] = [
    ("int", 0.0, 10.0, None, 5),
    ("int", 0.0, 10.0, None, "5"),
    ("int", 0.0, 10.0, None, "11"),
    ("int", None, None, None, "+5"),
    ("int", None, None, None, " 5"),
    ("int", None, None, None, "1_000"),
    ("int", None, None, None, True),
    ("float", None, None, None, 0.25),
    ("float", None, None, None, "1e-5"),
    ("float", None, None, None, 3),
    ("float", None, None, None, "NaN"),
    ("float", None, None, None, "Infinity"),
    ("float", None, None, None, "-inf"),
    ("bool", None, None, None, True),
    ("bool", None, None, None, "TRUE"),
    ("bool", None, None, None, "0"),
    ("bool", None, None, None, "yes"),
    ("json", None, None, None, {"5m": [6, 12, 39]}),
    ("json", None, None, None, '{"a": 1}'),
    ("json", None, None, None, "{'a': 1}"),
    ("str", None, None, ["a", "b"], "A"),
    ("str", None, None, ["a", "b"], "c"),
    ("string", None, None, None, "anything"),
]


def _guard_problem(cur, value_type, low, high, allowed, text: str) -> str | None:
    cur.execute(
        "INSERT INTO config_schema (config_key, value_type, min_value, max_value, allowed_values, "
        "description) VALUES (%s, %s, %s, %s, %s, 'agreement test') ON CONFLICT DO NOTHING",
        (_KEY, value_type, low, high, allowed),
    )
    cur.execute("SELECT fn_config_value_problem(%s, %s)", (_KEY, text))
    return cur.fetchone()[0]


@pytest.mark.parametrize(("value_type", "low", "high", "allowed", "value"), _CASES)
def test_what_the_writer_stores_the_guard_accepts(value_type, low, high, allowed, value):
    entry = ConfigSchemaEntry(
        config_key=_KEY,
        value_type=value_type,
        min_value=low,
        max_value=high,
        allowed_values=allowed,
    )
    result = validate_value(value, entry)
    if not result.valid:
        return
    assert result.encoded is not None
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        assert _guard_problem(cur, value_type, low, high, allowed, result.encoded) is None
        conn.rollback()


@pytest.mark.parametrize(("value_type", "low", "high", "allowed", "value"), _CASES)
def test_what_the_guard_accepts_the_reader_parses(value_type, low, high, allowed, value):
    if not isinstance(value, str):
        return
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        problem = _guard_problem(cur, value_type, low, high, allowed, value)
        conn.rollback()
    if problem is None:
        decode_value(value, value_type)  # raises on a text the reader cannot parse
