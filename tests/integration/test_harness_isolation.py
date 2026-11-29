"""The integration harness's own guarantees (todo 656, review focus 1 to 4), on the test cluster.

Every test builds its own throwaway templates and session databases under random names and drops them
afterwards, so none touches the real template or another session's database.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg import sql

from tests.integration import db

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

# A prefix the sessions' own sweep ignores: these tests create session-like databases without leases, and
# a worker starting meanwhile must not drop them as dead sessions.
PREFIX = "indicagent_itest_"


def _digest() -> str:
    return uuid.uuid4().hex + uuid.uuid4().hex


def _tiny_build(calls: list[str], delay: float = 0.0) -> Callable[[str], None]:
    def build(name: str) -> None:
        calls.append(name)
        time.sleep(delay)
        with psycopg.connect(db.url_for(name), autocommit=True) as conn:
            conn.execute("CREATE TABLE marker (n int)")
            conn.execute("INSERT INTO marker VALUES (1)")

    return build


@pytest.fixture
def cleanup() -> Iterator[list[str]]:
    names: list[str] = []
    yield names
    with db.maintenance() as conn:
        for name in names:
            db.drop_database(conn, name)


def _exists(name: str) -> bool:
    with db.maintenance() as conn:
        return db._database_flags(conn, name) is not None


def test_the_session_database_is_its_own_and_carries_the_session_timeout() -> None:
    with db.connect() as conn:
        assert conn.execute("SELECT current_database()").fetchone()[0] == db.TEST_DB_NAME
        assert conn.execute("SHOW statement_timeout").fetchone()[0] == "1min"
    assert db.TEST_DB_NAME.startswith(db.SESSION_PREFIX)


def test_two_sessions_with_no_template_build_it_once_and_both_reuse_it(cleanup: list[str]) -> None:
    digest, calls = _digest(), []
    cleanup.append(db.template_name(digest))
    results: list[str] = []
    threads = [
        threading.Thread(
            target=lambda: results.append(db.ensure_template(digest, _tiny_build(calls, 1.0)))
        )
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert results == [db.template_name(digest)] * 2
    assert calls == [db.template_name(digest)], "the second session built it again"


def test_a_failed_build_leaves_no_template_and_the_next_session_builds_again(
    cleanup: list[str],
) -> None:
    digest = _digest()
    name = db.template_name(digest)
    cleanup.append(name)

    def broken(_name: str) -> None:
        raise RuntimeError("build failed")

    with pytest.raises(RuntimeError, match="build failed"):
        db.ensure_template(digest, broken)
    assert not _exists(name)
    calls: list[str] = []
    assert db.ensure_template(digest, _tiny_build(calls)) == name and calls == [name]


def test_a_half_built_database_of_the_template_name_is_replaced(cleanup: list[str]) -> None:
    digest = _digest()
    name = db.template_name(digest)
    cleanup.append(name)
    with db.maintenance() as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    calls: list[str] = []
    db.ensure_template(digest, _tiny_build(calls))
    assert calls == [name]


def test_a_worktree_with_other_inputs_builds_its_own_template_and_leaves_main_s(
    cleanup: list[str],
) -> None:
    main, other = _digest(), _digest()
    cleanup += [db.template_name(main), db.template_name(other)]
    main_calls: list[str] = []
    other_calls: list[str] = []
    assert db.ensure_template(main, _tiny_build(main_calls)) != db.ensure_template(
        other, _tiny_build(other_calls)
    )
    with db.maintenance() as conn:
        assert db._database_flags(conn, db.template_name(main)) == (True, True)
    assert main_calls and other_calls


def test_concurrent_copies_from_one_template_all_succeed(cleanup: list[str]) -> None:
    digest = _digest()
    template = db.ensure_template(digest, _tiny_build([]))
    cleanup.append(template)
    names = [f"{PREFIX}{uuid.uuid4().hex[:8]}" for _ in range(4)]
    cleanup.extend(names)
    errors: list[BaseException] = []

    def copy(name: str) -> None:
        try:
            db.create_session_database(template, name)
        except BaseException as error:  # collected, asserted below
            errors.append(error)

    threads = [threading.Thread(target=copy, args=(n,)) for n in names]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert errors == []
    for name in names:
        with psycopg.connect(db.url_for(name)) as conn:
            assert conn.execute("SELECT n FROM marker").fetchone()[0] == 1


def test_the_sweep_drops_a_dead_session_s_database_and_never_a_live_one(
    cleanup: list[str],
) -> None:
    digest = _digest()
    template = db.ensure_template(digest, _tiny_build([]))
    cleanup.append(template)
    dead = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    live = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    cleanup += [dead, live]
    db.create_session_database(template, dead)  # its owner never held a lease: a killed session
    with db.session_lease(live):
        db.create_session_database(template, live)
        dropped = db.sweep_stale(template, only={dead, live}, session_prefix=PREFIX)
        assert dead in dropped and live not in dropped
        assert not _exists(dead) and _exists(live)
    assert _exists(db.TEST_DB_NAME), "the sweep dropped this session's own database"


def test_provisioning_builds_and_copies_in_one_step_and_refreshes_the_use_stamp(
    cleanup: list[str],
) -> None:
    digest = _digest()
    name = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    cleanup += [db.template_name(digest), name]
    calls: list[str] = []
    assert db.provision_session_database(digest, _tiny_build(calls), name) == db.template_name(
        digest
    )
    with db.maintenance() as conn:
        conn.execute(
            sql.SQL("COMMENT ON DATABASE {} IS 'used 2020-01-01T00:00:00+00:00'").format(
                sql.Identifier(db.template_name(digest))
            )
        )
    again = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    cleanup.append(again)
    db.provision_session_database(digest, _tiny_build(calls), again)
    assert len(calls) == 1, "the second session rebuilt a finished template"
    with db.maintenance() as conn:
        stamp = conn.execute(
            "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s",
            (db.template_name(digest),),
        ).fetchone()[0]
    assert not db._template_is_stale(stamp, datetime.now(UTC)), "a reuse must refresh the stamp"


def test_a_copy_of_a_template_that_is_gone_fails_loud_and_creates_nothing(
    cleanup: list[str],
) -> None:
    name = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    cleanup.append(name)
    with pytest.raises(RuntimeError, match="does not exist"):
        db.create_session_database(db.template_name(_digest()), name)
    assert not _exists(name)


def test_a_session_copy_keeps_the_per_database_settings_of_its_template(
    cleanup: list[str],
) -> None:
    digest = _digest()
    template_calls: list[str] = []

    def build(name: str) -> None:
        _tiny_build(template_calls)(name)
        with psycopg.connect(db.url_for("postgres"), autocommit=True) as conn:
            conn.execute(
                sql.SQL("ALTER DATABASE {} SET timezone = 'Asia/Tokyo'").format(
                    sql.Identifier(name)
                )
            )

    template = db.ensure_template(digest, build)
    name = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    cleanup += [template, name]
    db.create_session_database(template, name)
    with psycopg.connect(db.url_for(name)) as conn:
        assert conn.execute("SHOW timezone").fetchone()[0] == "Asia/Tokyo"
        assert conn.execute("SHOW statement_timeout").fetchone()[0] == "1min"


def test_a_half_built_leftover_is_swept_and_a_database_being_built_is_never_taken(
    cleanup: list[str],
) -> None:
    leftover = db.template_name(
        _digest()
    )  # a builder died: not a template, and nobody holds the lock
    cleanup.append(leftover)
    with db.maintenance() as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(leftover)))
    assert db.sweep_stale(db.template_name(_digest()), only={leftover}) == [leftover]
    digest, release, started = _digest(), threading.Event(), threading.Event()
    cleanup.append(db.template_name(digest))

    def slow(name: str) -> None:
        started.set()
        release.wait(30)
        _tiny_build([])(name)

    builder = threading.Thread(target=lambda: db.ensure_template(digest, slow))
    builder.start()
    assert started.wait(30)
    swept: list[str] = []
    sweeper = threading.Thread(
        target=lambda: swept.extend(
            db.sweep_stale(db.template_name(_digest()), only={db.template_name(digest)})
        )
    )
    sweeper.start()  # waits for the build lock: the builder holds it, so it cannot take the database
    time.sleep(1)
    assert sweeper.is_alive() and _exists(db.template_name(digest))
    release.set()
    builder.join(60)
    sweeper.join(60)
    assert swept == [], "a finished fresh template was swept"


def test_a_template_older_than_a_day_is_swept_and_a_fresh_one_is_not(cleanup: list[str]) -> None:
    old, fresh, current = _digest(), _digest(), _digest()
    cleanup += [db.template_name(d) for d in (old, fresh, current)]
    for digest in (old, fresh, current):
        db.ensure_template(digest, _tiny_build([]))
    with db.maintenance() as conn:
        conn.execute(
            sql.SQL("COMMENT ON DATABASE {} IS 'used 2020-01-01T00:00:00+00:00'").format(
                sql.Identifier(db.template_name(old))
            )
        )
    names = {db.template_name(d) for d in (old, fresh, current)}
    db.sweep_stale(db.template_name(current), only=names)
    assert not _exists(db.template_name(old))
    assert _exists(db.template_name(fresh)) and _exists(db.template_name(current))


def test_a_cluster_that_does_not_answer_raises_one_error_naming_the_container_and_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dead = "postgresql://postgres:postgres@localhost:59999"
    monkeypatch.setattr(db, "TEST_CLUSTER", dead)
    monkeypatch.setattr(db, "MAINTENANCE_URL", f"{dead}/postgres")
    with pytest.raises(db.ClusterDown) as raised:
        db.maintenance()
    message = str(raised.value)
    assert "indicagent-testdb" in message and "docker compose" in message
    assert "docker-compose.testdb.yml" in message
