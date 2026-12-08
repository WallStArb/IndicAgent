"""The post-IC determinism re-check (ledger 2026-11-27a): the sample rule, the refusals, and a
fixture record re-checked equal, and unequal on exactly a one-ulp change."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.research.determinism import ic_sweep_recheck as rc
from services import ic_sweep_recorder as rec
from src.intelligence.measure.session_ic import session_rank_ic

OOS = datetime(2025, 12, 24, 5, 15, tzinfo=UTC)
HORIZONS = (1, 5)


class _Ledger:
    def __init__(self):
        self.blocks: list[tuple] = []

    async def has_real_run(self, digest):
        return False

    async def record_sweep_block(self, request, cells):
        self.blocks.append((request, cells))
        return {name: "run" for name in cells}


def _session(k=7, width=2):
    rng = np.random.default_rng(11)
    n, m = 12, 40
    feats = rng.standard_normal((n, m, k))
    feats[3, :5, 1] = np.nan  # a column with holes: ranked on its own finite names
    targets = {h: 0.1 * h * feats[:, :, 0] + rng.standard_normal((n, m)) for h in HORIZONS}
    exists = np.ones((n, m), dtype=bool)
    grid = SimpleNamespace(
        timestamps=np.arange("2020-01-01", "2020-01-13", dtype="datetime64[D]").astype(
            "datetime64[ns]"
        ),
        valid_grid=lambda: exists,
    )
    ctx = SimpleNamespace(
        panels=[SimpleNamespace(bars_per_session=1)],
        grid=grid,
        present=exists,
        stack=lambda h: SimpleNamespace(targets=targets[h]),
    )
    names = [f"f{i}" for i in range(k)]
    return SimpleNamespace(
        ctx=ctx,
        names=names,
        run=SimpleNamespace(apr={rec._BLOCK_COLUMNS_KEY: width}, horizons=HORIZONS),
        fetch=lambda block: feats[:, :, [int(b[1:]) for b in block]],
    )


@pytest.fixture
def recorded(monkeypatch):
    """A fixture record through the recorder's own measure and record_blocks, read back as the
    ledger would hold it."""
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "p")
    session = _session()
    m = rec.measure(session, set(session.names), min_names=5)
    ledger = _Ledger()
    asyncio.run(
        rec.record_blocks(
            ledger,
            m,
            tf="1d",
            horizons=HORIZONS,
            min_names=5,
            oos_start=OOS,
            vintage="v",
            code_commit="c" * 40,
            declared_n_looks=2 * len(session.names) * len(HORIZONS),
            dry_run=False,
        )
    )
    blocks = []
    for i, (request, cells) in enumerate(ledger.blocks):
        blob = json.loads(request.spec_blob)
        blocks.append(
            rc.RecordedBlock(
                horizon=blob["horizon"],
                direction=blob["direction"],
                spec_hash=request.spec_hash,
                blob=blob,
                code_commit=request.code_commit,
                run_group=f"group-{i}",
                cells={n: (s.sessions.copy(), s.values.copy()) for n, (s, _ev) in cells.items()},
            )
        )
    return session, blocks


def _run(session, blocks, k=2):
    return rc.recheck(rec, session, blocks, session.names, k, OOS, announce=lambda *_: None)


def test_the_sample_is_a_pure_function_of_the_run_group():
    a = rc.sample_blocks(15, "g1", 3)
    assert a == rc.sample_blocks(15, "g1", 3) and a == sorted(a) and len(set(a)) == 3
    assert any(rc.sample_blocks(15, f"g{i}", 3) != a for i in range(2, 12))
    assert rc.sample_blocks(4, "g", 4) == [0, 1, 2, 3]
    for k in (0, 16):
        with pytest.raises(ValueError):
            rc.sample_blocks(15, "g", k)


def test_a_fixture_record_rechecks_equal(recorded):
    session, blocks = recorded
    report = _run(
        session, blocks, k=3
    )  # every fetch block: 7 columns at width 2 are blocks of 2, 2 and 3
    assert report["ok"], report["mismatches"]
    assert report["cells_compared"] == 7 * len(HORIZONS) * 2
    assert report["sample"] == {"blocks": [0, 1, 2], "of": 3, "width": 2}


def test_one_ulp_in_one_stored_value_fails_that_cell_only(recorded):
    session, blocks = recorded
    target = next(b for b in blocks if b.horizon == 5 and b.direction == "short")
    days, values = target.cells["f2"]
    values[4] = np.nextafter(values[4], np.inf)
    report = _run(session, blocks, k=3)
    assert not report["ok"]
    assert [
        (c["feature"], c["horizon"], c["direction"], c["verdict"]) for c in report["mismatches"]
    ] == [("f2", 5, "short", "differs")]


def test_a_cell_on_one_side_only_is_a_mismatch(recorded):
    session, blocks = recorded
    target = next(b for b in blocks if b.horizon == 1 and b.direction == "long")
    del target.cells["f0"]
    report = _run(session, blocks, k=3)
    assert [(c["feature"], c["verdict"]) for c in report["mismatches"]] == [
        ("f0", "recomputed_only")
    ]


def test_a_panels_difference_fails_with_every_cell_equal(recorded, monkeypatch):
    session, blocks = recorded
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "other")
    report = _run(session, blocks, k=3)
    assert not report["ok"] and not report["mismatches"]


def test_recorded_blocks_must_agree_and_be_one_per_horizon_and_direction(recorded):
    session, blocks = recorded
    with pytest.raises(rc.Refusal, match="code_commit"):
        rc.recorded_identity([*blocks[:-1], rc.dataclasses.replace(blocks[-1], code_commit="x")])
    with pytest.raises(rc.Refusal, match="one per"):
        rc.recorded_identity(blocks[:-1])
    with pytest.raises(rc.Refusal, match="not in the admitted"):
        rc.recheck(rec, session, blocks, session.names[1:], 2, OOS, announce=lambda *_: None)


def test_an_admitted_column_the_record_lacks_is_refused(recorded):
    session, blocks = recorded
    trimmed = [
        rc.dataclasses.replace(
            b,
            blob={**b.blob, "feature_names": [n for n in b.blob["feature_names"] if n != "f6"]},
            cells={n: v for n, v in b.cells.items() if n != "f6"},
        )
        for b in blocks
    ]
    with pytest.raises(rc.Refusal, match="not recorded"):
        rc.recheck(rec, session, trimmed, session.names, 2, OOS, announce=lambda *_: None)


def _with_unmeasurable_column(session):
    """The session plus one admitted column the recorder could not measure (all NaN)."""
    nan = np.full(session.fetch(["f0"]).shape[:2] + (1,), np.nan)

    def fetch(block):
        return np.concatenate([nan if b == "f7" else session.fetch([b]) for b in block], axis=2)

    return SimpleNamespace(**{**vars(session), "names": [*session.names, "f7"], "fetch": fetch})


def test_an_unmeasurable_admitted_column_is_accepted_only_at_the_recorded_count(recorded):
    session, blocks = recorded
    wider = _with_unmeasurable_column(session)
    recheck = lambda count: rc.recheck(  # noqa: E731
        rec, wider, blocks, wider.names, 4, OOS, announce=lambda *_: None, admitted_count=count
    )
    report = recheck(len(session.names) + 1)
    assert report["ok"], report["mismatches"]
    with pytest.raises(rc.Refusal, match="not recorded"):
        recheck(None)  # the strict default
    with pytest.raises(rc.Refusal, match="not recorded"):
        recheck(len(session.names) + 2)  # a real added column: the count differs


def test_an_unrecorded_column_that_measures_today_fails_even_outside_the_sample(recorded):
    session, blocks = recorded
    wider = _with_unmeasurable_column(session)
    rng = np.random.default_rng(5)
    live = rng.standard_normal(session.fetch(["f0"]).shape[:2] + (1,))
    plain = wider.fetch
    wider.fetch = lambda block: np.where(
        np.array([b == "f7" for b in block])[None, None, :], live, plain(block)
    )
    report = rc.recheck(
        rec, wider, blocks, wider.names, 1, OOS, announce=lambda *_: None, admitted_count=8
    )
    assert not report["ok"]
    assert {(c["feature"], c["verdict"]) for c in report["mismatches"]} == {
        ("f7", "recomputed_only")
    }


def test_the_reference_run_group_is_the_first_horizons_long_block(recorded):
    _session_, blocks = recorded
    ref = next(b for b in blocks if b.horizon == 1 and b.direction == "long")
    assert rc.recorded_identity(blocks)["run_group"] == ref.run_group


def test_a_module_outside_the_worktree_is_refused(tmp_path):
    rc.require_inside([SimpleNamespace(__name__="m", __file__=str(tmp_path / "a.py"))], tmp_path)
    with pytest.raises(rc.Refusal, match="outside"):
        rc.require_inside([rec], tmp_path)


def test_a_column_inside_its_block_equals_the_whole_grid_at_any_width():
    # documents the block rule's premise on the fixture; the re-check does not rely on it
    session = _session()
    feats = session.fetch(session.names)
    exists = session.ctx.present
    whole = session_rank_ic(feats, session.ctx.stack(1).targets, exists, min_names=5)
    for width in (1, 3):
        for block in rec.feature_blocks(session.names, width):
            got = session_rank_ic(
                session.fetch(block), session.ctx.stack(1).targets, exists, min_names=5
            )
            cols = [int(b[1:]) for b in block]
            np.testing.assert_array_equal(got, whole[:, cols])


def test_an_unexpected_error_exits_3_never_1(monkeypatch, capsys):
    monkeypatch.setattr(rc, "main", lambda: (_ for _ in ()).throw(RuntimeError("db down")))
    assert rc._entry() == 3
    assert "db down" in capsys.readouterr().err
