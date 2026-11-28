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

# (value_type, min, max, allowed, value): raw inputs the writer accepts
_WRITER_ACCEPTS: list[tuple[str, float | None, float | None, list[str] | None, Any]] = [
    ("int", 0.0, 10.0, None, 5),
    ("int", 0.0, 10.0, None, "5"),
    ("int", None, None, None, "+5"),
    ("int", None, None, None, " 5"),
    ("int", None, None, None, "1_000"),
    ("float", 0.0, 1.0, None, 0.25),
    ("float", None, None, None, "1e-5"),
    ("float", None, None, None, 3),
    ("bool", None, None, None, True),
    ("bool", None, None, None, "TRUE"),
    ("bool", None, None, None, "0"),
    ("json", None, None, None, {"5m": [6, 12, 39], "x": 0.1}),
    ("json", None, None, None, '{"a": 1}'),
    ("str", None, None, ["a", "b"], "A"),
    ("string", None, None, None, "anything"),
]

# (value_type, stored text) the guard accepts. Known gap, not listed: jsonb accepts a number beyond
# a finite float (1e400), which decode_value refuses; neither writer can store one.
_GUARD_ACCEPTS: list[tuple[str, str]] = [
    ("int", "5"),
    ("int", "007"),
    ("int", "-0"),
    ("float", "0.25"),
    ("float", "1e-5"),
    ("float", "1e300"),
    ("bool", "true"),
    ("bool", "TRUE"),
    ("bool", "0"),
    ("json", '{"a": [1, 2.5, null, true]}'),
    ("json", "[]"),
    ("str", "A"),
    ("string", ""),
]


def _guard_problem(cur, value_type, low, high, allowed, text: str) -> str | None:
    cur.execute(
        "INSERT INTO config_schema (config_key, value_type, min_value, max_value, allowed_values, "
        "description) VALUES (%s, %s, %s, %s, %s, 'agreement test') ON CONFLICT DO NOTHING",
        (_KEY, value_type, low, high, allowed),
    )
    cur.execute("SELECT fn_config_value_problem(%s, %s)", (_KEY, text))
    return cur.fetchone()[0]


@pytest.mark.parametrize(("value_type", "low", "high", "allowed", "value"), _WRITER_ACCEPTS)
def test_what_the_writer_stores_the_guard_accepts(value_type, low, high, allowed, value):
    entry = ConfigSchemaEntry(
        config_key=_KEY,
        value_type=value_type,
        min_value=low,
        max_value=high,
        allowed_values=allowed,
    )
    result = validate_value(value, entry)
    assert result.valid and result.encoded is not None, result.reason
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        assert _guard_problem(cur, value_type, low, high, allowed, result.encoded) is None
        conn.rollback()


@pytest.mark.parametrize(("value_type", "text"), _GUARD_ACCEPTS)
def test_what_the_guard_accepts_the_reader_parses(value_type, text):
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        assert _guard_problem(cur, value_type, None, None, None, text) is None
        conn.rollback()
    decode_value(text, value_type)  # raises on a text the reader cannot parse
