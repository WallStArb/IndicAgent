"""tools/gate.py line coverage (todo 779): a change to a research line no capture executed fails,
although the digest replay would report bit-identical."""

import difflib
import json
import subprocess

import pytest

from scripts.research.determinism import linecov
from tools import gate, gate_coverage

PATH = "src/intelligence/research/m.py"
MANIFEST = "research/captures/c/manifest.json"
SOURCE = """def ran(x):
    y = x + 1
    return y


def never(x):
    w = x - 1
    return w
"""
EXTRA = """

LIMIT = 5


@dataclass
class Config:
    width: int = 2
"""


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo, message):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    """A capture taken on SOURCE, then a commit that shifts every line down by two, so the
    manifest's numbering is not the merge base's."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    path = tmp_path / PATH
    path.parent.mkdir(parents=True)
    path.write_text(SOURCE)
    commit = _commit(tmp_path, "capture tree")
    manifest = tmp_path / MANIFEST
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"commit": commit, "lines": {PATH: [[1, 3], [6, 6]]}}))
    path.write_text("import os\nimport sys\n" + SOURCE)
    _commit(tmp_path, "merge base")
    return tmp_path


def _edit(repo, old, new):
    path = repo / PATH
    path.write_text(path.read_text().replace(old, new))


def _problems(repo, waive=""):
    waived = gate.linecov.parse_waivers(waive)
    return gate.coverage_problems(repo, "HEAD", [MANIFEST], waived).problems


def test_an_edit_of_an_executed_line_passes_after_the_lines_moved(repo):
    _edit(repo, "y = x + 1", "y = x + 2")
    assert _problems(repo) == []


def test_an_edit_in_a_function_no_workload_runs_fails(repo):
    _edit(repo, "w = x - 1", "w = x - 2")
    (problem,) = _problems(repo)
    assert "function never changed" in problem and "[[8, 8]]" in problem  # its def line


def test_a_waiver_discloses_the_gap_and_a_stray_one_fails(repo):
    _edit(repo, "w = x - 1", "w = x - 2")
    assert _problems(repo, f"{PATH}:8") == []
    assert "no edit needs" in _problems(repo, f"{PATH}:3,8")[0]
    assert "does not edit this file" in _problems(repo, f"{PATH}:8;src/x.py:1")[0]


def test_a_line_changed_since_the_capture_counts_as_never_run(repo):
    _edit(repo, "y = x + 1", "y = x + 2")
    _commit(repo, "landed without a capture")
    _edit(repo, "y = x + 2", "y = x + 3")
    assert "[[4, 4]]" in _problems(repo)[0]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("    w = x - 1\n", "    # why\n    w = x - 1\n"),
        ("    w = x - 1\n", "    w = x - 1  # why\n"),
        ("def never(x):\n", 'def never(x):\n    """Added."""\n'),
    ],
)
def test_comment_and_docstring_only_edits_pass(repo, old, new):
    # beside a real edit elsewhere, so the whole-file comparison does not decide it
    _edit(repo, "y = x + 1", "y = x + 2")
    _edit(repo, old, new)
    assert _problems(repo) == []


def test_a_rewritten_docstring_in_a_never_run_function_passes(repo):
    _edit(repo, "def never(x):\n", 'def never(x):\n    """One\n    two."""\n')
    _commit(repo, "docstring")
    _edit(repo, "y = x + 1", "y = x + 2")  # so the whole-file comparison does not decide it
    _edit(repo, "    two.", "    three.")
    assert _problems(repo) == []


def test_an_edit_inside_a_multi_line_string_is_not_taken_for_a_docstring(repo):
    _edit(repo, "w = x - 1", 'w = """a\n    b\n    """')
    _commit(repo, "string")
    _edit(repo, "    b\n", "    c\n")
    assert "function never changed" in _problems(repo)[0]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("def never(x):", "@cache\ndef never(x):"),
        ("def never(x):", "def never(x=1):"),
        ("def never(x):", "def never(x) -> int:"),
    ],
)
def test_a_changed_signature_or_decorator_of_a_never_run_function_fails(repo, old, new):
    _edit(repo, old, new)
    (problem,) = _problems(repo)
    assert "function never changed" in problem
    assert _problems(repo, f"{PATH}:8") == []


@pytest.fixture
def with_statements(repo):
    """EXTRA is in the capture tree's successor: module and class statements at the merge base."""
    path = repo / PATH
    path.write_text(path.read_text() + EXTRA)
    _commit(repo, "extra")
    return repo


@pytest.mark.parametrize(
    ("old", "new", "what"),
    [
        ("LIMIT = 5", "LIMIT = 6", "module level"),
        ("    width: int = 2\n", "    width: int = 2\n    depth: int = 3\n", "Config level"),
        ("@dataclass\n", "@dataclass(frozen=True)\n", "module level"),
        ("LIMIT = 5\n", "LIMIT = 5\nLIMIT = 6\n", "module level statement added"),
        ("    width: int = 2\n", "    pass\n", "Config level statement changed or removed"),
        ("LIMIT = 5\n", "", "module level statement changed or removed"),
        ("@dataclass\nclass Config:\n    width: int = 2\n", "", "Config level statement"),
    ],
)
def test_a_module_rebind_or_a_dataclass_field_fails(with_statements, old, new, what):
    _edit(with_statements, old, new)
    problems = _problems(with_statements)
    assert any(what in p for p in problems), problems
    waive = gate.coverage_problems(with_statements, "HEAD", [MANIFEST], {}).waive
    assert _problems(with_statements, waive) == []


def test_a_setter_added_after_other_new_methods_does_not_hide_them(repo):
    path = repo / PATH
    getter = "\n\nclass C:\n    @property\n    def v(self):\n        return 1\n"
    path.write_text(path.read_text() + getter)
    _commit(repo, "a class")
    _edit(
        repo,
        "        return 1\n",
        "        return 1\n\n    def other(self):\n        return 2\n"
        "\n    @v.setter\n    def v(self, x):\n        self.x = x\n",
    )
    problems = _problems(repo)
    assert any("new function C.other" in p for p in problems), problems
    assert any("new function C.v" in p for p in problems), problems


def test_a_second_same_named_definition_above_a_changed_one_is_new(repo):
    path = repo / PATH
    path.write_text(path.read_text().replace("def ran(x):", "@register\ndef ran(x):"))
    _commit(repo, "a registration")
    _edit(repo, "y = x + 1", "y = x + 2")  # a line the capture ran
    assert _problems(repo) == []
    # the changed one keeps its def line, so no hunk holds it
    _edit(
        repo,
        "@register\ndef ran(x):",
        "@register\ndef ran(x, k=9):\n    return k\n\n\n@register\ndef ran(x):",
    )
    (problem,) = _problems(repo)
    assert "new function ran" in problem
    waive = gate.coverage_problems(repo, "HEAD", [MANIFEST], {}).waive
    assert _problems(repo, waive) == []


def test_added_lines_are_counted_whether_or_not_the_check_passes(repo):
    _edit(repo, "    y = x + 1\n", "    y = x + 1\n    if x:\n        y += 1\n")
    report = gate.coverage_problems(repo, "HEAD", [MANIFEST], {})
    assert report.problems == [] and report.added_count == 2
    assert report.added == {PATH: "5-6"}
    assert "not shown to run: 2" in report.lines()[0]


def test_main_writes_the_waive_string_and_the_added_lines_to_result_json(repo, monkeypatch, capsys):
    _edit(repo, "w = x - 1", "w = x - 2")
    monkeypatch.chdir(repo)
    assert gate.main(["--base", "HEAD"]) == 1
    (result,) = (repo / "logs" / "gate").glob("*/result.json")
    record = json.loads(result.read_text())
    assert record["ok"] is False and record["coverage"]["added_count"] == 1
    assert record["coverage"]["waive"] == f"{PATH}:8"
    assert f"--waive '{PATH}:8'" in capsys.readouterr().out


def test_a_new_function_fails_until_waived(repo):
    _edit(repo, "def never(x):", "def added(x):\n    return x\n\n\ndef never(x):")
    (problem,) = _problems(repo)
    assert "new function added" in problem
    waive = gate.coverage_problems(repo, "HEAD", [MANIFEST], {}).waive
    assert _problems(repo, waive) == []


def test_an_untracked_file_under_the_research_tree_fails(repo):
    (repo / "src/intelligence/research/new.py").write_text("X = 1\n")
    assert "no capture ran this file" in _problems(repo)[0]
    assert _problems(repo, "src/intelligence/research/new.py:0") == []


def test_a_manifest_whose_commit_is_missing_fails_loudly(repo):
    (repo / MANIFEST).write_text(json.dumps({"commit": "f" * 40, "lines": {PATH: [[1, 1]]}}))
    _commit(repo, "bad manifest")
    _edit(repo, "y = x + 1", "y = x + 2")
    assert "not in this clone" in _problems(repo)[0]


def test_translate_lines_follows_insertions_deletions_and_replacements():
    assert gate.gate_coverage.translate_lines({1, 2, 3}, [(0, 0, 1, 2)]) == {3, 4, 5}
    assert gate.gate_coverage.translate_lines({1, 2, 3}, [(2, 1, 1, 0)]) == {1, 2}
    assert gate.gate_coverage.translate_lines({1, 2, 3}, [(2, 1, 2, 3)]) == {1, 5}
    assert gate.gate_coverage.translate_lines({1, 2, 3}, [(1, 0, 2, 1)]) == {1, 3, 4}


def _needs(old, new, ran):
    """file_needs on two sources, the hunks taken as git takes them (a whole-line diff)."""
    matcher = difflib.SequenceMatcher(None, old.splitlines(), new.splitlines(), autojunk=False)
    hunks = [
        (i1 + 1 if i2 > i1 else i1, i2 - i1, j1 + 1 if j2 > j1 else j1, j2 - j1)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes()
        if tag != "equal"
    ]
    return gate_coverage.file_needs(old, new, hunks, linecov.from_ranges(ran))[0]


@pytest.mark.parametrize(
    "old,new",
    [
        ("def f(x, n=252):\n    return x / n\n", "def f(x, n=250):\n    return x / n\n"),
        (  # the default's own line is not executable: without the rule nothing shows at all
            "def f(\n    x,\n    alpha=0.05,\n):\n    return x + alpha\n",
            "def f(\n    x,\n    alpha=0.06,\n):\n    return x + alpha\n",
        ),
        ("def f(x, *, n=1):\n    return x + n\n", "def f(x, *, n=2):\n    return x + n\n"),
    ],
)
def test_a_changed_default_fails_although_the_body_ran(old, new):
    needs = _needs(old, new, [[1, 6]])
    assert [(n.lines, n.why) for n in needs] == [
        (frozenset({1}), "a default of function f changed or was dropped")
    ]


def test_a_new_optional_parameter_of_a_function_that_ran_passes():
    old = "def f(x, n=1):\n    return x + n\n"
    new = "def f(x, n=1, extra=None):\n    return x + n\n"
    assert _needs(old, new, [[1, 2]]) == []


IMPORTS = "from numpy import mean as avg\nfrom os import sep\n\nWIDTH = 2\n\n\ndef f(x):\n    return avg(x)\n"


@pytest.mark.parametrize(
    "old,new,fails",
    [
        ("mean as avg", "median as avg", True),
        ("from numpy import mean as avg\n", "", False),  # the reader left behind raises
        ("from os import sep\n", "", False),
        ("from os import sep\n", "from os import sep\nfrom numpy import median as avg\n", True),
        ("from os import sep\n", "from os import sep\nfrom numpy import max\n", True),
        ("from os import sep\n", "from os import sep\nfrom math import tau as WIDTH\n", True),
        ("from os import sep\n", "from os import sep\nfrom math import *\n", True),
        ("from os import sep\n", "from os import sep, linesep\n", False),
        (
            "from numpy import mean as avg\nfrom os import sep\n",
            "from os import sep\nfrom numpy import mean as avg\n",
            False,
        ),
    ],
)
def test_an_import_that_rebinds_or_drops_a_name_fails(old, new, fails):
    assert old in IMPORTS
    needs = _needs(IMPORTS, IMPORTS.replace(old, new), [[1, 2], [4, 4], [7, 7]])
    assert bool([n for n in needs if n.why.startswith("import")]) is fails, needs


@pytest.mark.parametrize(
    "old,new",
    [
        ("from numpy import sum\n", ""),  # the builtin takes over
        ("WIDTH = 2\nfrom math import tau as WIDTH\n", "WIDTH = 2\n"),
        ("from math import *\nfrom cmath import sqrt\n", "from math import *\n"),
        (
            "try:\n    from a import f\nexcept ImportError:\n    f = None\n",
            "try:\n    from a import f\nexcept ImportError:\n    f = None\nfrom b import f\n",
        ),
    ],
)
def test_an_import_change_that_hands_a_name_to_another_binding_fails(old, new):
    needs = _needs(old, new, [[1, 6]])
    assert [n for n in needs if n.why.startswith("import")], needs
