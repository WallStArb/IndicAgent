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
        from src.intelligence.features.feature_factory_config import FeatureFactoryConfig
    finally:
        sys.path.pop(0)
    keys = set(FeatureFactoryConfig.apr_keys()) | set(select_books.APR_KEYS)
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


def test_the_fold_reads_a_quoted_table_name_as_the_plain_one():
    sql = "INSERT INTO \"config_guarded_key\" (config_key, group_name, reason) VALUES ('a.b', 'g', 'r');"
    assert cag.guard_fold([("689_x.sql", sql)]).guarded == {"a.b": "g"}
