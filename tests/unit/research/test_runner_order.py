"""Runner order and refusals (D-02, D-03, D-04, D-25) with a fake ledger, a fake snapshot
builder and a throwaway git repository."""

import asyncio
import dataclasses
import subprocess
import textwrap

import numpy as np
import pytest

from src.intelligence.research import panel as panel_mod
from src.intelligence.research import runner as runner_mod
from src.intelligence.research import store
from src.intelligence.research.families.common import declared_memory_rows
from src.intelligence.research.ledger import LedgerRefusal
from src.intelligence.research.panel import Panel
from src.intelligence.research.runner import BudgetConfig, RunContext, RunRefused, run_family
from src.intelligence.research.spec import load_spec_from_file, load_spec_from_head

BPS = 4
SESSIONS = 400
SPEC_PATH = "research/specs/f.yaml"
MEMBER = "src.intelligence.research.families.intraday_periodicity.same_slot_mean"


def _spec_text(member=MEMBER, mem1=None):
    mem1 = declared_memory_rows(1, BPS) if mem1 is None else mem1
    return textwrap.dedent(f"""
        kind: family
        family: test_fam
        prior_source: docs/plans/prereg.md
        horizon: 2
        factor_spec: vintage_1
        panel:
          universe: compute_eligible
          tf: 15m
          bars_per_session: {BPS}
          start: "2010-01-01"
          end_exclusive: "2012-01-01"
        members:
          - name: lag1
            signal: {member}
            params: {{window_sessions: 1}}
            slot_history_sessions: 1
            declared_memory_rows: {mem1}
          - name: mean5
            signal: {MEMBER}
            params: {{window_sessions: 5}}
            slot_history_sessions: 5
            declared_memory_rows: {declared_memory_rows(5, BPS)}
        construction:
          name: rank_vol_neutral
          direction: 1
          coverage_floor: 20
          vol_window_sessions: 20
          vol_min_finite_fraction: 0.5
        scoring:
          session_scoring: true
          trading_start: "2010-01-01"
          sub_periods: [["2010-01-01", "2011-12-31"]]
          min_shift: 5
          bootstrap_mean_block: 5
          bootstrap_reps: 200
          seed: 1
          warmup_sessions: 20
          calibration_refit_sessions: 10
          coverage_fraction: 0.5
          ridge_epsilon_fraction: 0.1
          mv_condition_max: 1000.0
          ic_shrinkage_k: 100.0
          timing_statistic: e17
        guards: {{seed: 3, n_random: 1, max_rows: 6, s1_probe_sessions: 330}}
        costs: {{bps_low: 1.0, bps_high: 5.0}}
        """)


def _panel(seed=0, m=30):
    rng = np.random.default_rng(seed)
    n = SESSIONS * BPS
    groups = np.arange(m) % 5
    r = (
        rng.normal(0, 0.002, n)[:, None] * rng.uniform(0.5, 1.5, m)
        + rng.normal(0, 0.0015, (n, 5))[:, groups]
        + rng.normal(0, 0.001, (n, m))
    )
    close = 100 * np.exp(np.cumsum(r, axis=0))
    opens = close * np.exp(-0.3 * r)
    missing = rng.random((n, m)) < 0.02
    close[missing] = np.nan
    opens[missing] = np.nan
    days = np.datetime64("2010-01-04T14:30") + np.repeat(np.arange(SESSIONS), BPS) * np.timedelta64(
        1, "D"
    )
    ts = days + np.tile(np.arange(BPS), SESSIONS) * np.timedelta64(15, "m")
    return Panel(
        tf="15m",
        symbols=tuple(f"S{i}" for i in range(m)),
        timestamps=ts,
        bars_per_session=BPS,
        valid=np.ones(n, dtype=bool),
        open=opens,
        close=close,
        volume=np.where(missing, np.nan, 1e5),
        manifest={
            "start": "2010-01-01",
            "end_exclusive": "2012-01-01",
            "universe": "compute_eligible",
        },
    )


class FakeLedger:
    def __init__(self, *, prior=False, refuse=False, fail_finish=False):
        self.calls = []
        self.prior, self.refuse, self.fail_finish = prior, refuse, fail_finish
        self.status = {}
        self.series = {}

    async def has_real_run(self, spec_hash):
        self.calls.append("has_real_run")
        return self.prior

    async def charged_book_tests(self, vintage):
        return 0

    async def start_runs(self, request, identities, run_concepts):
        self.calls.append("start_runs")
        if self.refuse:
            raise LedgerRefusal("budget exhausted")
        ids = {name: f"run-{i}" for i, name in enumerate(run_concepts)}
        self.status.update({v: "started" for v in ids.values()})
        return ids

    async def finish_run(
        self, run_id, *, status, snapshot_hash, evidence, series=None, universe_hash=None
    ):
        self.calls.append(("finish_run", status))
        self.series[run_id] = series
        if self.fail_finish:
            raise ConnectionError("database went away")
        self.status[run_id] = status
        self.snapshot_hash = snapshot_hash
        self.universe_hash = universe_hash
        self.evidence = evidence


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture(scope="module")
def saved_panel(tmp_path_factory):
    return panel_mod.save(_panel(), tmp_path_factory.mktemp("panels"))


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "research/specs").mkdir(parents=True)
    (tmp_path / "src/intelligence").mkdir(parents=True)
    (tmp_path / SPEC_PATH).write_text(_spec_text())
    (tmp_path / "src/intelligence/x.py").write_text("X = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def _ctx(repo, ledger, saved_panel, calls, budget_m=1):
    async def build(dsn, out_dir, spec):
        calls.append("build_snapshot")
        ledger.calls.append("build_snapshot")
        return saved_panel

    return RunContext(
        root=repo,
        budget=BudgetConfig(vintage_id="test", budget_m=budget_m, screen_alpha=0.05),
        ledger=ledger,
        build_snapshot=build,
    )


def _run(loaded, ctx, **kw):
    return asyncio.run(run_family(loaded, ctx, mode="real", **kw))


def test_real_mode_order(repo, saved_panel):
    ledger, calls = FakeLedger(), []
    out = _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, calls))
    assert ledger.calls[:3] == ["has_real_run", "start_runs", "build_snapshot"]
    assert ledger.calls[3:] == [("finish_run", "completed")] * 2
    assert {v["status"] for v in out.values()} == {"completed"}
    assert ledger.snapshot_hash == store.verify(saved_panel)
    assert len(ledger.snapshot_hash) == 64
    # Todo 491: the S0 symbol set the attempt ran on, hashed onto the run record.
    assert ledger.universe_hash == runner_mod._symbol_digest(panel_mod.load(saved_panel).symbols)
    assert ledger.evidence["power"] is None
    assert "data_quality" not in ledger.evidence  # a snapshot captured before todo 501
    for series in ledger.series.values():  # E18: each completed attempt's D_s
        assert series is not None and series.sessions.dtype == np.dtype("datetime64[D]")
        assert np.isfinite(series.values).all()


def test_recorded_series_reproduces_the_decision_statistic(repo, saved_panel):
    from src.intelligence.statistics.hac import hac_mean_test

    ledger = FakeLedger()
    out = _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, []))
    for member in out.values():
        series = ledger.series[member["run_id"]]
        decision = member["evidence"]["decision"]
        hac = hac_mean_test(series.values)
        assert hac.t == decision["t"] and hac.n == decision["n_sessions"]


def test_pinned_snapshot_evidence_carries_data_quality(repo, tmp_path):
    base = _panel()
    first = int(base.timestamps[0].astype("datetime64[s]").astype(np.int64))
    pinned = panel_mod.save(
        Panel(
            **{
                **{f.name: getattr(base, f.name) for f in dataclasses.fields(Panel)},
                "manifest": {
                    **base.manifest,
                    "d2_rule_version": None,
                    "data_quality_inputs": {
                        "moved_symbols": ["S0", "S1", "S2"],
                        "quarantine_keys": [["S3", first]],
                        "dividend_coverage": {},
                    },
                },
            }
        ),
        tmp_path / "pinned",
    )
    ledger = FakeLedger()
    _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, pinned, []))
    block = ledger.evidence["data_quality"]
    assert block["d2_rule_version"] is None
    assert block["venue_truncation_share"] == pytest.approx(0.1, abs=0.01)
    assert 0 < block["scrub_flag_share"] < 1e-3
    assert block["dividends"] == {"total_return": False, "uncovered_share": 1.0}


def _refused(repo, saved_panel, ledger=None, loaded=None):
    ledger = ledger or FakeLedger()
    calls = []
    loaded = loaded or load_spec_from_head(repo, SPEC_PATH)
    with pytest.raises(RunRefused):
        _run(loaded, _ctx(repo, ledger, saved_panel, calls))
    assert "start_runs" not in ledger.calls or ledger.refuse
    assert calls == []
    return ledger


def test_refuses_untracked_spec(repo, saved_panel):
    (repo / "research/specs/new.yaml").write_text(_spec_text())
    loaded = load_spec_from_file(repo / "research/specs/new.yaml", root=repo)
    _refused(repo, saved_panel, loaded=loaded)


def test_refuses_spec_modified_after_commit(repo, saved_panel):
    loaded = load_spec_from_head(repo, SPEC_PATH)
    (repo / SPEC_PATH).write_text(_spec_text() + "# edited\n")
    _refused(repo, saved_panel, loaded=loaded)


def test_refuses_untracked_code(repo, saved_panel):
    (repo / "src/intelligence/new.py").write_text("Y = 2\n")
    _refused(repo, saved_panel)


def test_refuses_prior_real_run(repo, saved_panel):
    ledger = _refused(repo, saved_panel, ledger=FakeLedger(prior=True))
    assert "start_runs" not in ledger.calls


def test_ledger_refusal_becomes_run_refused(repo, saved_panel):
    _refused(repo, saved_panel, ledger=FakeLedger(refuse=True))


def test_refuses_inconsistent_declared_memory(repo, saved_panel):
    (repo / SPEC_PATH).write_text(_spec_text(mem1=999))
    _git(repo, "commit", "-qam", "bad memory")
    _refused(repo, saved_panel)


def _peek(x):
    out = np.full(x.shape, np.nan)
    out[:-1] = x[1:]
    return out


def test_guard_failure_ends_rows_guard_failed(repo, saved_panel, monkeypatch):
    real_resolve = runner_mod.resolve_member

    def resolve(dotted):
        fn = real_resolve(dotted)
        if dotted.endswith(".same_slot_mean"):

            def peeking(x, **kw):
                out = fn(_peek(x), **kw)
                out[~np.isfinite(x)] = np.nan  # keep integrity clean so the probe is reached
                return out

            return peeking
        return fn

    monkeypatch.setattr(runner_mod, "resolve_member", resolve)
    ledger, calls = FakeLedger(), []
    out = _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, calls))
    assert {v["status"] for v in out.values()} == {"guard_failed"}
    assert "lookahead" in ledger.evidence["error"]


def test_evidence_runs_have_no_shift_floor(repo, saved_panel):
    """E16: the shift null is a diagnostic; a small panel is recorded, never refused."""
    ledger, calls = FakeLedger(), []
    out = _run(
        load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, calls, budget_m=30)
    )
    assert {v["status"] for v in out.values()} == {"completed"}
    assert ledger.evidence["decision"]["statistic"] == "hac_timing_t_e17"
    assert 0 < ledger.evidence["shift_null"]["n_shifts"] < 600


def test_exception_ends_rows_failed_and_propagates(repo, saved_panel, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("evaluate exploded")

    monkeypatch.setattr(runner_mod, "evaluate", boom)
    ledger, calls = FakeLedger(), []
    with pytest.raises(RuntimeError, match="exploded"):
        _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, calls))
    assert set(ledger.status.values()) == {"failed"}
    assert "exploded" in ledger.evidence["error"]


def test_hard_crash_leaves_rows_started(repo, saved_panel):
    ledger, calls = FakeLedger(fail_finish=True), []
    with pytest.raises(ConnectionError):
        _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, calls))
    assert set(ledger.status.values()) == {"started"}


def test_synthetic_mode_touches_no_git_ledger_or_snapshot(repo, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("provenance called in synthetic mode")

    for name in ("repo_root", "require_committed", "require_clean", "head_commit"):
        monkeypatch.setattr(runner_mod.provenance, name, forbidden)
    loaded = load_spec_from_file(repo / SPEC_PATH, root=repo)
    ctx = RunContext(root=repo, budget=BudgetConfig("test", 1, 0.05), build_snapshot=forbidden)
    out = asyncio.run(run_family(loaded, ctx, mode="synthetic", panel=_panel()))
    assert {v["status"] for v in out.values()} == {"completed"}
    assert {v["run_id"] for v in out.values()} == {None}
    rec = out["lag1"]["evidence"]
    assert rec["hashes"]["snapshot_hash"] is None and rec["shift_null"]["n_shifts"] >= 20


def test_store_verify_returns_digest_and_detects_tampering(saved_panel, tmp_path):
    digest = store.verify(saved_panel)
    assert len(digest) == 64 and saved_panel.name.endswith(digest[:16])
    copy = tmp_path / saved_panel.name
    copy.mkdir()
    for f in saved_panel.iterdir():
        (copy / f.name).write_bytes(f.read_bytes())
    arr = np.load(copy / "close.npy")
    arr[0, 0] = 1.0
    np.save(copy / "close.npy", arr)
    with pytest.raises(ValueError, match="mismatch"):
        store.verify(copy)


def test_universe_symbols_rejects_unknown_dimension():
    from src.intelligence.research.snapshot import universe_symbols

    with pytest.raises(ValueError, match="unknown universe dimension"):
        asyncio.run(universe_symbols("postgresql://nowhere/none", "is_active; DROP TABLE x"))


def test_refuses_spec_written_before_e17(repo, saved_panel):
    """A spec without scoring.timing_statistic predates E17: it keeps its recorded hash but
    never runs for real, so a record's spec hash always names its decision statistic."""
    pre = _spec_text().replace("  timing_statistic: e17\n", "")
    assert pre != _spec_text()
    (repo / SPEC_PATH).write_text(pre)
    _git(repo, "commit", "-qam", "pre-E17 spec")
    ledger = _refused(repo, saved_panel)
    assert "has_real_run" not in ledger.calls  # refused at the spec check, before the ledger


def test_refuses_a_construction_other_than_r1(repo, saved_panel):
    """The calibrated and fixed-sign rules are the construction attempt at capital readiness:
    the runner refuses them before the ledger until it builds their covariance plan."""
    other = _spec_text().replace("name: rank_vol_neutral", "name: mean_variance")
    assert other != _spec_text()
    (repo / SPEC_PATH).write_text(other)
    _git(repo, "commit", "-qam", "mean-variance construction")
    ledger = _refused(repo, saved_panel)
    assert "has_real_run" not in ledger.calls


def test_exploration_repeats_a_spec_is_counted_and_skips_the_shift_null(repo, saved_panel):
    ledger = FakeLedger(prior=True)  # a real run of this spec already exists
    requests = []
    start = ledger.start_runs

    async def capture(request, identities, run_concepts):
        requests.append(request)
        return await start(request, identities, run_concepts)

    ledger.start_runs = capture
    out = asyncio.run(
        run_family(
            load_spec_from_head(repo, SPEC_PATH),
            _ctx(repo, ledger, saved_panel, []),
            mode="exploration",
        )
    )
    assert "has_real_run" not in ledger.calls  # E18: exploration may repeat a spec
    assert requests[0].mode == "exploration"
    assert {v["status"] for v in out.values()} == {"completed"}
    assert all(v["evidence"]["shift_null"] is None for v in out.values())
    assert all(s is not None for s in ledger.series.values())


def test_synthetic_mode_refuses_a_real_snapshot_unless_replaying(repo):
    """Synthetic runs are uncounted, so a real S0 snapshot in synthetic mode would be an
    uncounted look at the vintage; only a replay of a recorded run may read one."""
    from src.intelligence.research import snapshot

    loaded = load_spec_from_head(repo, SPEC_PATH)
    real = dataclasses.replace(_panel(), manifest={"source": snapshot.PRICE_SOURCE})
    ctx = _ctx(repo, FakeLedger(), None, [])
    with pytest.raises(ValueError, match="uncounted"):
        asyncio.run(run_family(loaded, ctx, mode="synthetic", panel=real))
    out = asyncio.run(run_family(loaded, ctx, mode="synthetic", panel=real, replay=True))
    assert {v["status"] for v in out.values()} == {"completed"}


def test_a_run_that_fails_after_its_statistic_keeps_its_series(repo, saved_panel, monkeypatch):
    """Design 7.1: a run that computed a statistic and then failed still counts, so its series
    is stored and joins the selection universe."""

    def boom(*args, **kwargs):
        raise RuntimeError("evidence record failed")

    monkeypatch.setattr(runner_mod, "evidence_record", boom)
    ledger = FakeLedger()
    with pytest.raises(RuntimeError):
        _run(load_spec_from_head(repo, SPEC_PATH), _ctx(repo, ledger, saved_panel, []))
    assert set(ledger.status.values()) == {"failed"}
    first = next(iter(ledger.series))
    assert ledger.series[first] is not None  # the member that reached S5 kept its series


def _daily_spec_text():
    """_spec_text's daily twin: one panel_source member (no S1 reach), declared memory = history."""
    head, rest = _spec_text().split("members:\n", 1)
    tail = rest[rest.index("construction:") :]
    members = (
        "members:\n"
        "  - name: hd20\n"
        "    signal: src.intelligence.research.families.high_anchor.high_distance_member\n"
        "    panel_source: close\n"
        "    params: {window: 20, min_finite: 15}\n"
        "    slot_history_sessions: 20\n"
        "    declared_memory_rows: 20\n"
    )
    return (
        (
            head.replace("tf: 15m", 'tf: "1d"')
            .replace(f"bars_per_session: {BPS}", "bars_per_session: 1")
            .replace(
                'end_exclusive: "2012-01-01"',
                'end_exclusive: "2012-01-01"\n  total_return: {suspect_yield: 0.10}',
            )
        )
        + members
        + tail
    )


@pytest.mark.parametrize("daily", [True, False])
def test_run_family_passes_the_overlap_sessions_to_the_timing_test(tmp_path, monkeypatch, daily):
    """Todo 730: the call site is outside the battery code key, so a test pins the value the E17
    timing test receives: horizon - 1 (2 - 1) on daily bars, None on an intraday panel."""
    seen = []
    real = runner_mod.timing_test

    def spy(*args, **kwargs):
        seen.append((kwargs["bars_per_session"], kwargs["overlap_sessions"]))
        return real(*args, **kwargs)

    monkeypatch.setattr(runner_mod, "timing_test", spy)
    spec_path = tmp_path / SPEC_PATH
    spec_path.parent.mkdir(parents=True)
    spec_path.write_text(_daily_spec_text() if daily else _spec_text())
    loaded = load_spec_from_file(spec_path, root=tmp_path)
    panel = _panel()
    if daily:
        panel = dataclasses.replace(
            panel,
            tf="1d",
            bars_per_session=1,
            timestamps=panel.timestamps[::BPS],
            valid=panel.valid[::BPS],
            open=panel.open[::BPS],
            close=panel.close[::BPS],
            volume=panel.volume[::BPS],
        )
    ctx = RunContext(root=tmp_path, budget=BudgetConfig("test", 1, 0.05))
    out = asyncio.run(run_family(loaded, ctx, mode="synthetic", panel=panel))
    assert {v["status"] for v in out.values()} == {"completed"}, out
    assert seen and set(seen) == ({(1, 1)} if daily else {(BPS, None)})


def _with_total_return(repo, path):
    """The committed spec at `path` with a total_return panel, committed again."""
    text = (repo / path).read_text()
    anchor = 'end_exclusive: "2012-01-01"\n'
    assert anchor in text
    line = next(x for x in text.splitlines() if anchor.strip() in x)
    indent = line[: len(line) - len(line.lstrip())]
    text = text.replace(anchor, anchor + indent + "total_return: {suspect_yield: 0.10}\n", 1)
    (repo / path).write_text(text)
    _git(repo, "commit", "-q", "-a", "-m", "total return")


def _moved_distributions(monkeypatch):
    async def moved(*args):
        raise RunRefused("the distribution events moved")

    monkeypatch.setattr(runner_mod, "_require_current_distributions", moved)


def test_a_stale_snapshot_is_refused_before_the_ledger(repo, saved_panel, monkeypatch):
    _with_total_return(repo, SPEC_PATH)
    _moved_distributions(monkeypatch)
    ledger = FakeLedger()
    ctx = dataclasses.replace(_ctx(repo, ledger, saved_panel, []), snapshot=saved_panel, dsn="dsn")
    with pytest.raises(RunRefused, match="distribution events moved"):
        _run(load_spec_from_head(repo, SPEC_PATH), ctx)
    assert "start_runs" not in ledger.calls
