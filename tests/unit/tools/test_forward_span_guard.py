"""tools/forward_span_guard.py (todo 536): the tripwire against careless forward-span reads by agent
sessions. Decisions through `judge`; the hook edge through `main` with a fake database. Scope is
careless shapes only (lead ruling 2026-11-29); deliberate evasion is out of scope (ledger 2026-11-29a).
"""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.config.apr_read import APR_BY_KEYS_SQL
from src.core.service_utils import format_iso_ts
from tests.unit._apr_rows import apr_rows
from tools import forward_span_guard as guard

OOS = datetime(2025, 12, 24, 5, 15, tzinfo=UTC)
TABLES: dict[str, tuple[str, bool] | None] = {
    "feature_vectors": ("bar_ts", False),
    "market_regimes": ("ts", False),
    "concept_evaluation": ("window_end", True),
    "shadow_registry": None,
}
RULES = guard.Rules(TABLES, OOS)
_VIEW = "feature_vectors_view"  # a view the fake database reports over a listed table
PSQL = "PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent"
BOUNDED = "select 1 from feature_vectors where bar_ts < '2025-01-01'"
LOOK = " # -- forward_look: ledger 2026-11-29x confirmation read"


def _allowed(command: str, oos: datetime = OOS) -> bool:
    return guard.judge(command, guard.Rules(TABLES, oos)).allowed


# --- allowed -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        BOUNDED,
        "select * from feature_vectors f where f.bar_ts <= '2025-12-23' and symbol = 'X'",
        "select * from feature_vectors f where '2025-06-01T00:00:00Z'::timestamptz > f.bar_ts",
        "select * from market_regimes m where m.ts between '2020-01-01' and '2025-06-01'",
        "select * from market_regimes m join feature_vectors f on true "
        "where m.ts < '2025-01-01' and f.bar_ts < '2025-02-01'",
        "with x as (select * from feature_vectors where bar_ts < '2025-01-01') select * from x",
        "select feature_vectors.bar_ts from feature_vectors where feature_vectors.bar_ts < '2025-01-01'",
        "select count(*) from market_data_ohlcv_tradeable where timestamp > '2026-06-01'",  # bars
    ],
)
def test_a_read_bounded_below_oos_start_is_allowed(sql: str) -> None:
    assert _allowed(f'{PSQL} -c "{sql}"')


def test_the_bound_is_strict_and_follows_the_apr_value_not_the_clock() -> None:
    assert _allowed(
        f"{PSQL} -c \"select 1 from feature_vectors where bar_ts < '2025-12-24T05:15:00Z'\""
    )
    assert not _allowed(
        f"{PSQL} -c \"select 1 from feature_vectors where bar_ts <= '2025-12-24T05:15:00Z'\""
    )
    later = f"{PSQL} -c \"select 1 from feature_vectors where bar_ts < '2026-03-01T00:00:00Z'\""
    assert not _allowed(later)
    assert _allowed(later, oos=datetime(2026, 6, 1, tzinfo=UTC))


def test_a_zone_less_bound_carries_twelve_hours_of_slack() -> None:
    assert not _allowed(
        f"{PSQL} -c \"select 1 from feature_vectors where bar_ts < '2025-12-24 05:00'\""
    )
    assert _allowed(f"{PSQL} -c \"select 1 from feature_vectors where bar_ts < '2025-12-23'\"")


@pytest.mark.parametrize(
    "command",
    [
        f"{PSQL} <<'EOF'\n{BOUNDED};\nEOF",  # a quoted heredoc
        f'{PSQL} -Atc "{BOUNDED}"',  # bundled options
        f"{PSQL} -At -F '|' -c \"{BOUNDED}\"",
        f'P="{PSQL}"; $P -c "{BOUNDED}"',  # a psql command held in a variable
        f'n=$({PSQL} -Atc "{BOUNDED}"); echo "$n"',  # a command substitution
        f'{PSQL} -c "\\d feature_vectors"',  # describe reads the catalog
        f".venv/bin/python - <<'EOF'\nimport psycopg\nc.execute(\"{BOUNDED}\")\nEOF",  # python heredoc
        f".venv/bin/python -c \"import psycopg; c.execute('{BOUNDED.replace(chr(39), chr(92) + chr(39))}')\"",
        "grep -rn psql src | head",  # names no listed table
        "grep -rn feature_vectors src | head",  # names one but cannot reach the database
        "python3 - <<'EOF'\nfrom pathlib import Path\nPath('x').write_text('feature_vectors')\nEOF",
    ],
)
def test_common_careless_shapes_with_bounded_sql_are_allowed(command: str) -> None:
    assert _allowed(command)


# --- refused -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "fix"),
    [
        (f'{PSQL} -c "select * from feature_vectors"', "add `WHERE <alias>.bar_ts"),
        (f"{PSQL} -c \"select * from feature_vectors where bar_ts < '2026-01-01'\"", "add `WHERE"),
        (
            f"{PSQL} -c \"select * from feature_vectors where bar_ts < '2025-01-01' or true\"",
            "add `WHERE",
        ),
        (
            f"{PSQL} -c \"select * from feature_vectors where bar_ts > now() - interval '30 days'\"",
            "add `WHERE",
        ),
        (
            f"{PSQL} -c \"select * from feature_vectors f join feature_vectors g on true where f.bar_ts < '2025-01-01'\"",
            "g.bar_ts",
        ),
        (f'{PSQL} -c "select * from shadow_registry"', "forward_look"),
        (f'{PSQL} -c "select * from FEATURE_VECTORS"', "add `WHERE"),  # case folding
        (f"{PSQL} <<'EOF'\nselect max(bar_ts) from feature_vectors;\nEOF", "add `WHERE"),
        (
            ".venv/bin/python - <<'EOF'\nimport psycopg\nc.execute('select * from feature_vectors')\nEOF",
            "add `WHERE",
        ),
    ],
)
def test_an_unbounded_read_is_refused_with_a_one_line_fix(command: str, fix: str) -> None:
    verdict = guard.judge(command, RULES)
    assert not verdict.allowed
    assert "Fix: " in verdict.message and fix in verdict.message
    assert verdict.message.count("\n") == 0


@pytest.mark.parametrize(
    "command",
    [
        f"{PSQL} -c 'select 1' && grep -rn feature_vectors src",  # a mention outside the SQL
        f"{PSQL} -c \"select table_to_xml('feature_vectors', true, true, '')\"",  # a name in a string
        f"echo 'select * from feature_vectors' | {PSQL}",  # SQL through a pipe
        f"{PSQL} -c 'select 1' # feature_vectors",  # a comment
        f'{PSQL} -c "select * from feature_vectors where bar_ts < :cut"',  # a psql variable
        f".venv/bin/python - <<'EOF'\nimport psycopg\nsql = '{BOUNDED}'\nc.execute(sql)\nEOF",  # held in a variable
        ".venv/bin/python - <<'EOF'\nimport psycopg\nc.execute(f'select * from {t}')\nt = 'feature_vectors'\nEOF",
        f'{PSQL} -c "{BOUNDED}',  # unbalanced quotes
    ],
)
def test_a_mention_the_guard_cannot_account_for_is_refused(command: str) -> None:
    verdict = guard.judge(command, RULES)
    assert not verdict.allowed and "Fix: " in verdict.message


# --- the declared look -------------------------------------------------------------------------


def test_a_forward_look_reason_allows_and_marks_the_command_for_the_record() -> None:
    verdict = guard.judge(f'{PSQL} -c "select * from feature_vectors"{LOOK}', RULES)
    assert verdict.allowed and verdict.look_reason == "ledger 2026-11-29x confirmation read"


def test_a_short_forward_look_reason_is_refused() -> None:
    verdict = guard.judge(f'{PSQL} -c "select * from feature_vectors" -- forward_look: why', RULES)
    assert not verdict.allowed and "10+ characters" in verdict.message


def test_a_bounded_read_is_not_recorded_even_with_a_reason() -> None:
    assert guard.judge(f'{PSQL} -c "{BOUNDED}"{LOOK}', RULES).look_reason is None


# --- the hook edge: cache, record or refuse ----------------------------------------------------


class _FakeDb:
    def __init__(self, fail_insert: bool = False) -> None:
        self.fail_insert = fail_insert
        self.inserted: list[tuple] = []
        self.committed = False

    def __enter__(self) -> _FakeDb:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def cursor(self) -> _FakeDb:
        return self

    def execute(self, sql: str, params: object) -> None:
        self._last, self._params = sql, params
        if sql.startswith("INSERT"):
            if self.fail_insert:
                raise RuntimeError("insert refused")
            assert isinstance(params, tuple)
            self.inserted.append(params)

    def fetchall(self) -> list[tuple]:
        if self._last == APR_BY_KEYS_SQL:  # the list and oos_start, as config_state stores them
            listed = {
                name: (
                    None
                    if spec is None
                    else {"column": spec[0], "end_exclusive": True} if spec[1] else spec[0]
                )
                for name, spec in TABLES.items()
            }
            return apr_rows({guard.TABLES_KEY: listed, guard.OOS_START_KEY: format_iso_ts(OOS)})
        # the pg_depend expansion: it is handed exactly the listed names, and returns them plus a
        # view over one of them (a view is not in the list, so every read of it needs a reason)
        assert sorted(self._params["tables"]) == sorted(TABLES)
        return [(name,) for name in TABLES] + [(_VIEW,)]

    def commit(self) -> None:
        self.committed = True


def _run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: str, db: _FakeDb | Exception
) -> int:
    def connect() -> _FakeDb:
        if isinstance(db, Exception):
            raise db
        return db

    monkeypatch.setattr(guard, "CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.setattr(guard, "_connect", connect)
    event = {"session_id": "s1", "cwd": ".", "tool_input": {"command": command}}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
    return guard.main()


def test_a_command_naming_no_listed_table_never_opens_the_database_once_cached(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(guard, "CACHE_PATH", tmp_path / "cache.json")
    guard._write_cache(RULES)
    for command in (f"{PSQL} -c 'select 1'", "make lint", "echo $(psql -c 'select now()')"):
        assert _run(monkeypatch, tmp_path, command, AssertionError("connected")) == 0


def test_a_stale_or_corrupt_cache_is_a_miss(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = tmp_path / "cache.json"
    monkeypatch.setattr(guard, "CACHE_PATH", cache)
    guard._write_cache(RULES)
    cached = guard._cached_rules(max_age=guard.CACHE_SECONDS)
    assert cached is not None and cached.tables == TABLES and cached.oos == OOS
    stale = json.loads(cache.read_text())
    stale["written"] -= guard.CACHE_SECONDS + 1
    cache.write_text(json.dumps(stale))
    assert guard._cached_rules(max_age=guard.CACHE_SECONDS) is None
    stale["written"] += 3 * guard.CACHE_SECONDS  # a clock stepped back: written in the future
    cache.write_text(json.dumps(stale))
    assert guard._cached_rules(max_age=guard.CACHE_SECONDS) is None
    cache.write_text("{not json")
    assert guard._cached_rules(max_age=guard.CACHE_SECONDS) is None


def test_main_loads_the_rules_records_a_declared_look_and_allows_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = _FakeDb()
    assert _run(monkeypatch, tmp_path, f'{PSQL} -c "select * from feature_vectors"{LOOK}', db) == 0
    assert db.committed and len(db.inserted) == 1
    session, _cwd, _command, reason, oos = db.inserted[0]
    assert (session, reason, oos) == ("s1", "ledger 2026-11-29x confirmation read", OOS)
    assert (tmp_path / "cache.json").exists()


def test_main_refuses_a_look_it_cannot_record(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    command = f'{PSQL} -c "select * from feature_vectors"{LOOK}'
    assert _run(monkeypatch, tmp_path, command, _FakeDb(fail_insert=True)) == 2
    assert "could not judge" in capsys.readouterr().err


def test_with_the_database_down_a_command_that_cannot_read_still_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    down = OSError("connection refused")
    assert _run(monkeypatch, tmp_path, "ls -la", down) == 0
    assert _run(monkeypatch, tmp_path, "cd production && docker compose up -d", down) == 0
    assert _run(monkeypatch, tmp_path, f"{PSQL} -c 'select 1'", down) == 2  # can read, no list


def test_with_the_database_down_a_stale_cache_still_judges(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = tmp_path / "cache.json"
    monkeypatch.setattr(guard, "CACHE_PATH", cache)
    guard._write_cache(RULES)
    stale = json.loads(cache.read_text())
    stale["written"] -= 10 * guard.CACHE_SECONDS
    cache.write_text(json.dumps(stale))
    down = OSError("connection refused")
    assert _run(monkeypatch, tmp_path, f"{PSQL} -c 'select 1'", down) == 0
    assert _run(monkeypatch, tmp_path, f'{PSQL} -c "select * from feature_vectors"', down) == 2


def test_main_refuses_an_unbounded_read_with_the_reason_on_stderr(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _FakeDb()
    assert _run(monkeypatch, tmp_path, f'{PSQL} -c "select * from feature_vectors"', db) == 2
    assert "forward-span guard" in capsys.readouterr().err and not db.inserted


def test_main_refuses_malformed_hook_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert guard.main() == 2


@pytest.mark.parametrize(
    "sql",
    [
        "select pg_size_pretty(pg_total_relation_size('feature_vectors'))",
        "select hypertable_size('feature_vectors')",
        "select 'feature_vectors'::regclass",
        "select relname, n_live_tup from pg_stat_user_tables where relname = 'feature_vectors'",
        "select column_name from information_schema.columns where table_name = 'feature_vectors'",
        "select * from timescaledb_information.chunks where hypertable_name = 'feature_vectors'",
    ],
)
def test_a_catalog_lookup_by_name_is_accounted_for(sql: str) -> None:
    assert _allowed(f'{PSQL} -c "{sql}"')


def test_an_exclusive_end_column_may_be_bounded_at_oos_start() -> None:
    at_oos = "select * from concept_evaluation where window_end <= '2025-12-24T05:15:00Z'"
    assert _allowed(f'{PSQL} -c "{at_oos}"')
    assert not _allowed(
        f"{PSQL} -c \"select * from concept_evaluation where window_end <= '2025-12-25T00:00:00Z'\""
    )
    assert not _allowed(
        f"{PSQL} -c \"select * from feature_vectors where bar_ts <= '2025-12-24T05:15:00Z'\""
    )


def test_the_forward_look_marker_works_as_a_shell_comment_or_in_the_sql() -> None:
    in_sql = f'{PSQL} -c "select * from feature_vectors -- forward_look: ledger 2026-11-29x read"'
    assert guard.judge(in_sql, RULES).look_reason == 'ledger 2026-11-29x read"'
    assert guard.judge(f'{PSQL} -c "select * from feature_vectors"{LOOK}', RULES).allowed


def test_load_rules_decodes_the_list_through_apr_read_and_adds_views_without_a_column() -> None:
    """The rule load (todo 700): the list decoded by its schema type, each entry's column and end
    rule, a view over a listed table with no column, and oos_start in UTC."""
    rules = guard._load_rules(_FakeDb())
    assert rules.tables == {**TABLES, _VIEW: None}
    assert rules.oos == OOS and rules.oos.tzinfo == UTC
