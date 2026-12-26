#!/usr/bin/env python3
"""Fail when an outgoing code commit does not record its `/simplify` result.

Every outgoing commit touching .py, .ts, .tsx or .sh needs a body line
`Simplify: <what it changed|nothing>`. Merge commits, docs-only commits and commits already on a
remote are exempt, as are commits authored before the rule (a rebase keeps the author date). The
outgoing commits are the refs git passes a pre-push hook on stdin; run by hand, those of HEAD on no
remote. Known gap: code amended into a commit authored before the rule passes (accepted: a committer
date would refuse old rebased commits).
Failure it targets (owner 2026-12-26): 1 of 23 code commits in 7 days ran `/simplify` first;
`tools/simplify_rate.py` measures whether the skill really runs, check date 2027-01-02.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.check_secrets import _git, pushed_revisions

CODE_SUFFIXES = (".py", ".ts", ".tsx", ".sh")
RULE_START = datetime(2026, 12, 26, 17, 0, tzinfo=UTC).timestamp()
_LINE = re.compile(r"^Simplify:[ \t]*\S", re.MULTILINE)


def unrecorded(revisions: list[str]) -> list[str]:
    """`<sha> <subject>` of each commit in the range that needs the line and has none."""
    log = _git(Path.cwd(), "-c", "core.quotepath=off", "log", "--no-merges", "--no-renames",
               "--name-only", "--format=%x01%h%x00%at%x00%s%x00%b%x00", *revisions, "--")  # fmt: skip
    missing = []
    for record in log.split("\x01")[1:]:
        sha, authored, subject, body, names = record.split("\x00")
        if (
            int(authored) >= RULE_START
            and any(n.endswith(CODE_SUFFIXES) for n in names.splitlines())
            and not _LINE.search(body)
        ):
            missing.append(f"{sha} {subject}")
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", help="commits to check")
    args = parser.parse_args(argv)
    revisions = [args.range] if args.range else pushed_revisions()
    if revisions is None:
        revisions = ["HEAD", "--not", "--remotes"]
    missing = unrecorded(revisions) if revisions else []  # empty: the push only deletes
    for commit in missing:
        print(f"[check_simplify] no Simplify line: {commit}")
    if missing:
        print(
            "[check_simplify] run /simplify on the change, then amend the commit body with "
            "`Simplify: <what it changed|nothing>`"
        )
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
