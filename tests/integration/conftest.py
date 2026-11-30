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

# xdist modes that keep a class on one worker; the others split a class across workers.
_CLASS_SAFE_DIST = frozenset({"loadscope", "loadfile", "each"})
_DIST_KEY = "indicagent_integration_dist"  # the controller's final --dist, sent to each worker


def pytest_configure(config: pytest.Config) -> None:
    """Under xdist, distribute by class (todo 717). Two classes are one ordered sequence on a
    class-scoped fixture (TestIcMeasureIntegration, TestBulkLoadIntegration). `load`, `loadgroup`
    without marks and `worksteal` hand one class's cases to different workers, each with its own
    fixture, so a case runs without the rows its predecessors wrote. They become `loadscope` here,
    before xdist builds its scheduler; a class-safe mode is kept. The unit suite never loads this
    conftest."""
    if hasattr(config, "workerinput"):
        return
    if getattr(config.option, "dist", "no") not in _CLASS_SAFE_DIST | {"no"}:
        config.option.dist = "loadscope"


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node) -> None:  # noqa: ANN001 (xdist's WorkerController)
    """Controller side, once per worker: send the final --dist (xdist resets a worker's own)."""
    node.workerinput[_DIST_KEY] = node.config.option.dist


def class_scheduling_refusal(config: pytest.Config) -> str | None:
    """Why this xdist worker must not run: its controller did not load this conftest (a
    `pytest tests -n` run sends no mode) or schedules in a way that splits a class (todo 717).
    None outside xdist or when the mode keeps each class on one worker."""
    workerinput = getattr(config, "workerinput", None)
    if workerinput is None or workerinput.get(_DIST_KEY) in _CLASS_SAFE_DIST:
        return None
    return (
        "tests/integration under xdist must be distributed by class (its stateful classes are "
        "one ordered sequence each): run it as its own invocation, `pytest tests/integration "
        "-n 4`, which sets --dist loadscope itself"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """A live_catalog test reads production (todo 656): it runs only when asked for by flag."""
    if config.getoption("--live-catalog", default=False):
        return
    skip = pytest.mark.skip(reason="reads the production catalog: pass --live-catalog")
    for item in items:
        if item.get_closest_marker("live_catalog"):
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def migrated_test_database(request: pytest.FixtureRequest) -> Iterator[None]:
    """This session's database, copied from the template for the current inputs and dropped at the
    end. The liveness lease is taken first, so another session's sweep never drops a database that
    is still being created. A cluster that does not answer stops the run with one message naming
    the container and the command, not one error per test."""
    if refusal := class_scheduling_refusal(request.config):
        pytest.fail(refusal, pytrace=False)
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
