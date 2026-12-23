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


# Exposure rules. The samples are assembled so this file never matches the rules itself.
_DOT = "."


@pytest.mark.parametrize(
    ("line", "rule"),
    [
        ("HOST=" + _DOT.join(["192", "168", "4", "7"]), "private network address"),
        ("host " + _DOT.join(["10", "1", "2", "3"]) + " port 22", "private network address"),
        ("-h " + _DOT.join(["172", "18", "0", "1"]), "private network address"),
        ("ssh " + _DOT.join(["ssh3", "example", "com"]), "remote hostname"),
        ('"POSTGRES_PASS' + 'WORD": "x1y2z3"', "literal password"),
        ("POSTGRES_PASS" + 'WORD = "x1y2z3"', "literal password"),
        ("pass" + 'word: "x1y2z3"', "literal password"),
        ("echo hunter22 | su" + "do -k -S true", "literal password"),
        ("su" + "do -S true <<< hunter22", "literal password"),
        ("postgresql://u:" + "x1y2z3@host/db", "password in a URL"),
        ("POSTGRES_PASS" + "WORD=s3cr3t-value", "literal password"),
        ("GF_ADMIN_PASS" + "WORD: hunter22", "literal password"),
        ("echo 'hunter22' | su" + "do -S true", "literal password"),
    ],
)
def test_exposure_shapes_are_flagged(repo, capsys, line, rule):
    _commit(repo, "notes.txt", line + "\n")
    assert check_secrets.main(["--tree"]) == 1
    assert f"notes.txt: {rule}" in capsys.readouterr().out
    assert check_secrets.main(["--range", "base..HEAD"]) == 1


@pytest.mark.parametrize(
    "line",
    [
        "doc address 192.0.2.10 and version 3.10.1.2.3",
        "lan is 192.168.x.x or 10.x.x.x",
        "POSTGRES_PASS" + "WORD=${POSTGRES_PASSWORD:?set in production/.env}",
        "POSTGRES_PASS" + "WORD: postgres",
        "GF_PASS" + "WORD=<set in production/.env>",
        'echo "$PW" | su' + "do -S true",
        "systemctl status ssh.service",
        "PASS" + 'WORD: str = ""',
        "PASS" + "WORD: Optional[str]",
        "PASS" + "WORD=os.environ['X']",
        "PASS" + "WORD=...",
        "postgresql://postgres:postgres@localhost/db",
    ],
)
def test_placeholders_defaults_and_references_pass(repo, line):
    _commit(repo, "notes.txt", line + "\n")
    assert check_secrets.main(["--tree"]) == 0


def test_hostnames_of_the_private_domain_file_are_flagged(repo, tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    (home / ".cloudflare").mkdir(parents=True)
    (home / ".cloudflare/domain").write_text("example.test\n")
    monkeypatch.setattr(check_secrets.Path, "home", classmethod(lambda cls: home))
    _commit(repo, "notes.txt", "open https://grafana.example.test/x\n")
    assert check_secrets.main(["--tree"]) == 1
    assert "notes.txt: public hostname" in capsys.readouterr().out
