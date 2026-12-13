"""Instrument inserts outside onboarding never grant eligibility.

Phase 174 code review WR-04: compute_eligible defaulted to true and an insert path that did not
name it skipped the compute-readiness predicate. The API write routes and
DatabaseManager.upsert_instruments are deleted; the re-activation reset lives in migration 352's
trigger + CHECK, which these tests pin.
"""

from __future__ import annotations

import pytest

from src.core.database_manager import DatabaseManager


def test_migration_352_enforces_no_eligibility_while_inactive():
    """The re-activation rule lives in the database for every writer (soft delete, upserts).
    Verified live in a rolled-back transaction: new row f/f/f, active re-post keeps flags, soft
    delete clears, re-activated starts false, direct violation rejected by the CHECK even with
    the trigger disabled."""
    from pathlib import Path

    migration = next(
        (Path(__file__).resolve().parents[2] / "production/migrations").glob("352_*.sql")
    ).read_text()
    assert "BEFORE INSERT OR UPDATE ON instruments" in migration
    assert "IF NEW.is_active IS NOT TRUE THEN" in migration
    assert (
        "CHECK (is_active IS TRUE OR NOT (compute_eligible OR compute_eligible_1d OR "
        "live_tradeable))" in migration
    )
    # The stale rows must be cleared before the CHECK is added, or the ALTER fails.
    assert migration.index("WHERE is_active = false") < migration.index("ADD CONSTRAINT")


@pytest.mark.unit
def test_api_startup_never_seeds_instruments():
    """The API startup once seeded an empty instruments table from IBKR_CONTRACTS_JSON. Onboarding
    goes through the instrument onboarding SOP only, so the startup path holds no insert call."""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[2] / "src/api/main.py").read_text()
    assert "upsert_instruments" not in source
    assert not hasattr(DatabaseManager, "upsert_instruments")
    assert "IBKR_CONTRACTS_JSON" not in source
