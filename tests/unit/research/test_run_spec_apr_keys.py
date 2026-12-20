"""Every APR key the run launcher reads is classified by what carries it (todo 813)."""

import ast
import importlib.util
import re
import sys
from pathlib import Path

from tools import check_apr_guard as cag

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


_APR_KEY = re.compile(rf"^(?:{'|'.join(cag.APR_NAMESPACES)})\.[a-z0-9_.]+$")
_RUN_SPEC = REPO / "scripts" / "research" / "run_spec.py"


def _folded(node: ast.AST) -> str | None:
    """The string a constant or a concatenation of constants evaluates to, else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _folded(node.left), _folded(node.right)
        return None if left is None or right is None else left + right
    return None


def _keys_in(tree: ast.AST) -> set[str]:
    """Every key-shaped string in a tree, including whole concatenations (a half of one is not a key)."""
    out: set[str] = set()
    for node in ast.walk(tree):
        value = _folded(node)
        if value is not None and _APR_KEY.match(value):
            out.add(value)
    return out


def _module_constants(module: str) -> dict[str, set[str]]:
    """Module-level name -> the key-shaped strings its assigned value holds (one level; the importing module's own
    imports are not followed)."""
    try:
        spec = importlib.util.find_spec(module)
    except ModuleNotFoundError:  # `from mod import name` where name is not a submodule
        return {}
    if spec is None or spec.origin is None or not spec.origin.endswith(".py"):
        return {}
    out: dict[str, set[str]] = {}
    for node in ast.parse(Path(spec.origin).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    out.setdefault(target.id, set()).update(_keys_in(node.value))
    return out


_REPO_ROOTS = ("src", "services", "tools", "scripts")


def _apr_literals(tree: ast.AST) -> set[str]:
    """Key-shaped strings in the tree, plus those of the module-level constants it imports from the repo
    (`from m import NAME`, or `from pkg import mod` then `mod.NAME`)."""
    found = _keys_in(tree)
    modules: dict[str, dict[str, set[str]]] = {}  # local alias -> that module's constants
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.split(".")[0] in _REPO_ROOTS
        ):
            consts = _module_constants(node.module)
            for alias in node.names:
                if alias.name in consts:
                    found |= consts[alias.name]
                else:
                    sub = _module_constants(f"{node.module}.{alias.name}")
                    if sub:
                        modules[alias.asname or alias.name] = sub
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in modules
        ):
            found |= modules[node.value.id].get(node.attr, set())
    return found


def _built_at_run_time(tree: ast.AST) -> list[str]:
    """f-strings that start with an APR namespace (a key built at run time escapes the literal sweep)."""
    return [
        ast.unparse(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.JoinedStr)
        and node.values
        and isinstance(node.values[0], ast.Constant)
        and re.match(rf"(?:{'|'.join(cag.APR_NAMESPACES)})\.", str(node.values[0].value))
    ]


def _apr_literals_in_run_spec() -> set[str]:
    return _apr_literals(ast.parse(_RUN_SPEC.read_text(encoding="utf-8")))


def test_the_sweep_sees_concatenations_imported_constants_and_every_namespace():
    src = (
        "from src.intelligence.research.evidence import TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY\n"
        "A = 'feature.' + 'x.y'\nB = 'macro.z'\nC = f'alpha.{n}.k'\n"
    )
    tree = ast.parse(src)
    assert {"feature.x.y", "macro.z"} <= _keys_in(tree)
    assert _apr_literals(tree) >= {"feature.x.y", "macro.z"}
    assert _built_at_run_time(tree) == ["f'alpha.{n}.k'"]


def test_the_launcher_builds_no_apr_key_at_run_time():
    assert _built_at_run_time(ast.parse(_RUN_SPEC.read_text(encoding="utf-8"))) == []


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
