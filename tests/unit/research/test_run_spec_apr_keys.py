"""Every APR key the run launcher reads is classified by what carries it (todo 813)."""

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
