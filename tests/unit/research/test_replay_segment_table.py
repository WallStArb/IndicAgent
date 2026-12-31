"""The member-only segment replay of ledger 2026-12-25h: a real `run_book` on a synthetic daily
member panel, the stand-in ledger, and the checkout it may run in."""

import asyncio
import dataclasses
import os
import subprocess
import uuid
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.research import replay_segment_table as rp
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.families.common import declared_memory_rows
from src.intelligence.research.ledger import LedgerRefusal, PinnedRun
from src.intelligence.research.runner import run_book
from src.intelligence.research.segments import SegmentConfig
from src.intelligence.research.spec import BookSpec, load_spec_from_head
from tests.unit.research.test_runner_book import (
    BOOK_PATH,
    _book_text,
    _ctx,
    fast_power,  # noqa: F401  (fixture)
)
from tests.unit.research.test_runner_order import (
    BPS,
    MEMBER,
    SPEC_PATH,
    FakeLedger,
    _git,
    _spec_text,
)

SENTINEL = "STATISTIC-1.2345"
SEGMENTS = SegmentConfig(20, 20, 9, 30)


def _daily_spec() -> str:
    """The intraday test family made daily: two residual reversals on a membership universe."""
    text = _spec_text().replace("tf: 15m", "tf: 1d")
    text = text.replace("universe: compute_eligible", "universe: universe_membership")
    text = text.replace(f"bars_per_session: {BPS}", "bars_per_session: 1")
    text = text.replace(
        MEMBER, "src.intelligence.research.families.daily_residual.residual_reversal"
    )
    for window in (1, 5):
        text = text.replace(
            f"params: {{window_sessions: {window}}}",
            f"params: {{window_sessions: {window}}}",
        ).replace(
            f"declared_memory_rows: {declared_memory_rows(window, BPS)}",
            f"declared_memory_rows: {declared_memory_rows(window, 1)}",
        )
    return text.replace("2012-01-01", "2013-01-01")


def _daily_panel(n=600, m=30):
    """A daily member panel long enough for S1's residuals and the combiner's window."""
    rng = np.random.default_rng(747)
    r = (
        rng.normal(0, 0.008, n)[:, None] * rng.uniform(0.5, 1.5, m)
        + rng.normal(0, 0.006, (n, 5))[:, np.arange(m) % 5]
        + rng.normal(0, 0.008, (n, m))
    )
    close = 100 * np.exp(np.cumsum(r, axis=0))
    ts = np.datetime64("2010-01-04T21:00") + np.arange(n) * np.timedelta64(1, "D")
    return panel_mod.Panel(
        tf="1d",
        symbols=tuple(f"S{i}" for i in range(m)),
        timestamps=ts,
        bars_per_session=1,
        valid=np.ones(n, dtype=bool),
        open=close * np.exp(-0.3 * r),
        close=close,
        volume=np.exp(rng.normal(11, 1, (n, m))),
        member=np.ones((n, m), dtype=bool),
        manifest={
            "start": "2010-01-01",
            "end_exclusive": "2013-01-01",
            "universe": "universe_membership",
        },
    )


@pytest.fixture(scope="module")
def saved_panel(tmp_path_factory):
    return panel_mod.save(_daily_panel(), tmp_path_factory.mktemp("panels"))


@pytest.fixture
def repo(tmp_path):
    _init(tmp_path)
    (tmp_path / "research/specs").mkdir(parents=True)
    (tmp_path / "src/intelligence").mkdir(parents=True)
    (tmp_path / SPEC_PATH).write_text(_daily_spec())
    (tmp_path / BOOK_PATH).write_text(_book_text().replace("2011-12-31", "2012-12-31"))
    (tmp_path / "src/intelligence/x.py").write_text("X = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


@pytest.fixture
def counted(repo, saved_panel, fast_power, monkeypatch):  # noqa: F811
    """A counted run on the synthetic panel: (loaded, its stored row, a fresh replay context)."""
    monkeypatch.setattr(runner_mod.certificate, "admission_refusal", lambda *a: None)
    # the E17 static-size check has its own tests; this panel is too small for it
    # daily_residual defines no power plant; calibration is replaced by `fast_power` anyway
    plant = SimpleNamespace(make_plant=lambda *a, **k: None)
    monkeypatch.setattr(runner_mod, "check_family_plant", lambda families, power: [plant])
    monkeypatch.setattr(runner_mod, "static_precondition", lambda *a: {"passes": True})
    loaded = load_spec_from_head(repo, BOOK_PATH)

    def context(ledger):
        return dataclasses.replace(_ctx(repo, ledger, saved_panel), segments=SEGMENTS)

    ledger = FakeLedger()
    result = asyncio.run(run_book(loaded, context(ledger), mode="real"))
    assert result["status"] == "completed", result["evidence"]
    stored = PinnedRun(
        "r",
        "book_test",
        "completed",
        loaded.spec_hash,
        "test",
        ledger.evidence,
        ledger.series[result["run_id"]],
    )

    def replay_context():
        stand_in = rp.StandInLedger(loaded.spec_hash, "test")
        stand_in.calls = []  # the fixture's snapshot builder appends to it
        return context(stand_in)

    return loaded, stored, replay_context


def test_the_replay_prints_the_table_only_for_the_record_it_reproduces(counted):
    loaded, stored, context = counted

    def replay(row):
        return asyncio.run(rp.replay_table(loaded, context(), row))

    assert '"axes"' in replay(rp.check_record(stored, loaded))
    series = dataclasses.replace(stored.series, values=stored.series.values + 1e-3)
    with pytest.raises(rp.Refused, match="stored series"):
        replay(dataclasses.replace(stored, series=series))
    table = {**stored.evidence["segments"], "axes": []}
    with pytest.raises(rp.Refused, match="segment table"):
        replay(dataclasses.replace(stored, evidence={**stored.evidence, "segments": table}))


def _noisy(after_start: bool, raises: bool):
    async def run(loaded, ctx, *, mode):
        if after_start:
            await ctx.ledger.start_runs(
                SimpleNamespace(kind="book_test", spec_hash=loaded.spec_hash, vintage="test"),
                [],
                ["book.test_book"],
            )
        print(SENTINEL)
        os.write(1, SENTINEL.encode())
        os.write(2, SENTINEL.encode())
        subprocess.run(["echo", SENTINEL], check=True)
        if raises:
            raise RuntimeError(SENTINEL)
        return {"status": "completed"}

    return run


@pytest.mark.parametrize(
    "after_start, raises, outcome",
    [
        (False, True, rp.NotStarted),
        (True, True, rp.Crashed),
        (True, False, rp.Refused),  # completed, but no segment table was built
    ],
)
def test_nothing_the_run_says_reaches_the_output(monkeypatch, capfd, after_start, raises, outcome):
    loaded = SimpleNamespace(spec_hash="h")
    ctx = SimpleNamespace(ledger=rp.StandInLedger("h", "test"))
    monkeypatch.setattr(runner_mod, "run_book", _noisy(after_start, raises))
    capfd.readouterr()
    with pytest.raises(outcome) as caught:
        asyncio.run(rp.replay_table(loaded, ctx, None))
    printed = capfd.readouterr()
    assert SENTINEL not in printed.out + printed.err + str(caught.value)


def test_main_replays_once_on_a_read_only_connection(tmp_path, monkeypatch, capsys):
    """The command's own wiring, with every database read replaced."""
    _git(tmp_path, "init", "-q")
    monkeypatch.chdir(tmp_path)
    seen = {}
    apr = {
        "alpha.research.vintage_id": "v",
        "alpha.research.budget_m": 1,
        "alpha.research.screen_alpha": 0.05,
        "infra.blas_threads_per_worker": 1,
        rp.rehearse_book.MEM_FLOOR_KEY: 8,
        rp.rehearse_book.WORKERS_KEY: 2,
        rp.DISK_FLOOR_KEY: 0,
        **dict.fromkeys(rp.run_spec.SEGMENT_KEYS.values()),
    }

    async def returns(value):
        return value

    class Connection:
        def __init__(self, dsn):
            seen["read"] = dsn

        async def fetchrow(self, *a):
            return {"code_commit": "bind", "snapshot_hash": "s"}

        async def close(self):
            pass

    async def replay(loaded, ctx, stored):
        seen["ctx"] = ctx
        return "TABLE"

    url = SimpleNamespace(database_url="postgresql+asyncpg://u@h/d")
    model = SimpleNamespace(combiner=SimpleNamespace(kind="ridge_multi"))
    monkeypatch.setattr(rp, "Settings", lambda: url)
    monkeypatch.setattr(rp.rehearse_book, "_require_read_only", lambda dsn: returns(None))
    monkeypatch.setattr(rp, "connect_with_codecs", lambda dsn: returns(Connection(dsn)))
    monkeypatch.setattr(rp, "check_checkout", lambda root, commit: seen.update(bind=commit))
    monkeypatch.setattr(
        rp,
        "load_spec_from_head",
        lambda *a: SimpleNamespace(model=BookSpec.model_construct(**vars(model)), spec_hash="h"),
    )
    monkeypatch.setattr(
        rp,
        "PostgresLedger",
        lambda dsn: SimpleNamespace(
            pinned_run=lambda run_id: returns(SimpleNamespace(vintage="v"))
        ),
    )
    monkeypatch.setattr(rp, "check_record", lambda stored, loaded: stored)
    monkeypatch.setattr(rp, "check_settings", lambda stored, ctx: None)
    monkeypatch.setattr(rp.run_spec, "_apr", lambda dsn: returns(apr))
    monkeypatch.setattr(rp.rehearse_book, "_apr_values", lambda dsn, keys: returns(apr))
    monkeypatch.setattr(rp, "replay_table", replay)
    argv = ["--spec", "s.yaml", "--run-id", str(uuid.uuid4()), "--work-dir", "work"]

    assert rp.main(argv) == 0
    assert capsys.readouterr().out == "TABLE\n"
    ctx = seen["ctx"]
    assert seen["bind"] == "bind" and isinstance(ctx.ledger, rp.StandInLedger)
    assert ctx.workers == 2 and ctx.mem_floor_gib == 8
    assert all("default_transaction_read_only=on" in d for d in (ctx.dsn, seen["read"]))
    assert list((tmp_path / "work").iterdir()) == []  # the run's files are removed
    assert rp.main(argv) == 3  # one replay
    assert "already replayed" in capsys.readouterr().err
    assert len(list((tmp_path / rp.OUTCOME_DIR).iterdir())) == 1


def test_the_stand_in_opens_the_counted_book_test_once():
    ledger = rp.StandInLedger("hash", "v")
    request = SimpleNamespace(kind="book_test", spec_hash="hash", vintage="v")
    with pytest.raises(LedgerRefusal):
        asyncio.run(
            ledger.start_runs(
                SimpleNamespace(kind="book_test", spec_hash="other", vintage="v"), [], ["a"]
            )
        )
    assert not ledger.started
    assert asyncio.run(ledger.start_runs(request, [], ["a"])) == {"a": rp.STAND_IN_RUN_ID}
    with pytest.raises(LedgerRefusal):
        asyncio.run(ledger.start_runs(request, [], ["a"]))


@pytest.mark.parametrize("moved", ["segments", "budget_m", "alpha", None])
def test_other_settings_than_the_records_do_not_start(moved):
    config = dataclasses.asdict(SEGMENTS)
    screen = {"budget_m": 1, "alpha": 0.05}
    if moved == "segments":
        config["min_names"] += 1
    elif moved:
        screen[moved] *= 2
    evidence = {
        "schema": "research_evidence_v6",
        "segments": {"config": config, "axes": []},
        "screen": screen,
    }
    stored = PinnedRun("r", "book_test", "completed", "h", "v", evidence, None)
    ctx = SimpleNamespace(segments=SEGMENTS, budget=SimpleNamespace(budget_m=1, screen_alpha=0.05))
    if moved is None:
        rp.check_settings(stored, ctx)
    else:
        with pytest.raises(rp.NotStarted):
            rp.check_settings(stored, ctx)


def test_a_failed_capture_is_a_crash_not_a_refusal(monkeypatch):
    async def run(loaded, ctx, *, mode):
        await ctx.ledger.start_runs(
            SimpleNamespace(kind="book_test", spec_hash="h", vintage="v"), [], ["b"]
        )
        runner_mod._segments_block(*[None] * 7, memory_sessions=1, rule=None)
        return {"status": "completed"}

    monkeypatch.setattr(runner_mod, "run_book", run)
    monkeypatch.setattr(runner_mod, "_segments_block", lambda *a, **k: None)
    ctx = SimpleNamespace(ledger=rp.StandInLedger("h", "v"))
    with pytest.raises(rp.Crashed):
        asyncio.run(rp.replay_table(SimpleNamespace(spec_hash="h"), ctx, None))


def test_check_record_refuses_a_row_it_cannot_compare():
    loaded = SimpleNamespace(spec_hash="h")
    row = PinnedRun("r", "book_test", "completed", "h", "v", {}, None)
    for bad in (None, row, dataclasses.replace(row, status="failed")):
        with pytest.raises(rp.NotStarted):
            rp.check_record(bad, loaded)


def _init(root):
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")


@pytest.fixture
def bound(tmp_path):
    """A checkout one commit above a bind commit, adding exactly the replay's files."""
    _init(tmp_path)
    (tmp_path / "src/intelligence").mkdir(parents=True)
    (tmp_path / "src/intelligence/x.py").write_text("X = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "bind")
    bind = _head(tmp_path)
    (tmp_path / "scripts/research").mkdir(parents=True)
    for path in rp.ADDED:
        (tmp_path / path).write_text(f"# {path}\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "replay files")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path, bind


def _head(root):
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()


def test_check_checkout_accepts_the_added_files_only(bound):
    root, bind = bound
    rp.check_checkout(root, bind)


@pytest.mark.parametrize("damage", ["modified", "untracked", "extra", "unpublished", "other"])
def test_check_checkout_refuses_anything_else(bound, damage):
    root, bind = bound
    if damage == "modified":
        (root / "src/intelligence/x.py").write_text("X = 2\n")
    elif damage == "untracked":
        (root / "src/intelligence/y.py").write_text("Y = 1\n")
    elif damage == "extra":
        (root / "src/intelligence/y.py").write_text("Y = 1\n")
        _git(root, "add", ".")
        _git(root, "commit", "-q", "--amend", "--no-edit")
        _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    elif damage == "unpublished":
        (root / sorted(rp.ADDED)[0]).write_text("# changed\n")
        _git(root, "commit", "-q", "-a", "--amend", "--no-edit")
    else:  # HEAD is two commits above the bind
        _git(root, "commit", "-q", "--allow-empty", "-m", "on top")
    with pytest.raises(rp.NotStarted):
        rp.check_checkout(root, bind)


@pytest.fixture
def holding(tmp_path):
    """A checkout at a bind commit that already holds the replay's files as published."""
    _init(tmp_path)
    for path in ("src/intelligence/x.py", *rp.ADDED):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(f"# {path}\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "bind")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path, _head(tmp_path)


def test_check_checkout_accepts_a_bind_commit_that_holds_the_files(holding):
    rp.check_checkout(*holding)


@pytest.mark.parametrize("damage", ["script", "source", "commit_on_top", "republished", "one_held"])
def test_check_checkout_refuses_a_holding_bind_commit_that_differs(holding, damage):
    root, bind = holding
    script = root / sorted(rp.ADDED)[0]
    if damage == "script":
        script.write_text("# changed\n")
    elif damage == "source":
        (root / "src/intelligence/x.py").write_text("X = 2\n")
    elif damage == "commit_on_top":
        _git(root, "commit", "-q", "--allow-empty", "-m", "on top")
    elif damage == "republished":  # origin/main moved to another version after the bind
        script.write_text("# newer\n")
        _git(root, "commit", "-q", "-a", "-m", "newer")
        _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(root, "checkout", "-q", "--detach", bind)
    else:  # the bind lacks one file, and nothing adds it
        _git(root, "rm", "-q", sorted(rp.ADDED)[0])
        _git(root, "commit", "-q", "--amend", "--no-edit")
        bind = _head(root)
    with pytest.raises(rp.NotStarted):
        rp.check_checkout(root, bind)


def test_check_checkout_accepts_a_commit_adding_only_the_missing_file(holding):
    root, _ = holding
    missing = sorted(rp.ADDED)[0]
    _git(root, "rm", "-q", missing)
    _git(root, "commit", "-q", "-m", "bind without one")
    bind = _head(root)
    (root / missing).write_text(f"# {missing}\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "add it")
    rp.check_checkout(root, bind)
