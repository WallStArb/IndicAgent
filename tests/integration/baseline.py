"""The schema baseline, the seeds and the migration replay that fill the integration template
database (todo 656; history of the baseline and its cutoff below).

`build_template` fills an empty database on the test cluster; `template_inputs` lists every file whose
content decides the result, so `db.template_hash` names the template by them. The session fixture
(conftest.py) copies that template once per session. Moved out of conftest.py in todo 656, task 3: the
build now runs once per template, not once per session.

Why a pinned baseline instead of replaying production/migrations/ from empty:
about a quarter of the early migrations cannot apply to an empty database (`signal_ledger` and
`instruments` are referenced by dozens of them but their CREATE TABLE predates the migrations
directory), plus a handful of genuine bugs. The standard fix: pin a schema-only snapshot of production
(tests/integration/fixtures/schema_baseline_*) and require true replay only for migrations added after
it, which is the class of drift (Phase 160's migrations 233/234) this suite exists to catch.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import psycopg

from tests.integration import db

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
_CLUSTER_ROLES_SQL = _FIXTURES_DIR / "cluster_roles_2026-11-05.sql"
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

PSQL_TIMEOUT_SECONDS = (
    20 * 60
)  # one baseline or migration file; a hung one must not hold the build lock for good
_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent.parent / "production" / "migrations"


def _migration_number(path: Path) -> int:
    digits = "".join(ch for ch in path.name.split("_", 1)[0] if ch.isdigit())
    return int(digits) if digits else 0


def _run_psql_file(
    path: Path, database: str, *, tolerate_stderr_substrings: tuple[str, ...] = ()
) -> None:
    env = {**os.environ, "PGPASSWORD": "postgres"}
    result = subprocess.run(
        [
            "psql",
            "-U",
            "postgres",
            "-h",
            db.TEST_CLUSTER_HOST,
            "-p",
            str(db.TEST_CLUSTER_PORT),
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
            "-f",
            str(path),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=PSQL_TIMEOUT_SECONDS,
    )
    if result.returncode != 0 and not any(s in result.stderr for s in tolerate_stderr_substrings):
        raise RuntimeError(f"applying {path.name} failed:\n{result.stderr}")


def _run_sql(statement: str, database: str) -> None:
    with psycopg.connect(db.url_for(database), autocommit=True) as conn:
        conn.execute(statement)


def _apply_baseline(database: str) -> None:
    _run_psql_file(_CLUSTER_ROLES_SQL, database)  # roles are cluster objects a schema dump omits
    _run_sql("SELECT timescaledb_pre_restore();", database)
    _run_psql_file(_BASELINE_SCHEMA_SQL, database)
    _run_sql("SELECT timescaledb_post_restore();", database)
    # Baseline dump is schema-only; TimescaleDB's hypertable registration lives in
    # extension-owned catalog tables that --schema-only excludes, so re-register
    # explicitly. Several already come out of the dump as natively partitioned
    # (recent TimescaleDB stores hypertables via Postgres declarative partitioning),
    # which create_hypertable() then correctly refuses to convert further - the
    # structural partitioning is already present from the dump either way.
    _run_psql_file(
        _BASELINE_HYPERTABLES_SQL,
        database,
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
    _run_psql_file(_SEED_INSTRUMENTS_SQL, database)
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
    _run_psql_file(_SEED_TAG_VOCABULARY_SQL, database)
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
    _run_psql_file(_SEED_CONTROLLED_VOCABULARY_SQL, database)
    # Fourth table in the same class, discovered regenerating the baseline at cutoff
    # 433: config_schema/config_state (the APR registry) are seeded as data by
    # pre-cutoff migrations (e.g. 366's research-ledger budget keys), so the
    # schema-only baseline leaves both empty and every APR-reading integration test
    # (ic_measure, instrument_registry's get_active_contracts, research_ledger) fails
    # or silently no-ops against zero config rows. Every post-cutoff config_schema/
    # config_state INSERT in the migrations directory carries ON CONFLICT DO NOTHING
    # or DO UPDATE (the APR migration convention), so seeding the full current
    # snapshot here is safe.
    _run_psql_file(_SEED_CONFIG_SQL, database)
    # Fifth table class, todo 655: classification_scheme, classification_node and
    # instrument_classification are seeded by migrations 365, 370 and 372, all below the cutoff,
    # so the schema-only baseline held none and 16 classification tests failed on the missing
    # indicagent_v1 scheme. A data dump of the three (current rows only; the regenerate script
    # writes it with --disable-triggers because the node table references itself), loaded after
    # instruments, whose symbols the assignments reference. No post-cutoff migration touches them.
    _run_psql_file(_SEED_CLASSIFICATION_SQL, database)


def _replay_post_baseline_migrations(database: str) -> None:
    # Committed-but-unapplied migrations would be excluded here (the 465 pattern, 190-02 to
    # 190-06); the set is empty today. The live-build-only migrations are the one exclusion.
    for path in migrations_to_replay():
        _run_psql_file(path, database)
    for _, stub in _LIVE_BUILD_ONLY.values():
        _run_sql(stub, database)


def migrations_to_replay() -> list[Path]:
    """The migration files the template replays on top of the baseline."""
    return sorted(
        (
            p
            for p in _MIGRATIONS_DIR.glob("*.sql")
            if (
                _migration_number(p) > _BASELINE_MIGRATION_CUTOFF
                or _migration_number(p) in _NOT_IN_BASELINE
            )
            and _migration_number(p) not in _LIVE_BUILD_ONLY
        ),
        key=lambda p: (_migration_number(p), p.name),  # numeric: 1000 replays after 999
    )


def template_inputs() -> list[Path]:
    """Every file whose content decides what the template holds (hashed into its name)."""
    return [
        _CLUSTER_ROLES_SQL,
        _BASELINE_SCHEMA_SQL,
        _BASELINE_HYPERTABLES_SQL,
        _SEED_INSTRUMENTS_SQL,
        _SEED_TAG_VOCABULARY_SQL,
        _SEED_CONTROLLED_VOCABULARY_SQL,
        _SEED_CONFIG_SQL,
        _SEED_CLASSIFICATION_SQL,
        *migrations_to_replay(),
        Path(__file__),
        Path(db.__file__),
    ]


def build_template(database: str) -> None:
    """Fill an empty database on the test cluster: the baseline, the seeds, the replayed migrations."""
    _apply_baseline(database)
    _replay_post_baseline_migrations(database)
