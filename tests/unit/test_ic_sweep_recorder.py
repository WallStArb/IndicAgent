"""IC sweep recorder (todo 671, ledger 2026-11-24i): spec identity, series and direction, the
purge, the declared n_looks, resumability, and the per-session measurement. The ledger SQL has
its own tests (tests/unit/research/test_ledger_sweep_block.py)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest
import structlog

from services import ic_sweep_recorder as rec
from src.intelligence.measure.session_ic import session_rank_ic
from src.intelligence.research.ledger import AttemptSeries, LedgerRefusal

OOS = datetime(2025, 12, 24, 5, 15, tzinfo=UTC)


def _spec(**overrides):
    base = dict(
        tf="1d",
        horizon=5,
        direction="long",
        min_names=30,
        oos_start=OOS,
        panels_key="p",
        features_key="f",
        feature_names=["b", "a"],
        min_bar_fraction=None,
    )
    return rec.block_spec(**{**base, **overrides})


def test_spec_hash_moves_with_every_input_and_not_with_name_order():
    base = _spec()
    assert base == _spec(feature_names=["a", "b"])  # order does not matter
    assert base[2] != _spec(direction="short")[2]
    for change in (
        {"horizon": 1},
        {"min_names": 31},
        {"panels_key": "q"},
        {"features_key": "g"},
        {"feature_names": ["a"]},
    ):
        assert base[2] != _spec(**change)[2], change
    assert base[0].startswith("research/sweeps/1d_h5_long_") and base[0].endswith(".json")
    with pytest.raises(ValueError):
        _spec(direction="both")


def test_series_keeps_tested_sessions_and_short_is_the_negation():
    days = np.array(["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-06"], dtype="datetime64[D]")
    ic = np.array([0.1, np.nan, -0.2, 0.3])
    long = rec.cell_series(days, ic, direction="long", oos_start=OOS)
    short = rec.cell_series(days, ic, direction="short", oos_start=OOS)
    assert list(long.sessions) == [days[0], days[2], days[3]]
    np.testing.assert_array_equal(long.values, [0.1, -0.2, 0.3])
    np.testing.assert_array_equal(short.values, -long.values)
    assert rec.cell_series(days, np.full(4, np.nan), direction="long", oos_start=OOS) is None


def test_series_reaching_oos_start_is_refused():
    days = np.array(["2025-12-22", "2025-12-24"], dtype="datetime64[D]")
    with pytest.raises(ValueError, match="oos_start"):
        rec.cell_series(days, np.array([0.1, 0.2]), direction="long", oos_start=OOS)


def test_evidence_carries_the_cell_and_the_hac_disclosure():
    series = AttemptSeries(
        np.arange("2020-01-01", "2020-03-01", dtype="datetime64[D]"),
        np.random.default_rng(1).standard_normal(60) * 0.02 + 0.01,
    )
    ev = rec.cell_evidence(feature="f", tf="1d", horizon=5, direction="long", series=series)
    assert ev["cell"] == {"feature": "f", "tf": "1d", "horizon": 5, "direction": "long"}
    assert ev["decision"]["n_sessions"] == 60 and "t" in ev["decision"] and "p" in ev["decision"]


class FakeLedger:
    def __init__(self, recorded=()):
        self.recorded = set(recorded)
        self.blocks: list[tuple] = []

    async def has_real_run(self, digest):
        return digest in self.recorded

    async def record_sweep_block(self, request, cells):
        self.blocks.append((request, cells))
        return {name: "run" for name in cells}


def _measurement():
    sessions = np.arange("2020-01-01", "2020-01-11", dtype="datetime64[D]")
    ic = np.random.default_rng(2).standard_normal((10, 3)) * 0.05
    ic[:, 2] = np.nan  # a column with no tested session
    return rec.Measurement(
        sessions=sessions,
        names=("a", "b", "c"),
        ic={1: ic, 5: ic * 2},
        panels_key="p",
        features_key="f",
        excluded_no_concept=("zz",),
        excluded_inadmissible=(),
    )


def _record(ledger, m, **kw):
    args = dict(
        tf="1d",
        horizons=(1, 5),
        min_names=30,
        oos_start=OOS,
        vintage="v",
        code_commit="c" * 40,
        declared_n_looks=8,
        dry_run=False,
        earlier=(),
    )
    return asyncio.run(rec.record_blocks(ledger, m, **{**args, **kw}))


def test_two_attempts_per_cell_per_horizon_and_unmeasured_are_reported():
    ledger = FakeLedger()
    report = _record(ledger, _measurement())
    assert report["recorded"] == 8 and report["attempts_to_record"] == 8  # 2 cells x 2 x 2
    assert len(ledger.blocks) == 4
    assert report["unmeasured"] == {"1": ["c"], "5": ["c"]}
    assert report["excluded_no_concept"] == ["zz"]
    directions = [b[0].spec_path.split("_")[1:3] for b in ledger.blocks]
    assert sorted(d[1] for d in directions) == ["long", "long", "short", "short"]
    long = next(c for r, c in ledger.blocks if "_h1_long_" in r.spec_path)["a"][0]
    short = next(c for r, c in ledger.blocks if "_h1_short_" in r.spec_path)["a"][0]
    np.testing.assert_array_equal(short.values, -long.values)


def test_declared_n_looks_must_equal_the_attempts_before_any_write():
    ledger = FakeLedger()
    with pytest.raises(LedgerRefusal, match="declared n_looks 7"):
        _record(ledger, _measurement(), declared_n_looks=7)
    with pytest.raises(LedgerRefusal, match="declared n_looks None"):
        _record(ledger, _measurement(), declared_n_looks=None)
    assert ledger.blocks == []


def test_dry_run_writes_nothing_and_needs_no_declaration():
    ledger = FakeLedger()
    report = _record(ledger, _measurement(), dry_run=True, declared_n_looks=None)
    assert ledger.blocks == [] and report["recorded"] == 0 and report["attempts_to_record"] == 8
    # the dry run prints what the ledger line must say: the declaration it needs, the declared
    # value (none here), and the columns left out (no concept row, nothing measured)
    assert report["batch_attempts"] == 8 and report["declared_n_looks"] is None
    assert report["excluded_no_concept"] == ["zz"] and report["unmeasured"] == {
        "1": ["c"],
        "5": ["c"],
    }


def test_todo_690_two_dry_runs_compare_different_when_one_ic_value_moves():
    """Pilot gate (b) compares two dry-run reports byte for byte; before todo 690 the report held
    counts and names only, so a changed IC value compared identical."""
    from src.core.canonical_json import canonical_json

    def dry(m):
        return canonical_json(_record(FakeLedger(), m, dry_run=True, declared_n_looks=None))

    base = _measurement()
    assert dry(base) == dry(_measurement())  # same inputs, same bytes
    moved_ic = {h: v.copy() for h, v in base.ic.items()}
    moved_ic[5][3, 0] += 1e-12
    moved = dry(rec.Measurement(**{**base.__dict__, "ic": moved_ic}))
    assert moved != dry(base)
    respec = dry(rec.Measurement(**{**base.__dict__, "features_key": "g"}))  # same values
    assert respec != dry(base)
    blocks = _record(FakeLedger(), base, dry_run=True, declared_n_looks=None)["blocks"]
    assert [(b["horizon"], b["direction"], b["cells"]) for b in blocks] == [
        (1, "long", 2),
        (1, "short", 2),
        (5, "long", 2),
        (5, "short", 2),
    ]


def test_todo_690_series_digest_ignores_cell_order_and_sees_every_part():
    days = np.array(["2020-01-02", "2020-01-03"], dtype="datetime64[D]")
    a = AttemptSeries(sessions=days, values=np.array([0.1, -0.2]))
    b = AttemptSeries(sessions=days, values=np.array([0.3, 0.4]))
    digest = rec.series_digest({"a": a, "b": b})
    assert digest == rec.series_digest({"b": b, "a": a})
    later = AttemptSeries(sessions=days + 1, values=a.values)
    assert digest != rec.series_digest({"a": later, "b": b})  # a session moved
    assert digest != rec.series_digest({"a2": a, "b": b})  # a name changed
    assert digest != rec.series_digest({"a": a})  # a cell dropped


def test_each_recorded_block_counts_its_blocks_and_cells(monkeypatch):
    class _Counter:
        def __init__(self):
            self.calls = []

        def add(self, value, attrs):
            self.calls.append((value, attrs))

    blocks, cells = _Counter(), _Counter()
    monkeypatch.setattr(rec, "IC_SWEEP_BLOCKS_RECORDED_TOTAL", blocks)
    monkeypatch.setattr(rec, "IC_SWEEP_CELLS_RECORDED_TOTAL", cells)
    _record(FakeLedger(), _measurement())
    assert len(blocks.calls) == 4 and all(v == 1 for v, _ in blocks.calls)
    assert sum(v for v, _ in cells.calls) == 8
    assert {a["direction"] for _, a in blocks.calls} == {"long", "short"}


def test_a_recorded_block_is_skipped_and_the_declaration_is_the_whole_batch():
    first = FakeLedger()
    _record(first, _measurement())
    done = {r.spec_hash for r, _ in first.blocks[:2]}
    ledger = FakeLedger(recorded=done)
    with pytest.raises(LedgerRefusal, match="batch of 8 attempts"):
        _record(ledger, _measurement(), declared_n_looks=4)  # the remaining count is not the batch
    report = _record(ledger, _measurement(), declared_n_looks=8)
    assert report["attempts_already_recorded"] == 4 and report["recorded"] == 4
    assert report["batch_attempts"] == 8 and len(ledger.blocks) == 2


def test_a_finished_batch_needs_no_declaration():
    everything = FakeLedger()
    _record(everything, _measurement())
    done = FakeLedger(recorded={r.spec_hash for r, _ in everything.blocks})
    report = _record(done, _measurement(), declared_n_looks=None)
    assert report["recorded"] == 0 and done.blocks == []


def test_evidence_without_a_defined_hac_statistic_still_records():
    flat = AttemptSeries(
        np.arange("2020-01-01", "2020-01-05", dtype="datetime64[D]"), np.full(4, 0.01)
    )
    ev = rec.cell_evidence(feature="f", tf="1d", horizon=1, direction="long", series=flat)
    assert ev["decision"] == {"n_sessions": 4}


# --- measure: the per-session IC on a session's one grid ---------------------------------


def _session(n=8, m=40, k=4, horizons=(1, 2)):
    rng = np.random.default_rng(5)
    feats = rng.standard_normal((n, m, k))
    targets = {h: 0.2 * feats[:, :, 0] + rng.standard_normal((n, m)) for h in horizons}
    exists = np.ones((n, m), dtype=bool)
    grid = SimpleNamespace(
        timestamps=np.array([f"2020-01-0{i + 1}" for i in range(n)], dtype="datetime64[ns]"),
        valid_grid=lambda: exists,
    )
    ctx = SimpleNamespace(
        panels=[SimpleNamespace(bars_per_session=1)],
        grid=grid,
        present=exists,
        stack=lambda h: SimpleNamespace(targets=targets[h]),
    )
    names = [f"f{i}" for i in range(k)]
    session = SimpleNamespace(
        ctx=ctx,
        names=names,
        run=SimpleNamespace(apr={rec._BLOCK_COLUMNS_KEY: 2}, horizons=horizons),
        fetch=lambda block: feats[:, :, [int(b[1:]) for b in block]],
    )
    return session, feats, targets, exists


def test_measure_matches_the_pure_function_for_any_block_width(monkeypatch):
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "p")
    session, feats, targets, exists = _session()
    got = rec.measure(session, {"f0", "f1", "f2", "f3", "other"}, min_names=5)
    assert got.names == ("f0", "f1", "f2", "f3")
    for h in (1, 2):
        np.testing.assert_array_equal(
            got.ic[h], session_rank_ic(feats, targets[h], exists, min_names=5)
        )
    session.run.apr[rec._BLOCK_COLUMNS_KEY] = 4
    again = rec.measure(session, {"f0", "f1", "f2", "f3"}, min_names=5)
    for h in (1, 2):
        np.testing.assert_array_equal(got.ic[h], again.ic[h])
    assert got.features_key == again.features_key


def test_measure_logs_one_line_per_block_with_its_fetch_and_per_horizon_rank_seconds(monkeypatch):
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "p")
    session, *_ = _session(n=8, m=40, k=4, horizons=(1, 2))
    with structlog.testing.capture_logs() as logs:
        rec.measure(session, {"f0", "f1", "f2", "f3"}, min_names=5)
    lines = [line for line in logs if line["event"] == "ic_sweep_recorder.block_measured"]
    assert [(line["block"], line["of"], line["columns"], line["rows"]) for line in lines] == [
        (1, 2, 2, 8 * 40),
        (2, 2, 2, 8 * 40),
    ]
    assert all(set(line["rank_seconds"]) == {"1", "2"} for line in lines)
    assert all(
        line["fetch_seconds"] >= 0 and line["seconds"] >= line["fetch_seconds"] for line in lines
    )


def test_measure_excludes_columns_without_a_feature_concept(monkeypatch):
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "p")
    session, *_ = _session()
    got = rec.measure(session, {"f0", "f2"}, min_names=5)
    assert got.names == ("f0", "f2") and got.excluded_no_concept == ("f1", "f3")


def test_measure_excludes_columns_s0_refuses_as_members(monkeypatch):
    """Path dependent, builder pass-through and regime columns add no attempts (todo 674 R2, B1j)."""
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "p")
    session, *_ = _session()
    origins = {"f0": "price", "f1": "price", "f2": "regime", "f3": "price"}
    registry = SimpleNamespace(
        by_output=lambda n: SimpleNamespace(origin=origins[n]),
        is_path_dependent=lambda n: n == "f0",
        is_anchored_member=lambda n: False,
        builder_path_dependent_source=lambda n: ("src", "why") if n == "f1" else None,
    )
    got = rec.measure(session, {"f0", "f1", "f2", "f3"}, min_names=5, registry=registry)
    assert got.names == ("f3",)
    assert got.excluded_inadmissible == ("f0", "f1", "f2")


def test_an_intraday_clock_is_refused():
    session, *_ = _session()
    session.ctx.panels[0].bars_per_session = 78
    with pytest.raises(ValueError, match="1d clock"):
        rec.measure(session, {"f0"}, min_names=5)


# --- the intraday path: session mean of the per-bar IC, in time chunks -------------------------


def test_the_1d_spec_hash_is_pinned_and_the_intraday_spec_is_a_different_space():
    """The 1d blob is byte for byte what it was before the intraday path (value from main at
    e99fbcbde); an intraday spec carries its statistic and floor and hashes elsewhere."""
    assert _spec()[2] == "d960a3fe39498363fe9bc7a38b6af003f4943bdb87e118fc9841078e57c82ef8"
    intraday = _spec(tf="5m", min_bar_fraction=0.2)
    assert intraday[2] != _spec(tf="5m")[2]
    assert '"min_bar_fraction":0.2' in intraday[1].replace(" ", "")
    assert intraday[2] != _spec(tf="5m", min_bar_fraction=0.25)[2]


from services.ic_measure import column_digest, features_digest  # noqa: E402
from src.intelligence.measure.ic import existing_rows  # noqa: E402
from src.intelligence.measure.session_ic import session_mean_ic  # noqa: E402
from src.intelligence.measure.targets import stack_at_horizon, stack_grid  # noqa: E402
from tests.unit.measure.conftest import SLOTS, make_panel  # noqa: E402

_NAMES = tuple(f"S{j:02d}" for j in range(12))


def _intraday(*, sessions=9, time_chunk_rows=2 * SLOTS, horizons=(1, 3), block=2):
    panels = [
        make_panel(_NAMES[:6], sessions, SLOTS, seed=1),
        make_panel(_NAMES[6:], sessions, SLOTS, seed=2),
    ]
    grid = stack_grid(panels, "2027-01-01")
    n, m, k = len(grid.timestamps), len(_NAMES), 4
    rng = np.random.default_rng(11)
    feats = rng.standard_normal((n, m, k))
    feats[rng.random((n, m, k)) < 0.05] = np.nan
    present = rng.random((n, m)) > 0.1
    names = [f"f{i}" for i in range(k)]
    session = SimpleNamespace(
        ctx=SimpleNamespace(panels=panels, grid=grid, present=present),
        names=names,
        run=SimpleNamespace(
            apr={rec._BLOCK_COLUMNS_KEY: block},
            horizons=horizons,
            time_chunk_rows=time_chunk_rows,
            tf="15m",
        ),
        fetch_rows=lambda cols, a, b: feats[a:b][:, :, [int(c[1:]) for c in cols]],
    )
    return session, feats, panels, grid, present


def _dense_session_ic(feats, panels, grid, present, horizon, fraction, min_names=5):
    exists = existing_rows(grid.valid_grid(), present)
    targets = stack_at_horizon(grid, panels, horizon).targets
    bar_ic = session_rank_ic(feats, targets, exists, min_names=min_names)
    bps = grid.bars_per_session
    bars = grid.valid.reshape(-1, bps).sum(axis=1)
    return session_mean_ic(
        bar_ic, bars_per_session=bps, bars_in_session=bars, min_fraction=fraction
    )


@pytest.mark.parametrize("rows", [2 * SLOTS, 3 * SLOTS, 100 * SLOTS])
@pytest.mark.parametrize("block", [1, 2, 4])
def test_measure_chunked_equals_the_dense_session_mean_for_any_chunk_and_block(rows, block):
    session, feats, panels, grid, present = _intraday(time_chunk_rows=rows, block=block)
    got = rec.measure_chunked(session, {f"f{i}" for i in range(4)}, 5, 0.2)
    assert got.names == ("f0", "f1", "f2", "f3")
    assert got.sessions.shape == (9,) and got.sessions.dtype == np.dtype("datetime64[D]")
    for h in (1, 3):
        want = _dense_session_ic(feats, panels, grid, present, h, 0.2)
        assert got.ic[h].tobytes() == want.tobytes()
        assert np.isfinite(got.ic[h]).any()
    # the digests are the dense column digests, so a chunked run and a dense one share a spec
    want_key = features_digest(
        {f"f{i}": column_digest(f"f{i}", feats[:, :, i]) for i in range(4)}, present
    )
    assert got.features_key == want_key
    assert got.panels_key == rec.panels_digest(grid, panels)


def test_the_floor_leaves_a_thin_session_missing_not_filled():
    session, feats, panels, grid, present = _intraday()
    # horizon 3 has a target on 23 of a session's 26 bars (the last three leave the session)
    strict = rec.measure_chunked(session, {"f0", "f1"}, 5, 0.95)
    assert np.isnan(strict.ic[3]).all()
    loose = rec.measure_chunked(session, {"f0", "f1"}, 5, 0.2)
    assert np.isfinite(loose.ic[3]).all()


def test_measure_chunked_refuses_the_1d_clock_and_a_whole_grid_run():
    session, *_ = _intraday()
    session.ctx.grid = SimpleNamespace(bars_per_session=1)
    with pytest.raises(ValueError, match="1d clock"):
        rec.measure_chunked(session, {"f0"}, 5, 0.2)
    session, *_ = _intraday(time_chunk_rows=0)
    with pytest.raises(ValueError, match=r"time_chunk_rows\.15m"):
        rec.measure_chunked(session, {"f0"}, 5, 0.2)


def test_repeated_symbols_flag_keeps_every_name() -> None:
    from services import ic_sweep_recorder

    args = ic_sweep_recorder._parse_args(["--symbols", "A", "--symbols", "B", "C"])
    assert args.symbols == ["A", "B", "C"]


# -- todo 778: a resume under a moved spec refuses before any write -------------------------------


def _rows(ledger):
    """The run's rows as `read_run_cells` would return them after `ledger`'s blocks."""
    out = []
    for request, cells in ledger.blocks:
        spec = json.loads(request.spec_blob)
        out += [
            rec.RunCell(name, spec["tf"], spec["horizon"], spec["direction"], request.spec_hash)
            for name in cells
        ]
    return out


def _first_attempt(**kw):
    ledger = FakeLedger()
    _record(ledger, _measurement(), **kw)
    return _rows(ledger)


def _hashes(rows):
    return {r.spec_hash for r in rows}


def test_a_resume_under_a_moved_min_names_refuses_before_any_write():
    earlier = _first_attempt(min_names=10)
    ledger = FakeLedger(recorded=_hashes(earlier))
    with pytest.raises(LedgerRefusal, match="moved spec"):
        _record(ledger, _measurement(), min_names=20, earlier=earlier)
    assert ledger.blocks == []


def test_a_resume_whose_measured_columns_changed_still_refuses():
    # --symbols or --features move which cells are measured, so the column lists differ
    earlier = _first_attempt()
    m = dataclasses.replace(_measurement(), names=("a", "new", "c"), panels_key="moved")
    ledger = FakeLedger(recorded=_hashes(earlier))
    with pytest.raises(LedgerRefusal, match="moved spec"):
        _record(ledger, m, earlier=earlier)
    assert ledger.blocks == []


def test_a_moved_spec_in_a_later_block_writes_no_earlier_block():
    earlier = [r for r in _first_attempt(min_names=10) if r.horizon == 5]
    ledger = FakeLedger()
    with pytest.raises(LedgerRefusal, match="moved spec"):
        _record(ledger, _measurement(), min_names=20, earlier=earlier)
    assert ledger.blocks == []


def test_a_kill_and_resume_under_the_same_spec_writes_the_remaining_blocks():
    earlier = [r for r in _first_attempt() if r.horizon == 1]
    ledger = FakeLedger(recorded=_hashes(earlier))
    report = _record(ledger, _measurement(), earlier=earlier)
    assert report["recorded"] == 4 and report["attempts_already_recorded"] == 4


def test_a_second_batch_of_other_columns_in_the_same_run_is_not_a_resume():
    earlier = _first_attempt()
    m = dataclasses.replace(_measurement(), names=("d", "e", "c"), panels_key="moved")
    assert _record(FakeLedger(), m, earlier=earlier)["recorded"] == 8


def test_a_real_run_without_a_run_id_refuses_before_any_work():
    args = rec._parse_args(["--tf", "1d", "--declared-n-looks", "8"])
    with pytest.raises(LedgerRefusal, match="--run-id"):
        rec.run(args, "postgresql://unused")
