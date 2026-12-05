"""An entry point that imports `services` or `src` runs only as `python -m` (todo 740).

A script run by file path puts its own directory on sys.path, not the repo root, so `import services` fails. On
2026-12-04 a chain launched `scripts/ops/bars/ops_massive_load.py` by path: the 5m tier load stopped at once with
nothing loaded. On 2026-12-05 chain-scope-all.sh held `services/bar_reconciliation_audit.py` in a bash array and
ran `"${cmd[@]}"` after `"$PY"`: the same failure at the chain's last step, in a file this scan did not read
(untracked, under logs/lead) and through a form it did not see (an array literal). The scan reads every tracked shell
script and every chain template under logs/lead (armed, frozen copies excepted; a clean checkout has none), and fails
on a path-form entry point, direct or through an array a python word runs, when the target imports a repo package at
module level and does not put the repo root on sys.path itself. An array literal spanning lines is not read.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REPO_PACKAGES = {"services", "src", "scripts", "tools"}
_PY_WORD = r"(?:python[0-9.]*|\$\{?PY\}?|\"\$\{?PY\}?\")"
# a python interpreter word, then (before the next command separator) a *.py file that is not the argument of -m
_INVOCATION = re.compile(_PY_WORD + r"\s+(?:-[A-Za-z]+\s)*\"?((?:\$\{?REPO\}?/)?[\w./-]+\.py)\"?")
# a bash array assignment on one line: name=(words)
_ARRAY = re.compile(r"(?<![\w-])([A-Za-z_]\w*)=\(([^)]*)\)")
# Entry points allowed to run by path: they set sys.path themselves, or only import siblings run from their own folder.
ALLOWED_BY_PATH: dict[str, str] = {}


def tracked_shell_scripts() -> list[Path]:
    out = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "*.sh"], capture_output=True, text=True, check=True
    )
    return [REPO / line for line in out.stdout.splitlines() if line]


def chain_templates(root: Path = REPO / "logs" / "lead") -> list[Path]:
    """The chain templates under logs/lead: untracked, present only on the host that arms chains. Armed copies are
    frozen records of runs past and are not read."""
    if not root.is_dir():
        return []
    return sorted(path for path in root.glob("chain-*.sh") if "armed" not in path.name)


def scanned_shell_scripts() -> list[Path]:
    return tracked_shell_scripts() + chain_templates()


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


def _repo_relative(token: str) -> str:
    return re.sub(r"^\$\{?REPO\}?/", "", token)


def array_form_targets(text: str) -> list[tuple[int, str]]:
    """(line number, path) of every one-line array whose first word is a path-form *.py entry point and that a
    python word runs as its command somewhere in `text`."""
    out: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("#"):
            continue
        for match in _ARRAY.finditer(line):
            words = match.group(2).split()
            if not words or words[0].startswith("-"):  # options first: the module form, -m pkg.mod
                continue
            target = _repo_relative(words[0].strip("\"'"))
            if not target.endswith(".py"):
                continue
            run = re.search(
                _PY_WORD + r"\s+\"?\$\{?" + re.escape(match.group(1)) + r"\[\@\]\}?\"?", text
            )
            if run:
                out.append((number, target))
    return out


def path_form_invocations() -> list[tuple[str, int, str]]:
    """(script, line, target) of every path-form entry point a scanned script runs, direct or through an array."""
    hits = []
    for script in scanned_shell_scripts():
        text = script.read_text()
        where = str(script.relative_to(REPO))
        for number, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            for match in _INVOCATION.finditer(line):
                target = _repo_relative(match.group(1))
                if (REPO / target).is_file():
                    hits.append((where, number, target))
        for number, target in array_form_targets(text):
            if (REPO / target).is_file():
                hits.append((where, number, target))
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


def test_the_scan_reads_the_unarmed_chain_templates_only(tmp_path: Path) -> None:
    (tmp_path / "chain-post-ic.sh").write_text("")
    (tmp_path / "chain-battery-698.sh").write_text("")
    (tmp_path / "chain-post-ic.armed.20261205T135929Z.sh").write_text("")
    (tmp_path / "chain-after-stage-armed-0380r.sh").write_text("")
    (tmp_path / "watchers-68-status.sh").write_text("")
    assert [path.name for path in chain_templates(tmp_path)] == [
        "chain-battery-698.sh",
        "chain-post-ic.sh",
    ]
    assert chain_templates(tmp_path / "absent") == []


def test_the_scan_sees_array_form_invocations() -> None:
    """Guards the guard: an array a python word runs is a path-form invocation. The module form, an array no python
    word runs, a commented-out array and an array that carries its own interpreter (the direct pattern reads that
    one) are not array-form hits."""
    text = "\n".join(
        [
            "case $name in",
            "  daily) cmd=(-m services.bar_derivation --stage daily);;",
            "  *) cmd=(services/bar_reconciliation_audit.py);;",
            "esac",
            'nice -n 10 "$PY" "${cmd[@]}" > out 2>&1',
            "FILES=(scripts/ops/bars/ops_massive_load.py)",
            'ls "${FILES[@]}"',
            "# commented=(scripts/ops/old.py)",
            '"$PY" "${commented[@]}"',
            'JOB=("$PY" scripts/research/stepm_null_battery.py --workers 4)',
            'run "${JOB[@]}"',
        ]
    )
    assert array_form_targets(text) == [(3, "services/bar_reconciliation_audit.py")]
