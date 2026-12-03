"""Which files a corpus run executes have changed on main since the run was pinned (retro 2026-12-03 (a)).

A run executes the runner and every judge it invokes (the column screen, the pilot compute gate, the
canary) from its own worktree at its pinned commit. A ruling or fix that lands on main later never
reaches it: run dd6898ae reran its column screen at c8eb91dc5 without e97cccc1e's rulings and failed
again (2026-12-03, about 2.5 h of heavy slot). This tool names such drift before a step is retried
or a chain re-armed, so the answer is "re-pin first", not a second failure.

The file set is derived, not listed by hand: the import closure (first-party `src`, `services` and
`scripts`, I/O boundaries walked too) of `services.corpus_rerun` and of every script the runner
names as a module-level `Path` constant (`COLUMN_SCREEN`, `PILOT_COMPUTE_GATE`, `CANARY` today).
The closure is read from this checkout, which should be at `--ref`; the tool warns when it is not.

    .venv/bin/python tools/pin_drift.py <run_id> [--ref origin/main]
    .venv/bin/python tools/pin_drift.py --commit <sha> [--ref origin/main]

Read-only (one SELECT on corpus_run, git reads). Exit 0: no executed file drifted; 1: each drifted
file is printed (path, and whether it is the runner, a judge script or an import); 2: a usage or
lookup error.
"""

from __future__ import annotations

import argparse
import importlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core import code_identity  # noqa: E402

RUNNER = "services.corpus_rerun"
PACKAGES = ("src", "services", "scripts")
_RUN_SQL = "SELECT code_commit FROM corpus_run WHERE run_id = %s"


def judge_scripts(runner_module: str = RUNNER) -> dict[str, Path]:
    """{constant name: script path} of every module-level `Path` to a .py file in the runner."""
    module = importlib.import_module(runner_module)
    return {
        name: value
        for name, value in vars(module).items()
        if name.isupper() and isinstance(value, Path) and value.suffix == ".py"
    }


def _dotted(path: Path) -> str:
    return ".".join(path.with_suffix("").parts)


def executed_files(runner_module: str = RUNNER) -> dict[str, str]:
    """{repo-relative path: role} of the runner, its judge scripts and their import closure."""
    scripts = judge_scripts(runner_module)
    entries = [runner_module, *(_dotted(p) for p in scripts.values())]
    closure = code_identity.import_closure(entries, packages=PACKAGES, io_boundary=())
    roles = {str(p): f"judge {name}" for name, p in scripts.items()}
    runner_path = str(code_identity.source_path(runner_module).relative_to(ROOT))
    roles[runner_path] = "runner"
    out: dict[str, str] = {}
    for name in closure:
        path = str(code_identity.source_path(name).resolve().relative_to(ROOT))
        out[path] = roles.get(path, "import")
    return out


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True
    ).stdout


def drifted(pin: str, ref: str, files: dict[str, str]) -> list[tuple[str, str]]:
    """(path, role) of every file in `files` that differs between `pin` and `ref`."""
    changed = _git("diff", "--name-only", f"{pin}..{ref}", "--", *sorted(files)).split()
    return [(p, files[p]) for p in changed]


def _run_commit(run_id: str) -> str:
    import psycopg  # noqa: PLC0415 (only the run lookup needs a database)

    from src.config.settings import Settings  # noqa: PLC0415

    with psycopg.connect(
        Settings().database_url, options="-c default_transaction_read_only=on"
    ) as c:
        row = c.execute(_RUN_SQL, (run_id,)).fetchone()
    if row is None:
        raise LookupError(f"no corpus_run row for {run_id}")
    return row[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_id", nargs="?", help="a corpus_run id")
    parser.add_argument("--commit", help="a pinned commit instead of a run id")
    parser.add_argument("--ref", default="origin/main")
    args = parser.parse_args(argv)
    if bool(args.run_id) == bool(args.commit):
        parser.error("give exactly one of run_id or --commit")
    try:
        pin = args.commit or _run_commit(args.run_id)
        ref = _git("rev-parse", "--verify", f"{args.ref}^{{commit}}").strip()
        pin = _git("rev-parse", "--verify", f"{pin}^{{commit}}").strip()
    except (LookupError, subprocess.CalledProcessError) as error:
        print(f"pin_drift: {error}", file=sys.stderr)
        return 2
    head = _git("rev-parse", "HEAD").strip()
    if head != ref:
        print(f"pin_drift: WARN the closure is read at HEAD {head[:12]}, not {args.ref} {ref[:12]}")
    files = executed_files()
    found = drifted(pin, ref, files)
    label = args.run_id or pin[:12]
    if not found:
        print(
            f"pin_drift: {label} pin {pin[:12]} vs {args.ref} {ref[:12]}: no drift in {len(files)} executed files"
        )
        return 0
    print(
        f"pin_drift: {label} pin {pin[:12]} vs {args.ref} {ref[:12]}: {len(found)} executed files drifted; re-pin first"
    )
    for path, role in found:
        print(f"  {path}  ({role})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
