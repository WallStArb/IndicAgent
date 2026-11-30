#!/usr/bin/env python3
"""Todo claims (PLANNING-SYSTEM.md, "Claiming a todo"): each claim, its problems, its staleness.
Also the line-1 frontmatter parser the todo tests share, and the `objective:` rule
(PLANNING-SYSTEM.md, "Objectives"): `objective_errors`.

    .venv/bin/python tools/todo_claims.py        # the lead loop runs this
    .venv/bin/python tools/todo_claims.py --landed   # todo text calling landed commits open (705)

Read-only. Prints one line per claimed todo (file, worker, claimed_at, age), then one per problem:
a malformed claim (`parse_claim`, also held for the repo by
tests/unit/test_todo_priorities_link_integrity.py) or a stale one (claimed_at older than
STALE_DAYS; a worker still on it renews by rewriting claimed_at). Exit 0 when there is no problem,
1 otherwise. Staleness is reported here and never tested in the suite, so an abandoned claim
cannot turn an unrelated worker's suite red.

`--landed` (todo 705): pending todos and PRIORITIES rows that cite a commit as open work (a short
sha in a sentence saying ready, unpushed, on a branch or wip) when that commit is already on main
(`landed_citations`). It reads local refs only: main is `origin/main`, else `HEAD` (a CI checkout of
main). A sha the clone does not know is listed, not failed; a commit main reverted counts as not
landed. Exit 1 on a landed citation.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

TODOS_DIR = Path(__file__).resolve().parent.parent / ".planning" / "todos"
OBJECTIVES_FILE = TODOS_DIR.parent / "OBJECTIVES.md"
# the highest todo number when the objectives layer landed (2026-11-27): every later todo names one
OBJECTIVE_REQUIRED_AFTER = 687
STALE_DAYS = 3
CLOCK_SKEW = timedelta(minutes=5)
CLAIM_KEYS = ("claimed_by", "claimed_at")

_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# a claim-looking line (also indented, bulleted or quoted) in the head of a todo: its line-1
# block, or without one the lines before the first heading or blank line; the body is prose
_CLAIM_LINE = re.compile(rf"^[\s>*-]*[\"']?({'|'.join(CLAIM_KEYS)})[\"']?\s*:", re.M)
_HEAD_END = re.compile(r"^(?:#|\s*$)", re.M)
_SESSION_NAME = re.compile(r"indicagent-[a-z0-9]+")  # a ListAgents name, e.g. indicagent-03
_OBJECTIVE_ROW = re.compile(r"^\|\s*(O\d+)\s*\|", re.M)  # a table row of OBJECTIVES.md
TODO_NUMBER = re.compile(r"^(\d+)-")  # a todo file name: <number>-<slug>.md


@dataclass
class Claim:
    todo: str  # path under the todos dir, e.g. "pending/598-....md"
    fields: dict[str, str]
    claimed_at: datetime | None  # None when claimed_at is not a UTC ISO time
    errors: tuple[str, ...]


def _utc_time(value: str) -> datetime | None:
    """An ISO time with a zero UTC offset, or None (unparsable, naive or another offset)."""
    try:
        at = datetime.fromisoformat(value)
    except ValueError:
        return None
    return at if at.utcoffset() == timedelta(0) else None


def frontmatter(text: str) -> list[tuple[str, str]]:
    """Top-level `key: value` pairs of the frontmatter block on line 1, in order and with
    duplicates kept (quotes and trailing comments stripped); empty when there is no block."""
    match = _FRONTMATTER.match(text)
    pairs = []
    for line in match[1].splitlines() if match else ():
        key, sep, value = line.partition(":")
        if sep and key and not key[0].isspace():
            pairs.append((key.strip(), value.split(" #", 1)[0].strip().strip("'\"")))
    return pairs


def parse_claim(todo: str, text: str, now: datetime) -> Claim | None:
    """The claim in one todo file with every rule it breaks, or None when it carries no claim."""
    block = _FRONTMATTER.match(text)
    head_end = _HEAD_END.search(text)
    head = block[0] if block else text[: head_end.start() if head_end else len(text)]
    claim_lines = _CLAIM_LINE.findall(head)
    if not claim_lines:
        return None
    pairs = frontmatter(text)
    keys = [key for key, _value in pairs]
    fields = dict(pairs)
    errors = []
    if misplaced := [key for key in CLAIM_KEYS if claim_lines.count(key) != keys.count(key)]:
        errors.append(
            f"{' and '.join(misplaced)} outside the line-1 frontmatter or not a plain top-level key"
        )
    if duplicated := sorted({key for key in (*CLAIM_KEYS, "claimable") if keys.count(key) > 1}):
        errors.append(f"more than one {' and '.join(duplicated)} line (one claim per todo)")
    if not todo.startswith("pending/") or fields.get("claimable", "").lower() != "true":
        errors.append("a claim outside pending/ or without claimable: true")
    worker = fields.get("claimed_by", "")
    if not _SESSION_NAME.fullmatch(worker):
        errors.append(f"claimed_by {worker!r} is not a session name")
    at = _utc_time(fields.get("claimed_at", ""))
    if at is None:
        errors.append("claimed_at is not a UTC ISO time")
    elif at > now + CLOCK_SKEW:
        errors.append("claimed_at is in the future")
    return Claim(todo, fields, at, tuple(errors))


def objective_ids(objectives_text: str) -> list[str]:
    """The objective ids of OBJECTIVES.md's table, in order (a repeated id appears twice)."""
    return _OBJECTIVE_ROW.findall(objectives_text)


def objective_errors(name: str, text: str, ids: set[str]) -> tuple[str, ...]:
    """Every rule the `objective:` field of one todo file (its basename, e.g. 700-x.md) breaks:
    at most one line, its value one of `ids`, and present on every todo numbered above
    OBJECTIVE_REQUIRED_AFTER. Optional on older todos, but checked wherever it is set."""
    values = [value for key, value in frontmatter(text) if key == "objective"]
    number = TODO_NUMBER.match(name)
    if not values:
        if number and int(number[1]) > OBJECTIVE_REQUIRED_AFTER:
            return (
                "no objective: line in the line-1 frontmatter "
                f"(todos after {OBJECTIVE_REQUIRED_AFTER} name one)",
            )
        return ()
    errors = [f"objective {v!r} is not an id in OBJECTIVES.md" for v in values if v not in ids]
    if len(values) > 1:
        errors.append("more than one objective line (a todo serves one objective)")
    return tuple(errors)


def claims(todos_dir: Path, now: datetime) -> list[Claim]:
    found = []
    for path in sorted(todos_dir.glob("*/*.md")):
        claim = parse_claim(
            path.relative_to(todos_dir).as_posix(), path.read_text(encoding="utf-8"), now
        )
        if claim is not None:
            found.append(claim)
    return found


def is_stale(claim: Claim, now: datetime) -> bool:
    return claim.claimed_at is not None and now - claim.claimed_at > timedelta(days=STALE_DAYS)


# A short sha: 7 to 40 hex digits with at least one letter and one digit, not inside a word or path.
_SHA = re.compile(r"(?<![\w/.-])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![\w/-])")
# a sentence calling its work open, and one calling it landed (cited as landed, so not flagged)
_OPEN_WORDS = re.compile(r"\b(?:ready|unpushed|not pushed|on (?:a |the |its )?branch|wip)\b", re.I)
_LANDED_WORDS = re.compile(
    r"\b(?:landed|after landing|merged|reached main|already on main|on main as)\b", re.I
)
# a sha cited as the base a branch sits on ("on origin/main 00b49fc9f"), not as the branch's work
_BASE_BEFORE = re.compile(r"\b(?:origin/)?main\s*$")
_SENTENCE = re.compile(r"(?<=[.;])\s+|\|")


@dataclass(frozen=True)
class Citation:
    where: str  # "<file under the todos dir>:<line>"
    sha: str
    sentence: str


def open_citations(name: str, text: str) -> list[Citation]:
    """Every short sha cited as open work in one file: a sentence (a PRIORITIES cell, or text
    between '.' or ';') with an open word and no landed word, the sha not cited as main's base."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for sentence in _SENTENCE.split(line):
            if not _OPEN_WORDS.search(sentence) or _LANDED_WORDS.search(sentence):
                continue
            for match in _SHA.finditer(sentence):
                if not _BASE_BEFORE.search(sentence[: match.start()]):
                    found.append(Citation(f"{name}:{number}", match[0], sentence.strip()))
    return found


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def main_ref(repo: Path) -> str:
    """origin/main when the clone has it, else HEAD (CI checks out main itself). Raises when
    neither resolves: without a readable repo every sha would be 'unknown' and nothing checked."""
    for ref in ("origin/main", "HEAD"):
        if _git(repo, "rev-parse", "-q", "--verify", ref).returncode == 0:
            return ref
    raise RuntimeError(f"{repo} is not a git checkout git can read; cannot check landed shas")


def landed_citations(
    todos_dir: Path, repo: Path, ref: str
) -> tuple[list[Citation], list[Citation]]:
    """(landed, unknown): open citations in pending todos and PRIORITIES.md whose commit is an
    ancestor of `ref` and not reverted on it, and those whose sha the clone does not know."""
    files = [*sorted((todos_dir / "pending").glob("*.md")), todos_dir / "PRIORITIES.md"]
    cited = [
        citation
        for path in files
        if path.exists()
        for citation in open_citations(
            path.relative_to(todos_dir).as_posix(), path.read_text(encoding="utf-8")
        )
    ]
    full: dict[str, str | None] = {}
    for sha in {citation.sha for citation in cited}:
        resolved = _git(repo, "rev-parse", "-q", "--verify", f"{sha}^{{commit}}")
        full[sha] = resolved.stdout.strip() if resolved.returncode == 0 else None
    landed_shas = {
        sha
        for sha, commit in full.items()
        if commit
        and _git(repo, "merge-base", "--is-ancestor", commit, ref).returncode == 0
        and not _git(
            repo, "log", "--format=%H", "-1", f"--grep=This reverts commit {commit}", ref
        ).stdout.strip()
    }
    landed = [citation for citation in cited if citation.sha in landed_shas]
    unknown = [citation for citation in cited if full[citation.sha] is None]
    return landed, unknown


def report_landed(todos_dir: Path = TODOS_DIR) -> int:
    repo = todos_dir.parent.parent
    ref = main_ref(repo)
    landed, unknown = landed_citations(todos_dir, repo, ref)
    for citation in unknown:
        print(f"UNKNOWN {citation.where} {citation.sha} (not in this clone)")
    for citation in landed:
        print(f"LANDED {citation.where} {citation.sha} is on {ref} but cited as open:")
        print(f"    {citation.sentence[:160]}")
    print(f"{len(landed)} landed citation(s), {len(unknown)} unknown sha(s), against {ref}")
    return 1 if landed else 0


def main(todos_dir: Path = TODOS_DIR) -> int:
    now = datetime.now(UTC)
    problems = []
    found = claims(todos_dir, now)
    for claim in found:
        worker, at = claim.fields.get("claimed_by"), claim.fields.get("claimed_at")
        age = (
            f"{max(now - claim.claimed_at, timedelta(0)) / timedelta(hours=1):.1f} h"
            if claim.claimed_at
            else "?"
        )
        print(f"{claim.todo}  {worker}  claimed {at}  age {age}")
        problems += [f"{claim.todo}: {error}" for error in claim.errors]
        if is_stale(claim, now):
            problems.append(
                f"{claim.todo}: stale, age {age} > {STALE_DAYS * 24} h, release or renew it"
            )
    print(f"{len(found)} claim(s), {len(problems)} problem(s)")
    for problem in problems:
        print(f"PROBLEM {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(report_landed() if sys.argv[1:] == ["--landed"] else main())
