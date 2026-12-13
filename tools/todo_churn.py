#!/usr/bin/env python3
"""Todo churn (retro 2026-12-03): how many todos were filed and closed within a day.

A todo that closes the day it is filed was work that fit one commit; the file, the PRIORITIES row
and the claim were overhead (PLANNING-SYSTEM.md, "Filing rule"). The retro reads this beside the
critical-path landings, never alone.

    .venv/bin/python tools/todo_churn.py            # all time and per month
    .venv/bin/python tools/todo_churn.py --since 2026-12-01

Read-only; reads git history only. Filed date is the first commit that adds the todo's number
under `.planning/todos/`; closed date is the first commit that adds it under `completed/` or deletes
it from `pending/` or `deferred/` without adding its number elsewhere (a move is no closure).
"""

from __future__ import annotations

import argparse
import re
import subprocess
from collections import defaultdict
from datetime import date

TODOS = ".planning/todos"
_NUMBER = re.compile(r"/(\d+)-[^/]*\.md$")


def _git_log(*args: str) -> str:
    return subprocess.run(
        ["git", "log", "--no-renames", "--format=%x00%as", "--name-status", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def first_dates(log: str) -> tuple[dict[int, date], dict[int, date]]:
    """(filed, closed): number -> date of the oldest commit that adds it, and that closes it."""
    filed: dict[int, date] = {}
    closed: dict[int, date] = {}
    for block in log.split("\x00")[1:]:
        head, *lines = block.splitlines()
        day = date.fromisoformat(head)
        added: set[int] = set()
        done: set[int] = set()
        deleted: set[int] = set()
        for line in lines:
            status, _, path = line.partition("\t")
            if not (match := _NUMBER.search("/" + path)):
                continue
            number = int(match.group(1))
            if status == "A":
                added.add(number)
                if f"{TODOS}/completed/" in path:
                    done.add(number)
            elif status == "D" and f"{TODOS}/completed/" not in path:
                deleted.add(number)
        for target, numbers in ((filed, added), (closed, done | (deleted - added))):
            for number in numbers:
                target[number] = min(day, target.get(number, day))
    return filed, closed


def churn(since: date | None = None) -> dict[str, list[int]]:
    """Month -> list of days-to-close for every closed todo filed in the window."""
    filed, closed = first_dates(_git_log("--", TODOS))
    months: dict[str, list[int]] = defaultdict(list)
    for number, closed_on in closed.items():
        filed_on = filed.get(number)
        if filed_on is None or (since and filed_on < since):
            continue
        months[filed_on.strftime("%Y-%m")].append(max((closed_on - filed_on).days, 0))
    return months


def render(months: dict[str, list[int]]) -> str:
    lines = ["month    closed  same_day  within_1d  median_days"]
    total: list[int] = []
    for month in sorted(months):
        days = sorted(months[month])
        total += days
        lines.append(_row(month, days))
    lines.append(_row("all", sorted(total)))
    return "\n".join(lines)


def _row(label: str, days: list[int]) -> str:
    n = len(days)
    if not n:
        return f"{label:<8} 0"
    same = sum(d == 0 for d in days)
    near = sum(d <= 1 for d in days)
    return f"{label:<8} {n:>6}  {same / n:>7.0%}  {near / n:>8.0%}  {days[n // 2]:>10}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=date.fromisoformat, default=None)
    print(render(churn(parser.parse_args().since)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
