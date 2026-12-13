"""tools/check_secrets.py stops a secret in outgoing commits without printing it."""

import subprocess
import sys

import pytest

from tools import check_secrets

# assembled so this file does not itself match the key shapes
_KEY_SHAPED = "sk-" + "a1" * 16
_VALUE = "not-a-real-" + "secret-value"


def _git(repo, *args):
    identity = ["-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    subprocess.run(["git", "-C", str(repo), *identity, *args], check=True, capture_output=True)


def _commit(repo, name, text):
    (repo / name).write_text(text)
    _git(repo, "add", name)
    _git(repo, "commit", "-m", name)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q")
    _commit(tmp_path, "base.txt", "base\n")
    _git(tmp_path, "tag", "base")
    (tmp_path / ".env").write_text(f"SOME_API_KEY={_VALUE}\nPLAIN_HOST=localhost-name\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_env_value_added_then_removed_is_still_caught(repo, capsys):
    _commit(repo, "leak.txt", f"token is {_VALUE}\n")
    _commit(repo, "leak.txt", "clean\n")
    assert check_secrets.main(["--range", "base..HEAD"]) == 1
    out = capsys.readouterr().out
    assert "leak.txt: value of SOME_API_KEY" in out
    assert _VALUE not in out


def test_clean_commits_pass(repo):
    _commit(repo, "ok.txt", "localhost-name and a task-adjusted-" + "x" * 30 + "\n")
    assert check_secrets.main(["--range", "base..HEAD"]) == 0


def test_tree_mode_flags_key_shapes(repo, capsys):
    _commit(repo, "key.txt", f"KEY = {_KEY_SHAPED}\n")
    assert check_secrets.main(["--tree"]) == 1
    assert _KEY_SHAPED not in capsys.readouterr().out


@pytest.mark.parametrize("line", [f"++ {_VALUE}", f"\0binary {_VALUE}"])
def test_lines_that_look_like_headers_or_binary_are_scanned(repo, line):
    _commit(repo, "odd.bin", line + "\n")
    assert check_secrets.main(["--range", "base..HEAD"]) == 1


def test_merged_side_branch_and_commit_message_are_scanned(repo, capsys):
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "leak.txt", f"{_VALUE}\n")
    _commit(repo, "leak.txt", "clean\n")
    _git(repo, "checkout", "-q", "-")
    _commit(repo, "main.txt", "x\n")
    _git(repo, "merge", "--no-ff", "-m", "merge side", "side")
    assert check_secrets.main(["--range", "base..HEAD"]) == 1
    _git(repo, "commit", "--allow-empty", "-m", f"rotated {_VALUE}")
    assert check_secrets.main(["--range", "HEAD~1..HEAD"]) == 1
    assert "commit message: value of SOME_API_KEY" in capsys.readouterr().out


def test_env_comments_and_url_passwords(repo):
    (repo / ".env").write_text(
        f'export A_TOKEN={_VALUE} # note\nB_KEY="{_VALUE}" # note\nDATABASE_URL=postgresql://u:{_VALUE}-db@host/x\n'
    )
    assert check_secrets.env_secrets(repo) == {
        "A_TOKEN": _VALUE,
        "B_KEY": _VALUE,
        "DATABASE_URL": f"{_VALUE}-db",
    }


def test_pre_push_stdin_names_the_commits_even_from_another_checkout(repo):
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "leak.txt", f"{_VALUE}\n")
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    _git(repo, "checkout", "-q", "-")
    pushed = f"refs/heads/side {sha} refs/heads/side {'0' * 40}\n"
    done = subprocess.run(
        [sys.executable, check_secrets.__file__],
        cwd=repo,
        input=pushed,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 1, done.stderr


def test_long_alpaca_key_id_shape(repo):
    _commit(repo, "a.txt", "PK" + "A1" * 12 + "\n")
    assert check_secrets.main(["--tree"]) == 1
