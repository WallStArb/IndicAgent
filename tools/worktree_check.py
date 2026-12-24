#!/usr/bin/env python3
"""The mechanical half of "can this worktree be removed?" (/handoff, CLAUDE.md "Cleanup"). Read-only.

    .venv/bin/python tools/worktree_check.py              # every worktree
    .venv/bin/python tools/worktree_check.py <path> ...   # these ones

One line per worktree: `pass` (mechanical checks pass) or `KEEP` with every reason: uncommitted paths,
ignored files (they go with the worktree; tool caches and symlinks do not count), commits or merge
commits not on origin/main (and whether they are pushed), a paused rebase or cherry-pick, a lock, or a process whose cwd, executable,
open file or command line is under it. "Clean" and "in use" follow the worker reaper
(scripts/ops/spawn_worker.sh). A check that cannot run keeps the worktree. A pass says nothing about who
owns the worktree, or whether a resumable run or an armed script reads it. It reads local refs: run
`git fetch` first.

Exit 0 when every check ran, 2 when one could not run or a path is not a worktree.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import proc  # noqa: E402

FAILED = "check failed: "
# The same list as CACHE_RE in scripts/ops/spawn_worker.sh.
CACHE = re.compile(r"(.*/)?(__pycache__|\.ruff_cache|\.mypy_cache|\.pytest_cache)/")


@dataclass(frozen=True)
class Result:
    path: Path
    reasons: tuple[str, ...]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _links(pid: int) -> tuple[str, list[str]]:
    """A process's cwd ("" if unreadable) and everything it holds: cwd, executable, open files."""
    base = proc.PROC / str(pid)
    try:
        fds = list((base / "fd").iterdir())
    except OSError:  # gone, or another user's: the command line is still checked
        fds = []
    held = []
    cwd = ""
    for link in [base / "cwd", base / "exe", *fds]:
        try:
            target = os.readlink(link)
        except OSError:
            continue
        held.append(target)
        if link.name == "cwd":
            cwd = target
    return cwd, held


def _processes(path: Path, procs: dict[int, proc.Proc], me: int) -> list[int]:
    # Whole path components only: the main checkout's path is a prefix of its sibling worktrees'.
    under = re.compile(rf"{re.escape(str(path))}(?![\w.-])")
    # Our own callers name the path on their command line to ask about it; standing in it still counts.
    callers = proc.own_tree(procs, me)
    found = []
    for pid, p in sorted(procs.items()):
        if pid == me:
            continue
        cwd, held = _links(pid)
        if pid not in callers:
            # Relative and symlinked arguments, resolved the way the process would.
            held += [p.cmdline] + [
                os.path.realpath(os.path.join(cwd or "/", w)) for w in p.cmdline.split()
            ]
        if any(under.search(h) for h in held):
            found.append(pid)
    return found


def _reasons(path: Path, locked: bool, procs: dict[int, proc.Proc], me: int) -> list[str]:
    reasons = ["locked"] if locked else []
    reasons += [f"process {pid}" for pid in _processes(path, procs, me)]
    try:
        # A directory whose .git link is gone would be answered by the repository around it.
        top = Path(_git(path, "rev-parse", "--show-toplevel").strip()).resolve()
        if top != path:
            return [*reasons, f"{FAILED}git resolves it to {top}"]
        # A paused rebase or cherry-pick holds commits that HEAD does not have yet.
        git_dir = Path(_git(path, "rev-parse", "--absolute-git-dir").strip())
        reasons += [
            f"unfinished {name}"
            for name in ("rebase-merge", "rebase-apply", "sequencer")
            if (git_dir / name).exists()
        ]
        dirty, ignored = [], []
        status = _git(path, "status", "--porcelain", "--untracked-files=normal", "--ignored")
        for line in status.splitlines():
            state, name = line[:2], line[3:]
            if state != "!!":
                dirty.append(name)
            elif not CACHE.fullmatch(name) and not (path / name.rstrip("/")).is_symlink():
                ignored.append(name)
        if dirty:
            reasons.append(f"{len(dirty)} uncommitted path(s)")
        if ignored:
            more = f" and {len(ignored) - 3} more" if len(ignored) > 3 else ""
            reasons.append(f"ignored file(s): {', '.join(ignored[:3])}{more}")
        unlanded = sum(
            line.startswith("+")
            for line in _git(path, "cherry", "origin/main", "HEAD").splitlines()
        )
        merges = len(_git(path, "rev-list", "--merges", "origin/main..HEAD").split())
        lost = [f"{unlanded} commit(s)"] if unlanded else []
        if merges:
            lost.append(f"{merges} merge commit(s)")
        if lost:
            where = ""
            if unlanded:
                refs = _git(path, "for-each-ref", "--contains", "HEAD", "--format=%(refname:short)",
                            "refs/remotes").split()  # fmt: skip
                where = f", pushed to {', '.join(refs)}" if refs else ", NOT pushed"
            reasons.append(f"{' and '.join(lost)} not on origin/main{where}")
    except (subprocess.CalledProcessError, OSError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        reasons.append(FAILED + detail.strip().splitlines()[0])
    return reasons


def check(repo: Path, procs: dict[int, proc.Proc], me: int) -> list[Result]:
    """Every worktree of `repo`, the main checkout first (git's order)."""
    results = []
    blocks = _git(repo, "worktree", "list", "--porcelain").strip().split("\n\n")
    for index, block in enumerate(blocks):
        lines = block.splitlines()
        path = Path(lines[0].removeprefix("worktree ")).resolve()
        if index == 0:
            results.append(Result(path, ("main checkout",)))
            continue
        locked = any(line.split(" ")[0] == "locked" for line in lines)
        results.append(Result(path, tuple(_reasons(path, locked, procs, me))))
    return results


def main(argv: list[str] | None = None) -> int:
    wanted = [Path(a).resolve() for a in (sys.argv[1:] if argv is None else argv)]
    try:
        results = check(Path.cwd(), proc.snapshot(), os.getpid())
    except (subprocess.CalledProcessError, OSError) as error:
        print(f"worktree_check: {getattr(error, 'stderr', '') or error}", file=sys.stderr)
        return 2
    by_path = {r.path: r for r in results}
    unknown = [p for p in wanted if p not in by_path]
    for path in unknown:
        print(f"worktree_check: not a worktree of this repo: {path}", file=sys.stderr)
    shown = [by_path[p] for p in wanted if p in by_path] if wanted else results
    for r in shown:
        print(f"{'KEEP' if r.reasons else 'pass'}\t{r.path}\t{'; '.join(r.reasons)}".rstrip())
    failed = any(reason.startswith(FAILED) for r in shown for reason in r.reasons)
    return 2 if unknown or failed else 0


if __name__ == "__main__":
    sys.exit(main())
