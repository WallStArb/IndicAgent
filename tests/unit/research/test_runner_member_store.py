"""Plan 2 T9 and T10: the runner streams a ridge_multi book's members into the member store, and
S7/S8 on the store equal the in-memory stack bit for bit."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from src.intelligence.research import runner as runner_mod
from src.intelligence.research.member_store import MemberStore
from src.intelligence.research.runner import RunRefused
from tests.unit.research.test_runner_ridge_multi import (  # noqa: F401 - pytest fixture
    _CELL,
    _book,
    _combiner,
    _family,
    _runner_book_test,
    null_book,
)


def _store(stack: np.ndarray, directory):
    store = MemberStore(directory, *stack.shape)
    for k in range(stack.shape[2]):
        store.write(k, stack[:, :, k])
    return store.finish(7)


@pytest.mark.parametrize("block_rows", [1, 21, 50, 10_000])
def test_the_book_test_on_the_store_equals_the_in_memory_stack(
    null_book, tmp_path, block_rows  # noqa: F811 - the imported fixture
):
    """T10: the S8 statistic through the store, read in row blocks, is bit-identical to the
    in-memory path at every block size (the walker's RowSource branch, not its ArraySource
    shortcut)."""
    from tests.unit.research.test_runner_ridge_multi import nb  # noqa: PLC0415

    expected, series_e, fields_e = _runner_book_test(null_book)
    stored = _store(null_book["stack"], tmp_path / "s")
    book = _book(_family(), combiner=_combiner(min_members=nb.spec_for(_CELL).min_members))
    combiner = runner_mod._stored_combiner(
        runner_mod._combiner(book, [], 1, nb.SPAN_HORIZON), block_rows
    )
    got, series_g, fields_g = runner_mod._book_test(
        book,
        stored,
        null_book["target"],
        null_book["vol"],
        null_book["trade"],
        combiner=combiner,
        bps=1,
        warmup_sessions=book.scoring.warmup_sessions,
        memory_sessions=null_book["memory"],
        horizon=nb.HORIZON,
        horizon_rule=runner_mod._horizon_rule(book),
        row_session_dates=null_book["dates"],
        session_dates=null_book["dates"],
    )
    assert np.array_equal(got.combined, expected.combined, equal_nan=True)
    assert np.array_equal(got.weights, expected.weights, equal_nan=True)
    assert (got.timing.hac.t, got.timing.hac.p) == (expected.timing.hac.t, expected.timing.hac.p)
    assert np.array_equal(series_g.values, series_e.values, equal_nan=True)
    assert np.array_equal(series_g.influence, series_e.influence, equal_nan=True)
    assert fields_g == fields_e
    assert np.array_equal(stored.present, np.isfinite(null_book["stack"]).sum(axis=2))


def test_the_stored_combiner_keeps_the_certified_settings():
    family = _family()
    book = _book(family)
    base = runner_mod._combiner(book, [], 1, 5)
    stored = runner_mod._stored_combiner(base, 21)
    assert isinstance(stored, runner_mod.MultiInputRidgeSpec)
    assert stored.block_rows == 21 and stored.training_rows == base.training_rows
    for name in ("window_rows", "refit_rows", "embargo", "lambda_grid", "min_members"):
        assert getattr(stored, name) == getattr(base, name)
    assert runner_mod._store_block_rows(book, 1) == book.combiner.refit_sessions
    with pytest.raises(TypeError, match="ridge_multi"):
        runner_mod._stored_combiner(object(), 21)


def _panel(n=40, m=6):
    return SimpleNamespace(
        timestamps=np.arange(n),
        symbols=tuple(f"S{i}" for i in range(m)),
        bars_per_session=1,
        sources=SimpleNamespace(cache={}),
    )


def test_stream_members_writes_one_member_at_a_time_and_evicts_its_index(monkeypatch, tmp_path):
    """T9: each member goes through compute_members and member_guards on a one-member spec copy,
    in spec order; its member index leaves the sources cache before the next member, while the
    shared source panels stay; the store equals np.stack(columns).astype(float32)."""
    family = _family()
    panel = _panel()
    rng = np.random.default_rng(0)
    planes = {m.name: rng.standard_normal((40, 6)) for m in family.members}
    seen: list[str] = []
    panel.sources.cache["shared_panel"] = "kept"

    def compute(spec, resid_bar, *, bars_per_session, panel):
        (m,) = spec.members
        # the previous member's index is gone when the next one starts
        assert [k for k in panel.sources.cache if k != "shared_panel"] == []
        panel.sources.cache[(m.name, "feature")] = runner_mod.MemberIndex(None, None, None, None)
        return {m.name: planes[m.name]}

    def guard(panel_, spec, members, residuals, transform):
        (m,) = spec.members
        assert list(members) == [m.name]
        seen.append(m.name)
        return {}, {m.name: 1}, {m.name: {"ok": True}}

    monkeypatch.setattr(runner_mod, "compute_members", compute)
    monkeypatch.setattr(runner_mod, "member_guards", guard)
    stored, reach, reports = runner_mod.stream_members(
        family, SimpleNamespace(bar=None), panel, tmp_path / "s", block_rows=9
    )
    names = [m.name for m in family.members]
    assert seen == names and list(reach) == names and list(reports) == names
    assert list(panel.sources.cache) == ["shared_panel"]
    expected = np.stack([planes[n] for n in names], axis=2).astype(np.float32)
    assert np.array_equal(stored.rows(0, 40), expected)


def test_stream_members_refuses_panel_source_members(monkeypatch, tmp_path):
    monkeypatch.setattr(runner_mod.member_sources, "panel_source_members", lambda spec: {"x"})
    with pytest.raises(RunRefused, match="cannot stream"):
        runner_mod.stream_members(
            _family(), SimpleNamespace(bar=None), _panel(), tmp_path / "s", block_rows=9
        )


@pytest.mark.parametrize(
    "available, floor_gib, refused",
    [(2**40, None, False), (2**40, 1000.0, False), (2**20, None, True), (2**40, 0.001, True)],
)
def test_the_memory_budget_refuses_past_the_floor_or_memavailable(
    monkeypatch, available, floor_gib, refused
):
    from tests.unit.research.test_runner_ridge_multi import _ctx

    monkeypatch.setattr(runner_mod, "mem_available_bytes", lambda: available)
    book = _book(_family())
    ctx = _ctx(mem_floor_gib=floor_gib)
    block = runner_mod._book_memory_budget(book, 500, 300, 40, 1, 5, ctx, s0_read=(100, 16))
    assert block["refused"] is refused
    assert block["shape"] == [500, 300, 40] and block["estimated_peak_bytes"] > 0
