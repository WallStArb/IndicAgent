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
- the full unit suite (`pytest tests/unit -n auto`) for every change, text only ones included (there is no skip; the plan has no condition on it);
- the determinism replay (todo 746; replaces `repro_frozen`, whose artifacts the owner voided) when
  src/intelligence/research/, src/intelligence/statistics/, the determinism scripts or
  research/captures/ changed: every capture manifest committed on the merge base is replayed by the
  merge base's own comparator (scripts/research/determinism/replay.py, run from a detached
  worktree of the merge base on the changed tree) and must report bit-identical; with no committed
  capture the step fails loudly (the replacement is unsatisfied). A committed capture may not be
  modified or deleted (captures are append-only). A change to panel.py, snapshot.py or
  feature_inputs.py also needs `--arm1-base PATH --arm1-head PATH`: two arm1_sides.py reports of
  all fetch blocks, made by the merge base's copy of that tool on the same data, one at the merge
  base and one at this HEAD, equal in every digest. A change meant to alter output fails it;
  waiving that is a ledger entry, never a flag;
- line coverage (todo 779) before anything slow, for changes under src/intelligence/research/ and
  src/intelligence/statistics/: a replay says nothing about a line no workload runs, so the change
  is compared with the lines each committed capture's manifest (merge base) executed, mapped from
  that capture's commit to the merge base's numbers. What fails is listed in
  tools/gate_coverage.py. `--waive path:12,20-22` discloses a gap (merge base numbers); every run
  prints the exact string, and the count of added lines that nothing shows to run;
- the schema sync against the production catalog (`--live-catalog`, read only) when anything under
  production/migrations/ changed, the change that can make the committed migrations drift from the
  live schema. It compares both directions, so it passes only once the migration is applied live:
  run the gate after the `psql -f`. The integration session fixture runs on the disposable test
  cluster (`indicagent-testdb`, port 5442, todo 656), so start it first
  (docs/operations/operations-infrastructure.md); the production cluster is read for its catalog only;
- `--compare-all` and `--integration` only when asked.

The capture replay and `compare-all` run under one cross-session lock (logs/gate/parity.lock in the
main checkout), so two sessions never replay at once; a waiter prints who holds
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
import contextlib
import dataclasses
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.research.determinism import linecov  # noqa: E402
from src.core.file_lock import exclusive_file_lock  # noqa: E402
from tools import gate_coverage  # noqa: E402

# Paths whose edits can move a recorded research verdict (CLAUDE.md, "Determinism proof").
REPRO_PREFIXES = (
    "src/intelligence/research/",
    "src/intelligence/statistics/",
    "scripts/research/determinism/",
    "research/captures/",
)
CAPTURE_DIR = "research/captures/"
DETERMINISM_DIR = "scripts/research/determinism/"
# The paths whose changed lines a capture must have executed (todo 779).
COVERED_PREFIXES = ("src/intelligence/research/", "src/intelligence/statistics/")
REPLAY_TOOL = "scripts/research/determinism/replay.py"
# Paths the sweep-record replay (Arm 1) is the proof for: the price path of a counted sweep.
ARM1_PATHS = (
    "src/intelligence/research/panel.py",
    "src/intelligence/research/snapshot.py",
    "src/intelligence/research/feature_inputs.py",
)
# The Arm 1 source (todo 746, amendment 2026-12-16): the 1d record of run 9e302e3b. It fixes the scope of both
# sides (horizons, floor, the 237 columns of its `--features` list); no value is compared with it. Blocks of 16
# (`alpha.ic.feature_block_columns`) make 15 fetch blocks, and 2 directions x 4 horizons make 1,896 cells. All of
# them, always (lead ruling 2027-01-02: snapshot.py carries the feature fetch itself, so no sample is safe).
# Gate constants: changed only with a dated amendment in the 746 todo.
ARM1_SOURCE_COMMIT = "52dfd9e4ef75279310aa5ceabcebe417aacfbe69"
ARM1_BLOCKS = 15
ARM1_CELLS = 1896
ARM1_COMPARATOR = ("arm1_sides.py", "ic_sweep_recheck.py")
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


def _load_module(path: Path, source: bytes) -> ModuleType:
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


def arm1_problem(cwd: Path, merge_base: str, base: Path | None, head: Path | None) -> str | None:
    """Why the two side reports do not prove HEAD computes what the merge base computes, or None."""
    if base is None or head is None:
        return "no Arm 1 side reports were given (--arm1-base and --arm1-head, arm1_sides.py)"
    files = []
    for name in ARM1_COMPARATOR:  # arm1_sides.COMPARATOR_FILES, named here
        shown = subprocess.run(
            ["git", "-C", str(cwd), "show", f"{merge_base}:{DETERMINISM_DIR}{name}"],
            capture_output=True,
            check=False,
        )
        if shown.returncode != 0:
            return f"the merge base has no comparator ({name}): prove this head by ledger entry"
        files.append(shown.stdout)
    # the merge base's copy judges as well as measures, so a change cannot grade itself
    with tempfile.TemporaryDirectory() as folder:
        judge = _load_module(Path(folder) / "arm1_judge.py", files[0])
    return judge.gate_problem(
        json.loads(base.read_text()),
        json.loads(head.read_text()),
        merge_base=merge_base,
        head_sha=_git(cwd, "rev-parse", "HEAD").strip(),
        comparator=judge.comparator_digest(files),
        code_commit=ARM1_SOURCE_COMMIT,
        n_blocks=ARM1_BLOCKS,
        n_cells=ARM1_CELLS,
    )


@dataclasses.dataclass(frozen=True)
class Coverage:
    problems: list[str]
    waive: str  # the --waive string that discloses every gap, "" when there is none
    added: dict[str, str]  # added executable lines per file, not shown to run
    added_count: int

    def lines(self) -> list[str]:
        """What every run prints."""
        listed = "; ".join(f"{p}:{s}" for p, s in self.added.items())
        out = [
            f"added executable lines in covered paths not shown to run: {self.added_count}"
            + (f" ({listed})" if listed else "")
        ]
        if self.waive:
            out.append(
                f"paste into the commit body if the gaps are accepted: --waive '{self.waive}'"
            )
        return out


def coverage_problems(
    cwd: Path,
    merge_base: str,
    manifests: Sequence[str],
    waived: dict[str, list[list[int]]],
) -> Coverage:
    """The changes under COVERED_PREFIXES that the captures on the merge base say nothing about
    (todo 779, rules in tools/gate_coverage.py). Needs git only; runs no workload."""
    diffed = _git(cwd, "diff", "--name-only", "--no-renames", merge_base, "--", *COVERED_PREFIXES)
    untracked = _git(cwd, "ls-files", "--others", "--exclude-standard", "--", *COVERED_PREFIXES)
    paths = sorted({p for p in (diffed + untracked).splitlines() if p.endswith(".py")})
    problems = [
        f"{p}: waived, but the change does not edit this file" for p in waived if p not in paths
    ]
    if not paths:
        return Coverage(problems, "", {}, 0)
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
            why = f"{manifest}: no executed lines, or its commit {commit} is not in this clone"
            return Coverage([why], "", {}, 0)
    at_base = set(_git(cwd, "ls-tree", "-r", "--name-only", merge_base, "--", *paths).splitlines())
    waive_parts: list[str] = []
    added: dict[str, str] = {}
    count = 0
    for path in paths:
        old = _git(cwd, "show", f"{merge_base}:{path}") if path in at_base else ""
        new = (cwd / path).read_text() if (cwd / path).exists() else ""
        ran: set[int] = set()
        for record in records if old else ():
            ran |= gate_coverage.translate_lines(
                linecov.from_ranges(record["lines"].get(path, [])),
                linecov.diff_hunks(cwd, path, record["commit"], merge_base),
            )
        if path in at_base:
            hunks = linecov.diff_hunks(cwd, path, merge_base)
        else:
            hunks = [(0, 0, 1, len(new.splitlines()))]
        needs, lines = gate_coverage.file_needs(old, new, hunks, ran)
        problems += gate_coverage.judge(path, needs, linecov.from_ranges(waived.get(path, [])))
        if needs:
            wanted = set().union(*(n.lines for n in needs))
            waive_parts.append(f"{path}:{gate_coverage.spans(wanted)}")
        if lines:
            added[path] = gate_coverage.spans(lines)
            count += len(lines)
    return Coverage(problems, ";".join(waive_parts), added, count)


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
    workers: str = "auto",
) -> list[Step]:
    steps = (
        [Step("lint_env", ("bash", "tools/lint_env_check.sh"), unavailable=LINT_ENV_UNAVAILABLE)]
        if plan.needs_lint_env
        else []
    )
    steps += [
        Step(
            "unit",
            ("env", f"PYTHON={python}", "bash", "tools/run_suite.sh", "gate", workers, "-q"),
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
    for side, what in (("base", "merge base"), ("head", "HEAD")):
        parser.add_argument(
            f"--arm1-{side}",
            type=Path,
            default=None,
            help=f"arm1_sides.py report at the {what}; both are required when panel.py, "
            "snapshot.py or feature_inputs.py changed",
        )
    parser.add_argument(
        "--workers",
        default="auto",
        help="pytest-xdist workers for the unit step (default auto; use 4 under a heavy job)",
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
        reason = arm1_problem(cwd, merge_base, args.arm1_base, args.arm1_head)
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
    coverage = coverage_problems(cwd, merge_base, manifests, waived)
    if not manifests:  # the replay step fails on its own; the added lines are still listed
        coverage = dataclasses.replace(coverage, problems=[], waive="")
    for line in coverage.lines():
        print(f"[gate] coverage: {line}")
    if args.dry_run:
        for problem in coverage.problems:
            print(f"[gate] note (dry run): coverage: {problem}")
    else:
        problems += [f"coverage: {p}" for p in coverage.problems]
    if waived:
        print(f"[gate] coverage gaps disclosed by --waive, not proven: {args.waive}")
    record = {
        "base": merge_base,
        "changed": changed,
        "coverage": dataclasses.asdict(coverage),
        **({"coverage_waived": waived} if waived else {}),
    }
    root = main_checkout(cwd)
    head = _git(cwd, "rev-parse", "--short", "HEAD").strip()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logdir = root / "logs" / "gate" / f"{stamp}_{head}"
    for problem in problems:
        print(f"[gate] determinism: {problem}")
    if problems:
        if not args.dry_run:
            logdir.mkdir(parents=True, exist_ok=True)
            refused = {**record, "ok": False, "reason": "; ".join(problems)}
            (logdir / "result.json").write_text(json.dumps(refused, indent=2))
            print(f"[gate] FAILED before any step: {logdir / 'result.json'}")
        return 1

    if plan.needs_lint_env and (warning := shared_checkout_warning(cwd, root)):
        print(f"[gate] WARNING: {warning}")
    logs = root / "logs"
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
            workers=args.workers,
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
        **record,
        "head": _git(cwd, "rev-parse", "HEAD").strip(),
        "plan": [s.name for s in steps],
        "results": results,
        "ok": ok,
        **({"reason": reason} if reason else {}),
    }
    (logdir / "result.json").write_text(json.dumps(record, indent=2))
    print(f"[gate] {'PASSED' if ok else 'FAILED: ' + reason}: {logdir / 'result.json'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
