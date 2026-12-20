"""Every APR key the run launcher reads is classified by what carries it (todo 813)."""

import ast
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _run_spec():
    sys.path.insert(0, str(REPO / "scripts" / "research"))
    try:
        import run_spec
    finally:
        sys.path.pop(0)
    return run_spec


def test_the_three_classes_are_disjoint_and_name_what_the_launcher_reads():
    rs = _run_spec()
    classes = (rs.APR_RECIPE_KEYS, rs.APR_EVIDENCE_KEYS, rs.APR_EXECUTION_KEYS)
    flat = [k for c in classes for k in c]
    assert len(flat) == len(set(flat))
    assert set(rs._BUDGET_KEYS) == set(rs.APR_RECIPE_KEYS)
    assert set(rs._CONTRIBUTION_KEYS) <= set(rs.APR_EVIDENCE_KEYS)
    assert not any(k.startswith("alpha.research.contribution.shapley_s") for k in flat)


def test_every_evidence_key_has_a_record_field():
    from src.intelligence.research import contribution, evidence

    assert contribution.SCHEMA == 2  # exact_max_families is recorded in the block's settings
    assert "min_band_shifts" in evidence.TermStructureRecord.__dataclass_fields__


_APR_KEY = re.compile(r"^(alpha|infra|threshold)\.[a-z0-9_.]+$")


def _apr_literals_in_run_spec() -> set[str]:
    """Every string literal in the launcher that has the shape of an APR key."""
    tree = ast.parse((REPO / "scripts" / "research" / "run_spec.py").read_text(encoding="utf-8"))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and _APR_KEY.match(node.value)
    }


def test_every_apr_key_literal_in_the_launcher_is_classified():
    rs = _run_spec()
    classified = {*rs.APR_RECIPE_KEYS, *rs.APR_EVIDENCE_KEYS, *rs.APR_EXECUTION_KEYS}
    assert _apr_literals_in_run_spec() <= classified  # a fourth tuple or a bare cfg.get fails here


def test_a_retired_contribution_key_is_in_no_class_and_no_launcher_literal():
    from tools import check_apr_guard as cag

    rs = _run_spec()
    classified = {*rs.APR_RECIPE_KEYS, *rs.APR_EVIDENCE_KEYS, *rs.APR_EXECUTION_KEYS}
    retired = cag.retired_guarded()
    assert retired  # migration 691 retires three keys
    assert retired.isdisjoint(classified | _apr_literals_in_run_spec())
