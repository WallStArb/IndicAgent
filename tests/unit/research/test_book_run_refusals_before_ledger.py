"""Harness check (lead ruling 2026-12-07, a failure shape seen twice): every refusal a real
ridge_multi book can meet before its run starts happens before the ledger opens a row. A refused
row that carries a snapshot spends the spec hash (ledger.PRIOR_REAL_RUN_SQL), so a refusal after
`start_runs` would use up the one counted attempt.

The ledger here fails the test at `start_runs`. A baseline book that nothing refuses reaches it,
which proves the harness drives the real pre-ledger path. Each case then breaks one input, and the
run must refuse with that refusal and never call the ledger: the power share (`check_family_plant`),
the battery gate (`static_gate`'s `battery_pass.require`), the certificate's coverage floor
(`_admit_ridge_multi`), the missing store or floor, and the memory budget (`_book_memory_budget`
on `_preflight_book_shape`'s bounds)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from src.intelligence.research import runner as runner_mod
from src.intelligence.research.runner import RunRefused
from src.intelligence.research.spec import parse_spec_text
from tests.unit.research.test_runner_ridge_multi import (
    BOOK,
    CONFIG,
    _book,
    _certificate,
    _ctx,
    _family,
    member_set,  # noqa: F401 - the fixture
)


class _LedgerOpened(Exception):
    pass


class _Ledger:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def start_runs(self, request, identities, run_concepts):
        self.calls.append("start_runs")
        raise _LedgerOpened

    async def finish_run(self, *a, **k):
        self.calls.append("finish_run")


@pytest.fixture
def run(member_set, monkeypatch, tmp_path):  # noqa: F811 - the fixture
    """run_book in real mode on a book nothing refuses, except what the case breaks."""
    family = _family()

    async def gate(loaded, ctx):
        return tmp_path, "c" * 40

    async def preflight(spec, ctx):
        return {"1d": CONFIG}

    async def universe(dsn, spec):
        return [f"N{i}" for i in range(50)], None

    async def read_sizes(dsn):
        return 100, 16

    monkeypatch.setattr(runner_mod, "_gate", gate)
    monkeypatch.setattr(runner_mod, "preflight_member_memory", preflight)
    monkeypatch.setattr(runner_mod, "_universe", universe)
    monkeypatch.setattr(runner_mod, "_s0_read_sizes", read_sizes)
    monkeypatch.setattr(runner_mod.certificate, "load_certificate", lambda *a: _certificate())
    monkeypatch.setattr(runner_mod.certificate, "working_tree_fingerprint", lambda **k: {"x": "y"})
    monkeypatch.setattr(runner_mod.battery_pass, "require", lambda *a, **k: None)
    monkeypatch.setattr(runner_mod, "mem_available_bytes", lambda: 2**50)
    monkeypatch.setattr(runner_mod, "process_rss_bytes", lambda: 0)
    # the run request's own reads (recipes, identities, author): not refusals
    monkeypatch.setattr(runner_mod.recipe_mod, "book_recipes", lambda *a: {})
    monkeypatch.setattr(runner_mod, "book_identities", lambda loaded: {})
    monkeypatch.setattr(runner_mod.provenance, "git_author", lambda root: "test")
    power = parse_spec_text(BOOK).power.model_copy(update={"signal_share": 0.5})

    def go(*, book=None, **ctx_kw):
        b = book or _book(family).model_copy(update={"power": power})
        loaded = SimpleNamespace(
            model=b,
            families=[SimpleNamespace(model=family)],
            path="b.yaml",
            spec_hash="b" * 64,
            blob_sha="0" * 40,
        )
        ledger = _Ledger()
        kw = dict(dsn="dsn", member_store_dir=tmp_path, mem_floor_gib=1e6, workers=1) | ctx_kw
        try:
            asyncio.run(runner_mod.run_book(loaded, _ctx(ledger=ledger, **kw), mode="real"))
        finally:
            go.ledger = ledger  # type: ignore[attr-defined]
        return ledger

    go.family = family  # type: ignore[attr-defined]
    go.power = power  # type: ignore[attr-defined]
    return go


def test_the_baseline_book_reaches_the_ledger(run) -> None:
    with pytest.raises(_LedgerOpened):
        run()
    assert run.ledger.calls == ["start_runs"]


def _refused(run, match: str, **kw) -> None:
    with pytest.raises(RunRefused, match=match):
        run(**kw)
    assert run.ledger.calls == []  # no research_run row, so no spent hash


def test_the_power_share_refuses_before_the_ledger(run) -> None:
    book = _book(run.family).model_copy(update={"power": parse_spec_text(BOOK).power})
    _refused(run, "signal_share", book=book)


def test_the_battery_gate_refuses_before_the_ledger(run, monkeypatch) -> None:
    def no_pass(*a, **k):
        raise runner_mod.battery_pass.BatteryPassRefused("no recorded E17 battery pass")

    monkeypatch.setattr(runner_mod.battery_pass, "require", no_pass)
    _refused(run, "no recorded E17 battery pass")


def test_the_certificates_coverage_floor_refuses_before_the_ledger(run) -> None:
    construction = run.family.construction.model_copy(
        update={"coverage_floor": run.family.construction.coverage_floor + 1}
    )
    book = _book(run.family).model_copy(update={"power": run.power, "construction": construction})
    _refused(run, "ridge settings", book=book)


def test_a_missing_store_or_floor_refuses_before_the_ledger(run) -> None:
    _refused(run, "member_store_dir and mem_floor_gib", member_store_dir=None)
    _refused(run, "member_store_dir and mem_floor_gib", mem_floor_gib=None)


def test_the_memory_budget_refuses_before_the_ledger(run) -> None:
    _refused(run, "memory refused before the ledger", mem_floor_gib=0.001)


def test_memavailable_refuses_before_the_ledger(run, monkeypatch) -> None:
    monkeypatch.setattr(runner_mod, "mem_available_bytes", lambda: 2**20)
    _refused(run, "memory refused before the ledger")


def test_a_given_snapshot_refuses_before_the_ledger(run, tmp_path) -> None:
    """Review B3: the pre-ledger bound covers the snapshot the run builds; a given one can carry
    a longer warmup prefix or other names."""
    _refused(run, "builds its own snapshot", snapshot=tmp_path)
