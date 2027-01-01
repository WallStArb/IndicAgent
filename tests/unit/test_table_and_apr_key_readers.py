"""CI guard: every table the migrations create and every APR key they seed has a reader (185-44).

The table set is CREATE TABLE minus DROP TABLE (renames followed) and the APR key set is
config_schema inserts minus deletes, both parsed from production/migrations/ in order
(tests/unit/_migration_catalog.py). A reader is a reference in services/, src/ or scripts/
(*.py, *.sh, *.sql); migrations and tests do not count.

- APR key reader: the census rule (scripts/ops/ops_complexity_census.py `has_apr_reader`): the
  literal key, or a dotted prefix of it followed by a `{` placeholder, a `%` format or a closing
  quote (keys built in code by the registry's naming rule, e.g. `f"<prefix>.{tf}"`).
- table reader: any whole-word reference that is not the target of a write or DDL statement
  (INSERT INTO, UPDATE, DELETE FROM, COPY, TRUNCATE, ALTER/CREATE/DROP TABLE), so a table
  that is only ever written counts as reader-less.

A reader-less name fails unless it is
- in _KEEP_TABLES or _KEEP_KEYS with a reason (a record kept by rule, or a read this rule cannot
  see), or
- in _PENDING_RETIREMENT with a reason carrying `retire: <plan id>`: the plan that orphans a
  name adds the entry in its own commit, and test_temporary_allow_list_expiry.py fails the
  entry once that plan's SUMMARY exists while the name is still created or seeded, or as stale
  once the name is gone.

Keys seeded by SQL string concatenation inside a migration (`'alpha.frame.' || ...`) are invisible
to the parse and therefore to this guard; the census (which reads the live config_state) counts
them. CI-clean: filesystem only, no database.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from scripts.ops.ops_complexity_census import has_apr_reader, load_reader_corpus
from tests.unit._migration_catalog import (
    REPO_ROOT,
    catalog,
    migration_catalog,
    migration_files,
)

_RETIRE_CLAUSE = re.compile(r"retire:\s*\d{2,3}[A-Z]?(?:\.\d+)?-\d{2}\b")

_WRITE_TARGET = re.compile(
    r"(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM|COPY|TRUNCATE(?:\s+TABLE)?|"
    r"ALTER\s+TABLE(?:\s+IF\s+EXISTS)?|CREATE\s+(?:UNLOGGED\s+)?TABLE(?:\s+IF\s+NOT\s+EXISTS)?|"
    r"DROP\s+TABLE(?:\s+IF\s+EXISTS)?)\s+(?:ONLY\s+)?(?:public\.)?$",
    re.IGNORECASE,
)

# Tables kept by rule although nothing in services/, src/ or scripts/ reads them (raw market
# data is permanent; a table written here and read by another surface). Each needs a reason.
# Empty on 2026-10-06: every raw market data table has a reader today.
_KEEP_TABLES: dict[str, str] = {
    "distribution_event": (
        "distributions in kind (todo 516, migration 718); its reader changes the research "
        "closure and lands separately with the lead's approval. Remove this entry with it"
    ),
    "concept_annotation": (
        "UCR knowledge layer (docs/foundation/unified-concept-registry.md): research records "
        "nothing gates on; todo 571 backs them up"
    ),
    "factor_series_correlation": (
        "tag calibration evidence, written by services/tag_calibrator.py (docs/foundation/"
        "layer-map.md)"
    ),
    "shadow_registry": (
        "36 rows of I7 plugin enrollment settings; its readers (feature_validation_analyzer, the "
        "v2.x shadow path) were deleted in todo 509 item 2. Not empty, so outside the owner's "
        "2026-10-26 decision to drop the empty signal tables; dumped to "
        "data/backups/509-signal-surface/. Owner call: drop or keep"
    ),
    "roll_events": (
        "futures roll record; its writer (ops_roll_batch, deleted in todo 614 row 5) and its only readers were "
        "v2.x debug replay scripts deleted in plan 185-45. Kept until todo 509 decides whether a "
        "reader is owed"
    ),
    "macro_features": (
        "macro factor record; its writer (MacroAnalyzer, deleted in todo 614 row 5) was the only "
        "code that touched it. Kept with its rows until todo 509 decides whether a reader is owed"
    ),
    "borrow_availability_snapshots": (
        "IBKR daily shortability capture (todo 438), 15,315 rows 2026-10-31 to 2026-11-13; its writer "
        "was deleted with the IBKR removal (migration 590) and the rows stay as raw capture. No code "
        "reads it; the data adjacency register (todo 603) records it as frozen IBKR residue"
    ),
}

# APR keys read by a path the reader rule cannot see. Each needs a reason.
# cross_sectional_regime_model reads `<params_prefix>.%` with the prefix taken from the
# alpha.regime.groups JSON, and the signal modules consume the leaf names.
_KEEP_KEYS: dict[str, str] = dict.fromkeys(
    (
        "alpha.commodity_regime.momentum_window",
        "alpha.commodity_regime.primary_threshold",
        "alpha.commodity_regime.ts_proxy_threshold",
        "alpha.equity_regime.breadth_bull",
        "alpha.equity_regime.ma_window",
        "alpha.equity_regime.realized_vol_window",
        "alpha.equity_regime.vix_high_pct",
        "alpha.equity_regime.vix_low_pct",
        "alpha.equity_regime.vix_z_window",
        "alpha.fx_regime.carry_risk_on_threshold",
        "alpha.fx_regime.dollar_strong_threshold",
        "alpha.fx_regime.momentum_window",
        "alpha.rates_regime.credit_tight_threshold",
        "alpha.rates_regime.credit_window",
        "alpha.rates_regime.curve_window",
        "alpha.rates_regime.inverted_threshold",
        "alpha.rates_regime.steep_threshold",
    ),
    "read by prefix (alpha.regime.groups params_prefix) in services/cross_sectional_regime_model.py",
)

# name -> reason carrying `retire: <plan id>`. The plan that orphans a table or APR key adds its
# entry in the same commit; the retiring plan (185-43 for the data layer work) removes the name
# and the entry together. Checked by test_temporary_allow_list_expiry.py.
# infra.raw_backfill.statement_timeout_s and infra.backfill.ohlcv_insert_batch_size were retired
# by migration 499 (plan 191-16 deleted ops_raw_backfill.py, their subject; ops_selection_gate.py
# moved to infra.selection_gate.statement_timeout_s, seeded by migration 500).
# market_data_ohlcv_old (dropped by migration 501) and the five infra.canonical_swap.* keys
# (retired by migration 502) were retired by plan 191-17, which deleted
# ops_canonical_vendor_kind_swap.py, their only reader.
_PENDING_RETIREMENT: dict[str, str] = {}


def table_has_reader(table: str, corpus: str) -> bool:
    """A whole-word reference to `table` that is not the target of a write or DDL statement."""
    start = corpus.find(table)
    while start != -1:
        end = start + len(table)
        before = corpus[start - 1] if start else " "
        after = corpus[end] if end < len(corpus) else " "
        whole_word = not (before.isalnum() or before == "_") and not (
            after.isalnum() or after == "_"
        )
        if whole_word and not _WRITE_TARGET.search(corpus[max(0, start - 60) : start]):
            return True
        start = corpus.find(table, start + 1)
    return False


def reader_violations(
    tables: Iterable[str],
    keys: Iterable[str],
    corpus: str,
    *,
    keep_tables: Mapping[str, str],
    keep_keys: Mapping[str, str],
    pending: Mapping[str, str],
) -> list[str]:
    """Reader-less names that no list excuses, as messages."""
    excused = set(keep_tables) | set(keep_keys) | set(pending)
    problems = [
        f"table {table} has no reader in services/, src/ or scripts/"
        for table in sorted(tables)
        if table not in excused and not table_has_reader(table, corpus)
    ]
    problems += [
        f"APR key {key} has no reader in services/, src/ or scripts/"
        for key in sorted(keys)
        if key not in excused and not has_apr_reader(key, corpus)
    ]
    return problems


def list_violations(
    tables: Iterable[str],
    keys: Iterable[str],
    corpus: str,
    *,
    keep_tables: Mapping[str, str],
    keep_keys: Mapping[str, str],
    pending: Mapping[str, str],
) -> list[str]:
    """Stale or malformed list entries, as messages."""
    tables, keys = set(tables), set(keys)
    problems: list[str] = []
    for table, reason in sorted(keep_tables.items()):
        if not reason.strip():
            problems.append(f"keep entry {table} has no reason")
        if table not in tables:
            problems.append(f"keep entry {table} is no longer created: remove it")
        elif table_has_reader(table, corpus):
            problems.append(f"keep entry {table} now has a reader: remove it")
    for key, reason in sorted(keep_keys.items()):
        if not reason.strip():
            problems.append(f"keep entry {key} has no reason")
        if key not in keys:
            problems.append(f"keep entry {key} is no longer seeded: remove it")
        elif has_apr_reader(key, corpus):
            problems.append(f"keep entry {key} now has a reader: remove it")
    for name, reason in sorted(pending.items()):
        if not _RETIRE_CLAUSE.search(reason):
            problems.append(f"pending-retirement entry {name} has no `retire: <plan id>` clause")
    return problems


def test_every_migration_table_and_apr_key_has_a_reader():
    tables, keys = migration_catalog()
    problems = reader_violations(
        tables,
        keys,
        load_reader_corpus(REPO_ROOT),
        keep_tables=_KEEP_TABLES,
        keep_keys=_KEEP_KEYS,
        pending=_PENDING_RETIREMENT,
    )
    assert not problems, (
        "Reader-less names (a table or APR key nothing reads is debt). Delete it in a migration, "
        "or add a _PENDING_RETIREMENT entry with `retire: <plan id>` in this commit, or a "
        "_KEEP_TABLES or _KEEP_KEYS entry with a reason:\n" + "\n".join(problems)
    )


def test_keep_keys_may_only_shrink():
    """The 17 prefix-read regime keys are all that is excused (todo 780); a new entry needs a new ruling."""
    assert len(_KEEP_KEYS) <= 17


def test_reader_lists_have_no_stale_or_malformed_entries():
    tables, keys = migration_catalog()
    problems = list_violations(
        tables,
        keys,
        load_reader_corpus(REPO_ROOT),
        keep_tables=_KEEP_TABLES,
        keep_keys=_KEEP_KEYS,
        pending=_PENDING_RETIREMENT,
    )
    assert not problems, "\n".join(problems)


# ---------------------------------------------------------------------------------------------
# the guard's own behavior, on fakes


def _fake_tree(tmp_path: Path, migrations: dict[str, str], sources: dict[str, str]) -> Path:
    (tmp_path / "migrations").mkdir()
    for name, sql in migrations.items():
        (tmp_path / "migrations" / name).write_text(sql)
    for relative, text in sources.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


_FAKE_MIGRATIONS = {
    "001_a.sql": (
        "CREATE TABLE IF NOT EXISTS read_tbl (x int);\n"
        "CREATE TABLE unread_tbl (x int);\n"
        "CREATE TABLE written_tbl (x int);\n"
        "CREATE TABLE dropped_tbl (x int);\n"
        "-- CREATE TABLE commented_tbl (x int);\n"
        "INSERT INTO config_schema (config_key, value_type, default_value, description) VALUES\n"
        "  ('infra.fake.read_key', 'int', '1', 'read; it''s fine'),\n"
        "  ('infra.fake.test_only_key', 'int', '1', 'x'),\n"
        "  ('infra.fake.deleted_key', 'int', '1', 'x');\n"
    ),
    "002_b.sql": (
        "DROP TABLE IF EXISTS dropped_tbl CASCADE;\n"
        "DELETE FROM config_schema WHERE config_key = 'infra.fake.deleted_key';\n"
    ),
}

_FAKE_SOURCES = {
    "services/svc.py": (
        'SQL = "SELECT x FROM read_tbl"\n'
        'W = "INSERT INTO written_tbl (x) VALUES (1)"\n'
        'cfg.get_sync("infra.fake.read_key")\n'
    ),
    "tests/unit/test_svc.py": 'cfg.get_sync("infra.fake.test_only_key")\nSELECT FROM unread_tbl\n',
}


def _fake_violations(tmp_path: Path, **lists: object) -> list[str]:
    root = _fake_tree(tmp_path, _FAKE_MIGRATIONS, _FAKE_SOURCES)
    tables, keys = catalog(migration_files(root / "migrations"))
    kwargs = {"keep_tables": {}, "keep_keys": {}, "pending": {}}
    kwargs.update(lists)
    return reader_violations(tables, keys, load_reader_corpus(root), **kwargs)  # type: ignore[arg-type]


def test_fake_reader_less_table_and_test_only_key_fail(tmp_path):
    problems = _fake_violations(tmp_path)
    assert problems == [
        "table unread_tbl has no reader in services/, src/ or scripts/",
        "table written_tbl has no reader in services/, src/ or scripts/",
        "APR key infra.fake.test_only_key has no reader in services/, src/ or scripts/",
    ]


def test_fake_dropped_table_and_deleted_key_are_ignored(tmp_path):
    root = _fake_tree(tmp_path, _FAKE_MIGRATIONS, {})
    tables, keys = catalog(migration_files(root / "migrations"))
    assert "dropped_tbl" not in tables
    assert "commented_tbl" not in tables
    assert "infra.fake.deleted_key" not in keys
    assert {"read_tbl", "unread_tbl", "written_tbl"} <= tables


def test_fake_kept_and_pending_names_pass(tmp_path):
    problems = _fake_violations(
        tmp_path,
        keep_tables={
            "unread_tbl": "research record",
            "written_tbl": "raw data, read by an audit outside the repo",
        },
        pending={"infra.fake.test_only_key": "orphaned by 185-98 (retire: 185-99)"},
    )
    assert problems == []


def test_fake_stale_and_malformed_list_entries_fail(tmp_path):
    root = _fake_tree(tmp_path, _FAKE_MIGRATIONS, _FAKE_SOURCES)
    tables, keys = catalog(migration_files(root / "migrations"))
    problems = list_violations(
        tables,
        keys,
        load_reader_corpus(root),
        keep_tables={"read_tbl": " ", "dropped_tbl": "gone"},
        keep_keys={"infra.fake.read_key": "x", "infra.fake.deleted_key": "x"},
        pending={"infra.fake.test_only_key": "no clause here"},
    )
    assert problems == [
        "keep entry dropped_tbl is no longer created: remove it",
        "keep entry read_tbl has no reason",
        "keep entry read_tbl now has a reader: remove it",
        "keep entry infra.fake.deleted_key is no longer seeded: remove it",
        "keep entry infra.fake.read_key now has a reader: remove it",
        "pending-retirement entry infra.fake.test_only_key has no `retire: <plan id>` clause",
    ]
