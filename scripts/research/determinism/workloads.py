"""Determinism workloads for the Arm 2 capture (todo 746): small, seeded, database-free runs of
research code paths that no sweep record covers. Each workload maps a seed to named float or int
arrays; the capture digests them and the replay recomputes them under another tree.

Run as `python -m scripts.research.determinism.workloads --out DIR [--ids a,b] [--module M]`: it
writes DIR/<workload>/<output>.npy and prints one JSON line {"modules": [...]} naming every
first-party module file it loaded, so the parent can check the code under test is the tree it
meant. Fixed seeds, no wall clock, no database.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

Outputs = dict[str, np.ndarray]
SEED = 746  # the todo number; the workloads' only seed


def _timing_e17(seed: int) -> Outputs:
    """The E17 timing statistic and its influence series on a seeded panel (runner path)."""
    from src.intelligence.research.timing import timing_influence, timing_series

    rng = np.random.default_rng(seed)
    n, m = 400, 24
    weights = rng.normal(size=(n, m))
    fwd = rng.normal(0, 0.01, (n, m))
    fwd[rng.random((n, m)) < 0.05] = np.nan
    has = rng.random(n) > 0.1
    trade = np.ones(n, dtype=bool)
    trade[:3] = False
    kw = dict(warmup_sessions=10, memory_sessions=5, min_history_sessions=60)
    series = timing_series(weights, fwd, has, trade, bars_per_session=1, **kw)
    influence, total, count = timing_influence(weights, fwd, has, trade, **kw)
    return {
        "timing_series": np.asarray(series, dtype=np.float64),
        "influence": np.asarray(influence, dtype=np.float64),
        "influence_total": np.asarray([total], dtype=np.float64),
        "influence_count": np.asarray([count], dtype=np.float64),
    }


def _persistent_hac(seed: int) -> Outputs:
    """The persistence-robust HAC mean test on a seeded series (statistics path)."""
    from src.intelligence.statistics.hac_persistence import persistent_mean_test

    series = np.random.default_rng(seed).normal(0.001, 0.02, 600)
    out = {}
    for lags in (0, 3):
        result = persistent_mean_test(series, lags)
        out[f"lags{lags}"] = np.asarray([result.t, result.p, float(result.lag)], dtype=np.float64)
    return out


def _digest_bytes(text: str) -> np.ndarray:
    """A text's sha256 as 32 uint8, so a structure (key paths, symbol names) is an array output."""
    return np.frombuffer(hashlib.sha256(text.encode()).digest(), dtype=np.uint8).copy()


def _leaves(node, path: str = "") -> list[tuple[str, float]]:
    """Every number of a JSON-clean record in key order, as (path, value); a string or None is a
    structure leaf (value NaN) so a record that gains or loses a field, or changes a short string
    (a verdict, a refusal reason, a name), changes the structure digest."""
    if isinstance(node, dict):
        return [x for k in sorted(node) for x in _leaves(node[k], f"{path}/{k}")]
    if isinstance(node, (list, tuple)):
        return [x for i, v in enumerate(node) for x in _leaves(v, f"{path}[{i}]")]
    if isinstance(node, bool | int | float | np.integer | np.floating):
        return [(path, float(node))]
    text = node if isinstance(node, str) and len(node) <= 200 else ""
    return [(f"{path}#{type(node).__name__}#{text}", float("nan"))]


# The record leaves no digest holds: they name the code, not a result, so a later tree moves them
# without moving a number. Exact paths, never a pattern; each must be a string.
EXCLUDED_LEAVES = frozenset(
    {
        "/schema",  # the evidence record's schema version
        "/power/power_code_key",  # a hash of the power sources, one family
        "/power/test_fam/power_code_key",  # the same, the two-family book
        "/power/test_fam_two/power_code_key",
    }
)


def _kept_leaves(record) -> list[tuple[str, float]]:
    """`_leaves` without EXCLUDED_LEAVES; a number at an excluded path raises."""
    kept = []
    for path, value in _leaves(record):
        name, is_text, _ = path.partition("#")
        if name not in EXCLUDED_LEAVES:
            kept.append((path, value))
        elif not is_text:
            raise ValueError(f"excluded leaf {name} holds a number: it cannot be left out")
    return kept


def _refused_by(error: Exception) -> str:
    """Which check refused: the raising function and the condition of the outermost `if` around
    the raise. Stable under a reworded message, moved lines and a branch added inside the check.
    Two raises under one outer condition share an identity."""
    frame = error.__traceback__
    while frame.tb_next is not None:
        frame = frame.tb_next
    code, line = frame.tb_frame.f_code, frame.tb_lineno
    guards = [
        node
        for node in ast.walk(ast.parse(Path(code.co_filename).read_text()))
        if isinstance(node, ast.If) and any(s.lineno <= line <= s.end_lineno for s in node.body)
    ]
    condition = ast.unparse(min(guards, key=lambda n: n.lineno).test) if guards else ""
    return f"{type(error).__name__}|{code.co_qualname}|{condition}"


def _record_outputs(name: str, record) -> Outputs:
    leaves = _kept_leaves(record)
    return {
        f"{name}_values": np.asarray([v for _, v in leaves], dtype=np.float64),
        f"{name}_structure": _digest_bytes("\n".join(p for p, _ in leaves)),
    }


SUSPECT_YIELD = 0.10  # the dividend suspect threshold the dividend tests use


def _total_return_grid(seed: int) -> Outputs:
    """panel.total_return over a seeded daily panel and dividend grid: events, a suspect split, a
    coverage hole with a re-entry, a name with no covered session and a late start."""
    from src.intelligence.research import dividends
    from src.intelligence.research.panel import daily_panel

    rng = np.random.default_rng(seed)
    n, m = 160, 7
    close = 50 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, m)), axis=0))
    opens = close * np.exp(rng.normal(0, 0.002, (n, m)))
    volume = rng.uniform(1e4, 1e6, (n, m))
    panel = daily_panel(close, opens=opens, volume=volume)
    yield_ = np.zeros((n, m))
    unconfirmed = np.zeros((n, m))
    covered = np.ones((n, m), dtype=bool)
    for j in range(m - 2):  # ordinary, confirmed events
        for k in rng.choice(np.arange(5, n - 5), size=3, replace=False):
            yield_[k, j] = rng.uniform(0.002, 0.03)
    yield_[70, 1], unconfirmed[70, 1] = 0.4, 0.4  # a suspect yield: splits the name
    covered[100:110, 2] = False  # a hole inside coverage: re-entry opens a segment
    covered[:30, 3] = False  # a late start
    covered[:, 5] = False  # no covered session: dropped
    yield_[50, 4], unconfirmed[50, 4] = 0.05, 0.05  # below the suspect threshold
    grid = dividends.DividendGrid(panel.symbols, yield_, unconfirmed, covered)
    out = dividends.total_return(panel, grid, SUSPECT_YIELD)
    result: Outputs = {
        "open": np.asarray(out.open, dtype=np.float64),
        "close": np.asarray(out.close, dtype=np.float64),
        "volume": np.asarray(out.volume, dtype=np.float64),
        "valid": np.asarray(out.valid, dtype=np.uint8),
        "symbols": _digest_bytes("|".join(out.symbols)),
    }
    result |= _record_outputs("manifest", out.manifest.get("total_return", {}))
    return result


def _battery_cells(seed: int) -> Outputs:
    """One simulate of the cheapest full-size cell of the daily-residual and the seasonality
    batteries (about 0.4 s and 0.3 s, one worker): their members' t and p per arm."""
    from src.intelligence.research import null_battery_daily_residual as daily
    from src.intelligence.research import null_battery_seasonality as seasonal

    out: Outputs = {}
    for label, module, cell in (
        ("daily", daily, "daily_gaussian"),
        ("seasonal", seasonal, "seasonal_gaussian"),
    ):
        scenario = next(c for c in module.scenarios() if c.name == cell)
        arms = module.simulate(scenario, seed)
        for arm in sorted(arms):
            out[f"{label}_{arm}"] = np.asarray(arms[arm], dtype=np.float64)
    return out


_FAMILY_BPS = 4
_FAMILY_SESSIONS = 400
_FAMILY_MEMBER = "src.intelligence.research.families.intraday_periodicity.same_slot_mean"


def _family_spec_text(
    bps: int = _FAMILY_BPS,
    horizon: int = 2,
    windows: tuple[int, int] = (1, 5),
    construction_extra: str = "",
    probe_sessions: int = 330,
) -> str:
    from src.intelligence.research.families.common import declared_memory_rows

    names = [f"lag{windows[0]}" if windows[0] == 1 else f"mean{windows[0]}", f"mean{windows[1]}"]
    return f"""kind: family
family: test_fam
prior_source: docs/plans/prereg.md
horizon: {horizon}
factor_spec: vintage_1
panel:
  universe: compute_eligible
  tf: 15m
  bars_per_session: {bps}
  start: "2010-01-01"
  end_exclusive: "2012-01-01"
members:
  - name: {names[0]}
    signal: {_FAMILY_MEMBER}
    params: {{window_sessions: {windows[0]}}}
    slot_history_sessions: {windows[0]}
    declared_memory_rows: {declared_memory_rows(windows[0], bps)}
  - name: {names[1]}
    signal: {_FAMILY_MEMBER}
    params: {{window_sessions: {windows[1]}}}
    slot_history_sessions: {windows[1]}
    declared_memory_rows: {declared_memory_rows(windows[1], bps)}
construction:
  name: rank_vol_neutral
  direction: 1
  coverage_floor: 20
  vol_window_sessions: 20
  vol_min_finite_fraction: 0.5
{construction_extra}scoring:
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
guards: {{seed: 3, n_random: 1, max_rows: 6, s1_probe_sessions: {probe_sessions}}}
costs: {{bps_low: 1.0, bps_high: 5.0}}
"""


def _family_panel(
    seed: int,
    m: int = 30,
    bps: int = _FAMILY_BPS,
    half_days: tuple[int, ...] = (),
    sessions: int = _FAMILY_SESSIONS,
):
    """`half_days`: sessions whose rows from bps // 2 + 1 on are padding (invalid, no bars)."""
    from src.intelligence.research.panel import Panel

    rng = np.random.default_rng(seed)
    n = sessions * bps
    groups = np.arange(m) % 5
    r = (
        rng.normal(0, 0.002, n)[:, None] * rng.uniform(0.5, 1.5, m)
        + rng.normal(0, 0.0015, (n, 5))[:, groups]
        + rng.normal(0, 0.001, (n, m))
    )
    close = 100 * np.exp(np.cumsum(r, axis=0))
    opens = close * np.exp(-0.3 * r)
    missing = rng.random((n, m)) < 0.02
    valid = np.ones(n, dtype=bool)
    for session in half_days:
        valid[session * bps + bps // 2 + 1 : (session + 1) * bps] = False
    missing |= ~valid[:, None]
    close[missing] = np.nan
    opens[missing] = np.nan
    days = np.datetime64("2010-01-04T14:30") + np.repeat(np.arange(sessions), bps) * np.timedelta64(
        1, "D"
    )
    ts = days + np.tile(np.arange(bps), sessions) * np.timedelta64(15, "m")
    return Panel(
        tf="15m",
        symbols=tuple(f"S{i}" for i in range(m)),
        timestamps=ts,
        bars_per_session=bps,
        valid=valid,
        open=opens,
        close=close,
        volume=np.where(missing, np.nan, 1e5),
        manifest={
            "start": "2010-01-01",
            "end_exclusive": "2012-01-01",
            "universe": "compute_eligible",
        },
    )


def _run_family(seed: int, segments=None) -> Outputs:
    import asyncio
    import tempfile

    from src.intelligence.research.runner import BudgetConfig, RunContext, run_family
    from src.intelligence.research.spec import load_spec_from_file

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "research/specs").mkdir(parents=True)
        spec_path = root / "research/specs/f.yaml"
        spec_path.write_text(_family_spec_text())
        loaded = load_spec_from_file(spec_path, root=root)
        extra = {} if segments is None else {"segments": segments}
        ctx = RunContext(root=root, budget=BudgetConfig("test", 1, 0.05), **extra)
        rows = asyncio.run(run_family(loaded, ctx, mode="synthetic", panel=_family_panel(seed)))
    out: Outputs = {}
    for member in sorted(rows):
        record = rows[member]["evidence"]
        if segments is None:
            record = {k: v for k, v in record.items() if k != "segments"}
        out |= _record_outputs(member, record)
        out[f"{member}_status"] = _digest_bytes(str(rows[member]["status"]))
    return out


_GATED_BPS = 26
_GATED_SESSIONS = 400  # fewer sessions fail the static-size gate on this noise level
_GATED_PROBE_SESSIONS = 100
_GATED_HALF_DAYS = (60, 110)  # sessions with a 13:00 close: rows 14 to 25 are padding
# (a label, the spec's horizon, member windows and construction lines): the auction-to-auction
# hold (opening slot, keep 0.1, horizon 26) and the opening plus closing slots at horizon 2
_GATED_RUNS = (
    ("hold", 26, (5, 20), "  keep: 0.1\n  trade_slots: [0]\n"),
    ("slots", 2, (1, 5), "  keep: 0.1\n  trade_slots: [0, 12]\n"),
)


def _runner_family_gated(seed: int) -> Outputs:
    """The family runner on a 26-row seeded panel with two half days, for a spec that sets
    construction.keep and trade_slots (todo 457): each member's evidence record, its weights
    file's sha256 and the weights file's arrays. The one workload that passes
    allow_gated_synthetic."""
    import asyncio
    import tempfile

    from src.intelligence.research.runner import BudgetConfig, RunContext, run_family
    from src.intelligence.research.spec import load_spec_from_file

    out: Outputs = {}
    panel = _family_panel(
        seed, m=24, bps=_GATED_BPS, half_days=_GATED_HALF_DAYS, sessions=_GATED_SESSIONS
    )
    for label, horizon, windows, extra in _GATED_RUNS:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "research/specs").mkdir(parents=True)
            spec_path = root / "research/specs/f.yaml"
            spec_path.write_text(
                _family_spec_text(_GATED_BPS, horizon, windows, extra, _GATED_PROBE_SESSIONS)
            )
            loaded = load_spec_from_file(spec_path, root=root)
            ctx = RunContext(root=root, budget=BudgetConfig("test", 1, 0.05))
            rows = asyncio.run(
                run_family(loaded, ctx, mode="synthetic", panel=panel, allow_gated_synthetic=True)
            )
            for member in sorted(rows):
                record = rows[member]["evidence"]
                out |= _record_outputs(f"{label}_{member}", record)
                out[f"{label}_{member}_status"] = _digest_bytes(str(rows[member]["status"]))
                held = np.load(root / record["weights_file"]["path"], allow_pickle=False)
                out[f"{label}_{member}_weights"] = held["weights"]
                out[f"{label}_{member}_timestamps"] = held["timestamps"].astype("int64")
                out[f"{label}_{member}_file_sha"] = _digest_bytes(record["weights_file"]["sha256"])
    return out


def _book_spec_text(family_path: str) -> str:
    return f"""kind: book
book: arm2_book
prior_source: docs/plans/prereg.md
families: [{family_path}]
combiner: {{window_sessions: 80, refit_sessions: 10, penalty: 1.0, min_obs: 200}}
construction:
  name: rank_vol_neutral
  direction: 1
  coverage_floor: 20
  vol_window_sessions: 5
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
power:
  planted_rank_ic: 0.05
  participation_ratio: 10.0
  n_common_factors: 3
  plant_lags_sessions: 5
  replicates: 2
  seed: 11
  calibration_panels: 1
  calibration_seed: 12
  calibration_tolerance: 0.01
"""


def _book_once(seed: int, two_families: bool = False):
    import asyncio
    import tempfile

    from src.intelligence.research.runner import BudgetConfig, RunContext, run_book
    from src.intelligence.research.spec import load_spec_from_file

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "research/specs").mkdir(parents=True)
        (root / "research/specs/f.yaml").write_text(_family_spec_text())
        paths = "research/specs/f.yaml"
        if two_families:  # the book's power is the minimum over its families (todo 562)
            (root / "research/specs/g.yaml").write_text(
                _family_spec_text().replace("family: test_fam", "family: test_fam_two")
            )
            paths += ", research/specs/g.yaml"
        book_path = root / "research/specs/book.yaml"
        book_path.write_text(_book_spec_text(paths))
        loaded = load_spec_from_file(book_path, root=root)
        ctx = RunContext(root=root, budget=BudgetConfig("test", 1, 0.05))
        return asyncio.run(
            run_book(loaded, ctx, mode="synthetic", panel=_family_panel(seed), power_replicates=2)
        )


def _runner_book(seed: int) -> Outputs:
    """The book runner end to end in synthetic mode on a seeded panel (runner.run_book, a path the
    family runner does not reach): once with the real power estimate (which refuses this panel as
    underpowered) and once with a fixed powered decision, as tests/unit/research/test_runner_book
    does, so the S8 book test runs. Each outcome record, every number in key order."""
    from src.intelligence.research import runner as runner_mod
    from src.intelligence.research.power import PowerDecision, PowerRun
    from src.intelligence.research.synthetic import CalibratedPlant

    def _no_clock(node):  # the real power estimate records its wall time, which never reproduces
        if isinstance(node, dict):
            return {k: _no_clock(v) for k, v in node.items() if k != "seconds"}
        if isinstance(node, list | tuple):
            return [_no_clock(v) for v in node]
        return node

    out: Outputs = {}
    refused = _book_once(seed)
    out |= _record_outputs("refused", _no_clock(refused["evidence"]))
    out["refused_status"] = _digest_bytes(str(refused["status"]))
    real = (runner_mod.synthetic.calibrate_plant, runner_mod.power.estimate_power)
    runner_mod.synthetic.calibrate_plant = lambda *a, **k: CalibratedPlant(0.1, 0.05, 0.001, 3)
    runner_mod.power.estimate_power = lambda problem, **k: PowerRun(
        PowerDecision(True, 60, 10, 100, 0.5, 70), (), 1.0
    )
    try:
        powered = _book_once(seed)
        double = _book_once(seed, two_families=True)
    finally:
        runner_mod.synthetic.calibrate_plant, runner_mod.power.estimate_power = real
    out |= _record_outputs("powered", powered["evidence"])
    out["powered_status"] = _digest_bytes(str(powered["status"]))
    out |= _record_outputs("double", double["evidence"])
    out["double_status"] = _digest_bytes(str(double["status"]))
    return out


def _runner_helpers(seed: int) -> Outputs:
    """Runner helpers the end-to-end runs reach only on special inputs: the S1 probe sub-panel of a
    panel that carries session-level optional arrays (sector PIT, membership), and the spec-tree
    refusal of the persistent timing statistic on a book. Outputs are the sliced arrays' values and
    the identity of the check that refused (`_refused_by`)."""
    import dataclasses
    import tempfile

    from src.intelligence.research.runner import (
        RunRefused,
        _check_spec_tree,
        _check_supported_subset,
        _sub_panel,
    )
    from src.intelligence.research.spec import load_spec_from_file

    panel = _family_panel(seed)
    sessions = panel.n_sessions
    rng = np.random.default_rng(seed)
    member = rng.random((sessions, len(panel.symbols))) > 0.2
    sector = rng.integers(-1, 3, (sessions, len(panel.symbols))).astype(np.int16)
    panel = dataclasses.replace(
        panel,
        member=member,
        sector_pit=sector,
        manifest=panel.manifest | {"sector_codes": ["a", "b", "c"]},
    )
    sub = _sub_panel(panel, 40)
    out: Outputs = {
        "sub_member": sub.member.astype(np.float64),
        "sub_sector": sub.sector_pit.astype(np.float64),
        "sub_close": sub.close,
    }
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "research/specs").mkdir(parents=True)
        (root / "research/specs/f.yaml").write_text(_family_spec_text())
        book = root / "research/specs/book.yaml"
        book.write_text(
            _book_spec_text("research/specs/f.yaml").replace(
                "timing_statistic: e17", "timing_statistic: e17_persistent"
            )
        )
        loaded = load_spec_from_file(book, root=root)
        try:
            _check_spec_tree(loaded)
            message = "accepted"
        except RunRefused as error:
            message = _refused_by(error)
        family = load_spec_from_file(root / "research/specs/f.yaml", root=root)
        try:
            _check_supported_subset(family.model, None)
            subset = "accepted"
        except RunRefused as error:
            subset = _refused_by(error)
    out["refusal"] = _digest_bytes(message)
    out["subset"] = _digest_bytes(subset)
    return out


def _runner_family(seed: int) -> Outputs:
    """The family runner end to end on a seeded synthetic panel, no segments settings: each
    member's evidence record (every number, in key order)."""
    return _run_family(seed)


def _runner_family_segments(seed: int) -> Outputs:
    """The same run with the 747 segments settings: the record carries its segments block (K
    code; absent on a tree before it, where this workload is not registered)."""
    from src.intelligence.research.segments import SegmentConfig

    config = SegmentConfig(
        liquidity_window_sessions=20,
        idio_vol_window_sessions=20,
        min_names=5,
        min_tested_sessions=30,
    )
    return _run_family(seed, segments=config)


def _panel_fields(seed: int) -> Outputs:
    """A seeded daily panel saved, loaded and column-selected through panel.py; where the Panel
    carries the short interest fields (slot K) they ride along, per-session rows and all."""
    import dataclasses
    import tempfile

    from src.intelligence.research import panel as panel_mod

    rng = np.random.default_rng(seed)
    n, m = 60, 5
    close = 20 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, m)), axis=0))
    base = panel_mod.daily_panel(close, opens=close * 0.999, volume=rng.uniform(1e3, 1e5, (n, m)))
    names = {f.name for f in dataclasses.fields(panel_mod.Panel)}
    extra = {}
    if {"short_interest_level", "short_interest_change"} <= names:
        level = rng.uniform(0.5, 9.0, (n, m))
        level[rng.random((n, m)) < 0.1] = np.nan
        extra = {"short_interest_level": level, "short_interest_change": level * 0.1}
    base = dataclasses.replace(base, **extra)
    with tempfile.TemporaryDirectory() as tmp:
        loaded = panel_mod.load(panel_mod.save(base, Path(tmp)))
    chosen = panel_mod.select_symbols(loaded, [base.symbols[1], base.symbols[3]])
    out: Outputs = {}
    for label, p in (("loaded", loaded), ("chosen", chosen)):
        for name in ("open", "close", "volume", *extra):
            out[f"{label}_{name}"] = np.asarray(getattr(p, name), dtype=np.float64)
    return out


def _short_interest_panel(seed: int) -> Outputs:
    """The short interest panel path without a database: seeded version rows (revisions and a
    stale name) through versions_from_rows, the next-open decision times, and panel_arrays."""
    from datetime import UTC, datetime, timedelta

    from src.intelligence.research import short_interest_source as source
    from src.intelligence.research.snapshot import decision_times

    rng = np.random.default_rng(seed)
    symbols = [f"S{i}" for i in range(6)]
    sessions = np.array("2024-01-02", dtype="datetime64[D]") + np.arange(0, 260)
    sessions = sessions[np.is_busday(sessions)]
    rows = []
    for sym in symbols[:5]:  # the sixth name has no version at all
        settle = np.datetime64("2023-12-15")
        while settle < np.datetime64("2024-12-31"):
            published = datetime(*(settle + 8).astype(object).timetuple()[:3], 22, 0, tzinfo=UTC)
            level = float(rng.uniform(0.5, 9.0))
            rows.append((sym, settle.astype(object), published, level))
            if rng.random() < 0.2:  # a revision, published later
                rows.append(
                    (sym, settle.astype(object), published + timedelta(days=3), level * 1.1)
                )
            settle = settle + 15
    versions = dict(zip(symbols, source.versions_from_rows(rows, symbols), strict=True))
    level, change = source.panel_arrays(decision_times(sessions), symbols, versions)
    return {
        "level": np.asarray(level, dtype=np.float64),
        "change": np.asarray(change, dtype=np.float64),
    }


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:
        return False


WORKLOADS: dict[str, Callable[[int], Outputs]] = {
    "timing_e17": _timing_e17,
    "persistent_hac": _persistent_hac,
    "total_return_grid": _total_return_grid,
    "battery_cells": _battery_cells,
    "runner_family": _runner_family,
    "panel_fields": _panel_fields,
    "runner_book": _runner_book,
    "runner_helpers": _runner_helpers,
}
# The modules each workload must reach: the one-ulp mutation check (mutation_check.py) edits a float
# literal of each and requires the replay to change, so a module no workload exercises is refused.
_R = "src/intelligence/research/"
COVERED: dict[str, tuple[str, ...]] = {
    "timing_e17": (f"{_R}timing.py",),
    "persistent_hac": ("src/intelligence/statistics/hac_persistence.py",),
    "total_return_grid": (f"{_R}dividends.py::total_return",),
    "battery_cells": (
        f"{_R}null_battery_daily_residual.py::_arms",
        f"{_R}null_battery_seasonality.py::_arms",
    ),
    "runner_family": (
        f"{_R}runner.py::compute_residuals",
        f"{_R}evaluate.py",
        f"{_R}construction.py",
        f"{_R}spec.py",
    ),
    "panel_fields": (f"{_R}panel.py",),
    "runner_book": (f"{_R}runner.py::run_book",),
    "runner_helpers": (f"{_R}runner.py::_sub_panel",),
}
# Workloads of code a tree may not have yet: registered only where the module exists, so a capture
# on the tree before slot K covers what it has and a capture on the K head adds these.
if _has("src.intelligence.research.segments"):
    WORKLOADS["runner_family_segments"] = _runner_family_segments
    COVERED["runner_family_segments"] = (f"{_R}segments.py",)
if _has("src.intelligence.research.keep_gate"):
    WORKLOADS["runner_family_gated"] = _runner_family_gated
    COVERED["runner_family_gated"] = (f"{_R}keep_gate.py",)
if _has("src.intelligence.research.short_interest_source"):
    WORKLOADS["short_interest_panel"] = _short_interest_panel
    COVERED["short_interest_panel"] = (
        f"{_R}families/short_interest.py",
        f"{_R}short_interest_source.py",
    )


def run(
    out: Path, ids: list[str], module: str | None = None, seed: int = SEED, recorder=None
) -> dict:
    """Run the workloads; `recorder` is a started linecov.Recorder when line coverage is wanted."""
    registry = importlib.import_module(module).WORKLOADS if module else WORKLOADS
    for workload in ids:
        directory = out / workload
        directory.mkdir(parents=True, exist_ok=True)
        for name, array in sorted(registry[workload](seed).items()):
            np.save(directory / f"{name}.npy", np.ascontiguousarray(array), allow_pickle=False)
    files = sorted(
        {
            str(Path(getattr(mod, "__file__", "") or "").resolve())
            for key, mod in list(sys.modules.items())
            if key.split(".")[0] in {"src", "services", "scripts"}
            and getattr(mod, "__file__", None)
        }
    )
    report: dict = {"modules": files}
    if recorder is not None:
        report["lines"] = recorder.stop()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ids", default="")
    parser.add_argument("--module", default=None)
    parser.add_argument("--cover", action="store_true", help="record executed lines of src/")
    args = parser.parse_args(argv)
    recorder = None
    if args.cover:  # before the registry import, so import-time lines of src files are recorded
        from scripts.research.determinism.linecov import Recorder

        recorder = Recorder(Path.cwd())
        recorder.start()
    registry = importlib.import_module(args.module).WORKLOADS if args.module else WORKLOADS
    ids = [i for i in args.ids.split(",") if i] or sorted(registry)
    print(json.dumps(run(args.out, ids, args.module, recorder=recorder)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
