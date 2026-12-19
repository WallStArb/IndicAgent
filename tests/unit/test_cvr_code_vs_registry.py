"""The codes hardcoded in code agree with the codes the migrations seed in the controlled vocabulary (CVR).

CI's DB replay seeds differently from live, so this reads the migration SQL (the seed of record) and
compares it to the code constants: a code on one side only fails. Namespaces covered: the HMM regime
labels (`kernels/_hmm.py`), the research recipe codes (`recipe.py`, `spec.py`) and the namespaces the
raw-SQL readers name (`services/ohlcv_ingress_contract.py`).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

from src.intelligence.features.kernels import _hmm
from src.intelligence.research import recipe, spec

REPO = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "production" / "migrations"

_INSERT_START = re.compile(r"INSERT\s+INTO\s+controlled_vocabulary\b", re.I)
_TUPLE = re.compile(r"\(\s*'([a-z_0-9]+)'\s*,\s*'([^']+)'")
_DEPRECATE = re.compile(r"UPDATE\s+controlled_vocabulary\b[^;]*is_deprecated", re.S | re.I)
_DELETE = re.compile(r"DELETE\s+FROM\s+controlled_vocabulary\b", re.I)


def _insert_blocks(text: str) -> list[str]:
    """Each INSERT INTO controlled_vocabulary statement, up to its semicolon outside quotes (a seed
    description may hold a semicolon)."""
    blocks = []
    for start in _INSERT_START.finditer(text):
        in_quote = False
        for i in range(start.end(), len(text)):
            ch = text[i]
            if ch == "'":
                in_quote = not in_quote
            elif ch == ";" and not in_quote:
                blocks.append(text[start.end() : i])
                break
    return blocks


def _seeded() -> dict[str, set[str]]:
    """namespace -> codes inserted by any migration (the seed of record)."""
    out: dict[str, set[str]] = {}
    for path in sorted(MIGRATIONS.glob("*.sql")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for block in _insert_blocks(text):
            for namespace, code in _TUPLE.findall(block):
                out.setdefault(namespace, set()).add(code)
    return out


SEEDED = _seeded()


def _removed_namespaces() -> set[str]:
    """Namespaces a migration deprecates or deletes codes in (the seed alone is then not the live set)."""
    touched: set[str] = set()
    for path in sorted(MIGRATIONS.glob("*.sql")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in (_DEPRECATE, _DELETE):
            for match in pattern.finditer(text):
                window = text[match.start() : match.start() + 400]
                touched |= {ns for ns in SEEDED if f"'{ns}'" in window}
    return touched


HMM_TREND_CODES = {
    _hmm._LABEL_TRENDING_UP,
    _hmm._LABEL_TRENDING_DOWN,
    _hmm._LABEL_RANGING,
    _hmm._LABEL_TRANSITION_UP,
    _hmm._LABEL_TRANSITION_DOWN,
}
HMM_VOLATILITY_CODES = {_hmm._LABEL_CALM, _hmm._LABEL_ELEVATED, _hmm._LABEL_TURBULENT}

# (namespace, the codes the code uses, where they come from)
CODE_SETS = [
    ("regime_hmm", HMM_TREND_CODES, "kernels/_hmm.py _LABEL_* trend labels"),
    ("regime_volatility", HMM_VOLATILITY_CODES, "kernels/_hmm.py _LABEL_* volatility labels"),
    (
        recipe.NS_COMBINER,
        # recipe.py: _COMBINER_POINTERS keys plus the "pod" literal pod_recipes writes
        set(recipe._COMBINER_POINTERS) | {"pod"},
        "recipe.py _COMBINER_POINTERS and the pod combiner",
    ),
    (
        recipe.NS_CONSTRUCTION_RULE,
        set(get_args(spec.ConstructionSpec.model_fields["name"].annotation)),
        "spec.py ConstructionSpec.name",
    ),
    (
        recipe.NS_TIMEFRAME,
        set(get_args(spec.MemberInputSpec.model_fields["tf"].annotation)),
        "spec.py MemberInputSpec.tf (PanelSpec.tf is a free str the spec validator narrows to these)",
    ),
]


@pytest.mark.parametrize(
    ("namespace", "code_codes", "source"), CODE_SETS, ids=[c[0] for c in CODE_SETS]
)
def test_the_codes_in_code_equal_the_seeded_registry_codes(namespace, code_codes, source):
    seeded = SEEDED.get(namespace, set())
    assert seeded, f"no migration seeds the {namespace} namespace"
    assert code_codes == seeded, (
        f"{namespace}: only in code ({source}): {sorted(code_codes - seeded)}; "
        f"only in the migration seeds: {sorted(seeded - code_codes)}"
    )


def test_no_migration_deprecates_or_deletes_a_code_in_a_namespace_compared_here():
    """If one does, the seed alone no longer equals the live codes and this test must read the later change."""
    compared = {namespace for namespace, _codes, _source in CODE_SETS}
    assert _removed_namespaces() & compared == set()


def test_the_namespaces_the_raw_readers_name_are_seeded():
    """The ingress contract reads these namespaces from the table; a typo or a dropped seed makes it empty."""
    from services import ohlcv_ingress_contract as contract

    for namespace in (contract._VENDOR_NAMESPACE, contract._KIND_NAMESPACE):
        assert SEEDED.get(
            namespace
        ), f"{namespace} is read by services/ohlcv_ingress_contract.py but no migration seeds it"


def test_every_namespace_the_recipe_writes_is_one_the_ledger_can_validate():
    """ledger._check_cvr_codes validates (namespace, code) pairs from recipe.cvr_codes against the table."""
    for namespace in (recipe.NS_COMBINER, recipe.NS_CONSTRUCTION_RULE, recipe.NS_TIMEFRAME):
        assert SEEDED.get(namespace), namespace


def test_the_parser_reads_the_seed_of_a_known_namespace():
    assert {"calm", "elevated", "turbulent"} <= SEEDED["regime_volatility"]
