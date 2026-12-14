"""tools/gate.py line coverage (todo 779): a change to a research line no capture executed fails,
although the digest replay would report bit-identical."""

import json
import subprocess

import pytest

from tools import gate

PATH = "src/intelligence/research/m.py"
MANIFEST = "research/captures/c/manifest.json"
SOURCE = """def ran(x):
    y = x + 1
    return y


def never(x):
    w = x - 1
    return w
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
    return gate.coverage_problems(repo, "HEAD", [MANIFEST], waived)


def test_an_edit_of_an_executed_line_passes_after_the_lines_moved(repo):
    _edit(repo, "y = x + 1", "y = x + 2")
    assert _problems(repo) == []


def test_an_edit_in_a_function_no_workload_runs_fails(repo):
    _edit(repo, "w = x - 1", "w = x - 2")
    problems = _problems(repo)
    assert any("[[9, 9]]" in p for p in problems), problems
    assert any("never ran" in p for p in problems)


def test_a_waiver_discloses_the_gap_and_a_stray_one_fails(repo):
    _edit(repo, "w = x - 1", "w = x - 2")
    assert _problems(repo, f"{PATH}:9") == []
    assert "no edit needs" in _problems(repo, f"{PATH}:3,9")[0]
    assert "does not edit this file" in _problems(repo, f"{PATH}:9;src/x.py:1")[0]


def test_a_line_changed_since_the_capture_counts_as_never_run(repo):
    _edit(repo, "y = x + 1", "y = x + 2")
    _commit(repo, "landed without a capture")
    _edit(repo, "y = x + 2", "y = x + 3")
    assert "[[4, 4]]" in _problems(repo)[0]


def test_comment_only_edits_pass(repo):
    _edit(repo, "    w = x - 1\n", "    # why\n    w = x - 1\n")
    assert _problems(repo) == []


def test_a_new_function_fails_until_waived(repo):
    _edit(repo, "def never(x):", "def added(x):\n    return x\n\n\ndef never(x):")
    (problem,) = _problems(repo)
    assert "new function added" in problem
    anchor = problem.split("old line ")[1].split(")")[0]
    assert _problems(repo, f"{PATH}:{anchor}") == []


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
    assert gate.translate_lines({1, 2, 3}, [(0, 0, 1, 2)]) == {3, 4, 5}
    assert gate.translate_lines({1, 2, 3}, [(2, 1, 1, 0)]) == {1, 2}
    assert gate.translate_lines({1, 2, 3}, [(2, 1, 2, 3)]) == {1, 5}
    assert gate.translate_lines({1, 2, 3}, [(1, 0, 2, 1)]) == {1, 3, 4}
