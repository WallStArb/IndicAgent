#!/usr/bin/env python3
"""Fail when a secret is about to leave the host. Never prints a value, only its name and file.

Default: the added lines and message of every outgoing commit, against the values in the local
`.env` files, the common key shapes and the exposure rules (private network addresses, remote
hostnames, literal passwords: the repository is public, so these live outside it). As a pre-push hook the outgoing commits are the refs git
passes on stdin (any worktree); run by hand they are origin/main..HEAD. `--tree`: every tracked file, shapes only (CI, where
there is no `.env`).
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

ENV_FILES = (".env", "production/.env")
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASS")
_URL_PASSWORD = re.compile(r"://[^:/@\s]*:([^@\s]+)@")
_REF_LINE = re.compile(r"\S+ ([0-9a-f]{40}) \S+ [0-9a-f]{40}")
_MIN_LENGTH = 8  # shorter values collide with ordinary text
_PUBLIC_DEFAULTS = {"postgres", "password", "changeme"}
_SHAPES = re.compile(
    r"(?<![A-Za-z0-9_-])"
    r"(?:sk-[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}"
    r"|[PA]K(?=[A-Z0-9]*[0-9])[A-Z0-9]{18,}(?![A-Za-z0-9])|db-[A-Za-z0-9]{29}(?![A-Za-z0-9]))"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


# Exposure rules, one name each. A literal password is judged by shape; the public development default stays
# until the database password changes (security step B).
_NOT_LITERAL = r"(?!\$|<|\{|\?|\.\.\.|os\.|re\.|(?:str|Optional|None|postgres|password|changeme)(?![A-Za-z0-9_-]))"
_PASSWORD_VALUE = _NOT_LITERAL + r"""[^\s"'`$<{,;)\\]{3,}"""
_EXPOSURE = {
    "private network address": re.compile(
        r"(?<![\d.])(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])"
    ),
    "remote hostname": re.compile(r"(?i)\bssh\d*\.[a-z0-9-]+\.(?:com|net|io)\b"),
    "literal password": re.compile(
        # NAME=value, NAME: value, "NAME": "value"; lowercase names only with a quoted value
        r"""(?:PASSWORD|PASSWD)["']? ?[=:] ?["']?"""
        + _PASSWORD_VALUE
        + r"""|(?:password|passwd)["']? ?[=:] ?["']"""
        + _PASSWORD_VALUE
        + r"""["']"""
        + r"""|(?:echo|printf) +['"]?[^|'" $<]{6,}['"]? *\| *(?:\S*/)?sudo +(?:-\S+ +)*-S"""
        + r"""|sudo +(?:-\S+ +)*-S[^|]*<<< *["']?"""
        + _NOT_LITERAL
        + r"""[^\s"']{6,}"""
    ),
    "password in a URL": re.compile(
        r"://[^:/@\s\"'{}$<]*:" + _NOT_LITERAL + r"[^@\s/\"'{}$<*]{3,}@"
    ),
}
_DOMAIN_FILE = Path(".cloudflare/domain")


def exposure_rules() -> dict[str, re.Pattern[str]]:
    """The rules, plus the public domain's hostnames where the private domain file exists (not in CI)."""
    path = Path.home() / _DOMAIN_FILE
    domain = path.read_text().strip() if path.is_file() else ""
    if not domain:
        return _EXPOSURE
    return {**_EXPOSURE, "public hostname": re.compile(rf"(?i)\b{re.escape(domain)}\b")}


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    ).stdout


def env_secrets(root: Path) -> dict[str, str]:
    """Secret values by name, read from the main checkout (worktrees have no `.env`)."""
    main = (root / _git(root, "rev-parse", "--git-common-dir").strip()).resolve().parent
    secrets: dict[str, str] = {}
    for name in ENV_FILES:
        path = main / name
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            if not sep or key.startswith("#"):
                continue
            value = value.strip()
            quoted = re.match(r"([\"'])(.*?)\1", value)
            value = quoted.group(2) if quoted else value.split(" #")[0].strip()
            if not _SECRET_NAME.search(key):
                url = _URL_PASSWORD.search(value)
                value = url.group(1) if url else ""
            if len(value) >= _MIN_LENGTH and value.lower() not in _PUBLIC_DEFAULTS:
                secrets[key] = value
    return secrets


def added_lines(root: Path, revisions: list[str]) -> Iterator[tuple[str, str]]:
    """(path, text) of every line each commit in the range adds, side branches and merges included.

    Binary files are read as text; commit messages are reported under "commit message".
    """
    for line in _git(root, "log", "--format=%B", *revisions).splitlines():
        yield "commit message", line
    log = _git(
        root, "log", "-p", "-m", "--text", "--no-color", "--unified=0", "--format=", *revisions
    )
    path, in_hunk = "", False
    for line in log.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
        elif line.startswith("@@"):
            in_hunk = True
        elif not in_hunk and line.startswith("+++ "):
            path = line[4:].removeprefix("b/")
        elif in_hunk and line.startswith("+"):
            yield path, line[1:]


def pushed_revisions() -> list[str] | None:
    """What a pre-push hook is about to publish: None when stdin is not git's ref list, empty
    when the push only deletes."""
    if not stat.S_ISFIFO(os.fstat(sys.stdin.fileno()).st_mode):
        return None
    matches = [m for line in sys.stdin if (m := _REF_LINE.fullmatch(line.strip()))]
    if not matches:
        return None
    heads = [m.group(1) for m in matches if m.group(1).strip("0")]  # zeros: a deletion
    return [*heads, "--not", "--remotes"] if heads else []


def tracked_lines(root: Path) -> Iterator[tuple[str, str]]:
    for name in _git(root, "ls-files", "-z").split("\0"):
        path = root / name
        if name and path.is_file():
            for line in path.read_text(errors="replace").splitlines():
                yield name, line


def findings(lines: Iterator[tuple[str, str]], secrets: dict[str, str]) -> list[str]:
    found = set()
    exposure = exposure_rules()
    for path, text in lines:
        found.update(f"{path}: value of {key}" for key, value in secrets.items() if value in text)
        if _SHAPES.search(text):
            found.add(f"{path}: key-shaped string")
        found.update(f"{path}: {rule}" for rule, shape in exposure.items() if shape.search(text))
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tree", action="store_true", help="scan tracked files for key and exposure shapes"
    )
    parser.add_argument("--range", help="commits to scan")
    args = parser.parse_args(argv)
    root = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    if args.tree:
        problems = findings(tracked_lines(root), {})
    else:
        # a delete-only push scans the hand-run range too: an extra scan is harmless here
        revisions = [args.range] if args.range else pushed_revisions() or ["origin/main..HEAD"]
        problems = findings(added_lines(root, revisions), env_secrets(root))
    for problem in problems:
        print(f"[check_secrets] {problem}")
    if problems:
        print("[check_secrets] remove it from the commits; rotate anything that is a secret")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
