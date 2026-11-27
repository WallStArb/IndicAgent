"""No integration test names the production cluster or a fixed test database (todo 656, task 3).

Every file under tests/integration/ takes its database from `tests/integration/db.py`: the per-session
database on the dedicated test cluster (port 5442). A `:5432/` DSN literal, or a bare `indicagent_test"`
name, would send a test to the production cluster or to a database another session owns. `db.py` is the one
place that names ports; its production catalog URL is the only 5432 it may hold, used by the schema sync
test behind `--live-catalog`.
"""

from __future__ import annotations

import re
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parents[1] / "integration"

PRODUCTION_PORT = re.compile(r":5432\b")
FIXED_TEST_DATABASE = re.compile(r"""indicagent_test["'`]""")


def _files() -> list[Path]:
    return sorted(p for p in INTEGRATION.rglob("*.py") if "__pycache__" not in p.parts)


def test_the_integration_directory_is_scanned() -> None:
    names = {p.name for p in _files()}
    assert {"conftest.py", "db.py"} <= names


def test_no_integration_file_names_the_production_port() -> None:
    hits = [
        f"{p.relative_to(INTEGRATION)}:{n}"
        for p in _files()
        if p.name != "db.py"
        for n, line in enumerate(p.read_text().splitlines(), 1)
        if PRODUCTION_PORT.search(line)
    ]
    assert hits == [], "a DSN literal on :5432 (import it from tests/integration/db.py)"


def test_no_integration_file_names_the_fixed_test_database() -> None:
    hits = [
        f"{p.relative_to(INTEGRATION)}:{n}"
        for p in _files()
        for n, line in enumerate(p.read_text().splitlines(), 1)
        if FIXED_TEST_DATABASE.search(line)
    ]
    assert hits == [], "the bare indicagent_test name (the session database is db.TEST_DB_NAME)"


def test_the_only_production_url_in_db_py_is_the_catalog_one() -> None:
    lines = [
        line.strip()
        for line in (INTEGRATION / "db.py").read_text().splitlines()
        if PRODUCTION_PORT.search(line) and not line.lstrip().startswith("#")
    ]
    assert len(lines) == 1 and lines[0].startswith("PRODUCTION_CATALOG_URL"), lines
