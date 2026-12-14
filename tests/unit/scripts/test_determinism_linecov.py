"""Line coverage of an Arm 2 capture (todo 746): the executed lines are stored in the manifest, a
capture is refused when a line the edits ref changes never ran, and take stores the mutation
check's result (refusing a module neither the one-ulp edit nor line coverage proves)."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts.research.determinism import linecov
from scripts.research.determinism.capture import take

TREE = Path(__file__).resolve().parents[3]
FAKE = "tests.unit.scripts.determinism_fake_workloads"

OLD = """import os


def ran(x):
    y = x + 1
    z = y * 2
    return z


def never(x):
    w = x - 1
    return w


def other(x):
    return x
"""


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "r"
    (root / "src").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@t")
    _git(root, "config", "user.name", "t")
    (root / "src" / "m.py").write_text(OLD)
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    return root


def _edit(repo, old, new):
    _git(repo, "checkout", "-qb", "k")
    path = repo / "src" / "m.py"
    path.write_text(path.read_text().replace(old, new))
    _git(repo, "commit", "-qam", "k")
    _git(repo, "checkout", "-q", "main")


RAN = {"src/m.py": [[1, 1], [4, 7]]}


def test_an_edit_inside_executed_lines_is_covered(repo):
    _edit(repo, "z = y * 2", "z = y * 3")
    assert linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN) == []


def test_an_edit_of_a_line_that_never_ran_is_reported(repo):
    _edit(repo, "w = x - 1", "w = x - 2")
    problems = linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN)
    assert any("[[11, 11]]" in p for p in problems)


def test_an_insertion_in_a_function_needs_that_function_to_have_run(repo):
    _edit(repo, "    y = x + 1\n", "    y = x + 1\n    y += 0\n")
    assert linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN) == []
    _git(repo, "branch", "-D", "k")
    _edit(repo, "    w = x - 1\n", "    w = x - 1\n    w += 0\n")
    assert "never ran" in linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN)[0]


def test_a_module_level_insertion_has_no_old_code_to_require(repo):
    _edit(repo, "def other(x):", "def added(x):\n    return x\n\n\ndef other(x):")
    assert linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN) == []


def test_waivers_parse_and_cover_only_the_lines_an_edit_needs(repo):
    _edit(repo, "w = x - 1", "w = x - 2")
    assert linecov.parse_waivers("a.py:11,13-14;b.py:2") == {
        "a.py": [[11, 11], [13, 14]],
        "b.py": [[2, 2]],
    }
    assert linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN, {"src/m.py": [[11, 11]]}) == []
    stray = linecov.uncovered_edits(repo, "k", ["src/m.py"], RAN, {"src/m.py": [[11, 11], [5, 5]]})
    assert "waived lines no edit needs" in stray[0]


def test_the_def_line_running_at_import_does_not_show_the_function_ran(repo):
    # `never` (def at line 10) has its def line recorded, as import does, but no body line.
    ran = {"src/m.py": [[1, 1], [4, 7], [10, 10]]}
    _edit(repo, "    w = x - 1\n", "    w = x - 1\n    w += 0\n")
    assert "never ran" in linecov.uncovered_edits(repo, "k", ["src/m.py"], ran)[0]


def test_code_replacing_a_comment_in_a_function_that_never_ran_is_refused(repo):
    path = repo / "src" / "m.py"
    path.write_text(path.read_text().replace("    w = x - 1\n", "    # note\n    w = x - 1\n"))
    _git(repo, "commit", "-qam", "comment")
    _edit(repo, "    # note\n", "    w = 0\n")
    ran = {"src/m.py": [[1, 1], [4, 7], [10, 10]]}
    assert "never ran" in linecov.uncovered_edits(repo, "k", ["src/m.py"], ran)[0]


def test_docstring_and_blank_lines_are_not_executable():
    lines = linecov.executable_lines('"""doc"""\n\n\ndef f():\n    """d"""\n    return 1\n')
    assert 6 in lines and 3 not in lines and 5 not in lines


def test_take_stores_the_executed_lines_and_the_mutation_result(tmp_path):
    made = take(TREE, "l1", ["a", "b"], FAKE, dest=tmp_path / "c", require_clean=False)
    manifest = json.loads((made / "manifest.json").read_text())
    assert manifest["lines"]["src/core/stream_keys.py"]
    assert all(not k.startswith("/") for k in manifest["lines"])
    rows = manifest["mutation_check"]
    assert {r["verdict"] for r in rows} == {"caught"} and len(rows) == 2


def test_take_refuses_a_covered_module_nothing_proves(tmp_path):
    with pytest.raises(RuntimeError, match="not proved"):
        take(TREE, "l2", ["a", "c"], FAKE, dest=tmp_path / "c", require_clean=False)


def test_take_refuses_an_edit_the_capture_never_executes(tmp_path, monkeypatch):
    monkeypatch.setattr(linecov, "diff_hunks", lambda tree, path, *revs: [(400, 5, 400, 5)])
    with pytest.raises(RuntimeError, match="never executes"):
        take(
            TREE,
            "l3",
            ["a"],
            FAKE,
            dest=tmp_path / "c",
            require_clean=False,
            run_mutation_check=False,
            edits_ref="K",
            edit_paths=("src/intelligence/research/runner.py",),
        )
