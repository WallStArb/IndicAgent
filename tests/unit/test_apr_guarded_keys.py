"""The guarded keys of the ordered fold equal the APR keys the code reads (todos 812, 813 and 818).

The list is `tools.check_apr_guard.guard_fold()`: every guard insert and delete from migration 689 on, the same
reader the audit uses, so 690's dividend keys reach the live missing-key check and 691's retired keys leave it. The
code's keys come from imports (FeatureFactoryConfig.apr_keys, the ic_measure computational keys per timeframe,
select_books.APR_KEYS, run_spec's budget and contribution keys) plus a text scan of the research, statistics and
measure modules for literals under every APR namespace (ConfigService.OPS_PREFIXES, pinned by a test). A key the code
reads and the fold does not guard, or a guarded key the code no longer reads, fails here; so does a scanned module
that builds an APR key at run time.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from tools import check_apr_guard as cag

REPO = Path(__file__).resolve().parents[2]
MIGRATION = REPO / "production" / "migrations" / "689_apr_guarded_keys.sql"

_NAMESPACES = "|".join(cag.APR_NAMESPACES)
_LITERAL = re.compile(rf"""["']((?:{_NAMESPACES})\.[a-z0-9_.]+)["']""")
_SCANNED = ("src/intelligence/research", "src/intelligence/statistics", "src/intelligence/measure")
# APR keys read as literals in the scanned modules that are deliberately not guarded, with the reason.
_UNGUARDED = {
    "infra.research.snapshot_feature_chunk_symbols": "read chunk size; the snapshot manifest records it and it moves no value",
    "infra.research.snapshot_feature_column_block": "read column block; the snapshot manifest records it and it moves no value",
}
_TIMEFRAMES = ("1d", "1h", "15m", "5m")


def _seed() -> dict[str, str]:
    """Every guarded key after the ordered fold of every guard insert and delete from migration 689 on
    (tools/check_apr_guard.guard_fold: the same reader the audit uses, comments stripped)."""
    return dict(cag.guard_fold().guarded)


def _from_imports() -> set[str]:
    sys.path.insert(0, str(REPO / "scripts" / "research"))
    try:
        import run_spec
        import select_books

        from services import ic_measure, ic_sweep_recorder
        from services.backfill_feature_factory import _DIVIDEND_RULE_KEYS
        from src.intelligence.features.feature_factory_config import FeatureFactoryConfig
    finally:
        sys.path.pop(0)
    keys = set(FeatureFactoryConfig.apr_keys()) | set(select_books.APR_KEYS)
    keys |= set(_DIVIDEND_RULE_KEYS.values())
    keys |= set(run_spec._BUDGET_KEYS) | set(run_spec._CONTRIBUTION_KEYS)
    keys |= {
        ic_measure.HORIZONS_KEY,
        ic_sweep_recorder.MIN_NAMES_KEY,
        ic_sweep_recorder.MIN_BAR_FRACTION_KEY,
    }
    for tf in _TIMEFRAMES:
        keys |= set(ic_measure.computational_keys(tf))
    return keys


def _scanned_literals() -> set[str]:
    found: set[str] = set()
    for root in _SCANNED:
        for path in (REPO / root).rglob("*.py"):
            found |= {k for k in _LITERAL.findall(path.read_text(encoding="utf-8")) if "{" not in k}
    return found


def test_the_seed_parses_and_names_known_groups():
    seed = _seed()
    assert len(seed) > 200
    assert set(seed.values()) <= {
        "feature_factory",
        "ic_measure",
        "ic_sweep",
        "select_books",
        "research_statistics",
    }


def test_every_key_the_imports_read_is_guarded_and_nothing_else_is_unexplained():
    seed = set(_seed())
    imported = _from_imports()
    scanned = _scanned_literals()
    assert imported - seed == set(), f"read by code, not guarded: {sorted(imported - seed)}"
    assert (
        scanned - seed - set(_UNGUARDED) == set()
    ), f"read in research, statistics or measure modules, not guarded: {sorted(scanned - seed - set(_UNGUARDED))}"
    assert (
        set(_UNGUARDED) <= scanned
    ), "an allow-listed key is no longer read: drop it from _UNGUARDED"
    assert not set(_UNGUARDED) & seed, "an allow-listed key is guarded: drop it from _UNGUARDED"
    assert (
        seed - (imported | scanned) == set()
    ), f"guarded but no longer read by the code: {sorted(seed - (imported | scanned))}"


def test_operational_and_infrastructure_keys_stay_unguarded():
    seed = set(_seed())
    assert "alpha.ic.feature_block_columns" not in seed
    assert not any(k.startswith(("infra.", "threshold.bar_integrity.")) for k in seed)


def test_the_migration_states_its_limits():
    text = MIGRATION.read_text(encoding="utf-8")
    for needle in (
        "tripwire",
        "session_replication_role",
        "DISABLE TRIGGER",
        "NNN_revert_<key>.sql",
        "threshold.bar_integrity",
    ):
        assert needle in text


_RUNTIME_KEY = re.compile(
    rf"""f["'](?:{_NAMESPACES})\.[^"']*\{{"""  # f"alpha.ic.{name}"
    rf"""|["'](?:{_NAMESPACES})\.[a-z0-9_.]*%["']"""  # LIKE 'alpha.ic.%'
    rf"""|["'](?:{_NAMESPACES})\.[a-z0-9_.]*["']\s*\+"""  # "alpha.ic." + name
    rf"""|f["']\{{[A-Za-z_][A-Za-z0-9_.]*\}}\.(?!(?:npy|npz|json|parquet|csv|txt|log|sql|py|ya?ml)["'])[a-z0-9_.]+["']"""  # f"{prefix}.x"; a single-suffix file name such as f"{name}.npy" is not a hit
)


def test_the_namespace_list_equals_the_config_service_prefixes():
    from src.config.config_service import ConfigService  # noqa: PLC0415

    assert set(cag.APR_NAMESPACES) == {p.rstrip(".") for p in ConfigService.OPS_PREFIXES}


def test_no_scanned_module_builds_an_apr_key_at_run_time():
    """An f-string key or a LIKE prefix escapes the literal scan; one in these modules needs its keys listed."""
    hits = [
        f"{path.relative_to(REPO)}: {m.group(0)}"
        for root in _SCANNED
        for path in (REPO / root).rglob("*.py")
        for m in _RUNTIME_KEY.finditer(path.read_text(encoding="utf-8"))
    ]
    assert hits == [], f"keys built at run time in scanned modules: {hits}"


def test_the_retirement_migration_lists_keys_the_689_seed_guarded_and_the_code_no_longer_reads():
    retired = cag.retired_guarded()
    assert retired >= {
        "alpha.research.contribution.cluster_corr",
        "alpha.research.contribution.shapley_samples",
        "alpha.research.contribution.shapley_seed",
    }
    base = cag.guard_fold([(MIGRATION.name, MIGRATION.read_text(encoding="utf-8"))])
    assert retired <= set(base.guarded)  # each was guarded by 689 itself
    assert retired.isdisjoint(_from_imports() | _scanned_literals())
    assert not retired & set(_seed())


def test_the_dividend_dispute_keys_reach_the_fold_the_audit_checks():
    assert {
        "threshold.dividend_event.noise_margin",
        "threshold.dividend_event.source_yield_rel_tolerance",
    } <= set(cag.guard_fold().guarded)


@pytest.mark.parametrize(
    "sql",
    [
        "MERGE INTO config_guarded_key g USING t ON g.config_key = t.k WHEN NOT MATCHED THEN INSERT VALUES (t.k, 'a', 'b');",
        "COPY config_guarded_key FROM '/tmp/x.csv';",
        "DROP TABLE IF EXISTS public.config_guarded_key;",
        "ALTER TABLE config_guarded_key RENAME TO old_guard;",
        'DELETE FROM "config_guarded_key";',
    ],
)
def test_the_fold_fails_loudly_on_a_write_shape_it_cannot_read(sql):
    with pytest.raises(cag.GuardFoldError):
        cag.guard_fold([("689_x.sql", sql)])


@pytest.mark.parametrize(
    "target",
    ["public.config_guarded_key", '"public"."config_guarded_key"', 'public."config_guarded_key"'],
)
def test_a_schema_qualified_insert_fails_closed_rather_than_being_skipped(target):
    sql = f"INSERT INTO {target} (config_key, group_name, reason) VALUES ('a.b', 'g', 'r');"
    with pytest.raises(cag.GuardFoldError):
        cag.guard_fold([("689_x.sql", sql)])


def test_the_fold_reads_a_quoted_table_name_as_the_plain_one():
    sql = "INSERT INTO \"config_guarded_key\" (config_key, group_name, reason) VALUES ('a.b', 'g', 'r');"
    assert cag.guard_fold([("689_x.sql", sql)]).guarded == {"a.b": "g"}


_SEED = (
    "INSERT INTO config_guarded_key (config_key, group_name, reason) VALUES ('a.b', 'g', 'r');\n"
)


@pytest.mark.parametrize(
    "sql",
    [
        # a VALUES list with a row the reader does not parse (reviewer finding 1)
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r'), ('C.d', 'g', 'r');",
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r'), ('c.d', 'g', 'r' || ' more');",
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r'), ('c.d', 'g', E'r');",
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r'), ('c.d', 'g', 'r', 3);",
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r'), ('c.d', 'g', lower('R'));",
        "CREATE TEMP TABLE s (k text); INSERT INTO s VALUES ('a.b', 'g'), ('c.d', 'G');"
        " INSERT INTO config_guarded_key (config_key, group_name, reason) SELECT k, g, 'r' FROM s;",
        # shapes that name the table without the plain verb-then-table form (finding 2)
        _SEED + "DELETE FROM ONLY config_guarded_key WHERE config_key IN ('a.b');",
        _SEED + "UPDATE ONLY config_guarded_key SET config_key = 'x' WHERE config_key = 'a.b';",
        _SEED + "UPDATE config_guarded_key SET guard_version = 1, config_key = 'x';",
        _SEED + "TRUNCATE ONLY config_guarded_key;",
        _SEED + "TRUNCATE config_state, config_guarded_key;",
        _SEED + "DROP TABLE foo, config_guarded_key;",
        _SEED + "ALTER TABLE config_guarded_key SET SCHEMA x;",
        _SEED + "ALTER TABLE config_guarded_key DROP COLUMN group_name;",
        _SEED
        + "DO $$ BEGIN INSERT INTO config_guarded_key VALUES ('c.d', 'g', 'r'); DELETE FROM config_guarded_key; END $$;",
        _SEED
        + "CREATE FUNCTION f() RETURNS void AS $$ DELETE FROM config_guarded_key; $$ LANGUAGE sql;",
        _SEED + "DELETE/**/FROM config_guarded_key;",
        _SEED + "DELETE FROM public . config_guarded_key;",
        _SEED + "DELETE FROM CONFIG_GUARDED_KEY;",
        _SEED + "WITH d AS (DELETE FROM config_guarded_key RETURNING 1) SELECT * FROM d;",
        _SEED + "DELETE FROM config_guarded_key WHERE config_key IN ('a.b', 'not.guarded');",
    ],
)
def test_the_fold_fails_closed_on_any_other_write_to_the_table(sql):
    with pytest.raises(cag.GuardFoldError):
        cag.guard_fold([("689_x.sql", sql)])


def test_a_group_name_with_a_digit_is_read_not_dropped():
    sql = "INSERT INTO config_guarded_key VALUES ('a.b', 'ic_measure_5m', 'r'), ('c.d', 'g', 'r');"
    assert cag.guard_fold([("689_x.sql", sql)]).guarded == {"a.b": "ic_measure_5m", "c.d": "g"}


def test_a_commented_out_write_and_a_literal_with_parentheses_do_not_miscount():
    sql = (
        "-- DELETE FROM config_guarded_key;\n/* TRUNCATE config_guarded_key; */\n"
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'a (note), ok'), ('c.d', 'g', 'it''s (x)')\n"
        "ON CONFLICT DO NOTHING;"
    )
    assert set(cag.guard_fold([("689_x.sql", sql)]).guarded) == {"a.b", "c.d"}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM config_guarded_key;",
        "CREATE TABLE config_guarded_key (config_key text PRIMARY KEY);",
        "COMMENT ON TABLE config_guarded_key IS 'do not DROP TABLE config_guarded_key';",
        "ALTER TABLE config_guarded_key ADD COLUMN IF NOT EXISTS guard_version integer;",
        "ALTER TABLE config_guarded_key ALTER COLUMN guard_version SET NOT NULL;",
        "ALTER TABLE config_guarded_key DROP COLUMN IF EXISTS guard_version;",  # 692's revert moves no key
        "DO $$ BEGIN PERFORM 1 FROM config_guarded_key; END $$;",
        "CREATE TRIGGER t BEFORE INSERT ON config_guarded_key FOR EACH ROW EXECUTE FUNCTION f();",
        "UPDATE config_guarded_key SET guard_version = 3;",
    ],
)
def test_reads_and_ddl_that_move_no_key_do_not_raise(sql):
    assert cag.guard_fold([("689_x.sql", _SEED + sql)]).guarded == {"a.b": "g"}


def test_an_uppercase_migration_is_still_a_guard_file(tmp_path):
    (tmp_path / "689_x.sql").write_text("DELETE FROM CONFIG_GUARDED_KEY WHERE CONFIG_KEY IN ('a');")
    assert [n for n, _ in cag._guard_files(tmp_path)] == ["689_x.sql"]


_GUARD_INS = (
    "INSERT INTO config_guarded_key (config_key, group_name, reason) SELECT k, g, 'r' FROM s;"
)


@pytest.mark.parametrize(
    "sql",
    [
        # review 2, finding 1: seed-table writes the stash does not read
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s VALUES ('a.b', 'g');"
        " INSERT INTO s SELECT config_key, 'g' FROM config_state; " + _GUARD_INS,
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s VALUES ('a.b', 'g');"
        " UPDATE s SET k = 'z.z'; " + _GUARD_INS,
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s VALUES ('a.b', 'g');"
        " COPY s FROM '/tmp/x'; " + _GUARD_INS,
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s SELECT config_key, 'g' FROM config_state;"
        " INSERT INTO s VALUES ('a.b', 'g'); " + _GUARD_INS,
        # a set operation, an outer join or a DO UPDATE in the guard insert, and text after a VALUES list
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s VALUES ('a.b', 'g');"
        " INSERT INTO config_guarded_key (config_key, group_name, reason) SELECT k, g, 'r' FROM s"
        " UNION SELECT config_key, 'g', 'r' FROM config_state;",
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s VALUES ('a.b', 'g');"
        " INSERT INTO config_guarded_key (config_key, group_name, reason) SELECT k, g, 'r' FROM s"
        " LEFT JOIN config_state c ON true;",
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r') UNION SELECT config_key, 'g', 'r' FROM config_state;",
        "INSERT INTO config_guarded_key VALUES ('a.b', 'g', 'r')"
        " ON CONFLICT (config_key) DO UPDATE SET config_key = 'z.z';",
        # review 2, finding 2: forms the write-target regex missed, a multi-action ALTER, a rule, any other statement
        _SEED + "TRUNCATE config_state, ONLY config_guarded_key;",
        _SEED + "TRUNCATE a *, config_guarded_key;",
        _SEED + 'TRUNCATE "x y", config_guarded_key;',
        _SEED + "ALTER TABLE config_guarded_key ADD COLUMN x int, DROP COLUMN config_key;",
        _SEED
        + "ALTER TABLE config_guarded_key ADD COLUMN x int, ALTER COLUMN config_key TYPE text USING upper(config_key);",
        _SEED + "CREATE RULE r AS ON INSERT TO config_guarded_key DO INSTEAD NOTHING;",
        _SEED
        + "DELETE FROM config_state WHERE config_key IN (SELECT config_key FROM config_guarded_key);",
    ],
)
def test_the_fold_fails_closed_on_the_review_2_shapes(sql):
    with pytest.raises(cag.GuardFoldError):
        cag.guard_fold([("689_x.sql", sql)])


def test_a_cte_prefixed_seed_insert_is_read():
    sql = (
        "CREATE TEMP TABLE s (k text, g text);"
        " WITH q AS (SELECT 1) INSERT INTO s VALUES ('a.b', 'g'), ('c.d', 'g2');" + _GUARD_INS
    )
    assert cag.guard_fold([("689_x.sql", sql)]).guarded == {"a.b": "g", "c.d": "g2"}


def test_an_inner_join_on_the_seed_is_read():
    sql = (
        "CREATE TEMP TABLE s (k text, g text); INSERT INTO s VALUES ('a.b', 'g');"
        " INSERT INTO config_guarded_key (config_key, group_name, reason) SELECT s.k, s.g, 'r' FROM s"
        " JOIN config_schema c ON c.config_key = s.k ON CONFLICT (config_key) DO NOTHING;"
    )
    assert set(cag.guard_fold([("689_x.sql", sql)]).guarded) == {"a.b"}


def test_unfolded_guarded_lists_live_keys_neither_guarded_nor_retired():
    fold = cag.GuardFold({"a.b": "g"}, frozenset({"r.x"}))
    assert cag.unfolded_guarded(["a.b", "r.x", "z.z"], fold) == ["z.z"]
    assert cag.unfolded_guarded(["a.b", "r.x"], fold) == []


class _FakeCursor(list):
    def fetchone(self):
        return self[0] if self else None


class _FakeConn:
    def __init__(self, live_keys):
        self.live = live_keys

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        if "information_schema" in sql:
            return _FakeCursor([(False,)])
        if sql.startswith("SELECT config_key FROM config_guarded_key"):
            return _FakeCursor([(k,) for k in self.live])
        return _FakeCursor([])


def _audit_live(monkeypatch, live_keys, capsys):
    fold = cag.GuardFold({"a.b": "g"}, frozenset({"r.x"}))
    monkeypatch.setattr(cag, "guard_fold", lambda files=None: fold)
    monkeypatch.setattr(cag, "_connect", lambda dsn: _FakeConn(live_keys))
    monkeypatch.setattr(cag, "load_committed_values", lambda: {})
    monkeypatch.setattr(cag, "compare_values", lambda *a: [])
    monkeypatch.setattr(cag, "audit", lambda *a, **k: [])
    rc = cag.audit_live(list_findings=True)
    return rc, capsys.readouterr().out


def test_the_live_audit_refuses_a_live_guarded_key_the_fold_does_not_know(monkeypatch, capsys):
    rc, out = _audit_live(monkeypatch, ["a.b", "z.z"], capsys)
    assert rc == 1 and "z.z: guarded live but unknown" in out


def test_the_live_audit_exempts_a_key_a_pending_migration_retires(monkeypatch, capsys):
    rc, out = _audit_live(monkeypatch, ["a.b", "r.x"], capsys)
    assert rc == 0, out


def test_the_live_audit_is_clean_when_live_equals_the_fold(monkeypatch, capsys):
    assert _audit_live(monkeypatch, ["a.b"], capsys)[0] == 0
