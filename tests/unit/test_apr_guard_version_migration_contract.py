"""Migration 692 (todo 818 item 2): guard_version on config_guarded_key, filled at backfill and on every later insert."""

from pathlib import Path

SQL = (
    Path(__file__).resolve().parents[2] / "production" / "migrations" / "692_apr_guard_version.sql"
).read_text(encoding="utf-8")


def test_the_column_is_backfilled_then_required_and_filled_on_insert():
    assert "ADD COLUMN IF NOT EXISTS guard_version integer" in SQL
    assert "h.timestamp < k.created_at" in SQL  # the backfill: the version at guard time
    assert SQL.index("SET guard_version") < SQL.index("SET NOT NULL")
    assert "BEFORE INSERT ON config_guarded_key" in SQL
    assert "NEW.guard_version IS NULL" in SQL


def test_the_migration_guards_no_key_and_states_the_boundary():
    assert "INSERT INTO config_guarded_key" not in SQL
    assert "Does not guard the two threshold.dividend_event keys: migration 690" in SQL
    assert SQL.rstrip().endswith("COMMIT;") and "VACUUM" not in SQL.split("BEGIN;")[1]
