"""Find or signal processes by command line, never matching the caller (retro 2026-12-03 (b)).

`pgrep` and `pkill` in full-command-line mode match their own invoking shell: the `bash -c "... PATTERN
..."` that runs them holds the pattern in its command line, so a check reports a job alive that is
gone, and a kill can take down the session's own shell. This tool reads /proc and excludes its own
process tree (itself, every ancestor and every descendant) before matching.

    .venv/bin/python tools/proc.py find  'corpus_rerun.*0380ad27'
    .venv/bin/python tools/proc.py kill  'repro_frozen' [--signal TERM] [--group]
    .venv/bin/python tools/proc.py find  'job' --skip-launchers

A waiting gated launcher (gated_launch*.sh) holds the job command in its argv. It is matched by default, so a hand
`find` or `kill` reaches a stuck launcher; the standby probe and the launch guard pass `--skip-launchers` because a
waiting launcher is not the heavy job (todo 819, 822).

The pattern is a Python regex searched in the full command line (arguments joined by spaces).
`find` prints pid, ppid, pgid, elapsed seconds and the command line of each match. `kill` signals
each match (default TERM); `--group` signals each match's process group instead, which reaches
ProcessPoolExecutor workers too (see docs/reference/gotchas.md for the worker kill procedure).
A group that holds this tool is never signalled.

Exit 0: at least one match (found or signalled). 1: no match. 2: a usage error or a failed signal.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import sys
from dataclasses import dataclass
from pathlib import Path

PROC = Path("/proc")


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    pgid: int
    start_ticks: int
    cmdline: str


def _read(pid_dir: Path) -> Proc | None:
    """One process from /proc/<pid>, or None if it exited or is a kernel thread (no cmdline)."""
    try:
        raw = (pid_dir / "cmdline").read_bytes()
        stat = (pid_dir / "stat").read_text()
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None
    if not raw:
        return None
    # Fields after the parenthesised command name, which may itself hold spaces or parentheses.
    fields = stat[stat.rindex(")") + 2 :].split()
    cmdline = raw.rstrip(b"\0").replace(b"\0", b" ").decode(errors="replace")
    return Proc(int(pid_dir.name), int(fields[1]), int(fields[2]), int(fields[19]), cmdline)


def snapshot(proc_root: Path = PROC) -> dict[int, Proc]:
    out = {}
    for entry in proc_root.iterdir():
        if entry.name.isdigit() and (p := _read(entry)) is not None:
            out[p.pid] = p
    return out


def own_tree(procs: dict[int, Proc], me: int) -> set[int]:
    """`me`, its ancestors and its descendants."""
    tree = {me}
    pid = me
    while pid in procs and procs[pid].ppid not in tree and procs[pid].ppid > 0:
        pid = procs[pid].ppid
        tree.add(pid)
    children: dict[int, list[int]] = {}
    for p in procs.values():
        children.setdefault(p.ppid, []).append(p.pid)
    stack = [me]
    while stack:
        for child in children.get(stack.pop(), []):
            if child not in tree:
                tree.add(child)
                stack.append(child)
    return tree


_LAUNCHER = re.compile(r"gated_launch(-[0-9a-f]+-[0-9]+)?\.sh")


def _is_probe(p: Proc) -> bool:
    """Another run of this tool (a standby probe, a guard, a launcher's check), whose argv holds the pattern it looks
    for, so two probes in the same second would each report the other as the job (2026-12-05 review). Always skipped.
    """
    return any(w.endswith("tools/proc.py") for w in p.cmdline.split()[:3])


def _is_launcher(p: Proc) -> bool:
    """A gated launcher (scripts/ops/gated_launch.sh or its frozen copy), whose argv holds the job command it waits to
    start but which is not the job (todo 819: the standby probe counted a waiting launcher as the heavy job and the
    launcher's own guard then deferred on it). The job itself runs under the launcher's runner and is still counted.
    Skipped only on request (--skip-launchers, todo 822): a person looking for a stuck launcher by hand must see it.
    """
    return any(_LAUNCHER.fullmatch(w.rsplit("/", 1)[-1]) for w in p.cmdline.split()[:4])


def matches(
    procs: dict[int, Proc], pattern: str, me: int, skip_launchers: bool = False
) -> list[Proc]:
    rx = re.compile(pattern)
    excluded = own_tree(procs, me)
    return sorted(
        (
            p
            for p in procs.values()
            if p.pid not in excluded
            and not _is_probe(p)
            and not (skip_launchers and _is_launcher(p))
            and rx.search(p.cmdline)
        ),
        key=lambda p: p.pid,
    )


def _elapsed(p: Proc) -> int:
    uptime = float((PROC / "uptime").read_text().split()[0])
    return int(uptime - p.start_ticks / os.sysconf("SC_CLK_TCK"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("pattern")
    common.add_argument(
        "--skip-launchers",
        action="store_true",
        help="ignore gated launchers (gated_launch*.sh); the standby probe and the launch guard pass it",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("find", parents=[common])
    kill = sub.add_parser("kill", parents=[common])
    kill.add_argument(
        "--signal", default="TERM", help="a signal name without SIG, e.g. TERM, INT, KILL"
    )
    kill.add_argument("--group", action="store_true", help="signal each match's process group")
    args = parser.parse_args(argv)
    try:
        re.compile(args.pattern)
        sig = signal.Signals[f"SIG{args.signal.upper()}"] if args.action == "kill" else None
    except (re.error, KeyError) as error:
        print(f"proc: bad pattern or signal: {error}", file=sys.stderr)
        return 2
    procs = snapshot()
    me = os.getpid()
    found = matches(procs, args.pattern, me, args.skip_launchers)
    if not found:
        print(f"proc: no process matches {args.pattern!r}")
        return 1
    if args.action == "find":
        for p in found:
            print(f"{p.pid}\tppid={p.ppid}\tpgid={p.pgid}\tup={_elapsed(p)}s\t{p.cmdline}")
        return 0
    own_groups = {procs[pid].pgid for pid in own_tree(procs, me) if pid in procs}
    failed = False
    targets = sorted({p.pgid for p in found} - own_groups) if args.group else [p.pid for p in found]
    if args.group and len(targets) < len({p.pgid for p in found}):
        print("proc: skipped a process group that holds this tool", file=sys.stderr)
    for target in targets:
        try:
            (os.killpg if args.group else os.kill)(target, sig)
            print(f"proc: sent {sig.name} to {'group ' if args.group else ''}{target}")
        except ProcessLookupError:
            print(f"proc: {target} already gone")
        except PermissionError as error:
            print(f"proc: cannot signal {target}: {error}", file=sys.stderr)
            failed = True
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
