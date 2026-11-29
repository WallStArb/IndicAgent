"""Shared fixtures for tests/integration/.

Each session (and each xdist worker) runs on its own database on the integration test cluster
(`indicagent-testdb`, port 5442), copied from a template that is built once per hash of its inputs.
See `db.py` for the template, the liveness lock and the sweep, and `baseline.py` for what the
template holds and the history of the pinned schema baseline (todos 064, 119, 591, 655, 656).

Deliberately a directory-level conftest.py (not folded into tests/conftest.py) so the setup cost is
only paid for the tests/integration/ suite, never the unit test loop.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import suppress

import psycopg
import pytest

from tests.integration import baseline, db


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """A live_catalog test reads production (todo 656): it runs only when asked for by flag."""
    if config.getoption("--live-catalog", default=False):
        return
    skip = pytest.mark.skip(reason="reads the production catalog: pass --live-catalog")
    for item in items:
        if item.get_closest_marker("live_catalog"):
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def migrated_test_database() -> Iterator[None]:
    """This session's database, copied from the template for the current inputs and dropped at the
    end. The liveness lease is taken first, so another session's sweep never drops a database that
    is still being created. A cluster that does not answer stops the run with one message naming
    the container and the command, not one error per test."""
    if sys.platform not in ("linux", "darwin"):
        pytest.skip("the integration suite needs a local psql client")
    name = db.TEST_DB_NAME
    try:
        with db.session_lease(name):
            with db.maintenance() as conn:
                fingerprint = db.server_fingerprint(conn)
            try:
                template = db.provision_session_database(
                    db.template_hash(baseline.template_inputs(), fingerprint),
                    baseline.build_template,
                    name,
                )
                with suppress(
                    psycopg.Error
                ):  # housekeeping: another session's leftover is not this run's failure
                    db.sweep_stale(template)
                yield
            finally:
                with suppress(psycopg.Error, db.ClusterDown), db.maintenance() as conn:
                    db.drop_database(conn, name)
    except db.ClusterDown as error:
        pytest.exit(str(error), returncode=2)
