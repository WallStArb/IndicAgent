"""
pytest configuration and fixtures for IndicAgent tests.
"""

import os
import sys
import uuid
from pathlib import Path

# One BLAS/OpenMP/numba thread per pytest-xdist worker (todo 529): N workers that each start a
# full-width thread pool oversubscribe the cores and ran every test about 5x slower. This has to
# run before numpy or numba is first imported in the worker.
if os.environ.get("PYTEST_XDIST_WORKER"):
    for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"):
        os.environ.setdefault(_var, "1")

# Ensure the project root is on sys.path so services/ is importable
_project_root = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, _project_root)
# Also add services/ so that `import _path_bootstrap` works when test files
# import from services.* as a package (service scripts use services/ as sys.path[0])
_services_dir = str(Path(__file__).resolve().parent.parent / "services")
if _services_dir not in sys.path:
    sys.path.insert(0, _services_dir)

from unittest.mock import AsyncMock  # noqa: E402

import pytest  # noqa: E402

# Disable OTel startup validation in tests (no collector running)
os.environ.setdefault("OTEL_VALIDATION_DISABLED", "1")
# No test reaches a collector (2026-12-31: one test started a daemon, whose init_otel_providers pointed the
# whole worker at the live collector, and later tests raised eight false OneshotJobFailed alerts). The
# first provider set wins, so these, which export nowhere, keep init_otel_providers from adding an
# exporter; a subprocess gets a closed port instead of the live endpoint.
os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = "http://127.0.0.1:9"
from opentelemetry import metrics as _otel_metrics  # noqa: E402
from opentelemetry import trace as _otel_trace  # noqa: E402
from opentelemetry.sdk.metrics import MeterProvider as _MeterProvider  # noqa: E402
from opentelemetry.sdk.trace import TracerProvider as _TracerProvider  # noqa: E402

_otel_metrics.set_meter_provider(_MeterProvider())
_otel_trace.set_tracer_provider(_TracerProvider())
import pytest_asyncio  # noqa: E402

# Set test environment
os.environ["INDICAGENT_ENV"] = "test"
# This process's own integration database on the test cluster (port 5442, todo 656): one name per
# process, so every xdist worker and every session owns a database nobody else touches. The
# `indicagent_test` prefix keeps the unit-suite live-database guard treating it as non-live; the one
# place that names the cluster is tests/integration/db.py. Nothing connects unless an integration
# test asks for it.
os.environ["DATABASE_URL"] = (
    f"postgresql://postgres:postgres@localhost:5442/indicagent_test_{uuid.uuid4().hex[:8]}"
)


@pytest.fixture(scope="session", autouse=True)
def _contain_tempfile(tmp_path_factory):
    """Route every bare `tempfile` call into pytest's own temp root.

    Helpers that call `tempfile.mkdtemp()` without cleanup left about 10,000 directories in /tmp;
    pytest keeps only its last three runs' roots. TMPDIR covers worker subprocesses.
    """
    import tempfile

    root = str(tmp_path_factory.mktemp("tempfile"))
    old_tempdir, old_env = tempfile.tempdir, os.environ.get("TMPDIR")
    tempfile.tempdir = root
    os.environ["TMPDIR"] = root
    yield
    tempfile.tempdir = old_tempdir
    if old_env is None:
        os.environ.pop("TMPDIR", None)
    else:
        os.environ["TMPDIR"] = old_env


@pytest_asyncio.fixture
async def mock_database_connection():
    """Mock database connection for testing."""
    conn_mock = AsyncMock()
    conn_mock.fetchval = AsyncMock(return_value=1)
    conn_mock.fetch = AsyncMock(return_value=[])
    conn_mock.execute = AsyncMock(return_value="INSERT 0 1")
    conn_mock.close = AsyncMock()
    return conn_mock


def pytest_addoption(parser: pytest.Parser) -> None:
    """Here, not in tests/integration/conftest.py, so the flag parses whatever path pytest is
    given; the skip hook for the marker lives with the integration fixtures."""
    parser.addoption(
        "--live-catalog",
        action="store_true",
        default=False,
        help="run the tests marked live_catalog, which read the production catalog read-only",
    )


def pytest_xdist_auto_num_workers(config):
    """`-n auto` takes half the cores: the box also runs the live services and other sessions."""
    return max(1, (os.cpu_count() or 2) // 2)
