"""The integration test cluster and its per-session databases (todo 656, task 3).

Integration tests run on `indicagent-testdb`, a disposable Postgres on port 5442 (compose file
`production/docker-compose.testdb.yml`), never on the production cluster. Every session, and every
xdist worker, owns one database named `indicagent_test_<8 hex>` that it copies from a template
`indicagent_tmpl_<hash12>`. The template is built once per hash of its inputs (the baseline and seed
files, the replayed migrations, the server's version and extensions, this file and `baseline.py`) under
an advisory lock, so concurrent sessions wait and reuse it, and a worktree whose migrations differ
builds its own template without touching main's.

Liveness is an advisory lock: a session holds `pg_advisory_lock(hashtext(<its database name>))` on a
connection for its whole life, so a database whose lock another session can take belongs to a dead
session and is swept. The server frees the lock when the connection dies, however the session ended.

This is the one module that names ports. `PRODUCTION_CATALOG_URL` is the only production DSN in the
integration suite: the schema sync test reads catalogs from it behind `--live-catalog`.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg import sql

TEST_CLUSTER_HOST = "localhost"
TEST_CLUSTER_PORT = 5442
TEST_CLUSTER = f"postgresql://postgres:postgres@{TEST_CLUSTER_HOST}:{TEST_CLUSTER_PORT}"
MAINTENANCE_URL = f"{TEST_CLUSTER}/postgres"
PRODUCTION_CATALOG_URL = "postgresql://postgres:postgres@localhost:5432/indicagent"

SESSION_PREFIX = "indicagent_test_"
TEMPLATE_PREFIX = "indicagent_tmpl_"
TEMPLATE_STALE_AFTER = timedelta(hours=24)
SESSION_STATEMENT_TIMEOUT = (
    "60s"  # no test holds a backend longer; the template build runs without it
)

COMPOSE_HINT = (
    "docker compose -f production/docker-compose.testdb.yml -p indicagent-testdb up -d --wait"
)
_NAME = re.compile(r"^[a-z0-9_]{1,63}$")
_BUILD_LOCK_KEY = "indicagent_integration_template_build"

# tests/conftest.py sets DATABASE_URL once at import, to this process's own session database.
TEST_DB_URL = os.environ["DATABASE_URL"]
TEST_DB_NAME = TEST_DB_URL.rsplit("/", 1)[1]


class ClusterDown(RuntimeError):
    """The test cluster does not answer; the message names the container and the command."""


def url_for(database: str) -> str:
    """The test cluster DSN of one database."""
    return f"{TEST_CLUSTER}/{database}"


def _checked(name: str) -> str:
    if not _NAME.match(name):
        raise ValueError(f"unsafe database name {name!r}")
    return name


def _open(url: str, *, autocommit: bool) -> psycopg.Connection:
    try:
        return psycopg.connect(url, autocommit=autocommit, connect_timeout=5)
    except psycopg.OperationalError as error:
        if url.startswith(TEST_CLUSTER):
            raise ClusterDown(
                f"the integration test cluster is not answering on {TEST_CLUSTER_HOST}:"
                f"{TEST_CLUSTER_PORT} (container indicagent-testdb); start it with: {COMPOSE_HINT}\n"
                f"({error})"
            ) from error
        raise


def connect(*, autocommit: bool = True) -> psycopg.Connection:
    """A connection to this session's database."""
    return _open(TEST_DB_URL, autocommit=autocommit)


def maintenance(*, autocommit: bool = True) -> psycopg.Connection:
    """A connection to the cluster's `postgres` database, for creating and dropping databases."""
    return _open(MAINTENANCE_URL, autocommit=autocommit)


def template_name(digest: str) -> str:
    return f"{TEMPLATE_PREFIX}{digest[:12]}"


def template_hash(paths: Iterable[Path], extra: str = "") -> str:
    """SHA-256 over the content of every input file, by file name, and `extra` (the server
    fingerprint). The order of `paths` does not matter; a renamed or edited file moves the hash."""
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda p: p.name):
        digest.update(path.name.encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    digest.update(extra.encode())
    return digest.hexdigest()


def server_fingerprint(conn: psycopg.Connection) -> str:
    """The server version and the default version of each extension the baseline needs, so a new
    image builds a new template."""
    version = conn.execute("SHOW server_version").fetchone()[0]
    extensions = conn.execute(
        "SELECT name, default_version FROM pg_available_extensions "
        "WHERE name IN ('timescaledb', 'vector', 'timescaledb_toolkit') ORDER BY name"
    ).fetchall()
    return f"{version};" + ";".join(f"{n}={v}" for n, v in extensions)


@contextmanager
def _build_lock(conn: psycopg.Connection) -> Iterator[None]:
    """Serializes template builds and every copy from a template (a copy needs the source idle)."""
    conn.execute("SELECT pg_advisory_lock(hashtext(%s))", (_BUILD_LOCK_KEY,))
    try:
        yield
    finally:
        conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (_BUILD_LOCK_KEY,))


def _database_flags(conn: psycopg.Connection, name: str) -> tuple[bool, bool] | None:
    """(exists, is a finished template) as (datistemplate, not datallowconn), or None when absent."""
    row = conn.execute(
        "SELECT datistemplate, datallowconn FROM pg_database WHERE datname = %s", (name,)
    ).fetchone()
    return None if row is None else (row[0], not row[1])


def drop_database(conn: psycopg.Connection, name: str) -> None:
    """Drop a database, ending its backends first; a template is demoted so Postgres allows it."""
    _checked(name)
    if _database_flags(conn, name) is not None:
        conn.execute(
            sql.SQL("ALTER DATABASE {} WITH IS_TEMPLATE false ALLOW_CONNECTIONS true").format(
                sql.Identifier(name)
            )
        )
    conn.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = %s AND pid <> pg_backend_pid()",
        (name,),
    )
    conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))


def ensure_template(digest: str, build: Callable[[str], None]) -> str:
    """The name of the finished template for `digest`, building it with `build(database_name)` when
    it is missing. A leftover half-built database of that name (a killed builder) is dropped and
    rebuilt. The build runs under the cluster-wide build lock."""
    name = _checked(template_name(digest))
    with maintenance() as conn, _build_lock(conn):
        flags = _database_flags(conn, name)
        if flags == (True, True):
            return name
        drop_database(conn, name)
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            build(name)
            stamp = datetime.now(UTC).isoformat()
            conn.execute(
                sql.SQL("COMMENT ON DATABASE {} IS {}").format(
                    sql.Identifier(name), sql.Literal(f"built {stamp}")
                )
            )
            conn.execute(
                sql.SQL("ALTER DATABASE {} WITH IS_TEMPLATE true ALLOW_CONNECTIONS false").format(
                    sql.Identifier(name)
                )
            )
        except BaseException:
            drop_database(conn, name)
            raise
    return name


def create_session_database(template: str, name: str) -> None:
    """Copy `template` to a new database `name` with the session statement timeout."""
    _checked(template)
    _checked(name)
    with maintenance() as conn, _build_lock(conn):
        conn.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(name), sql.Identifier(template)
            )
        )
    with maintenance() as conn:
        conn.execute(
            sql.SQL("ALTER DATABASE {} SET statement_timeout = {}").format(
                sql.Identifier(name), sql.Literal(SESSION_STATEMENT_TIMEOUT)
            )
        )


@contextmanager
def session_lease(name: str) -> Iterator[None]:
    """Hold the liveness lock of one session database on its own connection until the block ends."""
    _checked(name)
    with maintenance() as conn:
        conn.execute("SELECT pg_advisory_lock(hashtext(%s))", (name,))
        yield


def sweep_stale(current_template: str, *, now: datetime | None = None) -> list[str]:
    """Drop the databases of dead sessions and templates older than a day that are not the current
    one. A session database whose liveness lock can be taken has no live owner. Returns the names
    dropped."""
    now = now or datetime.now(UTC)
    dropped: list[str] = []
    with maintenance() as conn:
        for (name,) in conn.execute(
            "SELECT datname FROM pg_database WHERE datname LIKE %s AND datname <> %s",
            (SESSION_PREFIX.replace("_", r"\_") + "%", TEST_DB_NAME),
        ).fetchall():
            if conn.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (name,)).fetchone()[0]:
                try:
                    drop_database(conn, name)
                    dropped.append(name)
                finally:
                    conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (name,))
        for name, comment in conn.execute(
            "SELECT d.datname, pg_catalog.shobj_description(d.oid, 'pg_database') "
            "FROM pg_database d WHERE d.datname LIKE %s AND d.datname <> %s",
            (TEMPLATE_PREFIX.replace("_", r"\_") + "%", current_template),
        ).fetchall():
            if _template_is_stale(comment, now):
                drop_database(conn, name)
                dropped.append(name)
    return dropped


def _template_is_stale(comment: str | None, now: datetime) -> bool:
    """A template with no readable build stamp is stale: only this module writes one."""
    if not comment or not comment.startswith("built "):
        return True
    try:
        built = datetime.fromisoformat(comment.removeprefix("built "))
    except ValueError:
        return True
    return now - built > TEMPLATE_STALE_AFTER
