"""Plan 2 T7 and T8 (todo 442): the runner's admission and S8 statistic for a ridge_multi book.

The book's certificate replaces the per-member route certificates: its members are the member
set's columns, each on the certified route, and its settings dict (member count, longest member
memory, L and the ten combiner, construction and scoring settings) is built from the book spec
and the members' preflight memories in the shape of `certificate.ridge_multi_config`, then
compared with the certificate before the ledger. S8 scores with the cells' statistic,
`persistent_book_timing`, and the stored series reproduces the record's t through select_books'
own re-test path."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from datetime import date

import pytest

from src.intelligence.research import certificate
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec
from src.intelligence.research.runner import BudgetConfig, RunContext, RunRefused
from src.intelligence.research.spec import CombinerSpec, parse_spec_text
from tests.unit.research.test_runner_feature_spec import (
    CONFIG,
    feature_in,
    make_spec_text,
    member_text,
    source_rows,
)
from tests.unit.research.test_spec import BOOK

COMBINED = nb.MEMBER_SIGNAL
FEATURES = "src.intelligence.research.families.features.centred"
# Real kernel outputs; active_demand_zones reaches 858 bars, past the 252-bar 1d feature route
# bound every per-member certificate holds, which a ridge_multi book must not consult.
COLUMNS = ("active_demand_zones", "price_percentile_slow", "rsi_slow")


def _member(name: str, column: str, *, signal: str = COMBINED, max_age: int = 1) -> str:
    rows = source_rows("1d", column, max_age=max_age)
    text = member_text(name, feature_in(column, "1d", max_age=max_age), rows)
    return text.replace(f"signal: {FEATURES}", f"signal: {signal}").replace(
        "params: {sign: 1}", "params: {}"
    )


def _family(columns=COLUMNS, *, horizon: int = nb.HORIZON, **member_kw):
    text = make_spec_text([_member(f"m_{c}", c, **member_kw) for c in columns], horizon=horizon)
    spec = parse_spec_text(text)
    construction = spec.construction.model_copy(
        update={
            "coverage_floor": nb.COVERAGE_FLOOR,
            "vol_window_sessions": nb.VOL_WINDOW_SESSIONS,
            "vol_min_finite_fraction": 0.5,
        }
    )
    scoring = spec.scoring.model_copy(
        update={"warmup_sessions": nb._WARMUP_SESSIONS, "timing_statistic": "e17_persistent"}
    )
    return spec.model_copy(update={"construction": construction, "scoring": scoring})


def _combiner(**overrides) -> CombinerSpec:
    fields = dict(
        kind="ridge_multi",
        window_sessions=nb.RIDGE_WINDOW_SESSIONS,
        refit_sessions=nb.RIDGE_REFIT_SESSIONS,
        lambda_grid=[float(g) for g in nb.LAMBDA_GRID],
        inner_blocks=nb.INNER_BLOCKS,
        min_obs_fraction=nb.MIN_OBS_FRACTION,
        min_members=nb.MIN_MEMBERS,
        refit_anchor=nb._REFIT_ANCHOR.isoformat(),
    )
    return CombinerSpec(**{**fields, **overrides})


def _book(family, *, combiner: CombinerSpec | None = None, **scoring):
    book = parse_spec_text(BOOK)
    return book.model_copy(
        update={
            "combiner": combiner or _combiner(),
            "construction": family.construction,
            "scoring": family.scoring.model_copy(update=scoring),
        }
    )


def _memories(family):
    return {m.name: runner_mod._member_memory(family, m, {"1d": CONFIG}) for m in family.members}


@pytest.fixture(autouse=True)
def family_module(monkeypatch):
    """T5's family module (families/combined_features.py, a Group A file) is not on this branch
    yet: a stand-in with its declared surface (the same centred object, the battery's name)."""
    import sys
    import types

    from src.intelligence.research.families import features

    module = types.ModuleType(COMBINED.rsplit(".", 1)[0])
    module.centred = features.centred
    module.NULL_BATTERY = nb.__name__
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return module


@pytest.fixture
def member_set(monkeypatch):
    """The active member set is the three columns at their member memory (what the resolver
    writes); every reader (the cells, certified_inputs, the runner's check) sees it."""
    family = _family()
    memory = {
        m.input.column: mem.sessions for m, mem in zip(family.members, _memories(family).values())
    }
    ms = nb.member_set_from_registry(memory, controls=(), origins={c: "x" for c in memory})
    monkeypatch.setattr(nb, "active_member_set", lambda: ms)
    return ms


def _certificate() -> dict:
    """A passing certificate whose ridge block is the battery's own config through its JSON round
    trip, as the bind writes it (never hand-typed)."""
    return {
        "schema": certificate.SCHEMA,
        "sessions": certificate.REAL_SESSIONS,
        "code": {"x": "y"},
        "ridge": json.loads(json.dumps(certificate.ridge_multi_config(nb))),
        "cells": {
            c: {lvl: {"holds": True} for lvl in certificate.GATED_LEVELS} for c in nb.GATING_CELLS
        },
    }


def _refusal(book, family, memories=None) -> str | None:
    settings = runner_mod._ridge_multi_settings(book, family, memories or _memories(family))
    return certificate.fitted_book_refusal(
        "ridge_multi", None, "real", _certificate(), {"x": "y"}, settings
    )


# --- the settings dict and the certificate comparison --------------------------------------


def test_the_settings_dict_is_the_certificates_shape_and_types(member_set):
    family = _family()
    settings = runner_mod._ridge_multi_settings(_book(family), family, _memories(family))
    want = json.loads(json.dumps(certificate.ridge_multi_config(nb)))
    assert settings == want
    assert {k: type(v) for k, v in settings.items()} == {k: type(v) for k, v in want.items()}
    assert (
        settings["members"] == 3 and settings["max_member_memory"] == member_set.max_member_memory
    )


def test_a_matching_book_is_admitted(member_set):
    family = _family()
    assert _refusal(_book(family), family) is None


@pytest.mark.parametrize(
    ("what", "book_of"),
    [
        ("anchor", lambda f: _book(f, combiner=_combiner(refit_anchor="2004-01-05"))),
        ("warmup", lambda f: _book(f, warmup_sessions=nb._WARMUP_SESSIONS - 1)),
        ("window", lambda f: _book(f, combiner=_combiner(window_sessions=126))),
        ("grid", lambda f: _book(f, combiner=_combiner(lambda_grid=[1.0, 10.0]))),
        ("member floor", lambda f: _book(f, combiner=_combiner(min_members=50))),
    ],
)
def test_a_book_with_another_setting_is_refused(member_set, what, book_of):
    family = _family()
    assert "ridge settings" in _refusal(book_of(family), family), what


def test_a_book_of_another_width_is_refused(member_set):
    family = _family(COLUMNS[:2])
    assert "ridge settings" in _refusal(_book(family), family)


def test_a_book_of_another_member_memory_and_l_is_refused(member_set):
    family = _family()
    memories = _memories(family)
    longest = max(memories, key=lambda n: memories[n].sessions)
    longer = dataclasses.replace(memories[longest], sessions=memories[longest].sessions + 30)
    settings = runner_mod._ridge_multi_settings(
        _book(family), family, {**memories, longest: longer}
    )
    want = certificate.ridge_multi_config(nb)
    assert settings["max_member_memory"] != want["max_member_memory"]
    assert settings["memory_sessions"] != want["memory_sessions"]  # L follows the memory
    assert "ridge settings" in _refusal(_book(family), family, {**memories, longest: longer})


def test_a_missing_anchor_is_refused_by_the_spec():
    with pytest.raises(ValueError, match="ridge_multi"):
        _combiner(refit_anchor=None)


# --- the admission before the ledger -------------------------------------------------------


def _ctx(**kw) -> RunContext:
    return RunContext(
        root=None, budget=BudgetConfig(vintage_id="v", budget_m=1, screen_alpha=0.05), **kw
    )


def test_admission_reads_the_preflight_memories_and_the_certificate(member_set, monkeypatch):
    family = _family()
    seen = []

    async def preflight(spec, ctx):
        return {"1d": CONFIG}

    def admission(kind, kappa, mode, ridge=None, features=(), in_fold=None):
        seen.append((kind, kappa, mode, ridge, features))
        return None

    monkeypatch.setattr(runner_mod, "preflight_member_memory", preflight)
    monkeypatch.setattr(runner_mod.certificate, "admission_refusal", admission)
    memories = asyncio.run(runner_mod._admit_ridge_multi(_book(family), family, _ctx(), "real"))
    assert memories == _memories(family)
    ((kind, kappa, mode, ridge, features),) = seen
    assert (kind, kappa, mode, features) == ("ridge_multi", None, "real", ())
    assert ridge == json.loads(json.dumps(certificate.ridge_multi_config(nb)))


def test_admission_refuses_a_book_its_certificate_does_not_cover(member_set, monkeypatch):
    family = _family()

    async def preflight(spec, ctx):
        return {"1d": CONFIG}

    monkeypatch.setattr(runner_mod, "preflight_member_memory", preflight)
    monkeypatch.setattr(runner_mod.certificate, "load_certificate", lambda *a: _certificate())
    monkeypatch.setattr(runner_mod.certificate, "working_tree_fingerprint", lambda **k: {"x": "y"})
    book = _book(family, combiner=_combiner(refit_anchor="2004-01-05"))
    with pytest.raises(RunRefused, match="ridge settings"):
        asyncio.run(runner_mod._admit_ridge_multi(book, family, _ctx(), "real"))
    assert asyncio.run(runner_mod._admit_ridge_multi(_book(family), family, _ctx(), "real"))


def test_admission_refuses_without_preflight_configs_or_with_contribution(member_set, monkeypatch):
    family = _family()

    async def none(spec, ctx):
        return None

    monkeypatch.setattr(runner_mod, "preflight_member_memory", none)
    with pytest.raises(RunRefused, match="provenance configs before the ledger"):
        asyncio.run(runner_mod._admit_ridge_multi(_book(family), family, _ctx(), "real"))
    with pytest.raises(RunRefused, match="contribution subset refits are off"):
        asyncio.run(
            runner_mod._admit_ridge_multi(
                _book(family), family, _ctx(contribution=object()), "real"
            )
        )
    assert (
        asyncio.run(runner_mod._admit_ridge_multi(_book(family), family, _ctx(), "synthetic"))
        is None
    )


def test_run_book_admits_a_ridge_multi_book_after_the_gate_and_before_the_ledger(
    member_set, monkeypatch
):
    """Through run_book's own wiring: the general admission is skipped for this kind, the
    provenance gate runs, then _admit_ridge_multi, and its refusal stops the run before the
    ledger opens one."""
    from types import SimpleNamespace

    from tests.unit.research.test_runner_order import FakeLedger

    family = _family()
    book = _book(family)
    ledger = FakeLedger()
    order = []

    async def gate(loaded, ctx):
        order.append("gate")
        return None, "c0ffee"

    async def admit(book_, spec, ctx, mode):
        order.append(("admit", book_.book, spec.family, mode))
        raise RunRefused("refused for the test")

    def general(*a, **k):
        order.append("general admission")

    monkeypatch.setattr(runner_mod, "check_family_plant", lambda *a: None)
    monkeypatch.setattr(runner_mod, "static_gate", lambda *a, **k: None)
    monkeypatch.setattr(runner_mod, "_gate", gate)
    monkeypatch.setattr(runner_mod, "_admit_ridge_multi", admit)
    monkeypatch.setattr(runner_mod.certificate, "admission_refusal", general)
    loaded = SimpleNamespace(model=book, families=[SimpleNamespace(model=family)])
    with pytest.raises(RunRefused, match="refused for the test"):
        asyncio.run(runner_mod.run_book(loaded, _ctx(ledger=ledger), mode="real"))
    assert order == ["gate", ("admit", book.book, family.family, "real")]
    assert "start_runs" not in ledger.calls


# --- the spec-load checks ------------------------------------------------------------------


def test_a_matching_family_passes_spec_load_with_members_past_the_route_bound(member_set):
    family = _family()
    runner_mod._check_spec(family, "real", _book(family))
    # the memory check after the provenance config: no per-member route is consulted
    runner_mod._check_member_memory(family, {"1d": CONFIG})


@pytest.mark.parametrize(
    ("family_of", "book_of", "match"),
    [
        (lambda: _family(tuple(reversed(COLUMNS))), None, "member columns are not the member set"),
        (lambda: _family(COLUMNS[:2]), None, "member columns are not the member set"),
        (lambda: _family(max_age=2), None, "not the certified 1d centred feature route"),
        (_family, lambda f: _book(f, timing_statistic="e17"), "the cells certify e17_persistent"),
        (_family, lambda f: _book(f, warmup_sessions=100), "warmup is not the family's"),
        (
            _family,
            lambda f: _book(f).model_copy(
                update={"construction": f.construction.model_copy(update={"coverage_floor": 10})}
            ),
            "construction is not the family's",
        ),
    ],
)
def test_each_ridge_multi_spec_rule_refuses(member_set, family_of, book_of, match):
    family = family_of()
    book = (book_of or _book)(family)
    with pytest.raises(RunRefused, match=match):
        runner_mod._check_spec(family, "real", book)


def test_the_combined_family_runs_only_in_a_ridge_multi_book(member_set):
    family = _family()
    equal = parse_spec_text(BOOK).model_copy(
        update={
            "combiner": CombinerSpec(
                kind="equal_weight", signs={f"features.{m.name}": 1 for m in family.members}
            )
        }
    )
    for book in (None, equal):
        with pytest.raises(RunRefused, match="runs only in a ridge_multi book"):
            runner_mod._check_spec(family, "real", book)
    plain = _family(signal=FEATURES)
    with pytest.raises(RunRefused, match="runs only in a ridge_multi book"):
        runner_mod._check_spec(plain, "real", _book(plain))
    runner_mod._check_spec(family, "synthetic", None)  # synthetic stays open


def test_the_persistent_statistic_is_open_on_a_ridge_multi_book_only(member_set, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(runner_mod, "_check_spec", lambda *a, **k: None)
    family = _family()
    book = _book(family)
    loaded = SimpleNamespace(model=book, families=[SimpleNamespace(model=family)])
    runner_mod._check_spec_tree(loaded)
    ridge = parse_spec_text(BOOK).model_copy(update={"scoring": book.scoring})
    with pytest.raises(RunRefused, match="only for a ridge_multi book"):
        runner_mod._check_spec_tree(SimpleNamespace(model=ridge, families=loaded.families))


# --- the combiner ---------------------------------------------------------------------------


def test_the_book_builds_the_cells_combiner():
    family = _family()
    book = _book(family)
    assert runner_mod._combiner_kind(book) == "ridge_multi"
    assert runner_mod._combiner_features(book) == ()
    built = runner_mod._combiner(book, [], 1, nb.HORIZON)
    assert isinstance(built, MultiInputRidgeSpec)
    assert built == nb.spec_for(nb.CombinedScenario("certified", members=nb.MIN_MEMBERS))
    assert built.refit_anchor == date(2004, 1, 2)
