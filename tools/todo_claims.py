#!/usr/bin/env python3
"""Todo claims (PLANNING-SYSTEM.md, "Claiming a todo"): each claim, its problems, its staleness.
Also the line-1 frontmatter parser the todo tests share, and the `objective:` rule
(PLANNING-SYSTEM.md, "Objectives"): `objective_errors`.

    .venv/bin/python tools/todo_claims.py        # the lead loop runs this
    .venv/bin/python tools/todo_claims.py --landed   # todo text calling landed commits open (705)
    .venv/bin/python tools/todo_claims.py --built 703   # todo already closed or built on a wip branch

Read-only. Prints one line per claimed todo (file, worker, claimed_at, age), then one per problem:
a malformed claim (`parse_claim`, also held for the repo by
tests/unit/test_todo_priorities_link_integrity.py), an aging one (over AGING_HOURS with no landing
or renewal, so a dropped lane surfaces the same day), or a stale one (claimed_at older than
STALE_DAYS; a worker still on it renews by rewriting claimed_at). Exit 0 when there is no problem,
1 otherwise. A claim whose holder is no longer a live session is a problem at once (`orphaned`; the
CLI reads the live names from the session records, as the harness snapshots do), because the
STALE_DAYS wait lets a dead holder block a todo for three days (retro 2026-12-02: 7a's claim on 702
sat 37 h after 7a was gone). Harness names recur across sessions, so a dead holder can read as live
under a namesake; the aging and stale flags still surface it. A session renamed mid-life reads
orphaned until its holder rewrites claimed_by. Staleness is reported here and never tested in the suite, so an abandoned claim
cannot turn an unrelated worker's suite red.

`--landed` (todo 705): pending todos and PRIORITIES rows that cite a commit as open work (a short
sha in a sentence saying ready, unpushed, on a branch or wip) when that commit is already on main
(`landed_citations`). It reads local refs only: main is the merge-base of HEAD and `origin/main`
(HEAD when there is no origin/main), so a tree behind main is judged against its own base. A sha
the clone does not know is listed, not failed; a commit main reverted counts as not landed; a
shallow clone raises. Exit 1 on a landed citation.

`--built [N ...]` (retro 2026-12-01): todos already closed (deleted from pending/ and deferred/ in
git history, or a file in completed/) or built ahead (a
commit on an origin/wip/* branch whose patch is not on origin/main and whose message, subject or
body, names the todo: `todo N`, `todos N, M and K`, `todos N & M`, `wip N`, `N/M ...`; numbers
compare whole), so a lane is never assigned or claimed twice. Default: the claimable or claimed
pending todos. A partial landing (the rest still on a wip branch) is reported too: ask the lead.
Run it after `git fetch --prune`; exit 1 names each branch. Stale wip branches whose work landed
under a changed patch show up here until they are deleted.
Known limits (review 2026-12-01, none can change a gate or a write): a parenthetical with trailing
text "(todo 586, item 2)", a slash list "todo 703/704", the prefixes "wip/703:", "[todo 703]" and
"todo703:" are not matched; "todo 710 filed ..." counts as a build; "100/250 names" reads as a
todo list; any message containing "This reverts commit" is skipped.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

TODOS_DIR = Path(__file__).resolve().parent.parent / ".planning" / "todos"
OBJECTIVES_FILE = TODOS_DIR.parent / "OBJECTIVES.md"
# the highest todo number when the objectives layer landed (2026-11-27): every later todo names one
OBJECTIVE_REQUIRED_AFTER = 687
STALE_DAYS = 3
# a claim this old without a landing or renewal is flagged so the lead pings the holder the same
# day, long before STALE_DAYS (retro 2026-12-05: a compaction dropped a session's 702 claim for
# 11 h and the lane sat idle; the holder renews by rewriting claimed_at, so a long lane says so)
AGING_HOURS = 12
CLOCK_SKEW = timedelta(minutes=5)
CLAIM_KEYS = ("claimed_by", "claimed_at")

_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# a claim-looking line (also indented, bulleted or quoted) in the head of a todo: its line-1
# block, or without one the lines before the first heading or blank line; the body is prose
_CLAIM_LINE = re.compile(rf"^[\s>*-]*[\"']?({'|'.join(CLAIM_KEYS)})[\"']?\s*:", re.M)
_HEAD_END = re.compile(r"^(?:#|\s*$)", re.M)
# a ListAgents name without its [ref]. Names are free-form titles (the harness generates them, and a
# session started by the lead takes its choice), so only the shape is checked; the live check judges identity
_SESSION_NAME = re.compile(r"(?!(?:null|none)$)[A-Za-z0-9][^\[\]]{0,79}", re.I)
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


def is_aging(claim: Claim, now: datetime) -> bool:
    """Past AGING_HOURS but not yet stale: the lead should ask, the holder should renew."""
    return (
        claim.claimed_at is not None
        and not is_stale(claim, now)
        and now - claim.claimed_at > timedelta(hours=AGING_HOURS)
    )


# A short sha: 7 to 40 hex digits with at least one letter and one digit, not inside a word or path.
_SHA = re.compile(r"(?<![\w/.-])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![\w/-])")
# a sentence calling its work open ("wip" as a word, not a wip/ branch name, which any sentence
# about a branch carries), and one calling it landed (cited as landed, so not flagged)
_OPEN_WORDS = re.compile(
    r"\b(?:ready|unpushed|not pushed|on (?:a |the |its )?branch|wip(?!/))\b", re.I
)
_LANDED_WORDS = re.compile(
    r"\b(?:landed|after landing|merged|reached main|(?:already |is )on main|on main as|fixes)\b",
    re.I,
)
# a sha cited as a base or a predecessor ("on origin/main 00b49fc9f", "rebased on (c9024eedc)",
# "off origin/main (81feccd06)", "branched from", "follow-up to"), not as the open work itself
_BASE_BEFORE = re.compile(
    r"\b(?:(?:origin/)?main|rebased on|based on|branched from|off|onto|from|follow-up to)"
    r"(?:\s+(?:origin/)?main)?[\s(`]*$",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\|")
# a line that starts a new block: a heading, a table row, or a list item
_BLOCK_START = re.compile(r"^\s*(?:#|\||[-*+]\s|\d+[.)]\s)")


@dataclass(frozen=True)
class Citation:
    where: str  # "<file under the todos dir>:<line of the sha>"
    sha: str
    sentence: str


def _blocks(text: str) -> list[tuple[str, list[int]]]:
    """Hard-wrapped prose joined into logical blocks (a paragraph to its blank line, a list item,
    a table row), each with the source line of every character, so a sentence wrapped across
    lines is judged whole and a sha is reported on its own line."""
    blocks: list[tuple[list[str], list[int]]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            blocks.append(([], []))
            continue
        if not blocks or not blocks[-1][0] or _BLOCK_START.match(line):
            blocks.append(([], []))
        chars, lines = blocks[-1]
        if chars:
            chars.append(" ")
            lines.append(number)
        chars.append(line)
        lines.extend([number] * len(line))
    return [("".join(chars), lines) for chars, lines in blocks if chars]


def open_citations(name: str, text: str) -> list[Citation]:
    """Every short sha cited as open work in one file: a sentence (a PRIORITIES cell, or text
    between sentence ends of a block) with an open word and no landed word, the sha not cited as a
    base or a predecessor."""
    found = []
    for block, line_of in _blocks(text):
        offset = 0
        for sentence in _SENTENCE.split(block):
            begin = block.index(sentence, offset)
            offset = begin + len(sentence)
            if not _OPEN_WORDS.search(sentence) or _LANDED_WORDS.search(sentence):
                continue
            for match in _SHA.finditer(sentence):
                if not _BASE_BEFORE.search(sentence[: match.start()]):
                    where = f"{name}:{line_of[begin + match.start()]}"
                    found.append(Citation(where, match[0], sentence.strip()))
    return found


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def main_ref(repo: Path) -> str:
    """The main this tree is built on: merge-base(HEAD, origin/main), so a tree behind origin/main
    is judged against its own base and never goes red for text a later commit fixed; HEAD when
    the clone has no origin/main. Raises on a shallow clone or a directory git cannot read:
    either would make every sha 'unknown' and check nothing."""
    if _git(repo, "rev-parse", "-q", "--verify", "HEAD").returncode:
        raise RuntimeError(f"{repo} is not a git checkout git can read; cannot check landed shas")
    if _git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        raise RuntimeError(f"{repo} is a shallow clone; landed shas need the full history")
    base = _git(repo, "merge-base", "HEAD", "origin/main")
    return base.stdout.strip() if base.returncode == 0 else "HEAD"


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


# the todos a commit names in its SUBJECT, as work and not as a mention: the subject opens with
# "todo N", "todos N, M and K" ("&", ", and"), "wip N" or a list "N/M" of todo numbers, or carries a
# "(todo N)" parenthetical. A free-text mention ("follow-up filed as todo 715") and a body line do
# not count; a date or a ratio is not a list (todo numbers are 3 or 4 digits, not 20xx).
_LIST_SEP = r"(?:\s*,\s*and\s+|\s*,\s*|\s+and\s+|\s*&\s*)"
_TODO_LIST = rf"todos?\s+(\d+(?:{_LIST_SEP}\d+)*)(?!\d)"
_TODO_REF = re.compile(
    rf"^{_TODO_LIST}|^wip\s+(\d+)(?!\d)|^(?!20\d\d/)(\d{{3,4}}(?:/\d{{3,4}})+)(?![\d/])|\({_TODO_LIST}\)",
    re.I,
)


def todo_numbers(message: str) -> set[int]:
    """Every todo number the subject of a commit message names as work (see _TODO_REF); a revert
    names none."""
    subject = message.strip().split("\n", 1)[0]
    if "This reverts commit" in message:
        return set()
    return {
        int(number)
        for match in _TODO_REF.finditer(subject)
        for number in re.findall(r"\d+", " ".join(group for group in match.groups() if group))
    }


@dataclass
class Built:
    number: int
    source: str  # "completed/<file>", "deleted/<file>" or "origin/wip/<branch>"
    detail: str  # a count of commits, or the file name
    lines: tuple[tuple[str, str], ...] = ()  # (short sha, subject) of every matching commit


def built_elsewhere(todos_dir: Path, repo: Path, numbers: list[int]) -> list[Built]:
    """Todos in `numbers` that are already closed (deleted, or a file in completed/) or built ahead (a commit
    on an origin/wip/* branch whose patch is not on origin/main, whose message names the todo): a lane
    for one of them is a redo (retro 2026-12-01: 668 assigned after its closure, 703 after its
    build). Reads local refs only, so fetch first."""
    wanted = set(numbers)
    found = [
        Built(int(match[1]), f"completed/{path.name}", path.name)
        for path in sorted((todos_dir / "completed").glob("*.md"))
        if (match := TODO_NUMBER.match(path.name)) and int(match[1]) in wanted
    ]
    if _git(repo, "rev-parse", "-q", "--verify", "origin/main").returncode:
        raise RuntimeError(f"{repo} has no origin/main; cannot tell built-ahead work from landed")
    counts: dict[tuple[int, str], list[tuple[str, str]]] = {}
    listing = _git(repo, "for-each-ref", "--format=%(refname)", "refs/remotes/origin/wip")
    if listing.returncode:
        raise RuntimeError(f"cannot list origin/wip/*: {listing.stderr.strip()}")
    for ref in listing.stdout.split():
        name = ref.removeprefix("refs/remotes/")
        # --cherry-pick drops a commit whose patch is already on origin/main (a rebased or reworded
        # landing), so only work main does not hold is left
        log = _git(
            repo,
            "log",
            "--cherry-pick",
            "--right-only",
            "--format=%h%x1f%B%x1e",
            f"origin/main...{ref}",
        )
        if log.returncode:
            raise RuntimeError(f"cannot read {name}: {log.stderr.strip()}")
        for entry in log.stdout.split("\x1e"):
            sha, _, message = entry.strip().partition("\x1f")
            for number in todo_numbers(message) & wanted:
                subject = message.strip().split("\n", 1)[0]
                counts.setdefault((number, name), []).append((sha, subject))
    found += [
        Built(number, name, f"{len(lines)} commit(s)", tuple(lines))
        for (number, name), lines in counts.items()
    ]
    # after the wip reads, so an unreadable wip ref is reported under its own name
    closed = {built.number for built in found if built.source.startswith("completed/")}
    found += _deleted(todos_dir, repo, wanted - closed)
    return sorted(found, key=lambda built: (built.number, built.source))


def _deleted(todos_dir: Path, repo: Path, numbers: set[int]) -> list[Built]:
    """Todos in `numbers` with no file left in any folder that history (HEAD or origin/main) shows
    deleted: the closure of PLANNING-SYSTEM.md's "Removal rule". A number never filed is absent."""
    present = {
        int(match[1])
        for path in todos_dir.glob("*/*.md")
        if (match := TODO_NUMBER.match(path.name))
    }
    log = _git(
        repo,
        "log",
        "HEAD",
        "origin/main",
        "--no-renames",
        "--diff-filter=D",
        "--format=",
        "--name-only",
        "--",
        todos_dir.relative_to(repo).as_posix(),
    )
    if log.returncode:
        raise RuntimeError(f"cannot read todo deletions: {log.stderr.strip()}")
    deleted: dict[int, str] = {}
    for line in log.stdout.split():
        name = line.rsplit("/", 1)[-1]
        if (match := TODO_NUMBER.match(name)) and int(match[1]) in numbers - present:
            deleted.setdefault(int(match[1]), name)
    return [Built(number, f"deleted/{name}", name) for number, name in deleted.items()]


def _candidate_numbers(todos_dir: Path) -> list[int]:
    """Pending todos a worker could take: claimable or already claimed."""
    numbers = []
    for path in sorted((todos_dir / "pending").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        match = TODO_NUMBER.match(path.name)
        if match and re.search(r"^(?:claimable:\s*true|claimed_by:)", text, re.M):
            numbers.append(int(match[1]))
    return numbers


def report_built(todos_dir: Path = TODOS_DIR, numbers: list[int] | None = None) -> int:
    """`--built [N ...]`: exit 1 when a todo is closed or built ahead (default: the claimable or
    claimed pending todos), every matching commit printed so the lead can rule fast; exit 2 when
    git cannot answer (no origin/main, an unreadable wip ref). A holder building its own todo sees
    its own wip branch here; the check is for a lane about to be assigned or claimed."""
    return built_exit_code(todos_dir, numbers)


def built_exit_code(todos_dir: Path, numbers: list[int] | None = None) -> int:
    repo = todos_dir.parent.parent
    try:
        found = built_elsewhere(
            todos_dir, repo, numbers if numbers is not None else _candidate_numbers(todos_dir)
        )
    except RuntimeError as error:
        print(f"ERROR cannot check for built work: {error}")
        return 2
    for built in found:
        print(f"BUILT {built.number} {built.source}: {built.detail}")
        for sha, subject in built.lines:
            print(f"    {sha} {subject}")
    print(f"{len(found)} todo(s) closed or built ahead")
    return 1 if found else 0


def is_orphaned(claim: Claim, live: Collection[str]) -> bool:
    """The holder of a well-formed claim is not among the live session names."""
    worker = claim.fields.get("claimed_by")
    return bool(worker) and not claim.errors and worker not in live


def live_session_names() -> set[str] | None:
    """Names of every session whose process is still running, whatever its cwd (a holder may work
    outside this repo's worktrees, or in one the lead has since removed). None when the session
    records cannot answer (none found, or any unreadable), so the orphan check is skipped rather
    than calling every claim orphaned."""
    root = str(TODOS_DIR.parent.parent)
    if root not in sys.path:  # run as a script, only tools/ is on the path
        sys.path.insert(0, root)
    # lazy: harness_signals imports this module (as tools.todo_claims, a second copy under a script run)
    from tools import harness_signals

    live: set[str] = set()
    unreadable = 0
    for path in sorted(harness_signals.SESSIONS_DIR.glob("*.json")):
        try:
            session = harness_signals._session(
                json.loads(path.read_text()), harness_signals._proc_start
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            unreadable += 1
            continue
        if session["alive"]:
            live.add(session["name"])
    return live if live and not unreadable else None


def main(todos_dir: Path = TODOS_DIR, live: Collection[str] | None = None) -> int:
    """`live` is the set of live session names; None skips the orphan check (tests, offline use)."""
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
        if live is not None and is_orphaned(claim, live):
            problems.append(f"{claim.todo}: orphaned, {worker} is not a live session, release it")
        if is_stale(claim, now):
            problems.append(
                f"{claim.todo}: stale, age {age} > {STALE_DAYS * 24} h, release or renew it"
            )
        elif is_aging(claim, now):
            problems.append(
                f"{claim.todo}: aging, {age} with no landing or renewal; renew claimed_at if still on it"
            )
    print(f"{len(found)} claim(s), {len(problems)} problem(s)")
    for problem in problems:
        print(f"PROBLEM {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv[:1] == ["--built"]:
        sys.exit(report_built(numbers=[int(n) for n in argv[1:]] or None))
    sys.exit(report_landed() if argv == ["--landed"] else main(live=live_session_names()))
