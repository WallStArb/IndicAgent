"""The one-ulp mutation check of an Arm 2 capture (todo 746): a covered module is proved when one
ulp in it changes the replay, and a module no workload reaches is refused."""

import ast
import json
from pathlib import Path

import numpy as np

from scripts.research.determinism import mutation_check as mc
from scripts.research.determinism import workloads
from scripts.research.determinism.capture import take

TREE = Path(__file__).resolve().parents[3]
FAKE = "tests.unit.scripts.determinism_fake_workloads"


def test_bump_moves_one_literal_by_one_ulp_and_nothing_else():
    source = "x = 1.5\ny = 2.0 * x\n"
    first = mc.float_literals(source)[0]
    out = mc.bump(source, first)
    assert out.split("\n")[1] == "y = 2.0 * x"
    assert float(out.split("\n")[0].split("=")[1]) == np.nextafter(1.5, np.inf)


def test_wrap_edits_a_multi_line_value_and_keeps_the_module_parseable():
    source = "def f(a):\n    out = np.add(\n        a,\n        1.0,\n    )\n    return out\n"
    site = next(s for s in mc.assigned_values(source) if s[0] == 2)
    wrapped = mc.wrap(source, site)
    ast.parse(wrapped)
    assert "nextafter(np.add(" in wrapped and wrapped.count("return out") == 1


def test_the_fake_covered_modules_are_proved(tmp_path):
    made = take(
        TREE,
        "m1",
        ["a", "b"],
        FAKE,
        dest=tmp_path / "c",
        require_clean=False,
        run_mutation_check=False,
    )
    assert mc.run(TREE, made / "manifest.json") == 0


def test_a_covered_module_no_workload_reaches_is_refused(tmp_path, capsys):
    made = take(
        TREE,
        "m2",
        ["a", "c"],
        FAKE,
        dest=tmp_path / "c",
        require_clean=False,
        run_mutation_check=False,
    )
    assert mc.run(TREE, made / "manifest.json") == 1
    out = capsys.readouterr().out
    assert "uncovered" in out and "determinism_fake_unused.py" in out


def test_every_real_workload_declares_covered_modules_that_exist():
    assert set(workloads.COVERED) == set(workloads.WORKLOADS)
    for entries in workloads.COVERED.values():
        for entry in entries:
            path, _, function = entry.partition("::")
            source = (TREE / path).read_text()
            assert mc.function_lines(source, function)


def test_a_manifest_the_unedited_tree_does_not_replay_is_an_error_not_a_proof(tmp_path):
    made = take(
        TREE, "m3", ["a"], FAKE, dest=tmp_path / "c", require_clean=False, run_mutation_check=False
    )
    path = made / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["workloads"]["a"]["x"] = "0" * 64
    path.write_text(json.dumps(manifest))
    assert mc.run(TREE, path) == 2
