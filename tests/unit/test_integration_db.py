"""The pure parts of the integration test cluster module (todo 656): template naming and hashing, name
checks, the staleness rule, and the compose file that defines the cluster. Nothing here connects."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from tests.integration import baseline, db

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def test_the_session_database_comes_from_the_process_environment() -> None:
    assert db.TEST_DB_NAME.startswith(db.SESSION_PREFIX)
    assert db.TEST_DB_URL == f"{db.TEST_CLUSTER}/{db.TEST_DB_NAME}"
    assert db.TEST_CLUSTER_PORT == 5442


def test_template_hash_follows_content_not_order(tmp_path: Path) -> None:
    a, b = tmp_path / "a.sql", tmp_path / "b.sql"
    a.write_text("one")
    b.write_text("two")
    assert db.template_hash([a, b], "x") == db.template_hash([b, a], "x")


@pytest.mark.parametrize("change", ["content", "name", "extra"])
def test_template_hash_moves_with_any_input(tmp_path: Path, change: str) -> None:
    a = tmp_path / "a.sql"
    a.write_text("one")
    base = db.template_hash([a], "17.1;timescaledb=2.32.0")
    if change == "content":
        a.write_text("two")
        assert db.template_hash([a], "17.1;timescaledb=2.32.0") != base
    elif change == "name":
        renamed = a.rename(tmp_path / "c.sql")
        assert db.template_hash([renamed], "17.1;timescaledb=2.32.0") != base
    else:
        assert db.template_hash([a], "17.1;timescaledb=2.33.0") != base


def test_template_name_is_the_prefix_and_twelve_hex() -> None:
    digest = db.template_hash([Path(db.__file__)])
    assert db.template_name(digest) == f"indicagent_tmpl_{digest[:12]}"
    assert db.template_name(digest).startswith(db.TEMPLATE_PREFIX)


@pytest.mark.parametrize("name", ["x; DROP DATABASE postgres", 'a"b', "Upper", "", "a" * 64, "a-b"])
def test_an_unsafe_database_name_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="unsafe database name"):
        db._checked(name)


def test_a_session_name_passes_the_check() -> None:
    assert db._checked(db.TEST_DB_NAME) == db.TEST_DB_NAME


@pytest.mark.parametrize(
    ("comment", "stale"),
    [
        (None, True),
        ("", True),
        ("used yesterday", True),
        ("used not-a-time", True),
        (f"used {(NOW - timedelta(hours=1)).replace(tzinfo=None).isoformat()}", False),
        (f"used {(NOW - timedelta(hours=30)).replace(tzinfo=None).isoformat()}", True),
        ("built 2026-11-27T11:00:00+00:00", True),
        (f"used {(NOW - timedelta(hours=23)).isoformat()}", False),
        (f"used {(NOW - timedelta(hours=25)).isoformat()}", True),
    ],
)
def test_a_template_is_stale_after_a_day_or_without_a_stamp(
    comment: str | None, stale: bool
) -> None:
    assert db._template_is_stale(comment, NOW) is stale


def test_the_template_inputs_exist_and_include_the_replayed_migrations_and_both_modules() -> None:
    inputs = baseline.template_inputs()
    assert all(p.is_file() for p in inputs)
    names = {p.name for p in inputs}
    assert {"baseline.py", "db.py"} <= names
    assert all(p in inputs for p in baseline.migrations_to_replay())
    assert not any(baseline._migration_number(p) in baseline._LIVE_BUILD_ONLY for p in inputs)


def test_the_replayed_migrations_are_those_above_the_cutoff_or_not_in_the_baseline() -> None:
    # empty right after a regeneration: every committed migration is then in the baseline
    numbers = {baseline._migration_number(p) for p in baseline.migrations_to_replay()}
    assert all(
        n > baseline._BASELINE_MIGRATION_CUTOFF or n in baseline._NOT_IN_BASELINE for n in numbers
    )


def test_the_compose_file_is_a_capped_disposable_cluster_on_5442() -> None:
    compose = yaml.safe_load((ROOT / "production" / "docker-compose.testdb.yml").read_text())
    service = compose["services"]["testdb"]
    assert compose["name"] == "indicagent-testdb"
    assert service["ports"] == ["127.0.0.1:5442:5432"]
    assert service["mem_limit"] == "4g" and service["cpus"] == 4
    assert any(entry.startswith("/var/lib/postgresql:") for entry in service["tmpfs"])
    assert "fsync=off" in service["command"] and "archive_mode=off" in service["command"]
    assert "volumes" not in service, "a data volume would outlive the container"


def test_the_compose_file_cannot_recreate_the_production_database() -> None:
    compose = yaml.safe_load((ROOT / "production" / "docker-compose.testdb.yml").read_text())
    production = yaml.safe_load((ROOT / "production" / "docker-compose.yml").read_text())
    assert compose["name"] != production.get("name")
    assert compose["services"]["testdb"]["container_name"] != "timescaledb"
    assert not any("5432:" in p and "5442" not in p for p in compose["services"]["testdb"]["ports"])


@pytest.mark.parametrize(
    "key", ["TimeZone", "DateStyle", "statement_timeout", "app.custom_setting"]
)
def test_the_canonical_names_the_server_stores_pass_the_setting_name_check(key: str) -> None:
    assert db._GUC.match(key)


@pytest.mark.parametrize("key", ["", "1abc", "a b", "x;y", 'a"b'])
def test_an_unsafe_setting_name_fails_the_check(key: str) -> None:
    assert not db._GUC.match(key)


def test_the_harness_refuses_a_database_url_off_the_test_cluster() -> None:
    """A process importing db.py with DATABASE_URL on another cluster (production on 5432) must
    stop at import, never take that database as its session database (todo 656 review)."""
    import os
    import subprocess
    import sys

    repo = Path(__file__).resolve().parents[2]
    # any URL off the test cluster: another host stands in for production, so no live DSN is named
    off_cluster = db.TEST_CLUSTER.replace(db.TEST_CLUSTER_HOST, "elsewhere.invalid") + "/indicagent"
    env = {**os.environ, "DATABASE_URL": off_cluster}
    result = subprocess.run(
        [sys.executable, "-c", "import tests.integration.db"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode != 0
    assert "not on the integration test cluster" in result.stderr


def test_migrations_replay_in_numeric_order(tmp_path, monkeypatch) -> None:
    """Sorted by number, not by file name: a four-digit migration replays after 999."""
    for name in ("999_a.sql", "1000_b.sql", "1001_c.sql"):
        (tmp_path / name).write_text("SELECT 1;")
    monkeypatch.setattr(baseline, "_MIGRATIONS_DIR", tmp_path)
    monkeypatch.setattr(baseline, "_LIVE_BUILD_ONLY", frozenset())
    names = [p.name for p in baseline.migrations_to_replay()]
    assert names == ["999_a.sql", "1000_b.sql", "1001_c.sql"]


def test_ci_replay_cutoff_equals_the_baseline_cutoff():
    """The CI db-tests job replays the migrations above its own `cutoff=`; a drift from baseline.py skips or repeats some."""
    import re
    from pathlib import Path

    from tests.integration import baseline

    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text()
    match = re.search(r"^\s*cutoff=(\d+)\s*$", ci, re.M)
    assert match is not None
    assert int(match.group(1)) == baseline._BASELINE_MIGRATION_CUTOFF
