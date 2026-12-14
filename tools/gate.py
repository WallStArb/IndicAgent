#!/usr/bin/env python3
"""The done-coding gate (CLAUDE.md, Done-Coding SOP): one command that decides what a change needs,
runs it in order, stops at the first failure, and records the result.

    .venv/bin/python tools/gate.py                  # classify the change, run what it needs
    .venv/bin/python tools/gate.py --dry-run        # print the plan only
    .venv/bin/python tools/gate.py --compare-all    # also the E17 parity gate (hours; locked)
    .venv/bin/python tools/gate.py --integration tests/integration/test_research_ledger.py

Run it from the worktree that holds the change (a detached scratch worktree off origin/main when
the shared checkout has other sessions' work in it; see docs/reference/gotchas.md). It compares
the working tree with the merge base against --base (default origin/main), so staged, unstaged,
untracked and already-committed-but-unpushed files all count.

What it decides, from the changed paths:
- migration numbers: a migration whose number another file already holds on origin/main, or that
  two changed files share, stops the gate before anything slow runs;
- `tools/lint_env_check.sh` first when any .py file changed (CI's lint env: vulture, mypy baseline);
- the full unit suite (`pytest tests/unit -n auto`) for any change that is not text only;
- the determinism replay (todo 746; replaces `repro_frozen`, whose artifacts the owner voided) when
  src/intelligence/research/, src/intelligence/statistics/, the determinism scripts or
  research/captures/ changed: every capture manifest committed on the merge base is replayed by the
  merge base's own comparator (scripts/research/determinism/replay.py, run from a detached
  worktree of the merge base on the changed tree) and must report bit-identical; with no committed
  capture the step fails loudly (the replacement is unsatisfied). A committed capture may not be
  modified or deleted (captures are append-only). A change to panel.py, snapshot.py or
  feature_inputs.py also needs `--arm1-report PATH`: an ic_sweep_recheck --replay-head report with
  ok true whose worktree is at this HEAD;
- line coverage (todo 779) before anything slow, on the same trigger paths under
  src/intelligence/research/ and src/intelligence/statistics/: a replay says nothing about a line
  no workload runs, so every line the change edits or deletes must have run in some committed
  capture's manifest (merge base), mapped from that capture's commit to the merge base's line
  numbers; a line changed since the capture counts as never run. A function the change adds, and
  any edit of a file no capture ran, fail too. `--waive path:12,20-22` discloses a gap (merge base
  line numbers; a new function is waived by the old line it is inserted after, a file no capture
  ran by 0).
  Not shown: that a line the change adds or rewrites runs after the change;
- the schema sync against the production catalog (`--live-catalog`, read only) when anything under
  production/migrations/ changed, the change that can make the committed migrations drift from the
  live schema. It compares both directions, so it passes only once the migration is applied live:
  run the gate after the `psql -f`. The integration session fixture runs on the disposable test
  cluster (`indicagent-testdb`, port 5442, todo 656), so start it first
  (docs/operations/operations-infrastructure.md); the production cluster is read for its catalog only;
- `--compare-all` and `--integration` only when asked.

`repro_frozen` and `compare-all` run under one cross-session lock (logs/gate/parity.lock in the
main checkout), so two sessions never replay the frozen verdicts at once; a waiter prints who holds
it. Ruff, black and the glossary check are the pre-commit hook's job; `tools/lint_env_check.sh`
(CI's lint env: ruff, black, vulture, the mypy baseline, duplicate tests, glossary) is not, so the
gate runs it first for any .py change (or a lint config file), because CI's lint job skips the unit
job when it is red. It scans the whole tree, so run the gate in a detached worktree: in the shared
checkout a peer's dirty .py file turns it red (the gate warns by name). Exit code 2 from that step
means the lint env is unavailable (uv, network): the gate fails with that reason and checks
nothing. Every run writes logs/gate/<stamp>_<head>/ with one log per step and result.json.

Exit 0: every step passed. Exit 1: a step failed, the lint env was unavailable, or the plan is unsafe. Exit 2: bad usage.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import dataclasses
import json
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.research.determinism import linecov  # noqa: E402
from src.core.file_lock import exclusive_file_lock  # noqa: E402

# Paths whose edits can move a recorded research verdict (CLAUDE.md, "Determinism proof").
REPRO_PREFIXES = (
    "src/intelligence/research/",
    "src/intelligence/statistics/",
    "scripts/research/determinism/",
    "research/captures/",
)
CAPTURE_DIR = "research/captures/"
# The paths whose changed lines a capture must have executed (todo 779).
COVERED_PREFIXES = ("src/intelligence/research/", "src/intelligence/statistics/")
REPLAY_TOOL = "scripts/research/determinism/replay.py"
# Paths the sweep-record replay (Arm 1) is the proof for: the price path of a counted sweep.
ARM1_PATHS = (
    "src/intelligence/research/panel.py",
    "src/intelligence/research/snapshot.py",
    "src/intelligence/research/feature_inputs.py",
)
# The Arm 1 source and sample (todo 746 ruling 2026-12-13; 3 fetch blocks, lead 2026-12-10): the
# 1d increment record of run 8432096a. Gate constants: changed only with a dated amendment there.
ARM1_TF = "1d"
ARM1_SOURCE_COMMIT = "20ecbf6e6c7c94322a4acc12c0074edceaacaaa7"
ARM1_BLOCKS = 3
ARM1_CELLS = 272
# non-Python files CI's lint job reads (docs and .sql changes are not: glossary and migration checks
# run on their own)
LINT_CONFIG_FILES = frozenset(
    {"tools/glossary_baseline.json", ".mypy-baseline.txt", "pyproject.toml"}
)
LINT_ENV_UNAVAILABLE = 2  # lint_env_check.sh: uv, the network or the lint venv is missing
MIGRATION_DIR = "production/migrations/"
SCHEMA_SYNC_TEST = "tests/integration/test_migration_schema_sync.py"
_MIGRATION_NUMBER = re.compile(r"^(\d+)_.+\.sql$")
LOCK_POLL_SECONDS = 15
LOCK_TIMEOUT_SECONDS = 8 * 3600


@dataclasses.dataclass(frozen=True)
class Plan:
    needs_repro: bool
    migrations: tuple[str, ...]
    needs_live_catalog: bool = False
    needs_lint_env: bool = False
    needs_arm1: bool = False


@dataclasses.dataclass(frozen=True)
class Step:
    name: str
    argv: tuple[str, ...]
    locked: bool = False
    expect: str | None = None  # text the output must contain (guards against a silent skip)
    unavailable: int | None = None  # an exit code meaning nothing was checked (not a code failure)


def classify(changed: Sequence[str]) -> Plan:
    return Plan(
        needs_repro=any(p.startswith(REPRO_PREFIXES) for p in changed),
        needs_arm1=any(p in ARM1_PATHS for p in changed),
        migrations=tuple(
            sorted(
                p
                for p in changed
                if p.startswith(MIGRATION_DIR) and p.endswith(".sql") and p.count("/") == 2
            )
        ),
        needs_live_catalog=any(p.startswith(MIGRATION_DIR) for p in changed),
        needs_lint_env=any(p.endswith(".py") or p in LINT_CONFIG_FILES for p in changed),
    )


def migration_clashes(changed: Sequence[str], base_names: Sequence[str]) -> list[str]:
    """Why a changed migration's number is unsafe: held by a different file on the base, or shared
    with another changed migration. `base_names` are file names under production/migrations/."""
    held: dict[int, set[str]] = {}
    for name in base_names:
        match = _MIGRATION_NUMBER.match(name)
        if match:
            held.setdefault(int(match.group(1)), set()).add(name)
    problems, seen = [], {}
    for path in changed:
        name = Path(path).name
        match = _MIGRATION_NUMBER.match(name)
        if not match:
            problems.append(f"{path}: not named <number>_<name>.sql")
            continue
        number = int(match.group(1))
        if held.get(number, set()) - {name}:
            problems.append(
                f"{path}: number {number} is held on the base by {sorted(held[number] - {name})}"
            )
        if number in seen and seen[number] != name:
            problems.append(f"{path}: shares number {number} with {seen[number]}")
        seen[number] = name
    return problems


def capture_problems(name_status: Sequence[str]) -> list[str]:
    """Captures are append-only: a `git diff --name-status` line that modifies, deletes or renames
    a file under research/captures/ is a problem; an added file is not."""
    problems = []
    for line in name_status:
        status, _, rest = line.partition("\t")
        paths = rest.split("\t")
        if any(p.startswith(CAPTURE_DIR) for p in paths) and not status.startswith("A"):
            problems.append(f"{line.replace(chr(9), ' ')}: a committed capture is append-only")
    return problems


def manifests_on(tree_listing: Sequence[str]) -> list[str]:
    """The capture manifests among `git ls-tree -r --name-only` paths."""
    return sorted(
        p for p in tree_listing if p.startswith(CAPTURE_DIR) and p.endswith("/manifest.json")
    )


def arm1_report_problem(report: dict | None, head: str) -> str | None:
    """Why an Arm 1 report does not satisfy the gate, or None: it must be an ic_sweep_recheck
    --replay-head report with ok true, taken in a worktree at exactly this HEAD, over the ruled
    source record (1d), the ruled number of fetch blocks and every cell that record stores, with
    the record's features digest recomputed equal (--features-digest): a rank IC does not move
    under a rank-preserving change of a feature, so equal cells alone do not show equal inputs."""
    if not report:
        return "no Arm 1 report (ic_sweep_recheck --replay-head) was given"
    if report.get("ok") is not True:
        return "the Arm 1 report is not ok"
    if report.get("replay_head") is not True:
        return "the Arm 1 report was not taken with --replay-head"
    if report.get("worktree_head") != head:
        return f"the Arm 1 report is for {report.get('worktree_head')}, not HEAD {head}"
    identity = report.get("identity") or {}
    for label, got, want in (
        ("tf", identity.get("tf"), ARM1_TF),
        ("source commit", identity.get("code_commit"), ARM1_SOURCE_COMMIT),
        ("sampled fetch blocks", len((report.get("sample") or {}).get("blocks", ())), ARM1_BLOCKS),
        ("stored cells", report.get("recorded_cells"), ARM1_CELLS),
        ("stored cells compared", report.get("recorded_cells_compared"), ARM1_CELLS),
    ):
        if got != want:
            return f"the Arm 1 report's {label} is {got}, the ruled proof needs {want}"
    digest = report.get("features_digest") or {}
    if not digest.get("recorded") or digest.get("recorded") != digest.get("recomputed"):
        return (
            "the Arm 1 report's features digest is not recorded == recomputed (--features-digest)"
        )
    return None


def translate_lines(lines: set[int], hunks: Sequence[linecov.Hunk]) -> set[int]:
    """Old-side line numbers as new-side numbers. A line a hunk changed or deleted is dropped,
    and a line a hunk added is never in the result: no record says either of them ran."""
    moved, offset, pending = set(), 0, sorted(lines)
    i = 0
    for start, count, _, added in hunks:
        first = start if count else start + 1
        while i < len(pending) and pending[i] < first:
            moved.add(pending[i] + offset)
            i += 1
        while i < len(pending) and pending[i] < first + count:
            i += 1
        offset += added - count
    moved.update(n + offset for n in pending[i:])
    return moved


def _functions(tree: ast.AST, prefix: str = "") -> list[tuple[str, int, int]]:
    """(qualified name, def line, last line) of every function, outer ones first."""
    found = []
    for node in ast.iter_child_nodes(tree):
        name = prefix
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            name = f"{prefix}{node.name}."
            if not isinstance(node, ast.ClassDef):
                found.append((name[:-1], node.lineno, node.end_lineno or node.lineno))
        found += _functions(node, name)
    return found


def file_coverage_problems(
    path: str,
    old: str,
    new: str,
    hunks: Sequence[linecov.Hunk],
    ran: set[int],
    waive: set[int],
) -> list[str]:
    """Why the change `old` -> `new` of one file is not covered: `ran` and `waive` are in `old`'s
    line numbers. An empty `old` is a new file, an empty `new` a deleted one."""
    old_tree, new_tree = ast.parse(old), ast.parse(new)
    used: set[int] = set()
    problems: list[str] = []
    if ast.dump(old_tree) == ast.dump(new_tree):
        pass  # comments and formatting only
    elif not ran:  # a new file, or one no capture ran: one waiver, line 0, for the whole file
        used = waive & {0}
        if not used:
            problems.append(f"{path}: no capture ran this file (waive line 0)")
    else:
        problems, used = linecov.uncovered_hunks(path, old, list(hunks), ran, waive)
        known = {name for name, _, _ in _functions(old_tree)}
        reported_to = 0
        for name, line, end in _functions(new_tree):
            anchors = [a for a, _, c, d in hunks if c <= line < c + d]
            if name in known or line <= reported_to or not anchors:
                continue
            reported_to = end
            if anchors[0] in waive:
                used.add(anchors[0])
            else:
                problems.append(
                    f"{path}: new function {name} (after old line {anchors[0]}) ran in no capture"
                )
    return problems + linecov.stray_waivers(path, waive, used)


def coverage_problems(
    cwd: Path,
    merge_base: str,
    manifests: Sequence[str],
    waived: dict[str, list[list[int]]],
) -> list[str]:
    """Changed lines under COVERED_PREFIXES that no capture on the merge base executed (todo 779).
    Needs git only; runs no workload."""
    diffed = _git(cwd, "diff", "--name-only", "--no-renames", merge_base, "--", *COVERED_PREFIXES)
    untracked = _git(cwd, "ls-files", "--others", "--exclude-standard", "--", *COVERED_PREFIXES)
    paths = sorted({p for p in (diffed + untracked).splitlines() if p.endswith(".py")})
    problems = [
        f"{p}: waived, but the change does not edit this file" for p in waived if p not in paths
    ]
    if not paths:
        return problems
    records = [json.loads(_git(cwd, "show", f"{merge_base}:{m}")) for m in manifests]
    for manifest, record in zip(manifests, records, strict=True):
        commit = record.get("commit")
        known = (
            commit
            and not subprocess.run(
                ["git", "-C", str(cwd), "cat-file", "-e", f"{commit}^{{commit}}"],
                capture_output=True,
                check=False,
            ).returncode
        )
        if not known or not record.get("lines"):
            return [f"{manifest}: no executed lines, or its commit {commit} is not in this clone"]
    at_base = set(_git(cwd, "ls-tree", "-r", "--name-only", merge_base, "--", *paths).splitlines())
    for path in paths:
        old = _git(cwd, "show", f"{merge_base}:{path}") if path in at_base else ""
        new = (cwd / path).read_text() if (cwd / path).exists() else ""
        ran: set[int] = set()
        for record in records if old else ():
            ran |= translate_lines(
                linecov.from_ranges(record["lines"].get(path, [])),
                linecov.diff_hunks(cwd, path, record["commit"], merge_base),
            )
        hunks = linecov.diff_hunks(cwd, path, merge_base) if path in at_base else []
        if not old:
            hunks = [(0, 0, 1, len(new.splitlines()))]
        waive = linecov.from_ranges(waived.get(path, []))
        problems += file_coverage_problems(path, old, new, hunks, ran, waive)
    return problems


def build_steps(
    plan: Plan,
    python: str,
    *,
    repro_dir: str,
    logs: str,
    compare_all: bool,
    integration: Sequence[str],
    manifests: Sequence[str] = (),
    base_tree: str | None = None,
    code_tree: str = ".",
) -> list[Step]:
    steps = (
        [Step("lint_env", ("bash", "tools/lint_env_check.sh"), unavailable=LINT_ENV_UNAVAILABLE)]
        if plan.needs_lint_env
        else []
    )
    steps += [
        Step(
            "unit",
            (python, "-m", "pytest", "tests/unit/", "-n", "auto", "-q", "-p", "no:cacheprovider"),
        )
    ]
    if plan.needs_repro:
        if not manifests or base_tree is None:
            steps.append(
                Step(
                    "determinism_replay",
                    (
                        python,
                        "-c",
                        "import sys; print('no committed capture in research/captures/: the "
                        "determinism proof replacement (todo 746) is unsatisfied'); sys.exit(1)",
                    ),
                )
            )
        for manifest in manifests if base_tree is not None else ():
            # the comparator is the merge base's, on PYTHONPATH, so nothing it imports is the
            # changed tree's (an edit to it cannot grade itself); replay.py runs the code under
            # test (--code-tree) in a child process whose PYTHONPATH is that tree
            steps.append(
                Step(
                    f"determinism_replay:{manifest.split('/')[-2]}",
                    (
                        "env",
                        f"PYTHONPATH={base_tree}",
                        python,
                        f"{base_tree}/{REPLAY_TOOL}",
                        "--code-tree",
                        code_tree,
                        "--manifest",
                        f"{base_tree}/{manifest}",
                        "--scratch",
                        f"{repro_dir}/{manifest.split('/')[-2]}",
                    ),
                    locked=True,
                    expect="bit-identical",
                )
            )
    if compare_all:
        steps.append(
            Step(
                "compare_all",
                (python, "scripts/research/backfill_attempt_series.py", "--compare-all"),
                locked=True,
            )
        )
    if plan.needs_live_catalog:
        steps.append(
            Step(
                "live_catalog",
                (
                    python,
                    "-m",
                    "pytest",
                    "-p",
                    "no:cacheprovider",
                    "--live-catalog",
                    SCHEMA_SYNC_TEST,
                    "-m",
                    "integration",
                ),
                expect="1 passed",  # a skip is no check; no -q here: pytest.ini addopts has it and -qq drops the summary
            )
        )
    if integration:
        steps.append(
            Step(
                "integration",
                (python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *integration),
            )
        )
    return steps


def parity_lock(
    path: Path, who: str, *, timeout: float, poll: float = LOCK_POLL_SECONDS
) -> contextlib.AbstractContextManager[None]:
    """The cross-session lock around the frozen-verdict replays (see src/core/file_lock.py)."""
    return exclusive_file_lock(path, who, timeout=timeout, poll=poll, label="parity lock")


def run_step(step: Step, cwd: Path, log: Path) -> dict:
    started = time.monotonic()
    with log.open("w") as out:
        proc = subprocess.run(step.argv, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, check=False)
    text = log.read_text(errors="replace")
    ok = proc.returncode == 0 and (step.expect is None or step.expect in text)
    unavailable = step.unavailable is not None and proc.returncode == step.unavailable
    return {
        **({"unavailable": True} if unavailable else {}),
        "step": step.name,
        "ok": ok,
        "returncode": proc.returncode,
        "seconds": round(time.monotonic() - started, 1),
        "log": str(log),
        **({} if step.expect is None or step.expect in text else {"missing": step.expect}),
    }


def run_steps(
    steps: Sequence[Step],
    cwd: Path,
    logdir: Path,
    lock_path: Path,
    *,
    lock_timeout: float = LOCK_TIMEOUT_SECONDS,
) -> list[dict]:
    """Run in order; stop at the first failure. A locked step waits for the parity lock."""
    logdir.mkdir(parents=True, exist_ok=True)
    results = []
    for step in steps:
        print(f"[gate] {step.name} ...", flush=True)
        log = logdir / f"{step.name}.log"
        if step.locked:
            with parity_lock(lock_path, f"{step.name} in {cwd}", timeout=lock_timeout):
                result = run_step(step, cwd, log)
        else:
            result = run_step(step, cwd, log)
        results.append(result)
        verdict = (
            "ok"
            if result["ok"]
            else "UNAVAILABLE, NOTHING CHECKED" if result.get("unavailable") else "FAILED"
        )
        print(f"[gate] {step.name}: {verdict} ({result['seconds']}s) {log}", flush=True)
        if not result["ok"]:
            break
    return results


def failure_reason(results: Sequence[dict]) -> str:
    """Why the gate stopped, for the last line: an unavailable lint env is not a code failure."""
    for result in results:
        if result.get("unavailable"):
            return (
                f"lint env unavailable ({result['step']} exited {result['returncode']}: uv, the "
                f"network or the lint venv is missing; nothing was checked, see {result['log']})"
            )
        if not result["ok"]:
            return f"{result['step']} failed ({result['log']})"
    return ""


def shared_checkout_warning(cwd: Path, root: Path) -> str:
    """ruff, black and vulture in the lint env scan every file in the tree, so in the shared checkout
    a peer's dirty or untracked .py file turns the lint step red. Names them; empty in a worktree.
    """
    if cwd.resolve() != root.resolve():
        return ""
    status = _git(cwd, "status", "--porcelain", "--untracked-files=all").splitlines()
    names = sorted(line[3:] for line in status if line[3:].endswith(".py"))
    if not names:
        return ""
    return (
        "this is the shared checkout and these .py files are dirty or untracked (the lint step scans "
        "them, a peer's work in progress can turn it red; run the gate in a detached worktree): "
        + ", ".join(names)
    )


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout


def changed_paths(cwd: Path, base: str) -> tuple[list[str], str]:
    """(paths changed against the merge base, including untracked files; the base commit)."""
    merge_base = _git(cwd, "merge-base", base, "HEAD").strip()
    tracked = _git(cwd, "diff", "--name-only", merge_base).split("\n")
    untracked = _git(cwd, "ls-files", "--others", "--exclude-standard").split("\n")
    return sorted({p for p in (*tracked, *untracked) if p}), merge_base


def main_checkout(cwd: Path) -> Path:
    """The primary checkout (the one holding .git), where shared logs live."""
    common = Path(_git(cwd, "rev-parse", "--git-common-dir").strip())
    return (common if common.is_absolute() else cwd / common).resolve().parent


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--dry-run", action="store_true", help="print the plan and run nothing")
    parser.add_argument("--compare-all", action="store_true", help="add the E17 parity gate")
    parser.add_argument(
        "--integration", nargs="+", default=[], metavar="TEST", help="add these integration tests"
    )
    parser.add_argument(
        "--arm1-report",
        type=Path,
        default=None,
        help="ic_sweep_recheck --replay-head report (ok true, at this HEAD), required when "
        "panel.py, snapshot.py or feature_inputs.py changed",
    )
    parser.add_argument(
        "--waive",
        default="",
        help="disclosed coverage gaps, path:12,20-22;path2:0 in merge base line numbers",
    )
    args = parser.parse_args(argv)
    waived = linecov.parse_waivers(args.waive)

    cwd = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    subprocess.run(["git", "-C", str(cwd), "fetch", "-q", "origin"], check=False)
    changed, merge_base = changed_paths(cwd, args.base)
    if not changed:
        print("[gate] nothing changed against", args.base)
        return 1
    plan = classify(changed)
    clashes = migration_clashes(
        plan.migrations,
        [
            Path(p).name
            for p in _git(cwd, "ls-tree", "--name-only", args.base, MIGRATION_DIR).split("\n")
            if p
        ],
    )
    for problem in clashes:
        print(f"[gate] migration: {problem}")
    if clashes:
        return 1

    problems = capture_problems(
        _git(cwd, "diff", "--name-status", merge_base, "--", CAPTURE_DIR).splitlines()
    )
    if plan.needs_arm1:
        report = json.loads(args.arm1_report.read_text()) if args.arm1_report else None
        reason = arm1_report_problem(report, _git(cwd, "rev-parse", "HEAD").strip())
        dirty = _git(
            cwd, "status", "--porcelain", "--untracked-files=all", "--", *ARM1_PATHS
        ).strip()
        if dirty:
            problems.append(
                f"the Arm 1 paths have uncommitted changes, so no report is for them: {dirty}"
            )
        if reason and not args.dry_run:
            problems.append(reason)
        elif reason:
            print(f"[gate] note (dry run): {reason}")
    manifests = manifests_on(
        _git(cwd, "ls-tree", "-r", "--name-only", merge_base, "--", CAPTURE_DIR).splitlines()
    )
    # with no committed capture the replay step fails on its own
    uncovered = coverage_problems(cwd, merge_base, manifests, waived) if manifests else []
    if args.dry_run:
        for problem in uncovered:
            print(f"[gate] note (dry run): coverage: {problem}")
    else:
        problems += [f"coverage: {p}" for p in uncovered]
    if waived:
        print(f"[gate] coverage gaps disclosed by --waive, not proven: {args.waive}")
    for problem in problems:
        print(f"[gate] determinism: {problem}")
    if problems:
        return 1

    root = main_checkout(cwd)
    if plan.needs_lint_env and (warning := shared_checkout_warning(cwd, root)):
        print(f"[gate] WARNING: {warning}")
    logs = root / "logs"
    head = _git(cwd, "rev-parse", "--short", "HEAD").strip()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logdir = logs / "gate" / f"{stamp}_{head}"
    with tempfile.TemporaryDirectory(prefix="gate_repro_") as repro_dir:
        base_tree = None
        if plan.needs_repro and manifests:
            base_tree = f"{repro_dir}/base"
            if not args.dry_run:
                _git(cwd, "worktree", "add", "--detach", base_tree, merge_base)
        steps = build_steps(
            plan,
            sys.executable,
            repro_dir=repro_dir,
            logs=str(logs),
            compare_all=args.compare_all,
            integration=args.integration,
            manifests=manifests,
            base_tree=base_tree,
            code_tree=str(cwd),
        )
        print(f"[gate] {len(changed)} changed file(s) against {args.base} @ {merge_base[:9]}")
        print(
            "[gate] plan: "
            + ", ".join(s.name for s in steps)
            + (" (migrations: " + ", ".join(plan.migrations) + ")" if plan.migrations else "")
        )
        try:
            if args.dry_run:
                return 0
            results = run_steps(steps, cwd, logdir, logs / "gate" / "parity.lock")
        finally:
            if base_tree is not None and not args.dry_run:
                subprocess.run(
                    ["git", "-C", str(cwd), "worktree", "remove", "--force", base_tree],
                    check=False,
                )
    ok = len(results) == len(steps) and all(r["ok"] for r in results)
    reason = failure_reason(results) if not ok else ""
    record = {
        "head": _git(cwd, "rev-parse", "HEAD").strip(),
        "base": merge_base,
        "changed": changed,
        "plan": [s.name for s in steps],
        "results": results,
        "ok": ok,
        **({"coverage_waived": waived} if waived else {}),
        **({"reason": reason} if reason else {}),
    }
    (logdir / "result.json").write_text(json.dumps(record, indent=2))
    print(f"[gate] {'PASSED' if ok else 'FAILED: ' + reason}: {logdir / 'result.json'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
