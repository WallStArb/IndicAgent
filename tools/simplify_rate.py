#!/usr/bin/env python3
"""Count, by day, the code commits in Claude Code transcripts that ran `/simplify` first.

A code commit is a `git commit` after an edit of a code file in the same transcript; it counts as
simplified when the skill (or a simplifier agent) ran since the previous one. The signal behind
`tools/check_simplify.py`, which can only check that the commit body says so.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.check_simplify import CODE_SUFFIXES
from tools.harness_signals import MAIN_ROOT

_COMMIT = re.compile(r"\bgit (?:-C \S+ )?commit\b")


def _is_code(path: str) -> bool:
    return path.endswith(CODE_SUFFIXES) and not path.startswith("/tmp/")  # /tmp: scratch


def events(lines: Iterable[str]) -> list[tuple[str, str]]:
    """(timestamp, kind) in time order: E a code edit, S a simplify run, C a commit."""
    found = []
    for line in lines:
        if not any(key in line for key in ("simplif", "commit", '"Edit"', '"Write"')):
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a line still being written
        content = (record.get("message") or {}).get("content")
        stamp = record.get("timestamp", "")
        if isinstance(content, str):
            if "<command-name>/simplify" in content:
                found.append((stamp, "S"))
            continue
        for block in content or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name, data = block.get("name"), block.get("input", {})
            agent = f"{data.get('subagent_type')} {data.get('description')}".lower()
            if (name == "Skill" and "simplify" in str(data.get("skill"))) or (
                name in ("Agent", "Task") and "simplif" in agent
            ):
                found.append((stamp, "S"))
            elif name == "Bash" and _COMMIT.search(data.get("command", "")):
                found.append((stamp, "C"))
            elif name in ("Edit", "Write") and _is_code(data.get("file_path", "")):
                found.append((stamp, "E"))
    return sorted(found)


def code_commits(found: list[tuple[str, str]]) -> list[tuple[str, bool]]:
    """(day, simplified) of each commit that follows a code edit."""
    commits = []
    edited = simplified = False
    for stamp, kind in found:
        if kind == "E":
            edited = True
        elif kind == "S":
            simplified = True
        elif edited:
            commits.append((stamp[:10], simplified))
            edited = simplified = False
    return commits


def _project_glob() -> str:
    """Transcript folders of this repository and its worktrees, all beside the main checkout."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(MAIN_ROOT.parent)) + "*/**/*.jsonl"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--days", type=int, default=7, help="transcripts changed in the last N days"
    )
    parser.add_argument("--projects", type=Path, default=Path.home() / ".claude" / "projects")
    args = parser.parse_args(argv)
    since = time.time() - args.days * 86400
    by_day: dict[str, list[int]] = {}
    for path in args.projects.glob(_project_glob()):
        if path.stat().st_mtime < since:
            continue
        with path.open(errors="replace") as lines:
            for day, simplified in code_commits(events(lines)):
                counts = by_day.setdefault(day, [0, 0])
                counts[0] += 1
                counts[1] += simplified
    for day in sorted(by_day):
        print(f"{day}  code commits {by_day[day][0]}  with /simplify first {by_day[day][1]}")
    total = sum(c[0] for c in by_day.values())
    print(f"total  code commits {total}  with /simplify first {sum(c[1] for c in by_day.values())}")
    if not total:
        print("no transcript matched: nothing was measured")
    return 0 if total else 1


if __name__ == "__main__":
    raise SystemExit(main())
