"""CI guard: no new raw reader of `config_value` outside this checked-in allow-list (todo 700).

An APR value is text in config_state; its type is `config_schema.value_type`. A reader that
casts the text itself (`float(row[0])`, `json.loads`, `== "true"`, `config_value::int`) can
disagree with the writer (todo 697's `encode_value`) and with every other reader. Every reader
goes through `src/config/apr_read.py` (or ConfigService), where `decode_value` parses by type.
A new file naming `config_value` fails here unless the allow-list says why it needs the column.

CI-clean: no DB, no network; a filesystem grep.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from tests.unit._source_grep_helpers import (
    assert_allow_list_has_no_stale_entries,
    assert_no_unlisted_references,
    find_pattern_references,
)

_REPO_ROOT = Path(__file__).parent.parent.parent
_COLUMN_PATTERN = re.compile(r"\bconfig_value\b")
_SQL_CAST_PATTERN = re.compile(r"\bconfig_value\s*::")
_SEARCH_DIRS = ("services", "src", "scripts", "tools")

# (file, reason): every file naming the column must appear here with a real reason.
_ALLOW_LIST: dict[str, str] = {
    "src/config/apr_read.py": "THE reader: selects value and value_type, decodes by type.",
    "src/config/config_service.py": "The APR writer and its cache reader (decode_value).",
    "src/config/config_consumer.py": "Kafka config updates: the payload's text, decode_value.",
    "src/config/outbox_publisher.py": "Transport: forwards the stored text; the consumer decodes.",
    "src/core/stream_keys.py": "The config-update message schema (documentation of the payload).",
    "services/batch_support/db.py": "load_config_service_sync fills a ConfigService cache via "
    "decode_value.",
    "tools/forward_span_guard.py": "todo 536's hook reads its table list and oos_start in one "
    "SQL statement (see _SQL_CAST_EXEMPT).",
    "scripts/research/determinism/results.py": "A frozen snapshot records (text, value_type) "
    "pairs; repro_frozen decodes them with decode_value.",
}


@functools.cache
def _hits() -> dict[str, int]:
    return find_pattern_references(_REPO_ROOT, _SEARCH_DIRS, _COLUMN_PATTERN)


def test_every_config_value_reader_is_on_the_allow_list():
    assert_no_unlisted_references(
        _hits(),
        _ALLOW_LIST,
        what="raw config_value readers",
        remedy="Read APR through src/config/apr_read.py (read_apr, read_apr_value or their async "
        "siblings), which decodes each value by its schema type.",
    )


def test_allow_list_has_no_stale_entries():
    assert_allow_list_has_no_stale_entries(_hits(), _ALLOW_LIST)


# (file, reason): a file allowed to cast config_value in SQL. MAY ONLY SHRINK.
_SQL_CAST_EXEMPT: dict[str, str] = {
    "tools/forward_span_guard.py": "todo 536's PreToolUse hook: one statement under a 15 s hook "
    "budget expands the json table list (jsonb_each) and the views over it (pg_depend); a session "
    "does not edit hook code, so its move onto apr_read is the lead's call (reported 2026-11-29).",
}


def test_no_sql_casts_config_value():
    """`config_value::int` parses in SQL by a rule no other reader shares; even an allow-listed
    file must decode in Python, unless _SQL_CAST_EXEMPT names it with a reason."""
    casts = find_pattern_references(_REPO_ROOT, _SEARCH_DIRS, _SQL_CAST_PATTERN)
    unexempt = {path: n for path, n in casts.items() if path not in _SQL_CAST_EXEMPT}
    assert not unexempt, f"SQL casts of config_value: {unexempt}"
    stale = sorted(set(_SQL_CAST_EXEMPT) - set(casts))
    assert not stale, f"stale _SQL_CAST_EXEMPT entries: {stale}"
