#!/usr/bin/env python3
"""Fail when an outgoing commit message credits an AI tool (owner's global rule: never add AI attribution).

Commits already on a remote are not read. The outgoing commits are the refs git passes a pre-push
hook on stdin; run by hand, those of HEAD on no remote.
Failure it targets: the tool's default reminder asks for the line, and 0ee50bca4 (2026-12-23)
reached main with one.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.check_secrets import _git, pushed_revisions

_LINE = re.compile(
    r"^\W*(?:co-authored-by:.*(?:claude|anthropic|cursor|codex|openai)|generated with \[?claude)",
    re.IGNORECASE | re.MULTILINE,
)


def credited(revisions: list[str]) -> list[str]:
    """`<sha> <subject>` of each commit in the range whose message credits an AI tool."""
    log = _git(Path.cwd(), "log", "--format=%x01%h%x00%s%x00%B", *revisions, "--")
    records = (record.split("\x00") for record in log.split("\x01")[1:])
    return [f"{sha} {subject}" for sha, subject, message in records if _LINE.search(message)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", help="commits to check")
    args = parser.parse_args(argv)
    revisions = [args.range] if args.range else pushed_revisions()
    if revisions is None:
        revisions = ["HEAD", "--not", "--remotes"]
    found = credited(revisions) if revisions else []  # empty: the push only deletes
    for commit in found:
        print(f"[check_attribution] AI attribution line, amend it out: {commit}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
