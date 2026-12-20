"""tools/check_apr_guard.py: a migration label on a guarded key must name a committed migration."""

from pathlib import Path

import pytest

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


def test_missing_guarded_keys_are_reported_from_the_expected_set():
    assert cag.missing_guarded(["a.key"], ["a.key", "b.key"]) == ["b.key"]
    assert cag.missing_guarded([], ["a.key", "b.key"]) == ["a.key", "b.key"]
    assert cag.missing_guarded(["a.key", "b.key", "z"], ["a.key", "b.key"]) == []


def test_a_row_without_a_migration_label_after_the_guard_is_a_finding(tmp_path):
    """A session that sets the rewrite bypass writes as itself: the audit must see it."""
    f = cag.audit([("a.key", 1, "brandon", "1")], _files(tmp_path))
    assert "not a migration label" in f[0].problem


def test_the_audit_is_read_only():
    source = Path(cag.__file__).read_text()
    assert "default_transaction_read_only=on" in source
    for forbidden in ("INSERT INTO", "DELETE FROM", "UPDATE config"):
        assert forbidden not in source


def test_the_committed_retirement_names_the_three_dead_contribution_keys():
    assert cag.retired_guarded() >= {
        "alpha.research.contribution.shapley_samples",
        "alpha.research.contribution.shapley_seed",
        "alpha.research.contribution.cluster_corr",
    }


_SEED = (
    "CREATE TEMP TABLE _guard_seed (config_key text, group_name text);\n"
    "INSERT INTO _guard_seed (config_key, group_name) VALUES ('alpha.a.one', 'x'), ('alpha.a.two', 'x'),\n"
    "    ('alpha.a.three', 'y');\n"
    "INSERT INTO config_guarded_key (config_key, group_name, reason)\n"
    "SELECT g.config_key, g.group_name, 'why; it moves results'\n  FROM _guard_seed g JOIN config_schema s USING (config_key)\n"
    "ON CONFLICT (config_key) DO NOTHING;\n"
)


def _fold(*files):
    return cag.guard_fold(list(files))


def test_the_fold_reads_a_temp_table_seed_and_a_delete_in_file_order():
    f = _fold(
        ("689_a.sql", _SEED),
        (
            "691_b.sql",
            "DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.two', 'alpha.a.three');",
        ),
    )
    assert f.guarded == {"alpha.a.one": "x"}
    assert f.retired == {"alpha.a.two", "alpha.a.three"}


def test_a_commented_out_guard_delete_retires_nothing():
    f = _fold(
        ("689_a.sql", _SEED),
        (
            "700_r.sql",
            "-- Reverse: DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.one');\n"
            "/* DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.two'); */\n"
            "DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.three');\n",
        ),
    )
    assert f.retired == {"alpha.a.three"}


def test_only_the_in_list_retires_a_key_never_a_literal_elsewhere_in_the_statement():
    """A DO block or a reason string naming another key retires nothing; a NOT IN delete is refused."""
    f = _fold(
        ("689_a.sql", _SEED),
        (
            "700_r.sql",
            "DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.one');\n"
            "DO $$ BEGIN RAISE NOTICE 'alpha.a.two'; END $$;\n",
        ),
    )
    assert f.retired == {"alpha.a.one"}
    with pytest.raises(cag.GuardFoldError):
        _fold(
            ("689_a.sql", _SEED),
            (
                "700_r.sql",
                "DELETE FROM config_guarded_key WHERE config_key NOT IN ('alpha.a.one');",
            ),
        )


def test_a_later_reinsert_clears_the_retirement():
    f = _fold(
        ("689_a.sql", _SEED),
        ("691_r.sql", "DELETE FROM config_guarded_key WHERE config_key IN ('alpha.a.two');"),
        (
            "693_back.sql",
            "INSERT INTO config_guarded_key (config_key, group_name, reason) VALUES ('alpha.a.two', 'x', 'it''s back');",
        ),
    )
    assert "alpha.a.two" in f.guarded
    assert f.retired == frozenset()


def test_the_fold_refuses_shapes_it_cannot_read():
    bad = (
        "DELETE FROM config_guarded_key;",
        "DELETE FROM config_guarded_key WHERE config_key IN ('alpha.never.guarded');",
        "TRUNCATE config_guarded_key;",
        "UPDATE config_guarded_key SET group_name = 'z';",
        "INSERT INTO config_guarded_key (config_key, group_name, reason) SELECT 1, 2, 3 FROM nowhere;",
    )
    for sql in bad:
        with pytest.raises(cag.GuardFoldError):
            _fold(("689_a.sql", _SEED), ("700_r.sql", sql))


def test_the_committed_fold_is_689_less_the_retired_plus_the_later_inserts():
    f = cag.guard_fold()
    base = cag.guard_fold(
        [(p.name, p.read_text()) for p in [cag.MIGRATIONS / "689_apr_guarded_keys.sql"]]
    )
    assert len(base.guarded) == 247
    assert f.retired == {
        "alpha.research.contribution.shapley_samples",
        "alpha.research.contribution.shapley_seed",
        "alpha.research.contribution.cluster_corr",
    }
    assert set(f.guarded) == (set(base.guarded) - f.retired) | (set(f.guarded) - set(base.guarded))


def test_the_guard_version_backfill_is_not_a_set_change_but_a_key_assignment_is():
    ok = "UPDATE config_guarded_key k SET guard_version = coalesce((SELECT 1), 0) WHERE k.guard_version IS NULL;"
    assert _fold(("689_a.sql", _SEED), ("692_v.sql", ok)).guarded.keys() == {
        "alpha.a.one",
        "alpha.a.two",
        "alpha.a.three",
    }
    with pytest.raises(cag.GuardFoldError):
        _fold(
            ("689_a.sql", _SEED),
            ("692_v.sql", "UPDATE config_guarded_key SET guard_version = 1, group_name = 'z';"),
        )


def test_the_history_window_is_by_version_once_the_column_exists():
    assert "h.version > k.guard_version" in cag._rows_sql(True)
    assert "h.version <= k.guard_version" in cag._legacy_sql(True)
    assert "min(created_at)" in cag._rows_sql(False) and "guard_version" not in cag._rows_sql(False)
    assert "min(created_at)" in cag._legacy_sql(False)


def test_a_guarded_value_that_differs_from_the_committed_one_is_a_finding_unless_a_migration_writes_it(
    tmp_path,
):
    (tmp_path / "700_set.sql").write_text(
        "INSERT INTO config_history (config_key, config_value, reason) VALUES ('a.key', '7', 'r');"
    )
    committed = {"a.key": "5", "b.key": "1", "c.key": "2"}
    live = {"a.key": "7", "b.key": "9", "c.key": "2", "d.key": "4"}
    found = cag.compare_values(
        live, committed, ["a.key", "b.key", "c.key", "d.key", "e.key"], tmp_path
    )
    assert [f.key for f in found] == [
        "b.key",
        "d.key",
    ]  # a.key explained by 700; e.key has no value on either side
    assert "differs" in found[0].problem and "missing" in found[1].problem


def test_a_value_dropped_from_state_but_committed_is_a_finding(tmp_path):
    found = cag.compare_values({}, {"a.key": "5"}, ["a.key"], tmp_path)
    assert [f.key for f in found] == ["a.key"]


def test_the_committed_values_cover_exactly_the_folded_guarded_keys():
    committed = cag.load_committed_values()
    assert committed is not None
    assert set(committed) == set(cag.guard_fold().guarded)


def test_the_committed_values_round_trip(tmp_path):
    path = tmp_path / "v.json"
    cag.write_committed_values({"b": "2", "a": "1"}, path)
    assert cag.load_committed_values(path) == {"a": "1", "b": "2"}
    assert path.read_text().index('"a"') < path.read_text().index('"b"')
    assert cag.load_committed_values(tmp_path / "none.json") is None
