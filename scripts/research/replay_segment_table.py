"""Replay a counted book run once and print its member-only segment table (ledger 2026-12-25h).

The replay calls the real `runner.run_book` with a stand-in ledger on a read-only connection, so it
writes no ledger row and no config. It prints the member-only table only when its arrays give the
run record's stored series and segment table (`segment_member_only`), and otherwise only the
refusal. Everything the run itself prints is discarded unread.

The record also has to be comparable before the run starts: the segment settings, the budget M and
the screen alpha in force must be the record's, or nothing is run. The outcome is one file under
the main checkout's logs, so a second worktree cannot replay the run again.

Where it runs: a worktree at the run's bind commit (the record's code_commit), which holds this file
and `segment_member_only.py` as published on origin/main. A bind commit without one or both of them
gets exactly one commit on top that adds what is missing and changes nothing. Run it right after the read, as the only heavy job, with no bar, dividend or feature write
from the counted run's S0 until the replay's S0 is done (stop the nightly writers), with
the environment `ic_sweep_launch.sh book-run` exports:

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 .venv/bin/python \\
        scripts/research/replay_segment_table.py --spec research/specs/<book>.yaml \\
        --run-id <research_run id> --work-dir <a volume with the book run's disk floor free>

Exit codes: 0 the table was printed; 2 refused, final without a new ledger entry; 3 not started (a
precondition failed before the run opened; fix it and run again); 1 the run crashed before it could
be compared (nothing was printed or recorded).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import json
import os
import shutil
import sys
import tempfile
import traceback
import uuid
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, ".")

from scripts.research import rehearse_book, run_spec, segment_member_only  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402
from src.intelligence.research import provenance, runner  # noqa: E402
from src.intelligence.research.evidence import segments_of  # noqa: E402
from src.intelligence.research.ledger import (  # noqa: E402
    LedgerRefusal,
    PinnedRun,
    PostgresLedger,
)
from src.intelligence.research.spec import BookSpec, LoadedSpec, load_spec_from_head  # noqa: E402

ADDED = frozenset(
    {
        "scripts/research/replay_segment_table.py",
        "scripts/research/segment_member_only.py",
    }
)
DISK_FLOOR_KEY = "infra.run_guarded.disk_floor_gib.book_run"
OUTCOME_DIR = "logs/research"
STAND_IN_RUN_ID = "replay-stand-in"


class NotStarted(Exception):
    """A precondition failed before the run opened: nothing was computed or recorded."""


class Refused(Exception):
    """The replay does not reproduce the record. Final without a new ledger entry."""


class Crashed(Exception):
    """The run died before it could be compared. Carries no message from the run."""


class StandInLedger:
    """The `LedgerPort` of a replay: in memory, no DSN. It admits the one counted spec again (the
    real ledger refuses a second run) and keeps only the finishing status."""

    def __init__(self, spec_hash: str, vintage: str) -> None:
        self.spec_hash, self.vintage = spec_hash, vintage
        self.started = False
        self.status: str | None = None
        self.snapshot_hash: str | None = None

    async def has_real_run(self, spec_hash: str) -> bool:
        return False

    async def start_runs(self, request, identities, run_concepts) -> dict[str, str]:
        if (
            self.started
            or len(run_concepts) != 1
            or (request.kind, request.spec_hash, request.vintage)
            != ("book_test", self.spec_hash, self.vintage)
        ):
            raise LedgerRefusal("the replay opens the counted run's one book test and nothing else")
        self.started = True
        return {run_concepts[0]: STAND_IN_RUN_ID}

    async def finish_run(
        self, run_id, *, status, snapshot_hash, evidence, series=None, universe_hash=None
    ) -> None:
        self.status, self.snapshot_hash = status, snapshot_hash

    async def pinned_run(self, run_id: str):
        raise LedgerRefusal("a replay reads no pinned run")

    async def start_subset_refits(self, parent_run_id: str, refits, author: str) -> dict:
        raise LedgerRefusal("a replay opens no subset refit")


def check_checkout(root: Path, bind_commit: str) -> None:
    """Refuses unless HEAD is the record's code commit, or one commit on it that only adds those of
    the replay's own two files it lacks, with both as published on origin/main and the checked code
    clean."""

    def git(*args: str) -> str:
        done = provenance._git(root, *args, check=False)
        if done.returncode != 0:
            raise NotStarted(f"git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout.strip()

    held = set(git("ls-tree", "--name-only", "--full-tree", bind_commit, *sorted(ADDED)).split())
    missing = sorted(ADDED - held)
    head, *parents = git("rev-list", "--parents", "-n", "1", "HEAD").split()
    if not missing:
        if head != bind_commit:
            raise NotStarted(
                f"the run's code commit {bind_commit} holds the replay's files: run at that commit"
            )
    elif parents != [bind_commit]:
        raise NotStarted(f"HEAD is not one commit on the run's code commit {bind_commit}")
    else:
        changes = git("diff", "--name-status", "--no-renames", bind_commit, "HEAD").splitlines()
        if sorted(changes) != [f"A\t{path}" for path in missing]:
            raise NotStarted(f"the commit on the bind commit must add exactly {missing}")
    for path in sorted(ADDED):
        if git("rev-parse", f"HEAD:{path}") != git("rev-parse", f"origin/main:{path}"):
            raise NotStarted(f"{path} differs from origin/main")
    try:
        provenance.require_clean(root, sorted(ADDED))
    except provenance.ProvenanceRefusal as error:
        raise NotStarted(str(error)) from error


def check_record(stored: PinnedRun | None, loaded: LoadedSpec) -> PinnedRun:
    """The stored run a replay of `loaded` can be compared with."""
    if stored is None:
        raise NotStarted("no research_run has that id")
    if (stored.kind, stored.status, stored.spec_hash) != (
        "book_test",
        "completed",
        loaded.spec_hash,
    ):
        raise NotStarted("the row is not a completed book test of this spec")
    table = segments_of(stored.evidence)
    if stored.series is None or not table or "axes" not in table:
        raise NotStarted("the row holds no series or no segment table to compare with")
    return stored


def check_settings(stored: PinnedRun, ctx: runner.RunContext) -> None:
    """Refuses to start under other segment settings, budget M or screen alpha than the record's:
    the run would take hours and end in a refusal the settings caused."""
    table = segments_of(stored.evidence)
    screen = stored.evidence.get("screen") or {}
    now = None if ctx.segments is None else dataclasses.asdict(ctx.segments)
    if (now, ctx.budget.budget_m, ctx.budget.screen_alpha) != (
        table["config"],
        screen.get("budget_m"),
        screen.get("alpha"),
    ):
        raise NotStarted("the segment settings, budget M or screen alpha are not the record's")


@contextlib.contextmanager
def silenced() -> Iterator[None]:
    """Discard stdout and stderr, the file descriptors included: log handlers and worker processes
    write past `sys.stdout`."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved = os.dup(1), os.dup(2)
    try:
        with open(os.devnull, "w") as null:
            os.dup2(null.fileno(), 1)
            os.dup2(null.fileno(), 2)
            with contextlib.redirect_stdout(null), contextlib.redirect_stderr(null):
                yield
    finally:
        for fd, copy in zip((1, 2), saved, strict=True):
            os.dup2(copy, fd)
            os.close(copy)


def _where(error: BaseException) -> str:
    """Type and place of an error, never its message: a run's messages can carry statistics."""
    frame = traceback.extract_tb(error.__traceback__)[-1]
    return f"{type(error).__name__} at {Path(frame.filename).name}:{frame.lineno}"


async def replay_table(loaded: LoadedSpec, ctx: runner.RunContext, stored: PinnedRun) -> str:
    """The member-only table of `stored`, from one silent `run_book` of `loaded`. `ctx.ledger` is a
    `StandInLedger`: an error before it opens the run is `NotStarted`."""
    ledger = ctx.ledger
    result = None
    try:
        with silenced(), segment_member_only.capture_segment_inputs() as captured:
            result = await runner.run_book(loaded, ctx, mode="real")
    except Exception as error:  # noqa: BLE001 - classified, and its message never printed
        if not ledger.started:
            # before the ledger nothing is scored, so a refusal's own words carry no statistic
            detail = str(error) if isinstance(error, runner.RunRefused) else _where(error)
            raise NotStarted(detail) from None
        raise Crashed(_where(error)) from None  # a failed capture too: nothing was compared
    if result["status"] != "completed":
        raise Refused(f"the replay ended {result['status']}, the record is completed")
    if len(captured) != 1:
        raise Refused(f"the replay built {len(captured)} segment tables, not one")
    try:
        with silenced():
            record = segment_member_only.member_only_record(
                captured[0],
                stored.series.sessions,
                stored.series.values,
                segments_of(stored.evidence),
            )
    except ValueError as error:  # the driver's own refusals, which carry no statistic
        raise Refused(str(error)) from None
    except Exception as error:  # noqa: BLE001 - the comparison did not finish
        raise Crashed(_where(error)) from None
    return json.dumps(record, indent=2, sort_keys=True)


def outcome_path(root: Path, run_id: str) -> Path:
    """In the main checkout, which every worktree of the repository shares."""
    common = provenance._git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common.stdout.strip()).parent / OUTCOME_DIR / f"segment_replay_{run_id}.txt"


async def _main(args: argparse.Namespace) -> str:
    root = provenance.repo_root(Path.cwd())
    run_id = str(uuid.UUID(args.run_id))
    outcome = outcome_path(root, run_id)
    if outcome.exists():
        raise NotStarted(f"this run was already replayed to an outcome: {outcome}")
    live = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    live = rehearse_book.read_only(live)
    await rehearse_book._require_read_only(live)
    conn = await connect_with_codecs(live)
    try:
        row = await conn.fetchrow(
            "SELECT code_commit, snapshot_hash FROM research_run WHERE run_id = $1",
            uuid.UUID(run_id),
        )
    finally:
        await conn.close()
    if row is None:
        raise NotStarted("no research_run has that id")
    check_checkout(root, row["code_commit"])
    loaded = load_spec_from_head(root, args.spec)
    if not isinstance(loaded.model, BookSpec) or not run_spec._ridge_multi(loaded):
        raise NotStarted(f"{args.spec} is not a ridge_multi book")
    stored = check_record(await PostgresLedger(live).pinned_run(run_id), loaded)
    with silenced():  # the config reader logs
        apr = await run_spec._apr(live) | await rehearse_book._apr_values(
            live, [rehearse_book.MEM_FLOOR_KEY, rehearse_book.WORKERS_KEY, DISK_FLOOR_KEY]
        )
    work = Path(args.work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    floor_gib = int(apr[DISK_FLOOR_KEY])
    if shutil.disk_usage(work).free < floor_gib * 1024**3:
        raise NotStarted(f"less than {floor_gib} GiB free under {work}")
    outcome.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="segment_replay_", dir=work) as directory:
        ctx = rehearse_book.run_context(
            loaded,
            root,
            apr,
            live_dsn=live,
            ledger=None,
            work=Path(directory),
            workers=int(apr[rehearse_book.WORKERS_KEY]),
        )
        ledger = StandInLedger(loaded.spec_hash, stored.vintage)
        ctx = dataclasses.replace(ctx, ledger=ledger)
        check_settings(stored, ctx)
        try:
            with run_spec._blas_pin(True):
                text = await replay_table(loaded, ctx, stored)
        except Refused as error:
            # says only whether the inputs moved or the computation differed
            same = "same" if ledger.snapshot_hash == row["snapshot_hash"] else "differs"
            refusal = f"{error} (snapshot hash: {same})"
            _record(outcome, f"REFUSED {refusal}")
            raise Refused(refusal) from None
    _record(outcome, text)
    return text


def _record(outcome: Path, text: str) -> None:
    """The replay's one outcome, exactly what is printed; never overwritten."""
    with outcome.open("x") as handle:
        handle.write(text + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").split("\n\n")[0], allow_abbrev=False
    )
    parser.add_argument("--spec", required=True, help="repo-relative book spec path")
    parser.add_argument("--run-id", required=True, help="the counted run's research_run id")
    parser.add_argument(
        "--work-dir", required=True, help="a disk volume for the snapshot and the member store"
    )
    args = parser.parse_args(argv)
    try:
        print(asyncio.run(_main(args)), flush=True)
    except NotStarted as error:
        print(f"NOT STARTED {error}", file=sys.stderr)
        return 3
    except Refused as error:
        print(f"REFUSED {error}")
        return 2
    except Crashed as error:
        print(f"CRASHED before comparison, nothing recorded: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
