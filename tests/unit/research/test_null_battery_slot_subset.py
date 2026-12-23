"""The slot-subset battery and its routing (todo 457 step 3, design 2026-12-22 tests 9 and 10)."""

import copy
import dataclasses
import json

import numpy as np
import pytest

from src.intelligence.research import battery_pass, keep_gate, null_battery, runner
from src.intelligence.research import null_battery_slot_subset as nb
from src.intelligence.research.runner import RunRefused, static_gate
from src.intelligence.research.spec import FamilySpec, load_spec_from_file
from tests.unit.research.test_spec_hashes_pinned import ROOT

SMALL = dict(sessions=700, names=25, bars_per_session=8)


def _spec(**construction) -> FamilySpec:
    base = load_spec_from_file(ROOT / "research/specs/family1_h2.yaml", root=ROOT).model
    dump = copy.deepcopy(base.model_dump(mode="json"))
    dump["construction"].update(construction)
    return FamilySpec.model_validate(dump)


def _gated(slots=(0, 12), keep=0.1, horizon=2) -> FamilySpec:
    dump = _spec().model_dump(mode="json")
    dump["construction"].update({"trade_slots": list(slots), "keep": keep})
    dump["horizon"] = horizon
    return FamilySpec.model_validate(dump)


def test_cells_are_family_ones_in_order():
    assert [c.name for c in nb.scenarios()] == [c.name for c in null_battery.scenarios()]
    assert nb.scenarios() == null_battery.scenarios()
    assert len(nb.CONFIGURATIONS) == 7 and len({c.name for c in nb.CONFIGURATIONS}) == 7


@pytest.mark.parametrize("s1", [False, True])
def test_one_simulation_scores_seven_configurations_and_draws_no_extra(monkeypatch, s1):
    sc = null_battery.NullScenario("t", s1=s1, t4_noise=True, **SMALL)
    seen = []
    real = np.random.default_rng

    def spy(seed):
        seen.append(real(seed))
        return seen[-1]

    monkeypatch.setattr(nb.np.random, "default_rng", spy)
    out = nb.simulate_timings(sc, 11)
    assert len(out) == 14 and {a.split("/")[1] for a in out} == {"mean5", "mean20"}
    assert len(seen) == 1
    fresh = real(11)  # the ungated simulation's draws: slots, listing, bar split
    u = null_battery._slot_returns(sc, fresh)
    null_battery.listing_mask(sc, fresh)
    null_battery._bars(u, fresh)
    assert seen[0].bit_generator.state == fresh.bit_generator.state


def test_s1_at_the_slot_horizon_is_null_battery_s1():
    sc = null_battery.NullScenario("s", s1=True, **SMALL)
    _, _, _, bars = nb.draw_panel(sc, 3)
    got = nb._s1_residuals(bars, sc, null_battery.SLOT_BARS)
    want = null_battery._s1(bars, sc)
    np.testing.assert_array_equal(got[0], want[0])
    np.testing.assert_array_equal(got[1], want[1])


@pytest.mark.parametrize("keep", [None, 0.1, 0.3])
def test_masked_scoring_equals_gating_every_row_then_masking(keep):
    rng = np.random.default_rng(4)
    for _ in range(3):
        n, m, bps = 8 * 40, 30, 8
        alpha = rng.normal(size=(n, m)).round(1)
        alpha[rng.random((n, m)) < 0.15] = np.nan
        vol = rng.uniform(0.005, 0.02, (n, m))
        vol[rng.random((n, m)) < 0.05] = np.nan
        mask = keep_gate.slot_rows(n, bps, (0, 3))
        if keep is None:
            full, has_full = nb.rank_vol_neutral_weights(
                alpha, vol=vol, direction=1.0, coverage_floor=20
            )
        else:
            full, has_full = keep_gate.keep_gate_weights(
                alpha, vol, keep=keep, coverage_floor=20, direction=1.0
            )
        w, has = nb.masked_weights(alpha, vol, mask, keep)
        np.testing.assert_array_equal(w[mask], full[mask])
        np.testing.assert_array_equal(has[mask], has_full[mask])
        assert not w[~mask].any() and not has[~mask].any()
        target = rng.normal(0, 0.01, (n, m))
        trade = np.ones(n, dtype=bool) & mask
        kw = dict(
            bars_per_session=bps, warmup_sessions=5, memory_sessions=3, min_history_sessions=5
        )
        a = nb.timing_test(w, target, has, trade, **kw)
        b = nb.timing_test(np.where(mask[:, None], full, 0.0), target, has_full & mask, trade, **kw)
        np.testing.assert_array_equal(a.series, b.series)


def test_closing_slot_is_the_last_slot_of_a_short_session():
    assert nb._cell_slots((0, 12), 26) == (0, 12)
    assert nb._cell_slots((0, 12), 8) == (0, 3)


# test 9: routing with fake records


def _record(spec, battery=nb.__name__):
    cells = [dataclasses.asdict(s) for s in nb.scenarios()]
    arms = [f"{c.name}/mean{w}" for c in nb.CONFIGURATIONS for w in nb.MEMBER_WINDOWS]
    gating = [c["name"] for c in cells if c["name"] not in nb.DIAGNOSTIC_CELLS]
    family = runner.family_module(spec)
    return {
        "schema": battery_pass.SCHEMA,
        "battery": battery,
        "sims_per_cell": 1000,
        "scenarios": cells,
        "diagnostic_cells": sorted(nb.DIAGNOSTIC_CELLS),
        "failures": [],
        "report": [
            {
                "cell": cell,
                "arm": arm,
                "sims": 1000,
                "levels": {str(a): {"rejected": 0} for a in battery_pass.ALPHAS},
            }
            for cell in gating
            for arm in arms
        ],
        "binding": {
            "family": spec.family,
            "battery_input_hash": battery_pass.battery_input_hash(spec),
            "battery_code_key": battery_pass.battery_code_key(battery, family.__name__),
        },
    }


def test_routing_refuses_family_ones_pass_and_admits_its_own(monkeypatch):
    spec = _gated(slots=(0,), keep=0.1, horizon=2)
    other = _gated(slots=(12,), keep=0.1, horizon=2)
    ungated = _spec()
    ungated_record = _record(ungated, battery="src.intelligence.research.null_battery")
    monkeypatch.setattr(battery_pass, "load_records", lambda: [ungated_record])
    with pytest.raises(RunRefused, match="no recorded E17 battery pass is current"):
        static_gate(spec, require_pass=True)
    monkeypatch.setattr(battery_pass, "load_records", lambda: [_record(spec)])
    assert static_gate(spec, require_pass=True).battery == nb.__name__
    with pytest.raises(RunRefused, match="recorded for other inputs"):  # another configuration
        static_gate(other, require_pass=True)


@pytest.mark.parametrize(
    "spec",
    [_gated(slots=(0,), keep=0.2), _gated(slots=(5,), keep=0.1), _gated(keep=0.1, horizon=4)],
)
def test_an_undeclared_configuration_is_refused_even_with_a_record(monkeypatch, spec):
    monkeypatch.setattr(battery_pass, "load_records", lambda: [_record(spec)])
    with pytest.raises(RunRefused, match="scores this gated configuration"):
        static_gate(spec, require_pass=True)
    with pytest.raises(RunRefused, match="scores this gated configuration"):
        static_gate(spec, require_pass=False)
    # a synthetic run charges nothing: the named allowance admits it (tests, the capture)
    assert static_gate(spec, require_pass=False, allow_gated_synthetic=True).battery == nb.__name__


def test_every_declared_configuration_has_its_own_input_hash():
    specs = [_gated(c.slots, c.keep, c.horizon) for c in nb.CONFIGURATIONS]
    assert all(nb.is_declared(s) for s in specs)
    assert len({battery_pass.battery_input_hash(s) for s in specs}) == 7
    assert battery_pass.battery_input_hash(_spec()) not in {
        battery_pass.battery_input_hash(s) for s in specs
    }


def test_inputs_mismatch_names_each_hard_coded_field():
    base = _gated(slots=(0,), keep=0.1, horizon=2)
    members = [m for m in base.members if m.params.get("window_sessions") in nb.MEMBER_WINDOWS]
    assert len(members) == 2
    good = base.model_copy(update={"members": members})
    assert nb.inputs_mismatch(good) == []
    assert len(nb.inputs_mismatch(base)) == 2  # the 1 and 40 session members

    def changed(path, value):
        if len(path) == 1:
            return good.model_copy(update={path[0]: value})
        block = getattr(good, path[0]).model_copy(update={path[1]: value})
        return good.model_copy(update={path[0]: block})

    cases = {
        "direction": (("construction", "direction"), -1.0),
        "coverage_floor": (("construction", "coverage_floor"), 19),
        "vol_min_finite": (("construction", "vol_min_finite_fraction"), 1.0),
        "warmup_sessions": (("scoring", "warmup_sessions"), 251),
        "factor_spec": (("factor_spec",), "vintage_0"),
    }
    for name, (path, value) in cases.items():
        assert nb.inputs_mismatch(changed(path, value)) == [name], name
    # a longer window also moves the finite-row minimum the battery simulates
    longer = changed(("construction", "vol_window_sessions"), 21)
    assert nb.inputs_mismatch(longer) == ["vol_window_sessions", "vol_min_finite"]
    loose = changed(("construction", "vol_min_finite_fraction"), 0.05)
    assert nb.inputs_mismatch(loose) == ["vol_min_finite"]


@pytest.mark.parametrize(
    "update, reason",
    [
        ({"panel_source": "close"}, "reads another series"),
        ({"input": object()}, "reads another series"),
        ({"slot_history_sessions": 60}, "history that is not its window"),
    ],
)
def test_inputs_mismatch_refuses_a_member_the_battery_does_not_simulate(update, reason):
    base = _gated(slots=(0,), keep=0.1, horizon=2)
    members = [m for m in base.members if m.params.get("window_sessions") in nb.MEMBER_WINDOWS]
    members[0] = members[0].model_copy(update=update)
    spec = base.model_copy(update={"members": members})
    assert [r for r in nb.inputs_mismatch(spec) if reason in r]


def test_another_session_grid_is_not_a_declared_configuration(monkeypatch):
    """A record binds no session grid (the input hash has none): the battery must refuse it."""
    spec = _gated(slots=(0,), keep=0.1, horizon=2)
    wide = spec.model_copy(
        update={"panel": spec.panel.model_copy(update={"tf": "5m", "bars_per_session": 78})}
    )
    assert wide.panel.analysis_bars_per_session == 78
    assert battery_pass.battery_input_hash(wide) == battery_pass.battery_input_hash(spec)
    assert any("26 rows" in reason for reason in nb.inputs_mismatch(wide))
    monkeypatch.setattr(battery_pass, "load_records", lambda: [_record(spec)])
    with pytest.raises(RunRefused, match="scores this gated configuration"):
        static_gate(wide, require_pass=True)


# the pass rule: every arm of every gating cell, at family 1's bounds (75, 22, 8). The looser
# per-configuration rule of design section 8 needs a ledger entry and the owner's yes.


@pytest.mark.parametrize("own_arm", [True, False])
@pytest.mark.parametrize("level, bound", [(0.05, 75), (0.01, 22), (0.00167, 8)])
def test_a_slot_subset_record_is_judged_on_every_arm_at_family_ones_bounds(
    monkeypatch, own_arm, level, bound
):
    spec = _gated(slots=(0,), keep=0.1, horizon=2)
    record = _record(spec)
    arm = "slots0_keep0.1/mean5" if own_arm else "slots12_all/mean5"
    monkeypatch.setattr(battery_pass, "load_records", lambda: [record])
    for row in record["report"]:
        if row["arm"] == arm:
            row["levels"][str(level)] = {"rejected": bound}
    assert static_gate(spec, require_pass=True).battery == nb.__name__
    for row in record["report"]:
        if row["arm"] == arm:
            row["levels"][str(level)] = {"rejected": bound + 1}
    with pytest.raises(RunRefused, match=f"{bound + 1} > {bound}"):
        static_gate(spec, require_pass=True)


def test_a_driver_failure_refuses_a_slot_subset_record(monkeypatch):
    spec = _gated(slots=(0,), keep=0.1, horizon=2)
    record = {**_record(spec), "failures": ["x/y at 0.05: 99 > 75"]}
    monkeypatch.setattr(battery_pass, "load_records", lambda: [record])
    with pytest.raises(RunRefused, match="non-diagnostic failure"):
        static_gate(spec, require_pass=True)


# What problems() of c16c91902 (the joint rule) returned for each stored record
# and for mutations of it. Records are never overwritten, so these stay true; the cells judged are
# the record's own.
_SAME_ARMS = "the gating cells do not all report the same arms"
_BEFORE = {
    "daily_residual_2026-11-21": "daily_gaussian/book_equal at 0.05: 250 > 249",
    "family10_volume_shock_2026-11-24": "volume_gaussian/book_equal at 0.05: 136 > 135",
    "seasonality_2026-11-21": "seasonal_gaussian/book_equal at 0.05: 76 > 75",
}


@pytest.mark.parametrize("name", sorted(_BEFORE))
def test_a_stored_record_gets_the_verdict_it_got_before(name):
    record = json.loads((battery_pass.RECORD_DIR / f"{name}.json").read_text())
    diagnostic = set(record.get("diagnostic_cells", ()))
    gating = next(c["name"] for c in record["scenarios"] if c["name"] not in diagnostic)
    first = next(i for i, r in enumerate(record["report"]) if r["cell"] == gating)
    bound = int(_BEFORE[name].rsplit("> ", 1)[1])

    def judged(change=lambda r, cells: None):
        out, cells = copy.deepcopy(record), copy.deepcopy(record["scenarios"])
        change(out, cells)
        return battery_pass.problems(out, cells)

    def reject(n):
        return lambda r, _: r["report"][first]["levels"].update({"0.05": {"rejected": n}})

    assert judged() == []
    assert judged(reject(bound)) == []
    assert judged(reject(bound + 1)) == [_BEFORE[name]]
    assert judged(lambda r, _: r["report"].pop(first)) == [_SAME_ARMS]
    assert judged(lambda _, cells: cells.append({"name": "absent_cell"})) == [
        "scenario absent_cell not run",
        "absent_cell: no report rows",
    ]
    assert judged(lambda r, _: r.update(failures=["x/y at 0.05: 99 > 75"])) == [
        "1 non-diagnostic failure(s), e.g. x/y at 0.05: 99 > 75"
    ]
    assert judged(lambda r, _: r.update(sims_per_cell=10)) == ["10 sims per cell, below 1000"]
