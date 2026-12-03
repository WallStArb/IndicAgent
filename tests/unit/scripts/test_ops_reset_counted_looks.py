"""The reset tool's pure decisions: what it refuses, what counts as nothing to do, how it builds
its libpq environment and what it deletes first (the database part is the integration test)."""

from __future__ import annotations

from scripts.ops import ops_reset_counted_looks as reset

_ROWS = {"research_run_series": 16, "research_run": 24, "feature_ic_scores": 3660}


def _live(rows: dict[str, int], digest: str = "a" * 32) -> dict[str, reset.Fingerprint]:
    return {table: reset.Fingerprint(rows.get(table, 0), digest) for table in reset.ALL_TABLES}


def _manifest(live: dict[str, reset.Fingerprint], verified: bool = True) -> dict:
    return {
        "verified": verified,
        "fingerprints": {t: {"rows": f.rows, "md5": f.md5} for t, f in live.items()},
    }


def test_empty_tables_are_nothing_to_do_even_with_a_stale_manifest() -> None:
    plan = reset.judge(_live({}), 0, _manifest(_live(_ROWS)))
    assert plan.action == "nothing"


def test_rows_with_no_archive_proceed() -> None:
    assert reset.judge(_live(_ROWS), 0, None).action == "proceed"


def test_a_started_run_refuses() -> None:
    plan = reset.judge(_live(_ROWS), 2, None)
    assert plan.action == "refuse"
    assert "2 research_run row(s) are 'started'" in plan.reasons[0]


def test_an_archive_of_another_state_refuses_per_table() -> None:
    live = _live(_ROWS)
    stale = _live({**_ROWS, "research_run": 23})
    plan = reset.judge(live, 0, _manifest(stale))
    assert plan.action == "refuse"
    assert len(plan.reasons) == 1 and plan.reasons[0].startswith("research_run:")


def test_an_archive_of_the_same_rows_proceeds() -> None:
    live = _live(_ROWS)
    assert reset.judge(live, 0, _manifest(live)).action == "proceed"


def test_children_are_deleted_before_their_parent_and_the_hypertable_is_last() -> None:
    assert reset.ALL_TABLES.index("research_run_series") < reset.ALL_TABLES.index("research_run")
    assert reset.ALL_TABLES[-1] == reset.HYPERTABLE


def test_only_the_three_544_triggers_are_disabled_and_all_five_are_checked() -> None:
    assert {name for _, name in reset.DISABLED_TRIGGERS} == {
        "trg_research_run_guard",
        "trg_research_run_no_delete",
        "trg_research_run_series_guard",
    }
    assert set(reset.DISABLED_TRIGGERS) < set(reset.ALL_TRIGGERS)
    assert len(reset.ALL_TRIGGERS) == 5


def test_the_pinned_keys_are_the_two_write_once_validation_keys() -> None:
    assert reset.PINNED_KEYS == (
        "alpha.validation.oos_start",
        "alpha.validation.forward_span_guard.tables",
    )


def test_libpq_environment_carries_the_password_not_the_command_line() -> None:
    env = reset.libpq_env("postgresql://u:secret@h:5439/db", "scratch")
    assert env["PGPASSWORD"] == "secret"
    assert (env["PGHOST"], env["PGPORT"], env["PGUSER"], env["PGDATABASE"]) == (
        "h",
        "5439",
        "u",
        "scratch",
    )


def test_every_table_has_one_literal_delete_in_order() -> None:
    assert tuple(reset.DELETE_SQL) == reset.ALL_TABLES
    assert all(text == f"DELETE FROM {table}" for table, text in reset.DELETE_SQL.items())


def test_archive_file_check_names_a_missing_a_changed_and_an_unlisted_file(tmp_path) -> None:
    names = (reset._DUMP_FILE, reset._INSERTS_FILE, reset._CSV_FILE)
    for name in names:
        (tmp_path / name).write_text(name)
    manifest = {"files": {name: reset.file_sha256(tmp_path / name) for name in names}}
    assert reset.check_archive_files(manifest, tmp_path) == []
    (tmp_path / names[0]).unlink()
    (tmp_path / names[1]).write_text("changed")
    del manifest["files"][names[2]]
    problems = reset.check_archive_files(manifest, tmp_path)
    assert [p.split(":")[0] for p in problems] == list(names)


def test_the_label_pattern_refuses_separators_and_dots_first() -> None:
    assert reset._LABEL_RE.match("reset-2026-12-03")
    for bad in ("../x", "a/b", ".hidden", "", "x" * 65, "a b"):
        assert not reset._LABEL_RE.match(bad)


def test_the_default_archive_root_is_anchored_to_the_repository() -> None:
    assert reset.DEFAULT_ARCHIVE_ROOT.is_absolute()
    assert reset.DEFAULT_ARCHIVE_ROOT == reset.project_root / "logs" / "archive"
