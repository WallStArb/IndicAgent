"""A column the registry flags as a control is refused as a member before the ledger opens a run
(lead ruling 2026-12-06). The sweep's admission path admits the canaries and the positive control
leaks by design, so only the registry flag (concept_registry.is_control) keeps it out of a book.
No database: the registry read is replaced."""

import asyncio

import pytest

from src.intelligence.research import runner as runner_mod
from src.intelligence.research.runner import RunContext, RunRefused
from tests.unit.research.test_runner_feature_spec import (
    FEATURE,
    feature_member,
    kernel_member,
    make_spec,
)


def _patch_sources(monkeypatch):
    """The preflight's later memory check reads the provenance config; it is not under test."""

    async def symbols(dsn, spec):
        return ["A"], None

    async def no_sources(dsn, spec, symbols):
        return [], {}

    monkeypatch.setattr(runner_mod, "_universe", symbols)
    monkeypatch.setattr(runner_mod, "_source_configs", no_sources)


def test_a_flagged_column_is_refused_naming_the_member_the_flag_and_the_expectation(monkeypatch):
    _patch_sources(monkeypatch)
    spec = make_spec([feature_member("m1")])

    async def controls(dsn, columns):
        assert dsn == "dsn" and columns == [FEATURE]  # asked for the member's own column
        return {FEATURE: "positive_control"}

    monkeypatch.setattr(runner_mod, "_control_members", controls)
    with pytest.raises(RunRefused) as caught:
        asyncio.run(
            runner_mod.preflight_member_memory(spec, RunContext(root=None, budget=None, dsn="dsn"))
        )
    message = str(caught.value)
    assert "m1" in message and FEATURE in message
    assert "concept_registry.is_control" in message and "positive_control" in message


def test_a_column_the_registry_does_not_flag_proceeds(monkeypatch):
    _patch_sources(monkeypatch)
    spec = make_spec([feature_member("m1")])

    async def controls(dsn, columns):
        return {}

    monkeypatch.setattr(runner_mod, "_control_members", controls)
    asyncio.run(
        runner_mod.preflight_member_memory(spec, RunContext(root=None, budget=None, dsn="dsn"))
    )


def test_a_kernel_member_is_not_looked_up_as_a_feature_concept(monkeypatch):
    _patch_sources(monkeypatch)
    spec = make_spec([kernel_member("k1")])

    async def never(dsn, columns):
        raise AssertionError("a kernel column is not a feature concept; the registry was read")

    monkeypatch.setattr(runner_mod, "_control_members", never)
    asyncio.run(
        runner_mod.preflight_member_memory(spec, RunContext(root=None, budget=None, dsn="dsn"))
    )


def test_a_run_that_cannot_reach_the_registry_is_refused_not_assumed_clean(monkeypatch):
    _patch_sources(monkeypatch)
    spec = make_spec([feature_member("m1")])

    async def never(dsn, columns):
        raise AssertionError("unreachable: there is no dsn to read with")

    monkeypatch.setattr(runner_mod, "_control_members", never)
    ctx = RunContext(root=None, budget=None, snapshot="path")  # a handed snapshot, no dsn
    with pytest.raises(RunRefused, match="cannot read concept_registry"):
        asyncio.run(runner_mod.preflight_member_memory(spec, ctx))
