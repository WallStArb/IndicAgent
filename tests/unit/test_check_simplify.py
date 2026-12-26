"""tools/check_simplify.py refuses an outgoing code commit without its Simplify line, and
tools/simplify_rate.py counts the commits that ran the skill."""

import io
import json
import subprocess

import pytest

from tools import check_secrets, check_simplify, simplify_rate

_AFTER = "2027-01-01T00:00:00Z"
_BEFORE = "2026-12-01T00:00:00Z"


def _git(repo, *args, when=_AFTER):
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when, "PATH": "/usr/bin:/bin"}
    identity = ["-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    return subprocess.run(
        ["git", "-C", str(repo), *identity, *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout


def _commit(repo, name, message, when=_AFTER):
    (repo / name).write_text(f"{message}\n")
    _git(repo, "add", name)
    _git(repo, "commit", "-m", message, when=when)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "base.py", "base", when=_BEFORE)
    _git(tmp_path, "tag", "base")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_code_commit_without_the_line_is_refused(repo, capsys):
    _commit(repo, "a.py", "add a")
    _commit(repo, "b.sh", "add b\n\nSimplify:")  # empty value records nothing
    _commit(repo, "c.py", "Simplify: in the subject only")
    assert check_simplify.main(["--range", "base..HEAD"]) == 1
    out = capsys.readouterr().out
    assert out.count("no Simplify line") == 3 and "run /simplify" in out


def test_recorded_docs_old_and_merge_commits_pass(repo):
    _commit(repo, "a.py", "add a\n\nSimplify: nothing")
    _commit(repo, "notes.md", "docs only")
    _commit(repo, "old.py", "written before the rule", when=_BEFORE)
    _git(repo, "checkout", "-q", "-b", "side", "base")
    _commit(repo, "s.ts", "side\n\nSimplify: merged two helpers")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    assert check_simplify.main(["--range", "base..HEAD"]) == 0


@pytest.mark.parametrize(
    ("refs", "expected"),
    [
        ("(delete) " + "0" * 40 + " refs/heads/x " + "1" * 40, []),
        (
            "refs/heads/x " + "a" * 40 + " refs/heads/x " + "0" * 40,
            ["a" * 40, "--not", "--remotes"],
        ),
        ("", None),
    ],
)
def test_a_deletion_push_is_not_a_hand_run(monkeypatch, refs, expected):
    stdin = io.StringIO(refs)
    stdin.fileno = lambda: 0
    monkeypatch.setattr(check_secrets.sys, "stdin", stdin)
    monkeypatch.setattr(check_secrets.stat, "S_ISFIFO", lambda mode: True)
    assert check_secrets.pushed_revisions() == expected


def test_a_deletion_push_checks_nothing(repo, monkeypatch):
    _commit(repo, "a.py", "unrecorded")
    monkeypatch.setattr(check_simplify, "pushed_revisions", lambda: [])
    assert check_simplify.main([]) == 0


def test_a_hand_run_exempts_commits_already_on_a_remote(repo, monkeypatch):
    _commit(repo, "a.py", "pushed unrecorded")
    _git(repo, "update-ref", "refs/remotes/origin/wip", "HEAD")
    monkeypatch.setattr(check_simplify, "pushed_revisions", lambda: None)
    assert check_simplify.main([]) == 0
    _commit(repo, "b.py", "not pushed")
    assert check_simplify.main([]) == 1


def _use(when, name, **data):
    block = {"type": "tool_use", "name": name, "input": data}
    return json.dumps({"timestamp": when, "message": {"content": [block]}})


def test_rate_counts_only_commits_after_code_edits():
    lines = [
        _use("2027-01-01T01", "Edit", file_path="/r/src/a.py"),
        _use("2027-01-01T02", "Skill", skill="simplify"),
        _use("2027-01-01T03", "Bash", command="git -C /r commit -m x"),
        _use("2027-01-01T04", "Bash", command="git commit -m docs"),
        _use("2027-01-02T01", "Write", file_path="/r/tools/b.sh"),
        _use("2027-01-02T02", "Bash", command="git commit -m y"),
        "not json commit",
    ]
    assert simplify_rate.code_commits(simplify_rate.events(lines)) == [
        ("2027-01-01", True),
        ("2027-01-02", False),
    ]
