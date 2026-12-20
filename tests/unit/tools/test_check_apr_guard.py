"""tools/check_apr_guard.py: a migration label on a guarded key must name a committed migration."""

from pathlib import Path

from tools import check_apr_guard as cag


def _files(tmp_path: Path) -> dict[str, list[Path]]:
    (tmp_path / "700_seed.sql").write_text(
        "INSERT INTO config_history (config_key, config_value) VALUES ('alpha.research.vintage_id', '1');"
    )
    (tmp_path / "701_other.sql").write_text("nothing relevant")
    # lists every key, writes none of them: how 689's guard seed looks
    (tmp_path / "702_guard_seed.sql").write_text(
        "INSERT INTO config_guarded_key (config_key) VALUES ('alpha.research.vintage_id');"
    )
    return cag.migration_files(tmp_path)


def test_a_label_naming_a_migration_that_mentions_the_key_is_clean(tmp_path):
    rows = [
        ("alpha.research.vintage_id", 2, "migration_700"),
        ("alpha.research.vintage_id", 3, "migration:700"),
    ]
    assert cag.audit(rows, _files(tmp_path)) == []


def test_a_label_naming_no_committed_migration_is_a_finding(tmp_path):
    f = cag.audit([("a.key", 1, "migration_999")], _files(tmp_path))
    assert [x.problem for x in f] == ["no committed migration 999"]


def test_a_label_naming_a_migration_that_does_not_mention_the_key_is_a_finding(tmp_path):
    f = cag.audit([("alpha.research.vintage_id", 1, "migration_701")], _files(tmp_path))
    assert "does not write the key" in f[0].problem


def test_a_migration_that_only_lists_the_key_does_not_explain_a_row(tmp_path):
    """migration_689 names all 247 keys in its guard seed; a forged migration_689 label must not pass."""
    f = cag.audit([("alpha.research.vintage_id", 1, "migration_702")], _files(tmp_path))
    assert "does not write the key" in f[0].problem


def test_text_after_the_number_is_a_finding(tmp_path):
    f = cag.audit([("alpha.research.vintage_id", 1, "migration_700 anything")], _files(tmp_path))
    assert f[0].problem == "label has text after the migration number"


def test_a_bare_label_cannot_be_checked(tmp_path):
    f = cag.audit([("a.key", 1, "migration")], _files(tmp_path))
    assert f[0].problem == "bare label, no migration number"


def test_a_backfill_label_needs_its_migration_to_write_history(tmp_path):
    (tmp_path / "632_guard.sql").write_text(
        "INSERT INTO config_history SELECT * FROM config_state;"
    )
    (tmp_path / "633_nothing.sql").write_text("-- no write")
    assert cag.audit([("a.key", 1, "history_backfill_633")], cag.migration_files(tmp_path)) != []
    assert cag.audit([("a.key", 1, "history_backfill_632")], cag.migration_files(tmp_path)) == []
    assert cag.audit([("a.key", 1, "history_backfill_555")], cag.migration_files(tmp_path)) != []


def test_a_row_without_a_migration_label_after_the_guard_is_a_finding(tmp_path):
    """A session that sets the rewrite bypass writes as itself: the audit must see it."""
    f = cag.audit([("a.key", 1, "brandon")], _files(tmp_path))
    assert "not a migration label" in f[0].problem


def test_the_audit_is_read_only():
    source = Path(cag.__file__).read_text()
    assert "default_transaction_read_only=on" in source
    for forbidden in ("INSERT INTO", "DELETE FROM", "UPDATE config"):
        assert forbidden not in source
