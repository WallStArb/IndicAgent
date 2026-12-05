"""An entry point that imports `services` or `src` runs only as `python -m` (todo 740).

A script run by file path puts its own directory on sys.path, not the repo root, so `import services` fails. On
2026-12-04 a chain launched `scripts/ops/bars/ops_massive_load.py` by path: the 5m tier load stopped at once with
nothing loaded. This scan reads every tracked shell script and fails on a path-form `python x.py` whose target
imports a repo package at module level and does not put the repo root on sys.path itself."""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REPO_PACKAGES = {"services", "src", "scripts", "tools"}
# a python interpreter word, then (before the next command separator) a *.py file that is not the argument of -m
_INVOCATION = re.compile(
    r"(?:python[0-9.]*|\$\{?PY\}?|\"\$\{?PY\}?\")\s+(?:-[A-Za-z]+\s+)*\"?((?:\$\{?REPO\}?/)?[\w./-]+\.py)\"?"
)
# Entry points allowed to run by path: they set sys.path themselves, or only import siblings run from their own folder.
ALLOWED_BY_PATH: dict[str, str] = {}


def tracked_shell_scripts() -> list[Path]:
    out = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "*.sh"], capture_output=True, text=True, check=True
    )
    return [REPO / line for line in out.stdout.splitlines() if line]


def imports_repo_package(path: Path) -> bool:
    """True when the file imports a repo package at module level and never edits sys.path."""
    text = path.read_text()
    if "sys.path" in text:
        return False
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    for node in tree.body:
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        if any(name.split(".")[0] in REPO_PACKAGES for name in names):
            return True
    return False


def path_form_invocations() -> list[tuple[str, int, str]]:
    hits = []
    for script in tracked_shell_scripts():
        for number, line in enumerate(script.read_text().splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            for match in _INVOCATION.finditer(line):
                target = re.sub(r"^\$\{?REPO\}?/", "", match.group(1))
                if (REPO / target).is_file():
                    hits.append((str(script.relative_to(REPO)), number, target))
    return hits


def test_a_script_importing_a_repo_package_is_never_run_by_file_path() -> None:
    bad = [
        f"{where}:{number}: `python {target}` imports a repo package and sets no sys.path; run it as "
        f"`python -m {target.removesuffix('.py').replace('/', '.')}` from the repo root"
        for where, number, target in path_form_invocations()
        if target not in ALLOWED_BY_PATH and imports_repo_package(REPO / target)
    ]
    assert not bad, "\n".join(bad)


def test_the_scan_sees_path_form_invocations_and_the_import_judge_works(tmp_path: Path) -> None:
    """Guards the guard: the pattern finds real invocations, and the judge tells a package import from none."""
    assert (
        path_form_invocations()
    ), "the invocation pattern matched nothing in the tracked launchers"
    risky = tmp_path / "risky.py"
    risky.write_text("from services.thing import x\n")
    safe = tmp_path / "safe.py"
    safe.write_text("import sys\nsys.path.insert(0, '.')\nfrom services.thing import x\n")
    plain = tmp_path / "plain.py"
    plain.write_text("import json\n")
    assert (
        imports_repo_package(risky)
        and not imports_repo_package(safe)
        and not imports_repo_package(plain)
    )
    assert (
        _INVOCATION.search('nice -n 10 "$PY" scripts/ops/x.py --apply').group(1)
        == "scripts/ops/x.py"
    )
    assert _INVOCATION.search('"$PY" -m scripts.ops.bars.x --apply') is None
