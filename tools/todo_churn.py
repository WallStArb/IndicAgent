#!/usr/bin/env python3
"""Todo churn (retro 2026-12-03): how many todos were filed and closed within a day.

A todo that closes the day it is filed was work that fit one commit; the file, the PRIORITIES row
and the claim were overhead (PLANNING-SYSTEM.md, "Filing rule"). The retro reads this beside the
critical-path landings, never alone.

    .venv/bin/python tools/todo_churn.py            # all time and per month
    .venv/bin/python tools/todo_churn.py --since 2026-12-01

Read-only; reads git history only. Filed date is the first commit that adds the todo's number
under `.planning/todos/`; closed date is the first commit that adds it under `completed/`.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from collections import defaultdict
from datetime import date

TODOS = ".planning/todos"
_NUMBER = re.compile(r"/(\d+)-[^/]*\.md$")


def _first_dates(paths: list[str]) -> dict[int, date]:
    """Number -> date of the oldest commit adding a file of that number under `paths`."""
    out = subprocess.run(
        ["git", "log", "--diff-filter=AR", "-M", "--format=%x00%as", "--name-only", "--", *paths],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    first: dict[int, date] = {}
    day: date | None = None
    for line in out.splitlines():
        if line.startswith("\x00"):
            day = date.fromisoformat(line[1:])
        elif day is not None and (match := _NUMBER.search("/" + line)):
            number = int(match.group(1))
            first[number] = min(day, first.get(number, day))
    return first


def churn(since: date | None = None) -> dict[str, list[int]]:
    """Month -> list of days-to-close for every closed todo filed in the window."""
    filed = _first_dates([f"{TODOS}/pending", f"{TODOS}/deferred", f"{TODOS}/completed"])
    closed = _first_dates([f"{TODOS}/completed"])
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
