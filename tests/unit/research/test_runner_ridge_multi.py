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

import numpy as np
import pytest

from src.intelligence.research import certificate, synthetic_members
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec
from src.intelligence.research.families import combined_features, features
from src.intelligence.research.runner import (
    BudgetConfig,
    ContributionConfig,
    RunContext,
    RunRefused,
)
from src.intelligence.research.spec import CombinerSpec, TargetWindow, parse_spec_text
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
    window = TargetWindow(**nb.TARGET_WINDOW, max_late_exit_share=0.005, max_unpriced_share=1.0)
    panel = spec.panel.model_copy(update={"target_window": window})
    return spec.model_copy(
        update={"panel": panel, "construction": construction, "scoring": scoring}
    )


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
            "construction": family.construction.model_copy(
                update={
                    "scored_names_only": nb.SCORED_NAMES_ONLY,
                    "vol_floor_quantile": nb.VOL_FLOOR_QUANTILE,
                }
            ),
            "scoring": family.scoring.model_copy(update=scoring),
        }
    )


def _memories(family):
    return {m.name: runner_mod._member_memory(family, m, {"1d": CONFIG}) for m in family.members}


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


# --- T5: the family module ----------------------------------------------------------------


def test_the_family_module_is_combined_features_and_names_the_combined_battery():
    """T5 pins NULL_BATTERY: the runner routes the book to this battery through it."""
    assert COMBINED == "src.intelligence.research.families.combined_features.centred"
    assert combined_features.NULL_BATTERY == nb.__name__
    assert combined_features.centred is features.centred  # _check_member_signal's identity
    assert runner_mod.family_module(_family()) is combined_features


_SHARED = dataclasses.make_dataclass("P", [("signal_share", float), ("seed", int)])(0.5, 3)


def test_check_family_plant_accepts_the_module_and_refuses_an_intraday_book():
    family = _family()
    assert runner_mod.check_family_plant([family], _SHARED) == [combined_features]
    with pytest.raises(ValueError, match="daily"):
        combined_features.validate_plant(_SHARED, 78)


def test_validate_plant_refuses_a_power_spec_without_a_signal_share():
    power = parse_spec_text(BOOK).power
    with pytest.raises(ValueError, match="signal_share"):
        combined_features.validate_plant(power, 1)
    with pytest.raises(RunRefused, match="signal_share"):
        runner_mod.check_family_plant([_family()], power)


def test_run_book_refuses_a_book_without_a_signal_share_before_the_ledger(monkeypatch):
    """The share refusal runs in check_family_plant, before the provenance gate and before the
    ledger opens a run: a refused book is never charged."""
    from types import SimpleNamespace

    from tests.unit.research.test_runner_order import FakeLedger

    family = _family()
    book = _book(family)
    ledger = FakeLedger()

    async def gate(loaded, ctx):
        raise AssertionError("the gate ran: the share refusal came too late")

    monkeypatch.setattr(runner_mod, "_gate", gate)
    loaded = SimpleNamespace(model=book, families=[SimpleNamespace(model=family)])
    with pytest.raises(RunRefused, match="signal_share"):
        asyncio.run(runner_mod.run_book(loaded, _ctx(ledger=ledger), mode="real"))
    assert ledger.calls == []  # no ledger call at all, so no research_run row


def test_run_book_refuses_on_memory_before_the_ledger(monkeypatch, tmp_path):
    """Plan 2 T10 (review B3, B4): n is S0's sessions with the members' warmup prefix and m the
    universe count, never from S0; the estimate is the resident arrays plus the largest phase,
    the power phase counting each worker's replicate and process baseline, so an out-of-memory
    refusal never charges a look."""
    from types import SimpleNamespace

    from tests.unit.research.test_runner_order import FakeLedger

    family = _family()
    power = parse_spec_text(BOOK).power.model_copy(update={"calibration_panels": 4})
    book = _book(family).model_copy(update={"power": power})
    ledger = FakeLedger()
    universe_calls = []

    async def gate(loaded, ctx):
        return tmp_path, "c" * 40

    async def admit(book, spec, ctx, mode):
        return _memories(spec)

    async def universe(dsn, spec):
        universe_calls.append(spec.panel.universe)
        return [f"N{i}" for i in range(300)], None

    async def read_sizes(dsn):
        return 100, 16

    async def analysis_panel(*a, **k):
        raise AssertionError("S0 ran: the memory refusal came too late")

    monkeypatch.setattr(runner_mod, "check_family_plant", lambda families, power: None)
    monkeypatch.setattr(runner_mod, "_gate", gate)
    monkeypatch.setattr(runner_mod, "_admit_ridge_multi", admit)
    monkeypatch.setattr(runner_mod, "_universe", universe)
    monkeypatch.setattr(runner_mod, "_analysis_panel", analysis_panel)
    monkeypatch.setattr(runner_mod, "_s0_read_sizes", read_sizes)
    monkeypatch.setattr(runner_mod, "mem_available_bytes", lambda: 2**40)
    loaded = SimpleNamespace(model=book, families=[SimpleNamespace(model=family)])
    ctx = _ctx(ledger=ledger, dsn="dsn", member_store_dir=tmp_path, mem_floor_gib=0.001, workers=3)
    with pytest.raises(RunRefused, match="memory refused before the ledger"):
        asyncio.run(runner_mod.run_book(loaded, ctx, mode="real"))
    assert ledger.calls == []  # no research_run row
    assert universe_calls == [family.panel.universe]

    assert family.panel.total_return is None  # m is the universe count here
    n, m, basis = asyncio.run(runner_mod._preflight_book_shape(family, ctx, _memories(family)))
    span = (date.fromisoformat(family.panel.start), date.fromisoformat(family.panel.end_exclusive))
    scored = len([d for d in runner_mod.nyse_sessions(*span) if d < span[1]])
    prefix = basis["warmup_prefix"]
    assert prefix == runner_mod._warmup_prefix(family, {"1d": CONFIG}) > 0
    assert m == 300 and n == (scored + prefix) * family.panel.bars_per_session

    from src.intelligence.research import member_store

    monkeypatch.setattr(runner_mod, "process_rss_bytes", lambda: 10**8)
    bps = family.panel.bars_per_session
    block = runner_mod._book_memory_budget(
        book, n, 300, len(family.members), bps, 5, ctx, s0_read=(100, 16)
    )
    terms = block["terms"]
    combiner = runner_mod._combiner(book, [], bps, 5)
    walker = dict(
        block_rows=block["block_rows"],
        buffer_rows=combiner.training_rows + book.combiner.refit_sessions * bps,
        inner_rows=-(-combiner.window_rows // combiner.inner_blocks) + 1,
    )
    replicate = member_store.replicate_peak_bytes(n, 300, len(family.members), **walker)
    assert terms["power"] == 3 * (replicate + 10**8)
    assert terms["calibration"] >= 4 * (3 * 8 + 1) * n * 300
    phases = ("s2", "calibration", "power", "s8", "diagnostics", "shift")
    assert block["estimated_peak_bytes"] == max(
        terms["s0"], terms["resident"] + max(terms[p] for p in phases)
    )


def test_make_plant_reads_the_member_set_taus_and_refuses_without_a_signal_share(member_set):
    power = parse_spec_text(BOOK).power
    with pytest.raises(ValueError, match="signal_share"):
        combined_features.make_plant(power, None, 1)
    shared = _SHARED
    plant = combined_features.make_plant(shared, None, 1)
    memory = dict(member_set.memory_sessions)
    assert plant.taus == tuple(nb.member_tau(memory[c]) for c in member_set.columns)
    assert isinstance(plant, synthetic_members.MemberPlant)


def test_the_battery_closure_is_section_4_2_plus_the_family_module_and_the_plant():
    """52 entries with families.features standing in (51 before the window target joined
    transforms, 72 before the 2026-12-30 move of the shared helpers into synthetic_daily); the real family module adds exactly itself and T11's plant, and no Group B file (power.py).
    """
    from src.core import code_identity
    from src.intelligence.research import battery_pass

    def closure(family: str) -> set[str]:
        entries = [nb.__name__, family, *battery_pass.EXTRA_ENTRIES]
        return set(code_identity.import_closure(entries, io_boundary=battery_pass.OPAQUE))

    stand_in = closure(features.__name__)
    real = closure(combined_features.__name__)
    print(sorted(real))
    assert len(stand_in) == 52
    assert real - stand_in == {combined_features.__name__, synthetic_members.__name__}
    assert stand_in <= real
    assert "src.intelligence.research.power" not in real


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


def test_run_book_refuses_a_contribution_config_before_the_gate_and_the_ledger(monkeypatch):
    """Plan 2 G11: a contribution config on the context refuses a ridge_multi book in run_book
    itself, before the gate and the ledger, so it is never charged. The S8 check that raises the
    same message sits behind this one."""
    from types import SimpleNamespace

    from tests.unit.research.test_runner_order import FakeLedger

    family = _family()
    ledger = FakeLedger()

    async def gate(loaded, ctx):
        raise AssertionError("the gate ran: the contribution refusal came too late")

    monkeypatch.setattr(runner_mod, "check_family_plant", lambda *a: None)
    monkeypatch.setattr(runner_mod, "static_gate", lambda *a, **k: None)
    monkeypatch.setattr(runner_mod, "_gate", gate)
    loaded = SimpleNamespace(model=_book(family), families=[SimpleNamespace(model=family)])
    ctx = _ctx(ledger=ledger, contribution=ContributionConfig(exact_max_families=12))
    with pytest.raises(RunRefused, match="contribution subset refits are off"):
        asyncio.run(runner_mod.run_book(loaded, ctx, mode="real"))
    assert ledger.calls == []  # no ledger call at all, so no research_run row


def test_run_book_admits_a_ridge_multi_book_after_the_gate_and_before_the_ledger(
    member_set, monkeypatch, tmp_path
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
    ctx = _ctx(ledger=ledger, member_store_dir=tmp_path, mem_floor_gib=64.0)
    with pytest.raises(RunRefused, match="refused for the test"):
        asyncio.run(runner_mod.run_book(loaded, ctx, mode="real"))
    assert order == ["gate", ("admit", book.book, family.family, "real")]
    assert "start_runs" not in ledger.calls
    # plan 2 T9: a real ridge_multi book without a member store volume is refused after the gate
    order.clear()
    with pytest.raises(RunRefused, match="member_store_dir and mem_floor_gib"):
        asyncio.run(runner_mod.run_book(loaded, _ctx(ledger=ledger), mode="real"))
    assert order == ["gate"]
    assert "start_runs" not in ledger.calls


# --- the spec-load checks ------------------------------------------------------------------


def test_a_matching_family_passes_spec_load_with_members_past_the_route_bound(member_set):
    family = _family()
    runner_mod._check_spec(family, "real", _book(family))
    # the memory check after the provenance config: no per-member route is consulted
    runner_mod._check_member_memory(family, {"1d": CONFIG})


def _family_with(**construction):
    f = _family()
    return f.model_copy(update={"construction": f.construction.model_copy(update=construction)})


@pytest.mark.parametrize(
    ("construction", "match"),
    [
        ({"name": "vol_normalized"}, "construction vol_normalized: the cells certify"),
        ({"name": "mean_variance"}, "construction mean_variance: the cells certify"),
        ({"direction": -1}, "direction -1: the cells run direction 1"),
        ({"vol_min_finite_fraction": 0.8}, "vol_min_finite 48: the cells run 30"),
    ],
)
def test_a_family_construction_the_cells_do_not_run_is_refused(member_set, construction, match):
    """Admission checks the construction directly (name, direction, vol fraction), so it does
    not depend on the family module naming the battery whose inputs_mismatch also checks it."""
    family = _family_with(**construction)
    with pytest.raises(RunRefused, match=match):
        runner_mod._check_ridge_multi_members(family, _book(family))


def test_the_certified_construction_is_admitted(member_set):
    family = _family()
    assert family.construction.name == nb.CONSTRUCTION
    runner_mod._check_ridge_multi_members(family, _book(family))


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


def _panel_family(**panel):
    """A 1d family whose panel the parser would refuse: model_copy skips the validators, so the
    runner's own check is what is tested."""
    family = _family()
    return family.model_copy(update={"panel": family.panel.model_copy(update=panel)})


@pytest.mark.parametrize(
    ("panel", "match"),
    [
        ({"transform": "session_legs"}, "transform session_legs"),
        ({"bars_per_session": 78}, "78 analysis rows per session"),
    ],
)
def test_a_ridge_multi_book_off_the_identity_daily_panel_is_refused(member_set, panel, match):
    family = _panel_family(**panel)
    with pytest.raises(RunRefused, match=match):
        runner_mod._check_ridge_multi_members(family, _book(family))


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
    built = runner_mod._combiner(book, [], 1, nb.SPAN_HORIZON)
    assert isinstance(built, MultiInputRidgeSpec)
    assert built == nb.spec_for(nb.CombinedScenario("certified", members=nb.MIN_MEMBERS))
    assert built.refit_anchor == date(2004, 1, 2)


# --- T8: S8 on the certified statistic ------------------------------------------------------

_CELL = nb.CombinedScenario(
    "t8", members=8, names=40, sessions=900, tau_mix="5:4,60:4", max_member_memory=30
)


@pytest.fixture(scope="module")
def null_book():
    """One small H0 panel of the battery (its own generator, seed, dates, vol and trade), and the
    battery's `book_ridge` arm on it, called directly."""
    from src.intelligence.research.construction import RankVolNeutral, scored_name_vol
    from src.intelligence.research.horizon import HorizonRule
    from src.intelligence.research.portfolio import trailing_vol
    from src.intelligence.research.timing_persistence import persistent_book_timing

    seed = 5
    resid, target = nb.null_panel(_CELL, seed)
    stack = nb.member_stack(_CELL, seed, resid)
    dates = nb._session_bounds(_CELL.sessions)[0]
    vol = trailing_vol(
        resid, window_rows=nb.VOL_WINDOW_SESSIONS, min_finite=nb.VOL_WINDOW_SESSIONS // 2
    )
    trade = np.zeros(len(resid), dtype=bool)
    trade[nb._WARMUP_SESSIONS :] = True
    memory = nb.cell_memory_sessions(_CELL)
    vol = scored_name_vol(vol, target, trade, memory_sessions=memory, bars_per_session=1)
    arm = persistent_book_timing(
        stack,
        target,
        vol,
        trade,
        combiner=nb.spec_for(_CELL),
        overlap_sessions=nb.HORIZON - 1,
        rule=RankVolNeutral(1.0, nb.COVERAGE_FLOOR, vol_floor_quantile=nb.VOL_FLOOR_QUANTILE),
        bars_per_session=1,
        warmup_sessions=nb._WARMUP_SESSIONS,
        memory_sessions=memory,
        row_session_dates=dates,
        horizon_rule=HorizonRule(),
    )
    return dict(
        stack=stack, target=target, vol=vol, trade=trade, dates=dates, memory=memory, arm=arm
    )


def _runner_book_test(null_book):

    family = _family()
    book = _book(family, combiner=_combiner(min_members=nb.spec_for(_CELL).min_members))
    return runner_mod._book_test(
        book,
        null_book["stack"],
        null_book["target"],
        null_book["vol"],
        null_book["trade"],
        combiner=runner_mod._combiner(book, [], 1, nb.SPAN_HORIZON),
        bps=1,
        warmup_sessions=book.scoring.warmup_sessions,
        memory_sessions=null_book["memory"],
        horizon=nb.HORIZON,
        horizon_rule=runner_mod._horizon_rule(book),
        row_session_dates=null_book["dates"],
        session_dates=null_book["dates"],
    )


def test_the_runner_scores_a_ridge_multi_book_with_the_batterys_book_ridge_arm(null_book):
    booked, series, fields = _runner_book_test(null_book)
    arm = null_book["arm"].timing
    assert (booked.timing.hac.t, booked.timing.hac.p, booked.timing.hac.n) == (
        arm.hac.t,
        arm.hac.p,
        arm.hac.n,
    )
    np.testing.assert_array_equal(booked.combined, null_book["arm"].combined)
    assert np.isfinite(arm.hac.t) and arm.persistence_lags > 0
    # the series carries the influence series and its lags; the decision names them
    assert (series.overlap_lags, series.persistence_lags) == (
        nb.HORIZON - 1,
        arm.persistence_lags,
    )
    assert len(series.influence) == np.isfinite(arm.influence).sum()
    assert fields == {
        "statistic": "hac_timing_t_e17_persistent",
        "overlap_lags": nb.HORIZON - 1,
        "persistence_lags": arm.persistence_lags,
    }


def test_select_books_retest_of_the_stored_series_reproduces_the_records_t(null_book):
    """The counted read tests the statistic the record reports: the stored book series, as the
    ledger stores it (research_run_series), through select_books' own universe and StepM path,
    gives the record's t. It sums the influence series where the record sums D_s
    (stepm_persistent's docstring), so the two agree to floating point, not bit for bit: on this
    panel they differ by one ulp (4.4e-16 at t = 1.91, measured 2026-12-07). Bit equality would
    need an edit to timing_persistence (certified) or stepm_persistent (attested)."""
    from scripts.research import select_books as sb

    booked, series, fields = _runner_book_test(null_book)
    row = {
        "run_id": "book",
        "is_control": False,
        "statistic": fields["statistic"],
        "sessions": series.sessions_as_dates(),
        "d_s": series.values.tolist(),
        "influence_sessions": series.influence_dates(),
        "influence": series.influence_values(),
        "influence_overlap_lags": series.overlap_lags,
        "influence_persistence_lags": series.persistence_lags,
    }
    assert sb.is_persistent(row) and sb.persistent_refusal([row]) == []
    _, matrix = sb.universe_matrix([row])
    out = sb.run_stepm(
        [row],
        matrix,
        persistent=True,
        block_mean=20.0,
        max_horizon_sessions=nb.HORIZON,
        reps=20,
        fwer=0.05,
        seed=1,
    )
    assert out.t[0] == pytest.approx(booked.timing.hac.t, rel=1e-12, abs=0)
