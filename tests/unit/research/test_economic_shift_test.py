# ruff: noqa: F811  (fixtures imported from test_runner_book are used as arguments)
"""The one-session shift test (plan 184-14 task 2, 184-REVIEWS row 7): economic releases moved one
NYSE session later, the members recomputed and the book rescored, recorded as `shift_test` beside
the unshifted verdict.

`shift_calendar`: the panel transform on a real economic member. `shift_test`: the record and its
wiring through run_family and run_book. A synthetic economic member holds one value per row for
every symbol, so under the `centred` signal its alpha is zero and the statistic is degenerate; the
wiring tests therefore stand an identity shift in for the economic members (patched below) and
check the plumbing, which is exact: an unmoved column rescored through the same path gives the
unshifted statistic bit for bit. `unchanged` and `absent` pin the other fields.
"""

import asyncio
import json
from datetime import date

import numpy as np
import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.research import (
    clock,
    economic_inputs,
    null_battery_persistent,
    snapshot,
    static_sizes,
)
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.evidence import evidence_record, shift_test_record
from src.intelligence.research.runner import BudgetConfig, RunContext, run_book, run_family
from src.intelligence.research.spec import CostSpec, LoadedSpec, load_spec_from_file
from src.intelligence.statistics.hac import HacTestResult
from tests.unit.research.test_economic_runner import econ_spec, snapshot_with_series
from tests.unit.research.test_runner_book import (  # noqa: F401  (fixtures)
    BOOK_PATH,
    _book_text,
    fast_power,
)
from tests.unit.research.test_runner_evidence import PERIODS, TIMING
from tests.unit.research.test_runner_feature_members import attach, feature_name, manifest_for
from tests.unit.research.test_runner_feature_members import spec_of as feature_spec_of
from tests.unit.research.test_runner_feature_spec import feature_member
from tests.unit.research.test_runner_order import SPEC_PATH, _git, _panel, _spec_text

SHIFT_KEYS = {"shift", "t", "p", "mean", "delta_t", "delta_mean"}


# --- shift_calendar: the panel transform ---------------------------------------------------


def _session_days(panel):
    return np.repeat(snapshot.session_dates(panel), panel.bars_per_session)


def test_shift_calendar_lands_each_release_on_the_next_sessions_close(tmp_path):
    spec = econ_spec(max_age=3)
    panel, _, released = snapshot_with_series(tmp_path)
    m = spec.members[0]
    shifted = runner_mod._shifted_economic_panel(spec, panel)
    base = runner_mod.member_index(spec, m, panel)
    moved = runner_mod.member_index(spec, m, shifted)
    assert np.array_equal(base.src_closes, released)
    # every release is the close of a book session here, so it moves to the next book row's close
    rows = np.searchsorted(panel.closes_at, released)
    assert np.array_equal(moved.src_closes, panel.closes_at[rows + 1])
    assert np.array_equal(
        moved.src_closes,
        economic_inputs.shift_one_session(released, panel.closes_at, _session_days(panel)),
    )


def test_shift_calendar_reads_each_value_one_session_later(tmp_path):
    spec = econ_spec(max_age=3)
    panel, values, released = snapshot_with_series(tmp_path)
    m = spec.members[0]
    shifted = runner_mod._shifted_economic_panel(spec, panel)
    now = runner_mod.member_input(spec, m, panel, panel.close)
    later = runner_mod.member_input(spec, m, shifted, panel.close)
    first = int(np.searchsorted(panel.closes_at, released[0], side="left"))
    assert now[first, 0] == values[0]
    assert np.isnan(later[first, 0])
    assert later[first + 1, 0] == values[0]
    # a value still ages out max_age_sessions after the shifted release, one row later than before
    assert now[first + 3, 0] == values[0] and np.isnan(now[first + 4, 0])
    assert later[first + 4, 0] == values[0] and np.isnan(later[first + 5, 0])


def test_shift_calendar_leaves_the_unshifted_panel_untouched(tmp_path):
    spec = econ_spec(max_age=3)
    panel, _, released = snapshot_with_series(tmp_path)
    m = spec.members[0]
    runner_mod.member_index(spec, m, panel)
    cached = dict(panel.sources.cache)
    shifted = runner_mod._shifted_economic_panel(spec, panel)
    assert shifted.sources is not panel.sources
    assert panel.sources.cache.keys() == cached.keys()
    assert np.array_equal(panel.sources.array("econ__DGS10__available_at"), released)
    assert shifted.close is panel.close and shifted.closes_at is panel.closes_at


def test_the_shift_needs_the_panels_sources_and_clock():
    spec = econ_spec()
    bare = _panel()
    with pytest.raises(runner_mod.RunRefused, match="input sources"):
        runner_mod._shifted_economic_panel(spec, bare)


# --- shift_test: the record -----------------------------------------------------------------


def test_shift_test_record_is_the_shifted_statistic_and_its_change():
    base = HacTestResult(0.010, 0.002, 5.0, 1e-6, 8, 3000)
    shifted = HacTestResult(0.002, 0.004, 0.5, 0.31, 8, 3000)
    rec = shift_test_record(base, shifted)
    assert set(rec) == SHIFT_KEYS and rec["shift"] == "one_session"
    assert (rec["t"], rec["p"], rec["mean"]) == (0.5, 0.31, 0.002)
    assert rec["delta_t"] == pytest.approx(-4.5) and rec["delta_mean"] == pytest.approx(-0.008)


def _record(**kw):
    return evidence_record(
        TIMING,
        None,
        kind="evidence",
        subject="s",
        n_shifts=0,
        power=None,
        static_sizes={},
        coverage={},
        turnover=1.0,
        costs=CostSpec(bps_low=1.0, bps_high=5.0),
        hashes={},
        guards={},
        sub_periods=PERIODS,
        **kw,
    )


def test_absent_shift_test_leaves_the_record_bit_identical():
    plain = _record()
    assert "shift_test" not in plain
    assert _record(shift_test=None) == plain
    block = shift_test_record(TIMING.hac, TIMING.hac)
    with_block = _record(shift_test=block)
    assert with_block["shift_test"] == json.loads(json.dumps(block))
    assert {k: v for k, v in with_block.items() if k != "shift_test"} == plain


# --- run_family and run_book wiring ---------------------------------------------------------


@pytest.fixture
def identity_shift(monkeypatch):
    """Every member counts as economic and its shift moves nothing: the plumbing alone."""
    monkeypatch.setattr(runner_mod, "_economic_members", lambda spec: list(spec.members))
    monkeypatch.setattr(runner_mod, "_shifted_economic_panel", lambda spec, panel: panel)


def _family_run(tmp_path, monkeypatch):
    open_gate = static_sizes.StaticGate("test", 1, (1.0,), (1.0,))
    monkeypatch.setattr(null_battery_persistent, "static_gate", lambda certificates=None: open_gate)
    sessions = sorted(nyse_sessions(date(2010, 1, 4), date(2011, 12, 30)))
    n, m = len(sessions), 30
    rng = np.random.default_rng(4)
    r = rng.normal(0, 0.01, (n, m))
    close = 100 * np.exp(np.cumsum(r, axis=0))
    ts = np.array(sessions, dtype="datetime64[D]")
    valid = np.ones(n, dtype=bool)
    book = panel_mod.Panel(
        tf="1d",
        symbols=tuple(f"S{i:02d}" for i in range(m)),
        timestamps=ts,
        bars_per_session=1,
        valid=valid,
        open=close * np.exp(-0.3 * r),
        close=close,
        volume=np.full((n, m), 1e5),
        manifest={
            "start": "2010-01-04",
            "end_exclusive": "2012-01-03",
            "universe": "compute_eligible",
            **manifest_for("1d"),
        },
        closes_at=clock.closes_at(ts, valid, "1d", 1),
    )
    feature = np.vstack([r[1:], np.full((1, m), np.nan)]).astype(np.float32)
    panel = attach(book, tmp_path, {feature_name("1d"): feature})
    loaded = LoadedSpec(
        "research/specs/f.yaml", feature_spec_of([feature_member("f1")]), "", "h", None
    )
    ctx = RunContext(root=tmp_path, budget=BudgetConfig("test", 1, 0.05))
    out = asyncio.run(run_family(loaded, ctx, mode="synthetic", panel=panel))
    assert out["f1"]["status"] == "completed", out["f1"]
    return out["f1"]["evidence"]


def test_family_run_without_an_economic_member_has_no_shift_test_absent(tmp_path, monkeypatch):
    assert "shift_test" not in _family_run(tmp_path, monkeypatch)


def test_family_shift_test_of_an_unmoved_column_is_the_unshifted_statistic(
    tmp_path, monkeypatch, identity_shift
):
    rec = _family_run(tmp_path, monkeypatch)
    block, decision = rec["shift_test"], rec["decision"]
    assert set(block) == SHIFT_KEYS and block["shift"] == "one_session"
    assert (block["t"], block["p"], block["mean"]) == (
        decision["t"],
        decision["p"],
        decision["mean_session_pnl"],
    )
    assert block["delta_t"] == 0 and block["delta_mean"] == 0


def test_family_unchanged_the_shift_test_alters_no_other_field(
    tmp_path, monkeypatch, identity_shift
):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    with_test = _family_run(tmp_path / "a", monkeypatch)
    monkeypatch.setattr(runner_mod, "shift_test_record", lambda base, shifted: None)
    without = _family_run(tmp_path / "b", monkeypatch)
    assert "shift_test" not in without
    assert {k: v for k, v in with_test.items() if k != "shift_test"} == without


def _book_repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "research/specs").mkdir(parents=True)
    (tmp_path / "src/intelligence").mkdir(parents=True)
    (tmp_path / SPEC_PATH).write_text(_spec_text())
    (tmp_path / BOOK_PATH).write_text(_book_text())
    (tmp_path / "src/intelligence/x.py").write_text("X = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def _book_run(repo):
    loaded = load_spec_from_file(repo / BOOK_PATH, root=repo)
    ctx = RunContext(root=repo, budget=BudgetConfig("test", 1, 0.05))
    return asyncio.run(run_book(loaded, ctx, mode="synthetic", panel=_panel(), power_replicates=2))


def test_book_run_without_an_economic_member_has_no_shift_test_absent(tmp_path, fast_power):
    assert "shift_test" not in _book_run(_book_repo(tmp_path))["evidence"]


def test_book_shift_test_of_an_unmoved_stack_is_the_unshifted_statistic(
    tmp_path, fast_power, identity_shift
):
    rec = _book_run(_book_repo(tmp_path))["evidence"]
    block, decision = rec["shift_test"], rec["decision"]
    assert set(block) == SHIFT_KEYS
    assert (block["t"], block["mean"]) == (decision["t"], decision["mean_session_pnl"])
    assert block["delta_t"] == 0 and block["delta_mean"] == 0


def test_book_unchanged_the_shift_test_alters_no_other_field(
    tmp_path, fast_power, monkeypatch, identity_shift
):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    with_test = _book_run(_book_repo(tmp_path / "a"))["evidence"]
    monkeypatch.setattr(runner_mod, "shift_test_record", lambda base, shifted: None)
    without = _book_run(_book_repo(tmp_path / "b"))["evidence"]
    assert {k: v for k, v in with_test.items() if k != "shift_test"} == without
