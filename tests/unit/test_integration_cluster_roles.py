"""The integration template's roles fixture creates every role the schema baseline names."""

import re
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "integration" / "fixtures"
_NAMED = re.compile(r"\b(?:TO|FROM)\s+([a-z_][a-z0-9_]*)\s*;")
_CREATED = re.compile(r"CREATE ROLE\s+([a-z_][a-z0-9_]*)")


def test_the_roles_fixture_creates_every_role_the_baseline_names() -> None:
    named = set(_NAMED.findall((FIXTURES / "schema_baseline_2026-11-05.sql").read_text()))
    created = set(_CREATED.findall((FIXTURES / "cluster_roles_2026-11-05.sql").read_text()))
    assert named - {"postgres", "public"} <= created, sorted(
        named - {"postgres", "public"} - created
    )
