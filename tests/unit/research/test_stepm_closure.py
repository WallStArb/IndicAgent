"""The narrow persistent StepM hash and its re-attestation (todo 820).

The hash covers the statistic: every edit to it moves the hash, plumbing does not, and a new call
path out of an inventoried definition raises until the inventory is updated."""

from __future__ import annotations

import ast
import contextlib
import dataclasses
import importlib
import subprocess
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
        (R + "runner", lambda s: s + "\nfrom src.intelligence.research import keep_gate\n"),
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
    # a __getattr__, _apr or __post_init__ that runs from a module hashed by name only
    plumbing = {"feature_vector_persistence.py", "_hmm.py", "hmm_jit.py", "massive_dividends.py",
                "universe_membership.py", "combiner_multi.py"}  # fmt: skip
    escaped = sorted(
        f"{path}:{name}"
        for path, name in seen
        if Path(path) not in walked
        and (path, name) not in hashed
        and Path(path).name not in plumbing
    )
    assert not escaped


def _head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def _record() -> dict:
    return {"stepm_sha256": closure.wide_sha256_at(_head()), "battery": "x"}


def test_a_record_is_reattested_when_the_statistic_is_unchanged(tmp_path) -> None:
    record = _record()
    assert not closure.reattested(record, tmp_path)
    closure.write_attestation(record, _head(), tmp_path)
    assert closure.reattested(record, tmp_path)


def test_reattestation_refuses_an_altered_record(tmp_path) -> None:
    record = _record()
    closure.write_attestation(record, _head(), tmp_path)
    assert not closure.reattested({**record, "failures": ["pooled"]}, tmp_path)


def test_reattestation_refuses_a_commit_that_did_not_produce_the_record(tmp_path) -> None:
    record = {"stepm_sha256": "0" * 64}
    with pytest.raises(closure.ClosureRefused, match="did not run on"):
        closure.write_attestation(record, _head(), tmp_path)


def test_reattestation_refuses_once_the_statistic_changes(tmp_path) -> None:
    record = _record()
    closure.write_attestation(record, _head(), tmp_path)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(closure, "narrow_sha256_at", lambda commit: "0" * 64)
        assert not closure.reattested(record, tmp_path)


def test_the_driver_attests_the_narrow_hash() -> None:
    narrow = closure.narrow_sha256()
    for mode in driver.PERSISTENT_STUDENTIZE:
        assert driver.stepm_source_sha256(True, mode) == narrow


def test_the_admission_check_honors_a_reattestation_for_persistent_records_only(
    monkeypatch,
) -> None:
    from scripts.research import select_books

    apr = {
        "alpha.selection.stepm.fwer": 0.05,
        "alpha.selection.stepm.block_mean_sessions": 126,
    }
    record = {"stepm_sha256": "0" * 64}
    refusal = "battery ran on different StepM code"

    def refusals(persistent: bool, mode: str) -> list[str]:
        return select_books.battery_refusals(record, apr, "1" * 64, persistent, mode)

    monkeypatch.setattr(closure, "reattested", lambda r: r is record)
    assert refusal not in refusals(True, "draw")
    assert refusal in refusals(False, "draw")
    monkeypatch.setattr(closure, "reattested", lambda r: False)
    assert refusal in refusals(True, "draw")


_S1 = "    s1_panel = _s1_input(panel)\n"
_IMPORT = "from src.intelligence.research import keep_gate"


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
        (R + "runner", _after_s1(f"{_IMPORT}\n    keep_gate.run()"), "keep_gate"),
        (R + "runner", _chain(_after_s1("keep_gate.run()"), _append(_IMPORT)), "keep_gate"),
        (R + "runner", _after_s1(f"{_IMPORT.replace('keep_gate', 'snapshot')}"), "snapshot"),
        (
            R + "runner",
            _after_s1("from src.intelligence import research\n    research.keep_gate.run()"),
            "src.intelligence.research",
        ),
        (R + "runner", _after_s1("import src.intelligence.research.keep_gate"), "keep_gate"),
        (R + "runner", _after_s1("from . import keep_gate"), "keep_gate"),
        # a later binding of a listed name
        (R + "runner", _append("from x import y as compute_residuals"), "compute_residuals"),
        (
            R + "runner",
            _append("if True:\n    def compute_residuals():\n        pass"),
            "compute_residuals",
        ),
        (closure.DRIVER, _append("try:\n    from x import y as summarize\nexcept ImportError:\n    pass"),
         "summarize"),  # fmt: skip
        (R + "runner", _append("def _patch():\n    global compute_residuals"), "compute_residuals"),
        (closure.DRIVER, lambda s: s.replace(
            '__name__ == "__main__":\n', '__name__ == "__main__":\n    summarize = None\n'),
         "summarize"),  # fmt: skip
        # a read name bound any other way than a definition or a top-level import
        (R + "runner", _reads("_K", "_K, _J = 2, 3"), "_K"),
        (R + "runner", _reads("_K", "def _f(a=(_K := 2)):\n    pass"), "_K"),
        (R + "runner", _reads("_K", "if True:\n    _K = 2"), "_K"),
        (R + "runner", _reads("_K", "for _K in (1, 2):\n    pass"), "_K"),
        (R + "runner", _reads("_K", "try:\n    import os as _K\nexcept ImportError:\n    pass"), "_K"),
        (R + "runner", _reads("_K", "_K = 1\n_K += 1"), "_K"),
        # bindings no walk can name
        (R + "runner", _append("from os import *"), "import \\*"),
        (R + "runner", _append('globals()["compute_residuals"] = None'), "globals"),
        # a whole-hashed module reaching past the walk through a package or module object
        (R + "portfolio", _append("from src.intelligence import research"), "research"),
        (R + "portfolio", _append("import src.intelligence.research.runner"), "runner"),
        (R + "portfolio", _append("from . import runner\nrunner.run_book()"), "run_book"),
        (R + "portfolio", _append("from src.intelligence.research import runner\n_r = runner"),
         "runner"),  # fmt: skip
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
            _after_s1("from .keep_gate import run\n    run()"),
            "keep_gate",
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
        "submodule-lazy", "submodule-top", "opaque-module", "package-object", "dotted-import",
        "relative-import", "late-import", "conditional-def", "try-import", "global-rebind",
        "main-guard-rebind", "tuple-constant", "default-walrus", "if-constant", "for-target", "try-constant",
        "augmented", "star", "globals", "walked-package-object", "walked-dotted",
        "walked-relative", "walked-module-alias", "walked-shadowed-import",
        "relative-from-module", "walked-relative-from-module", "shadowed-alias",
    ],  # fmt: skip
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
        "assigned-mutation", "annotated-mutation", "guard-mutation", "guard-call",
        "walked-script", "walked-tool", "definition-tool",
    ],  # fmt: skip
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
