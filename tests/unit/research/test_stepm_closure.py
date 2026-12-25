"""The narrow persistent StepM hash (todo 820).

The hash covers the statistic: every edit to it moves the hash, plumbing does not, and a new call
path out of an inventoried definition raises until the inventory is updated."""

from __future__ import annotations

import ast
import contextlib
import dataclasses
import importlib
import sys
from pathlib import Path

import pytest

from scripts.research import stepm_closure as closure
from scripts.research import stepm_null_battery as driver
from src.core import code_identity

ROOT = Path(__file__).resolve().parents[3]
R = "src.intelligence.research."
BATTERY = R + "null_battery_persistent_h5_stepm"


@contextlib.contextmanager
def _source(tmp_path: Path, module: str, edit):
    """`module` reads as `edit(its source)`."""
    real = code_identity.source_path
    copy = tmp_path / f"{module}.py"
    copy.write_text(edit(real(module).read_text()))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(code_identity, "source_path", lambda n: copy if n == module else real(n))
        yield


def _edit_definition(name: str):
    """A logic edit inside one top-level definition (function, class or assignment)."""

    def edit(source: str) -> str:
        tree = ast.parse(source)
        for node in tree.body:
            if getattr(node, "name", None) == name:
                node.body.append(ast.parse("_edited = 1").body[0])
                break
            targets = getattr(node, "targets", [getattr(node, "target", None)])
            if any(getattr(t, "id", None) == name for t in targets):
                node.value = ast.Tuple(elts=[node.value], ctx=ast.Load())
                break
        else:
            raise AssertionError(f"no definition {name}")
        return ast.unparse(tree)

    return edit


INVENTORY = [(m, n) for m, names in closure.STATISTIC_DEFINITIONS.items() for n in names]


@pytest.mark.parametrize(("module", "name"), INVENTORY, ids=[n for _, n in INVENTORY])
def test_an_edit_inside_the_inventory_moves_the_hash(module, name, tmp_path) -> None:
    before = closure.narrow_sha256()
    with _source(tmp_path, module, _edit_definition(name)):
        assert closure.narrow_sha256() != before


@pytest.mark.parametrize("module", [R + "portfolio", R + "factors", R + "transforms", BATTERY])
def test_an_edit_to_a_whole_hashed_module_moves_the_hash(module, tmp_path) -> None:
    before = closure.narrow_sha256()
    with _source(tmp_path, module, lambda s: s + "\n_EDITED = 1\n"):
        assert closure.narrow_sha256() != before


@pytest.mark.parametrize(
    ("module", "edit"),
    [
        (R + "runner", _edit_definition("static_gate")),
        (R + "runner", lambda s: s + "\nfrom src.intelligence.research import recipe\n"),
        (R + "runner", lambda s: s + "\ndef _new_plumbing():\n    return 1\n"),
        (R + "spec", _edit_definition("FamilySpec")),
        (R + "runner", lambda s: s + "\n# a comment\n"),
        (closure.DRIVER, _edit_definition("stepm_source_sha256")),
        (closure.DRIVER, _edit_definition("cell_code_identity")),
    ],
    ids=["function", "import", "new-function", "spec-class", "comment", "hasher", "cell-identity"],
)
def test_an_edit_outside_the_statistic_leaves_the_hash(module, edit, tmp_path) -> None:
    before = closure.narrow_sha256()
    with _source(tmp_path, module, edit):
        assert closure.narrow_sha256() == before


def test_a_rebound_import_in_the_driver_moves_the_hash(tmp_path) -> None:
    before = closure.narrow_sha256()
    old = "from src.intelligence.statistics.stepm import stepm  # noqa: E402"
    new = "from src.intelligence.statistics.stepm_persistent import stepm_persistent as stepm"
    with _source(tmp_path, closure.DRIVER, lambda s: s.replace(old, new)):
        assert closure.narrow_sha256() != before


def test_a_missing_inventoried_name_raises(monkeypatch) -> None:
    monkeypatch.setitem(
        closure.STATISTIC_DEFINITIONS, R + "spec", ("GONE", "TIMING_STATISTIC_PERSISTENT")
    )
    with pytest.raises(closure.ClosureRefused, match="GONE"):
        closure.narrow_sha256()


@pytest.mark.parametrize(
    ("module", "old", "new", "named"),
    [
        (
            R + "runner",
            "    s1_panel = _s1_input(panel)\n",
            "    s1_panel = _s1_input(panel)\n    static_gate(None)\n",
            "static_gate",
        ),
        (
            R + "runner",
            "    s1_panel = _s1_input(panel)\n",
            "    s1_panel = _s1_input(panel)\n    lag_term_structure()\n",
            "term_structure_lag",
        ),
        (
            R + "portfolio",
            "from __future__ import annotations\n",
            "from __future__ import annotations\nfrom src.intelligence.research.runner import run_book\n",
            "run_book",
        ),
    ],
    ids=["same-module", "unwalked-import", "walked-module-reaches-runner"],
)
def test_a_new_call_path_fails_loudly(module, old, new, named, tmp_path) -> None:
    def edit(source: str) -> str:
        assert old in source
        return source.replace(old, new, 1)

    with _source(tmp_path, module, edit):
        with pytest.raises(closure.ClosureRefused, match=named):
            closure.narrow_sha256()


@pytest.mark.parametrize(
    "statement",
    [
        'FACTOR_SPECS["vintage_2"] = None',
        "FACTOR_SPECS.update({})",
        "if True:\n    Residuals = None",
    ],
    ids=["item", "method", "conditional"],
)
def test_a_statement_that_rewrites_a_hashed_name_fails_loudly(statement, tmp_path) -> None:
    with _source(tmp_path, R + "runner", lambda s: f"{s}\n{statement}\n"):
        with pytest.raises(closure.ClosureRefused, match="outside its definition"):
            closure.narrow_sha256()


def test_every_function_a_simulation_executes_is_hashed() -> None:
    battery = importlib.import_module(BATTERY)
    importlib.import_module(R + "runner")  # import-time code is not the statistic
    wanted = {"mix_gaussian", "mix_s1_hostile", "mix_ridge", "mix_kappa_0.5_static"}
    cells = [sc for sc in battery.scenarios() if sc.name in wanted]
    assert len(cells) == len(wanted)
    seen: set[tuple[str, str]] = set()

    def profile(frame, event, _arg) -> None:
        code = frame.f_code
        # co_flags 2 (CO_NEWLOCALS): a function, not a module or class body
        if event == "call" and code.co_flags & 2 and code.co_filename.startswith(str(ROOT)):
            if "/.venv/" not in code.co_filename:
                seen.add((code.co_filename, code.co_qualname.split(".")[0]))

    previous = sys.getprofile()
    sys.setprofile(profile)
    try:
        for k, sc in enumerate(cells):
            sc = dataclasses.replace(sc, sessions=1600, plain_horizons=(1, 5, 21, 63))
            driver.simulate_stepm((BATTERY, sc, k, 10, 126.0, 0.05, "persistent_overlap_kappa"))
    finally:
        sys.setprofile(previous)

    walked = {code_identity.source_path(m) for m in closure._modules()[1]}
    hashed = {
        (str(code_identity.source_path(m)), n)
        for m, names in closure.STATISTIC_DEFINITIONS.items()
        for n in names
    }
    escaped = sorted(
        f"{path}:{name}"
        for path, name in seen
        if Path(path) not in walked and (path, name) not in hashed
    )
    assert not escaped


def test_the_driver_attests_the_narrow_hash() -> None:
    narrow = closure.narrow_sha256()
    for mode in driver.PERSISTENT_STUDENTIZE:
        assert driver.stepm_source_sha256(True, mode) == narrow


_S1 = "    s1_panel = _s1_input(panel)\n"
_IMPORT = "from src.intelligence.research import recipe"


def _after_s1(line: str):
    return lambda s: s.replace(_S1, f"{_S1}    {line}\n", 1)


def _append(text: str):
    return lambda s: f"{s}\n{text}\n"


def _chain(*edits):
    def edit(source: str) -> str:
        for one in edits:
            source = one(source)
        return source

    return edit


def _reads(name: str, binding: str):
    """`compute_residuals` reads `name`, bound at module level by `binding`."""
    return _chain(_after_s1(f"str({name})"), _append(binding))


@pytest.mark.parametrize(
    ("module", "edit", "named"),
    [
        # a module the walk never hashed, reached through its walked package (todo 820 review)
        (R + "runner", _after_s1(f"{_IMPORT}\n    recipe.run()"), "recipe"),
        (R + "runner", _chain(_after_s1("recipe.run()"), _append(_IMPORT)), "recipe"),
        (R + "runner", _after_s1(f"{_IMPORT.replace('recipe', 'snapshot')}"), "snapshot"),
        (
            R + "runner",
            _after_s1("from src.intelligence import research\n    research.recipe.run()"),
            "src.intelligence.research",
        ),
        (R + "runner", _after_s1("import src.intelligence.research.recipe"), "recipe"),
        (R + "runner", _after_s1("from . import recipe"), "recipe"),
        # a later binding of a listed name
        (R + "runner", _append("from x import y as compute_residuals"), "compute_residuals"),
        (
            R + "runner",
            _append("if True:\n    def compute_residuals():\n        pass"),
            "compute_residuals",
        ),
        (
            closure.DRIVER,
            _append("try:\n    from x import y as summarize\nexcept ImportError:\n    pass"),
            "summarize",
        ),
        (R + "runner", _append("def _patch():\n    global compute_residuals"), "compute_residuals"),
        (
            closure.DRIVER,
            lambda s: s.replace(
                '__name__ == "__main__":\n', '__name__ == "__main__":\n    summarize = None\n'
            ),
            "summarize",
        ),
        # a read name bound any other way than a definition or a top-level import
        (R + "runner", _reads("_K", "_K, _J = 2, 3"), "_K"),
        (R + "runner", _reads("_K", "def _f(a=(_K := 2)):\n    pass"), "_K"),
        (R + "runner", _reads("_K", "if True:\n    _K = 2"), "_K"),
        (R + "runner", _reads("_K", "for _K in (1, 2):\n    pass"), "_K"),
        (
            R + "runner",
            _reads("_K", "try:\n    import os as _K\nexcept ImportError:\n    pass"),
            "_K",
        ),
        (R + "runner", _reads("_K", "_K = 1\n_K += 1"), "_K"),
        # bindings no walk can name
        (R + "runner", _append("from os import *"), "import \\*"),
        (R + "runner", _append('globals()["compute_residuals"] = None'), "globals"),
        # a whole-hashed module reaching past the walk through a package or module object
        (R + "portfolio", _append("from src.intelligence import research"), "research"),
        (R + "portfolio", _append("import src.intelligence.research.runner"), "runner"),
        (R + "portfolio", _append("from . import runner\nrunner.run_book()"), "run_book"),
        (
            R + "portfolio",
            _append("from src.intelligence.research import runner\n_r = runner"),
            "runner",
        ),
        (
            R + "portfolio",
            _append(
                "def f():\n    from src.intelligence.research.runner import run_book as x\n"
                "def g():\n    from math import pi as x"
            ),
            "run_book",
        ),
        (
            R + "runner",
            _after_s1("from .recipe import run\n    run()"),
            "recipe",
        ),
        (R + "portfolio", _append("from .runner import run_book"), "run_book"),
        (
            R + "runner",
            _after_s1(
                "from src.intelligence.research.runner import run_book as x\n"
                "    from math import pi as x"
            ),
            "run_book",
        ),
    ],
    ids=[
        "submodule-lazy",
        "submodule-top",
        "opaque-module",
        "package-object",
        "dotted-import",
        "relative-import",
        "late-import",
        "conditional-def",
        "try-import",
        "global-rebind",
        "main-guard-rebind",
        "tuple-constant",
        "default-walrus",
        "if-constant",
        "for-target",
        "try-constant",
        "augmented",
        "star",
        "globals",
        "walked-package-object",
        "walked-dotted",
        "walked-relative",
        "walked-module-alias",
        "walked-shadowed-import",
        "relative-from-module",
        "walked-relative-from-module",
        "shadowed-alias",
    ],
)
def test_a_shape_the_walk_cannot_hash_refuses(module, edit, named, tmp_path) -> None:
    def changed(source: str) -> str:
        out = edit(source)
        assert out != source
        return out

    with _source(tmp_path, module, changed):
        with pytest.raises(closure.ClosureRefused, match=named):
            closure.narrow_sha256()


def _in_guard(line: str):
    guard = 'if __name__ == "__main__":\n'
    return lambda s: s.replace(guard, f"{guard}    {line}\n", 1)


_SCRIPT = "from scripts.research.e17_null_battery import _write_atomic"


@pytest.mark.parametrize(
    ("module", "edit", "named"),
    [
        (R + "runner", _append('_x = FACTOR_SPECS.pop("vintage_1")'), "FACTOR_SPECS"),
        (R + "runner", _append("_x: None = FACTOR_SPECS.clear()"), "FACTOR_SPECS"),
        (closure.DRIVER, _in_guard("_BATTERY_CELLS.clear()"), "_BATTERY_CELLS"),
        (closure.DRIVER, _in_guard('main(["x"])'), "main"),
        (R + "portfolio", _append(_SCRIPT), "_write_atomic"),
        (R + "portfolio", _append("from tools import check_glossary"), "check_glossary"),
        (R + "runner", _after_s1("from tools import check_glossary"), "check_glossary"),
    ],
    ids=[
        "assigned-mutation",
        "annotated-mutation",
        "guard-mutation",
        "guard-call",
        "walked-script",
        "walked-tool",
        "definition-tool",
    ],
)
def test_a_touch_or_import_outside_the_walk_refuses(module, edit, named, tmp_path) -> None:
    def changed(source: str) -> str:
        out = edit(source)
        assert out != source
        return out

    with _source(tmp_path, module, changed):
        with pytest.raises(closure.ClosureRefused, match=named):
            closure.narrow_sha256()


def test_a_chained_item_assignment_on_a_listed_name_refuses(tmp_path) -> None:
    with _source(tmp_path, R + "runner", _append('_y = FACTOR_SPECS["vintage_2"] = None')):
        with pytest.raises(closure.ClosureRefused, match="FACTOR_SPECS"):
            closure.narrow_sha256()


_SIBLING = "from battery_reuse import reuse_stepm"
_TESTS = "from tests.unit.research.helpers import fake"


def _first_line_of(name: str, line: str):
    """`line` as the first statement of the driver's or a module's function `name`."""

    def edit(source: str) -> str:
        tree = ast.parse(source)
        node = next(n for n in tree.body if getattr(n, "name", None) == name)
        node.body.insert(0, ast.parse(line).body[0])
        return ast.unparse(tree)

    return edit


def _top_import(line: str, name: str, use: str):
    anchor = "import numpy as np\n"
    return _chain(lambda s: s.replace(anchor, f"{anchor}{line}\n", 1), _first_line_of(name, use))


@pytest.mark.parametrize(
    ("module", "edit", "named"),
    [
        # in-repo code the walk never hashes (todo 820 review 2)
        (closure.DRIVER, _first_line_of("summarize", _SIBLING), "battery_reuse"),
        (closure.DRIVER, _top_import(_SIBLING, "summarize", "str(reuse_stepm)"), "battery_reuse"),
        (R + "portfolio", _append(_SIBLING), "battery_reuse"),
        (closure.DRIVER, _first_line_of("summarize", _TESTS), "tests"),
        (R + "portfolio", _append(_TESTS), "tests"),
        # an exemption belongs to the reader it was reviewed for
        (closure.DRIVER, _first_line_of("summarize", "str(_apr_value)"), "_apr_value"),
        (closure.DRIVER, _first_line_of("simulate_stepm", "str(_apr_value)"), "_apr_value"),
        (
            closure.DRIVER,
            _first_line_of("simulate_stepm", "from services.ic_measure import horizons_for"),
            "horizons_for",
        ),
        (
            R + "portfolio",
            _append("from src.intelligence.research.spec import BookSpec"),
            "BookSpec",
        ),
    ],
    ids=[
        "sibling-lazy",
        "sibling-top",
        "sibling-walked",
        "tests-definition",
        "tests-walked",
        "exempt-local-summarize",
        "exempt-local-simulate",
        "exempt-import",
        "exempt-module",
    ],
)
def test_an_unhashed_import_or_borrowed_exemption_refuses(module, edit, named, tmp_path) -> None:
    with _source(tmp_path, module, edit):
        with pytest.raises(closure.ClosureRefused, match=named):
            closure.narrow_sha256()


def test_every_exemption_is_used(monkeypatch) -> None:
    used: set[tuple[str, str]] = set()
    real = closure._exempt

    def spy(reader: str, target: str) -> bool:
        if real(reader, target):
            used.add((reader, target))
        return real(reader, target)

    monkeypatch.setattr(closure, "_exempt", spy)
    closure.narrow_sha256()
    assert used == {(r, t) for r, targets in closure.UNEXECUTED.items() for t in targets}


_VIA = "from src.intelligence.research.construction import BookSpec"
_VIA_MODULE = "from src.intelligence.research import construction"
_PATH = 'sys.path.insert(0, "scripts/ops")'


@pytest.mark.parametrize(
    ("module", "edit", "named"),
    [
        # an exempt name borrowed through the hashed module that imports it
        (closure.DRIVER, _first_line_of("simulate_stepm", _VIA), "BookSpec"),
        (
            closure.DRIVER,
            _chain(
                _first_line_of("simulate_stepm", "str(construction.BookSpec)"),
                _first_line_of("simulate_stepm", _VIA_MODULE),
            ),
            "BookSpec",
        ),
        (R + "portfolio", _append(_VIA), "BookSpec"),
        # in-repo code reached through another path entry
        (
            closure.DRIVER,
            lambda s: s.replace("import numpy", f"{_PATH}\nimport numpy", 1),
            "sys.path",
        ),
        (closure.DRIVER, _first_line_of("summarize", _PATH), "sys.path"),
        (R + "portfolio", _append(f"import sys\n{_PATH}"), "sys.path"),
        (R + "portfolio", _append("from sys import path"), "sys.path"),
    ],
    ids=[
        "reexport-definition",
        "reexport-attribute",
        "reexport-walked",
        "path-driver-top",
        "path-definition",
        "path-walked",
        "path-imported",
    ],
)
def test_a_way_round_the_import_checks_refuses(module, edit, named, tmp_path) -> None:
    def changed(source: str) -> str:
        out = edit(source)
        assert out != source
        return out

    with _source(tmp_path, module, changed):
        with pytest.raises(closure.ClosureRefused, match=named):
            closure.narrow_sha256()
