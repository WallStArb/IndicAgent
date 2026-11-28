"""Shared fixtures for tests/integration/.

Rebuilds `indicagent_test` from a pinned schema baseline before any integration test
runs (session-scoped, autouse) - see todo 064/119. Fixes 064 (indicagent_test
previously had only 3 legacy tables, so tests/integration/test_instrument_registry.py
etc. failed) and gives test_migration_schema_sync.py a freshly-rebuilt database to
diff against production.

Why a pinned baseline instead of replaying production/migrations/ from empty:
attempting a true from-empty replay (all 226 files) surfaced that ~25% of migrations
cannot apply to an empty database at all - `signal_ledger` and `instruments` are
referenced by dozens of early migrations but their original CREATE TABLE predates this
migrations/ directory existing as the source of truth, plus a handful of genuine bugs
(missing pg_trgm/pgvector extensions, CREATE INDEX CONCURRENTLY inside a hypertable,
one bad RAISE call). Reconstructing 20 years of lost DDL history is high-risk guesswork
for zero forward value. The standard fix for exactly this situation: pin a schema-only
snapshot of production as of a known date (tests/integration/fixtures/schema_baseline_*),
and only require true replay-reproducibility for migrations added AFTER that date - which
is exactly the class of drift (Phase 160's migrations 233/234) this check exists to catch.

Deliberately a directory-level conftest.py (not folded into tests/conftest.py) so the
rebuild cost is only paid for the tests/integration/ suite, never the unit test loop.

2026-07-18: bumped baseline from 2026-07-14 (cutoff 234) to 2026-07-18 (cutoff 241,
later renumbered to 234 - see below). The pre-bump migration numbered 237 (landed
2026-07-17, after the old cutoff) did pure DML - UPDATE/INSERT/DELETE on
`instrument_tags` keyed by rows only an earlier pre-cutoff migration (schema-only in
the baseline) had inserted - so replaying it against the old baseline's empty
`instrument_tags`/`tag_vocabulary` tables threw a real FK violation
(`instrument_tags_tag_fkey`, tag='spread_leg' not in tag_vocabulary). This had been
silently broken since that migration landed; nothing caught it because this suite only
runs under `pytest -m integration`, never in CI (no GitHub-hosted runner has a path to
the local production DB this test needs). Bumping the cutoff to the latest migration
and regenerating the baseline from current production is the fix the module docstring
above already prescribes ("bump this... periodically, or whenever this drifts far
enough to be annoying") - there is no way to reconstruct the exact 2026-07-14 data
state now that production has moved past it, so this resets the goalposts to today
rather than guessing at history.

2026-07-18 (later same day): production/migrations/ was renumbered to close 14
duplicate leading-number collisions accumulated across the project's history
(001 through 239 - concurrent worktree sessions repeatedly picking the same "next"
number independently). The renumbering only changes filenames, never file content, so
the baseline dump above (a snapshot of production's actual live schema, independent of
migration filenames) needed no changes - only _BASELINE_MIGRATION_CUTOFF below, which
is a pure filename-number comparison. Old range was 001-241 with gaps and duplicates;
new range is a clean 001-234 with none, so the cutoff drops from 241 to 234 (still
"every migration that exists today," just counted correctly).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import asyncpg
import psycopg
import pytest

from src.core.file_lock import exclusive_file_lock

_MAINTENANCE_DB_URL = "postgresql://postgres:postgres@localhost:5432/postgres"
TEST_DB_URL = "postgresql://postgres:postgres@localhost:5432/indicagent_test"
_TEST_DB_NAME = "indicagent_test"

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
_BASELINE_SCHEMA_SQL = _FIXTURES_DIR / "schema_baseline_2026-11-05.sql"
_BASELINE_HYPERTABLES_SQL = _FIXTURES_DIR / "schema_baseline_2026-11-05_hypertables.sql"
_SEED_INSTRUMENTS_SQL = _FIXTURES_DIR / "seed_instruments_2026-11-05.sql"
_SEED_TAG_VOCABULARY_SQL = _FIXTURES_DIR / "seed_tag_vocabulary_2026-11-05.sql"
_SEED_CONTROLLED_VOCABULARY_SQL = _FIXTURES_DIR / "seed_controlled_vocabulary_2026-11-05.sql"
_SEED_CONFIG_SQL = _FIXTURES_DIR / "seed_config_2026-11-05.sql"
_SEED_CLASSIFICATION_SQL = _FIXTURES_DIR / "seed_classification_2026-11-05.sql"

# Highest migration number folded into the baseline snapshot above. Only migrations
# numbered above this need to be replayed on top - everything <= this is already
# reflected in the pinned schema dump. Bump this (and regenerate the baseline files)
# periodically, or whenever this drifts far enough to be annoying.
#
# 2026-09-27: bumped 234 -> 380 (baseline, hypertables, instruments and tag_vocabulary
# seeds regenerated from production; controlled_vocabulary seed added same day, see
# _apply_baseline). Trigger: the whole tests/integration/ suite had been failing the
# session rebuild since migration 322 - the schema-only baseline drops pre-cutoff data
# rows (controlled_vocabulary codes) and later migrations' DML depends on live data
# added by scripts after the seed date (371's instrument_tags for names onboarded
# after 2026-07-18, e.g. VIXY), so the replay chain broke in three places by
# 2026-09-27. Also fixed in the same pass: migration 328's INSERT needed the domain
# CHECK widened in 329 (numbered after it), duplicated idempotently into 328.
#
# 2026-10-02: bumped 380 -> 433 (all six baseline/seed files regenerated from
# production, config_schema/config_state added as a fourth seed in the same class
# as instruments/tag_vocabulary/controlled_vocabulary above). Trigger: migration 426
# replay failure - the old baseline dump left old-chain hypertable chunks carrying
# auto pg_depend entries on their parents without being attached partitions in
# pg_inherits, so 426's plain DROP TABLE refused where production's live catalog
# dropped cleanly (discovered 2026-10-02 running 185-12's D-15 checks, todo 486).
# Applied migrations are immutable, so the fix is regenerating from current
# production (old-chain tables absent post-426) rather than editing 426 or
# accepting CASCADE semantics. The hypertables file also gained explicit
# chunk_time_interval/compression re-registration (previously bare create_hypertable
# calls with no compression at all), which uncovered a second dump artifact: the
# schema-only dump restores every production _compressed_hypertable_N storage table
# as an orphaned stub, colliding with the compression re-registration's own next-free
# N (fixed in the hypertables file itself, not here).
# 2026-11-05: bumped 433 -> 576 with scripts/infrastructure/regenerate_integration_baseline.py
# (todo 591), so indicagent_test carries the kernel feature_vectors (570) and the 413
# feature_ic_scores (575); the old replay could not reach either (462 dropped
# feature_vectors_v2 after the 433 baseline).
_BASELINE_MIGRATION_CUTOFF = 576

# Numbers at or below the cutoff that were NOT applied in production when the baseline was
# dumped (reserved by an unlanded change), so they are not in it and must still replay. Without
# this a reserved number landing later would be skipped silently. 2026-11-05: 568 and 571-574
# belong to the todo 587 split-rescale landing. Empty this set at the next regeneration once
# they are applied.
_NOT_IN_BASELINE: frozenset[int] = frozenset({568, 571, 572, 573, 574})

# No committed-but-unapplied migrations right now. (Migration 465 rode this exclusion from
# its 190-02 commit until the 190-06 cutover applied it live with the fetcher stopped, in
# the same breath as the coverage writer's conflict-target flip; the entry was removed in
# that same breath per the 190-02 handoff note.)

# Post-baseline migrations that pin one live build and refuse on any other database. They can never
# replay into an empty indicagent_test, so each is not replayed: its refusal text is asserted by
# test_live_build_only_migrations.py (the guard stays covered), and the structure it leaves in
# production is created empty by its stub below so test_migration_schema_sync.py still sees the
# live schema. 605 resets the stage 2 membership (empty here) and keeps two record tables.
_LIVE_BUILD_ONLY: dict[int, tuple[str, str]] = {
    605: (
        "this reset is for that build only",
        """
        CREATE TABLE universe_membership_build_pre605 AS TABLE universe_membership_build WITH NO DATA;
        CREATE TABLE universe_membership_pre605 AS TABLE universe_membership WITH NO DATA;
        CREATE TRIGGER trg_universe_membership_pre605_insert_only
            BEFORE UPDATE OR DELETE ON universe_membership_pre605
            FOR EACH ROW EXECUTE FUNCTION universe_membership_insert_only();
        CREATE TRIGGER trg_universe_membership_pre605_no_truncate
            BEFORE TRUNCATE ON universe_membership_pre605
            FOR EACH STATEMENT EXECUTE FUNCTION universe_membership_insert_only();
        CREATE TRIGGER trg_universe_membership_build_pre605_insert_only
            BEFORE UPDATE OR DELETE ON universe_membership_build_pre605
            FOR EACH ROW EXECUTE FUNCTION universe_membership_insert_only();
        CREATE TRIGGER trg_universe_membership_build_pre605_no_truncate
            BEFORE TRUNCATE ON universe_membership_build_pre605
            FOR EACH STATEMENT EXECUTE FUNCTION universe_membership_insert_only();
        """,
    )
}

_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent.parent / "production" / "migrations"


def connect(*, autocommit: bool = True) -> psycopg.Connection:
    """A psycopg connection to indicagent_test, shared by the integration files that write
    through the real bulk_load and IC writer."""
    return psycopg.connect(TEST_DB_URL, autocommit=autocommit)


def write_apr(
    conn: psycopg.Connection, key: str, value: str, *, value_type: str | None = None
) -> None:
    """Set an APR value the way ConfigService.set does, in one transaction: the schema row when
    value_type is given and the key has none, a config_history row at the key's next version, then
    the config_state row (the migration 632 guard refuses a state write without its history)."""
    with conn.transaction():
        if value_type is not None:
            conn.execute(
                "INSERT INTO config_schema (config_key, value_type, default_value, description) "
                "VALUES (%s, %s, %s, 'integration test seed') ON CONFLICT (config_key) DO NOTHING",
                (key, value_type, value),
            )
        version = conn.execute(
            "SELECT greatest(coalesce((SELECT version FROM config_state WHERE config_key = %s), 0),"
            " coalesce((SELECT max(version) FROM config_history WHERE config_key = %s), 0)) + 1",
            (key, key),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by,"
            " reason) VALUES (clock_timestamp(), %s, %s, %s, 'integration-test', 'test fixture')",
            (key, version, value),
        )
        conn.execute(
            "INSERT INTO config_state (config_key, config_value, version) VALUES (%s, %s, %s) "
            "ON CONFLICT (config_key) DO UPDATE SET config_value = EXCLUDED.config_value, "
            "version = EXCLUDED.version, updated_at = now()",
            (key, value, version),
        )


def _migration_number(path: Path) -> int:
    digits = "".join(ch for ch in path.name.split("_", 1)[0] if ch.isdigit())
    return int(digits) if digits else 0


async def _recreate_test_database() -> None:
    conn = await asyncpg.connect(_MAINTENANCE_DB_URL)
    try:
        await conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = $1 AND pid <> pg_backend_pid()",
            _TEST_DB_NAME,
        )
        await conn.execute(f"DROP DATABASE IF EXISTS {_TEST_DB_NAME}")
        await conn.execute(f"CREATE DATABASE {_TEST_DB_NAME}")
    finally:
        await conn.close()


def _run_psql_file(path: Path, *, tolerate_stderr_substrings: tuple[str, ...] = ()) -> None:
    env = {**os.environ, "PGPASSWORD": "postgres"}
    result = subprocess.run(
        [
            "psql",
            "-U",
            "postgres",
            "-h",
            "localhost",
            "-d",
            _TEST_DB_NAME,
            "-v",
            "ON_ERROR_STOP=1",
            "-f",
            str(path),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 and not any(s in result.stderr for s in tolerate_stderr_substrings):
        raise RuntimeError(f"applying {path.name} failed:\n{result.stderr}")


async def _run_sql(sql: str) -> None:
    conn = await asyncpg.connect(TEST_DB_URL)
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


def _apply_baseline() -> None:
    asyncio.run(_run_sql("SELECT timescaledb_pre_restore();"))
    _run_psql_file(_BASELINE_SCHEMA_SQL)
    asyncio.run(_run_sql("SELECT timescaledb_post_restore();"))
    # Baseline dump is schema-only; TimescaleDB's hypertable registration lives in
    # extension-owned catalog tables that --schema-only excludes, so re-register
    # explicitly. Several already come out of the dump as natively partitioned
    # (recent TimescaleDB stores hypertables via Postgres declarative partitioning),
    # which create_hypertable() then correctly refuses to convert further - the
    # structural partitioning is already present from the dump either way.
    _run_psql_file(
        _BASELINE_HYPERTABLES_SQL,
        tolerate_stderr_substrings=("already a hypertable", "already partitioned"),
    )
    # Schema alone isn't a usable test database - a green test against zero rows is a
    # false-confidence signal, not a real check. instruments is small (1,551 rows in the
    # 2026-10-16 snapshot; the 2026-10-02 one carried 954) and a correctness-relevant
    # reference table (get_active_contracts() reads it), so seed it from a real production
    # snapshot rather than leaving tests/integration/test_instrument_
    # registry.py passing against fabricated data or failing against none. Regenerated
    # 2026-10-16 (plan 191-14): migrations 494/495 write bar_source_policy rows for names
    # the older snapshot lacked, and the FK brought the whole replay down at 494.
    _run_psql_file(_SEED_INSTRUMENTS_SQL)
    # Same reasoning, same fix shape, todo 293: tag_vocabulary (~75 rows) is seeded by
    # migrations 220/221/229/230, all <= _BASELINE_MIGRATION_CUTOFF -- baked into live
    # production but NOT into this schema-only baseline dump, so the table came out of
    # _apply_baseline() empty until this seed. Every post-baseline migration that inserts
    # into tag_vocabulary itself (287/296/299) already carries ON CONFLICT (tag) DO
    # NOTHING, so seeding the full current snapshot here (rather than a hand-curated
    # pre-cutoff subset) is safe -- those migrations' own inserts simply no-op on replay.
    # Without this, any post-baseline migration referencing a pre-cutoff tag (e.g. 287's
    # `mid_cycle`) fails the whole session-scoped rebuild fixture with an
    # instrument_tags_tag_fkey violation before a single integration test can run.
    _run_psql_file(_SEED_TAG_VOCABULARY_SQL)
    # Third table in the same class, todo 329-era: controlled_vocabulary,
    # vocabulary_group and vocabulary_group_member are seeded as data by pre-cutoff
    # migrations (231/233/234), so the schema-only baseline leaves them empty, and
    # post-cutoff DML referencing vocabulary codes (322's timeframe group members)
    # fails the rebuild with an FK violation before any integration test can run.
    # Discovered 2026-09-27 running phase 185 plan 02's D1 integration test; the
    # whole tests/integration/ suite had been broken at migration 322 since it
    # landed. Every post-cutoff vocabulary INSERT (307/317/322) carries ON CONFLICT
    # DO NOTHING (migration 233's pattern), so seeding the full current snapshot is
    # safe -- those migrations' own inserts simply no-op on replay.
    _run_psql_file(_SEED_CONTROLLED_VOCABULARY_SQL)
    # Fourth table in the same class, discovered regenerating the baseline at cutoff
    # 433: config_schema/config_state (the APR registry) are seeded as data by
    # pre-cutoff migrations (e.g. 366's research-ledger budget keys), so the
    # schema-only baseline leaves both empty and every APR-reading integration test
    # (ic_measure, instrument_registry's get_active_contracts, research_ledger) fails
    # or silently no-ops against zero config rows. Every post-cutoff config_schema/
    # config_state INSERT in the migrations directory carries ON CONFLICT DO NOTHING
    # or DO UPDATE (the APR migration convention), so seeding the full current
    # snapshot here is safe.
    _run_psql_file(_SEED_CONFIG_SQL)
    # Fifth table class, todo 655: classification_scheme, classification_node and
    # instrument_classification are seeded by migrations 365, 370 and 372, all below the cutoff,
    # so the schema-only baseline held none and 16 classification tests failed on the missing
    # indicagent_v1 scheme. A data dump of the three (current rows only; the regenerate script
    # writes it with --disable-triggers because the node table references itself), loaded after
    # instruments, whose symbols the assignments reference. No post-cutoff migration touches them.
    _run_psql_file(_SEED_CLASSIFICATION_SQL)


def _replay_post_baseline_migrations() -> None:
    # Committed-but-unapplied migrations would be excluded here (the 465 pattern, 190-02 to
    # 190-06); the set is empty today. The live-build-only migrations are the one exclusion.
    new_migrations = sorted(
        p
        for p in _MIGRATIONS_DIR.glob("*.sql")
        if (
            _migration_number(p) > _BASELINE_MIGRATION_CUTOFF
            or _migration_number(p) in _NOT_IN_BASELINE
        )
        and _migration_number(p) not in _LIVE_BUILD_ONLY
    )
    for path in new_migrations:
        _run_psql_file(path)
    for _, stub in _LIVE_BUILD_ONLY.values():
        asyncio.run(_run_sql(stub))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """A live_catalog test reads production (todo 656): it runs only when asked for by flag."""
    if config.getoption("--live-catalog", default=False):
        return
    skip = pytest.mark.skip(reason="reads the production catalog: pass --live-catalog")
    for item in items:
        if item.get_closest_marker("live_catalog"):
            item.add_marker(skip)


# Interim cross-session lock (todo 656, task 2): every session rebuilds the one shared
# indicagent_test, and a rebuild kills the sessions already running on it. The lock is held for the
# whole session, not only the rebuild. Removed when the per-session databases land (task 3).
_SESSION_LOCK_TIMEOUT_SECONDS = 2 * 3600


def _session_lock_path() -> Path:
    """logs/integration/test_db.lock in the main checkout, one file for every worktree."""
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return Path(common).parent / "logs" / "integration" / "test_db.lock"


@pytest.fixture(scope="session", autouse=True)
def migrated_test_database() -> Iterator[None]:
    """Rebuild indicagent_test from the pinned baseline + any post-baseline migrations, holding
    the cross-session lock until the last test of this session has run."""
    if sys.platform not in ("linux", "darwin"):
        pytest.skip("schema rebuild fixture requires a local psql client")

    with exclusive_file_lock(
        _session_lock_path(),
        f"integration tests in {Path.cwd()}",
        timeout=_SESSION_LOCK_TIMEOUT_SECONDS,
        poll=5.0,
        label="integration test database lock",
    ):
        asyncio.run(_recreate_test_database())
        _apply_baseline()
        _replay_post_baseline_migrations()
        # After the rebuild (a large restore or a long migration is not a test): no test may hold a
        # backend for more than a minute. New sessions of the test database inherit it.
        asyncio.run(_run_sql(f"ALTER DATABASE {_TEST_DB_NAME} SET statement_timeout = '60s'"))
        yield
