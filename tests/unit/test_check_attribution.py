"""tools/check_attribution.py refuses an outgoing commit that credits an AI tool."""

import subprocess

import pytest

from tools import check_attribution


def _git(repo, *args):
    identity = ["-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    subprocess.run(["git", "-C", str(repo), *identity, *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "--allow-empty", "-m", "base")
    _git(tmp_path, "tag", "base")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "line",
    [
        "Co-Authored-By: Claude Opus <noreply@anthropic.com>",
        "co-authored-by: Someone <noreply@anthropic.com>",
        "Co-authored-by: Cursor <cursoragent@cursor.com>",
        "Co-Authored-By: Codex <codex@openai.com>",
        "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)",
    ],
)
def test_an_attribution_line_is_refused(repo, capsys, line):
    _git(repo, "commit", "--allow-empty", "-m", f"change\n\nbody\n\n{line}")
    assert check_attribution.main(["--range", "base..HEAD"]) == 1
    assert "change" in capsys.readouterr().out


def test_other_messages_pass(repo):
    _git(repo, "commit", "--allow-empty", "-m", "refuse a Co-Authored-By: Claude line")
    _git(repo, "commit", "--allow-empty", "-m", "y\n\nGenerated with tools/x.py from CLAUDE.md")
    _git(repo, "commit", "--allow-empty", "-m", "x\n\nCo-Authored-By: A Person <a@example.invalid>")
    assert check_attribution.main(["--range", "base..HEAD"]) == 0
