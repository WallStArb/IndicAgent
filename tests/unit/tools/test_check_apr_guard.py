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


def test_a_label_naming_a_migration_that_writes_the_key_is_clean(tmp_path):
    rows = [("alpha.research.vintage_id", 2, "migration_700", "1")]
    assert cag.audit(rows, _files(tmp_path)) == []


def test_label_spellings_of_one_migration_are_one_pair(tmp_path):
    """migration_700, migration:700 and migration-700 all name file 700: a second one is a repeat."""
    rows = [
        ("alpha.research.vintage_id", v, by, "1")
        for v, by in ((2, "migration_700"), (3, "migration:700"), (4, "migration-700"))
    ]
    assert [f.version for f in cag.audit(rows, _files(tmp_path))] == [3, 4]


def test_a_value_must_be_an_exact_literal_not_a_substring(tmp_path):
    (tmp_path / "720_w.sql").write_text(
        "INSERT INTO config_history (config_key, config_value, version) VALUES ('a.key', '20', 1);"
    )
    files = cag.migration_files(tmp_path)
    for bad in ("2", "0", "", "1"):
        f = cag.audit([("a.key", 1, "migration_720", bad)], files)
        assert f and "does not write the key and value" in f[0].problem, bad
    assert cag.audit([("a.key", 1, "migration_720", "20")], files) == []


def test_a_key_inside_an_escaped_reason_or_a_dollar_body_comment_is_not_a_write(tmp_path):
    (tmp_path / "730_w.sql").write_text(
        "INSERT INTO config_history (config_key, config_value, reason) "
        "VALUES ('b.key', '1', 'also moves ''a.key'' later');\n"
        "DO $b1$ BEGIN\n-- 'a.key' '1' here\nINSERT INTO config_history (config_key, config_value) "
        "VALUES ('c.key', '1'); END $b1$;"
    )
    files = cag.migration_files(tmp_path)
    assert cag.audit([("a.key", 1, "migration_730", "1")], files) != []
    assert cag.audit([("b.key", 1, "migration_730", "1")], files) == []
    assert cag.audit([("c.key", 1, "migration_730", "1")], files) == []


def test_a_value_not_written_as_a_literal_fails_loud(tmp_path):
    """Known limit: a computed value or a loop-built key name is a finding, never a silent pass."""
    (tmp_path / "740_w.sql").write_text(
        "INSERT INTO config_history (config_key, config_value) VALUES ('a.' || tf, (1 * 2)::text);"
    )
    assert cag.audit([("a.1d", 1, "migration_740", "2")], cag.migration_files(tmp_path)) != []


def test_a_label_naming_no_committed_migration_is_a_finding(tmp_path):
    f = cag.audit([("a.key", 1, "migration_999", "1")], _files(tmp_path))
    assert [x.problem for x in f] == ["no committed migration 999"]


def test_a_label_naming_a_migration_that_does_not_mention_the_key_is_a_finding(tmp_path):
    f = cag.audit([("alpha.research.vintage_id", 1, "migration_701", "1")], _files(tmp_path))
    assert "does not write the key" in f[0].problem


def test_a_migration_that_only_lists_the_key_does_not_explain_a_row(tmp_path):
    """migration_689 names all 247 keys in its guard seed; a forged migration_689 label must not pass."""
    f = cag.audit([("alpha.research.vintage_id", 1, "migration_702", "1")], _files(tmp_path))
    assert "does not write the key" in f[0].problem


def test_text_after_the_number_is_a_finding(tmp_path):
    f = cag.audit(
        [("alpha.research.vintage_id", 1, "migration_700 anything", "1")], _files(tmp_path)
    )
    assert f[0].problem == "label has text after the migration number"


def test_a_bare_label_cannot_be_checked(tmp_path):
    f = cag.audit([("a.key", 1, "migration", "1")], _files(tmp_path))
    assert f[0].problem == "bare label, no migration number"


def test_a_backfill_label_after_the_guard_is_always_a_finding(tmp_path):
    (tmp_path / "632_guard.sql").write_text(
        "INSERT INTO config_history SELECT * FROM config_state;"
    )
    f = cag.audit([("a.key", 1, "history_backfill_632", "1")], cag.migration_files(tmp_path))
    assert "backfill label after the guard" in f[0].problem


def test_the_legacy_backfill_is_the_one_label_696_written_by_632(tmp_path):
    (tmp_path / "632_guard.sql").write_text(
        "INSERT INTO config_history SELECT * FROM config_state;"
    )
    files = cag.migration_files(tmp_path)
    assert cag.audit([("a.key", 1, "history_backfill_696", "")], files, post_guard=False) == []
    assert cag.audit([("a.key", 1, "history_backfill_632", "")], files, post_guard=False) != []
    assert cag.audit([("a.key", 1, "history_backfill_555", "")], files, post_guard=False) != []


def test_replaying_a_seed_migration_below_the_guard_is_a_finding(tmp_path):
    (tmp_path / "685_seed.sql").write_text(
        "INSERT INTO config_history (config_key, config_value) VALUES ('a.key', '1');"
    )
    f = cag.audit([("a.key", 1, "migration_685", "1")], cag.migration_files(tmp_path))
    assert "predates the guard" in f[0].problem


def test_a_value_the_statement_does_not_hold_is_a_finding(tmp_path):
    f = cag.audit([("alpha.research.vintage_id", 1, "migration_700", "999")], _files(tmp_path))
    assert "does not write the key and value" in f[0].problem


def test_the_same_key_and_label_twice_is_a_finding(tmp_path):
    rows = [("alpha.research.vintage_id", v, "migration_700", "1") for v in (2, 3)]
    f = cag.audit(rows, _files(tmp_path))
    assert [x.version for x in f] == [3]


def test_a_key_named_only_in_a_reason_string_or_comment_is_not_a_write(tmp_path):
    (tmp_path / "710_other.sql").write_text(
        "-- 'a.key' is mentioned here\n"
        "INSERT INTO config_history (config_key, config_value, reason) "
        "VALUES ('b.key', '1', 'also moves a.key; later'); /* 'a.key' */"
    )
    files = cag.migration_files(tmp_path)
    f = cag.audit([("a.key", 1, "migration_710", "1")], files)
    assert "does not write the key" in f[0].problem
    assert cag.audit([("b.key", 1, "migration_710", "1")], files) == []


def test_missing_guarded_keys_are_reported_from_the_seed_list():
    seed = "  ('a.key', 'ic_measure'),\n  ('b.key', 'ic_sweep')\n"
    assert cag.missing_guarded(["a.key"], seed) == ["b.key"]
    assert cag.missing_guarded([], seed) == ["a.key", "b.key"]
    assert cag.missing_guarded(["a.key", "b.key"], seed) == []


def test_a_row_without_a_migration_label_after_the_guard_is_a_finding(tmp_path):
    """A session that sets the rewrite bypass writes as itself: the audit must see it."""
    f = cag.audit([("a.key", 1, "brandon", "1")], _files(tmp_path))
    assert "not a migration label" in f[0].problem


def test_the_audit_is_read_only():
    source = Path(cag.__file__).read_text()
    assert "default_transaction_read_only=on" in source
    for forbidden in ("INSERT INTO", "DELETE FROM", "UPDATE config"):
        assert forbidden not in source


def test_a_retired_guarded_key_is_not_missing():
    seed = "    ('a.b', 'x'),\n    ('c.d', 'x'),\n"
    assert cag.missing_guarded([], seed, retired=["a.b"]) == ["c.d"]
    assert cag.missing_guarded(["c.d"], seed, retired=["a.b"]) == []


def test_the_committed_retirement_names_the_three_dead_contribution_keys():
    assert cag.retired_guarded() >= {
        "alpha.research.contribution.shapley_samples",
        "alpha.research.contribution.shapley_seed",
        "alpha.research.contribution.cluster_corr",
    }


def test_a_commented_out_guard_delete_retires_nothing(monkeypatch, tmp_path):
    (tmp_path / "689_apr_guarded_keys.sql").write_text("-- seed\n", encoding="utf-8")
    (tmp_path / "700_retire.sql").write_text(
        "-- Reverse: DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.commented');\n"
        "/* DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.blocked'); */\n"
        "DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.real');\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cag, "MIGRATIONS", tmp_path)
    assert cag.retired_guarded() == {"alpha.a.real"}
