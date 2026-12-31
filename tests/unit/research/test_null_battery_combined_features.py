"""The combined-feature book's H0 battery (todo 442, certificate plan Task 3). Small panels:
the full 4,000 x 60 x 199 cells belong to the run."""

import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest

from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research.spec import TargetWindow

_SMALL = dict(sessions=900, names=25, members=10, max_member_memory=10)


def _cell(**kw) -> nb.CombinedScenario:
    return nb.CombinedScenario("small", **{**_SMALL, **kw})


def test_cells_are_the_twelve_declared_in_order() -> None:
    names = [sc.name for sc in nb.scenarios()]
    assert names == [
        "cfr_mix",
        "cfr_fast",
        "cfr_slow",
        "cfr_path",
        "cfr_t4",
        "cfr_factor",
        "cfr_static",
        "cfr_late",
        "cfr_hostile",
        "cfr_hostile_n600",
        "cfr_static_n600",
        "cfr_static_vol_stress",
    ]
    assert nb.GATING_CELLS == tuple(n for n in names if n != "cfr_static_vol_stress")
    assert nb.DIAGNOSTIC_CELLS == {"cfr_static_vol_stress"}
    assert sum(c for _, c in nb.MEMBER_TAU_CLASSES) == nb.MEMBERS


def test_the_member_stack_has_the_declared_tau_classes_and_missingness() -> None:
    taus = nb._taus(nb.CombinedScenario("mix"))
    assert [(t, taus.count(t)) for t, _ in nb.MEMBER_TAU_CLASSES] == list(nb.MEMBER_TAU_CLASSES)
    sc = _cell(late_fraction=0.4, late_name=True, undefined_share=0.5, members=20)
    resid, _ = nb.daily_null_panel(nb._daily(sc), 3)
    stack = nb.member_stack(sc, 3, resid)
    assert stack.shape == (900, 25, 20) and stack.dtype == np.float32
    # unlisted cells are NaN in every member
    assert np.isnan(stack[~np.isfinite(resid)]).all()
    # an undefined name loses the same contiguous block of members
    block = np.isnan(stack[300:]).all(axis=(0, 2))
    assert not block.any()  # a name is not wholly absent...
    absent = np.isnan(stack[300:]).all(axis=0)  # [m, K]
    assert absent.any() and (absent.sum(axis=1) <= 6).all()


def test_members_are_independent_of_the_target_under_h0() -> None:
    sc = _cell(members=20, names=40)
    resid, target = nb.daily_null_panel(nb._daily(sc), 5)
    stack = nb.member_stack(sc, 5, resid)
    for j in (0, 7, 19):
        x, y = stack[:, :, j].ravel(), target.ravel()
        ok = np.isfinite(x) & np.isfinite(y)
        assert abs(np.corrcoef(x[ok], y[ok])[0, 1]) < 0.02


def test_a_path_built_member_reads_returns_up_to_t_minus_one_only() -> None:
    sc = _cell(path_built=True, members=8)
    resid, _ = nb.daily_null_panel(nb._daily(sc), 9)
    t = 400
    changed = resid.copy()
    changed[t:] = np.random.default_rng(0).standard_normal(changed[t:].shape)
    changed[t:][~np.isfinite(resid[t:])] = np.nan
    a, b = nb.member_stack(sc, 9, resid), nb.member_stack(sc, 9, changed)
    np.testing.assert_array_equal(a[: t + 1], b[: t + 1])
    assert not np.array_equal(a[t + 20 :], b[t + 20 :], equal_nan=True)


def test_the_book_arm_is_scored_on_the_669_statistic_at_the_declared_L(monkeypatch) -> None:
    assert nb.cell_memory_sessions(nb.CombinedScenario("x")) == 1164 + 10 + 263
    seen: dict = {}
    real = nb.persistent_book_timing

    def spy(*args, **kw):
        seen.update(memory=kw["memory_sessions"], overlap=kw["overlap_sessions"])
        seen["dates"] = kw["row_session_dates"]
        return real(*args, **kw)

    monkeypatch.setattr(nb, "persistent_book_timing", spy)
    sc = _cell()
    nb.simulate_detail(sc, 1)
    assert seen["memory"] == nb.cell_memory_sessions(sc)
    assert seen["overlap"] == nb.HORIZON - 1
    assert len(seen["dates"]) == sc.sessions


def test_the_book_is_built_with_the_declared_vol_window(monkeypatch) -> None:
    windows = []
    real = nb.trailing_vol

    def spy(returns, *, window_rows, min_finite):
        windows.append(window_rows)
        return real(returns, window_rows=window_rows, min_finite=min_finite)

    monkeypatch.setattr(nb, "trailing_vol", spy)
    nb.simulate_detail(_cell(), 1)
    assert windows == [60]


def test_a_small_panel_runs_end_to_end_and_is_bit_identical_across_calls() -> None:
    sc = _cell()
    first = nb.simulate_detail(sc, 4)
    assert list(first) == ["book_ridge"]
    assert first == nb.simulate_detail(sc, 4)
    t, p, n = first["book_ridge"]
    assert np.isfinite(t) and 0.0 <= p <= 1.0 and n > 0


def test_the_diagnostic_cell_reports_three_arms() -> None:
    sc = nb.CombinedScenario("cfr_static_vol_stress", **_SMALL)
    assert list(nb.simulate_detail(sc, 2)) == [
        "book_ridge",
        "report_ridge_e17",
        "report_equal_infold",
    ]


def test_the_old_set_is_the_199_members_at_memory_1164_with_no_resolved_file() -> None:
    assert nb.active_member_set(nb._CODE_ROOT / "no-such-root") == nb.LEGACY_MEMBER_SET
    assert (nb.LEGACY_MEMBER_SET.members, nb.LEGACY_MEMBER_SET.max_member_memory) == (199, 1164)
    for sc in nb.scenarios(nb.LEGACY_MEMBER_SET):
        assert (sc.members, sc.max_member_memory) == (199, 1164)
    assert (
        nb.cell_memory_sessions(nb.scenarios(nb.LEGACY_MEMBER_SET)[0]) == 1437
    )  # 1164 + span 10 + training 263


def test_a_larger_member_set_flows_into_every_cell_and_the_admission_check(monkeypatch) -> None:
    wide = nb.MemberSet(240, 1500)
    monkeypatch.setattr(nb, "active_member_set", lambda *_: wide)
    cells = nb.scenarios()
    assert {(sc.members, sc.max_member_memory) for sc in cells} == {(240, 1500)}
    taus = nb._taus(cells[0])
    assert len(taus) == 240 and set(taus) == {1, 5, 20, 60, 200}
    assert set(nb._taus(cells[2])) == {200}  # cfr_slow stays tau 200 at any count
    assert nb.certified_inputs() == {
        "target_window": nb.TARGET_WINDOW,
        "members": 240,
        "max_member_memory": 1500,
        "memory_sessions": nb.cell_memory_sessions(cells[0]),
    }


_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "member_memory_199.json"


def _member_set_199() -> nb.MemberSet:
    """The 199 real members at their member memory, the capture's `member_memory_sessions` (the
    resolver's input): the declared reach (`reach_bars`, feature_memory_bars under the stored 1d
    batches' provenance projection, R18)
    through the one member-memory definition at 1d, max_age_rows 1, no smoothing, no slot history
    (lead ruling 2026-12-07). The test re-derives it from the reach, so the two maps cannot
    drift apart."""
    from src.intelligence.research.member_memory import feature_member_memory_sessions

    capture = json.loads(_FIXTURE.read_text())
    memory = capture["member_memory_sessions"]
    assert memory == {
        c: feature_member_memory_sessions(
            source_memory_bars=r,
            source_bars_per_session=1,
            max_age_rows=1,
            smoothing_half_life=None,
            slot_history_sessions=0,
            book_bars_per_session=1,
        )
        for c, r in capture["reach_bars"].items()
    }
    return nb.member_set_from_registry(memory, controls=(), origins={c: "x" for c in memory})


def test_the_tau_classes_of_the_199_members_at_member_memory() -> None:
    ms = _member_set_199()
    assert ms.members == 199
    assert ms.max_member_memory == nb.LEGACY_MAX_MEMBER_MEMORY == 1164  # L's one definition
    assert nb.tau_classes(ms) == ((5, 20), (20, 55), (60, 44), (200, 80))
    cells = nb.scenarios(ms)
    assert {sc.tau_mix for sc in cells} == {"5:20,20:55,60:44,200:80"}
    taus = nb._taus(cells[0])
    assert [(t, taus.count(t)) for t, _ in nb.tau_classes(ms)] == list(nb.tau_classes(ms))
    assert set(nb._taus(cells[1])) <= {1, 5, 20} and set(nb._taus(cells[2])) == {200}


def test_the_prereg_map_with_the_328_to_504_band_at_tau_200() -> None:
    bands = {0: 1, 1: 5, 20: 5, 21: 20, 63: 20, 64: 60, 327: 60, 328: 200, 504: 200, 1164: 200}
    assert {m: nb.member_tau(m) for m in bands} == bands
    with pytest.raises(ValueError):
        nb.member_tau(-1)


def test_a_240_member_set_has_its_own_histogram() -> None:
    memory = {f"c{i:03d}": m for i, m in enumerate([0] * 10 + [15] * 50 + [40] * 80 + [400] * 100)}
    ms = nb.member_set_from_registry(memory, controls=(), origins={c: "x" for c in memory})
    assert ms.members == 240
    assert nb.tau_classes(ms) == ((1, 10), (5, 50), (20, 80), (200, 100))
    assert nb._taus(nb.scenarios(ms)[0]).count(200) == 100


def test_the_legacy_set_keeps_todays_classes_and_member_stacks() -> None:
    assert nb.tau_classes(nb.LEGACY_MEMBER_SET) == nb.MEMBER_TAU_CLASSES
    cell = nb.scenarios(nb.LEGACY_MEMBER_SET)[0]
    assert cell.tau_mix == nb.LEGACY_TAU_MIX == "1:17,5:32,20:53,60:23,200:74"
    before = nb.CombinedScenario("cfr_mix", **{**_SMALL, "members": 199})  # the default mix
    after = dataclasses.replace(before, tau_mix=cell.tau_mix)
    resid, _ = nb.daily_null_panel(nb._daily(before), 2)
    assert np.array_equal(
        nb.member_stack(before, 2, resid), nb.member_stack(after, 2, resid), equal_nan=True
    )
    with pytest.raises(ValueError, match="tau:count"):
        nb.CombinedScenario("bad", tau_mix="1x17")


def test_controls_are_excluded_by_the_registry_flag_not_by_name() -> None:
    memory = {"a": 10, "b": 700, "canary_x": 5000, "c": 40}
    origins = {"a": "price", "b": "smc", "canary_x": "control", "c": "volume"}
    ms = nb.member_set_from_registry(memory, controls={"canary_x"}, origins=origins)
    assert (ms.members, ms.max_member_memory) == (3, 700)  # the control's 5,000 never counts
    assert ms.columns == ("a", "b", "c")
    assert dict(ms.memory_sessions) == {"a": 10, "b": 700, "c": 40}
    assert dict(ms.origin) == {"a": "price", "b": "smc", "c": "volume"}
    # a name is not a flag: an unflagged canary-looking column stays a member
    named = nb.member_set_from_registry(memory, controls=set(), origins=origins)
    assert "canary_x" in named.columns and named.max_member_memory == 5000
    with pytest.raises(ValueError, match="no member is left"):
        nb.member_set_from_registry({"canary_x": 1}, controls={"canary_x"}, origins=origins)
    with pytest.raises(ValueError, match="no origin"):
        nb.member_set_from_registry({"a": 1, "z": 2}, controls=(), origins=origins)


def _named(**kw) -> nb.MemberSet:
    base = dict(
        members=3,
        max_member_memory=700,
        columns=("a", "b", "c"),
        memory_sessions=(("a", 10), ("b", 700), ("c", 40)),
        origin=(("a", "price"), ("b", "smc"), ("c", "volume")),
    )
    return nb.MemberSet(**{**base, **kw})


def test_names_and_count_agree_and_inconsistent_derived_fields_are_refused() -> None:
    ms = _named()
    assert ms.members == len(ms.columns)
    assert ms.max_member_memory == max(m for _, m in ms.memory_sessions)
    with pytest.raises(ValueError, match="members 4"):
        _named(members=4)
    with pytest.raises(ValueError, match="max_member_memory 699"):
        _named(max_member_memory=699)
    with pytest.raises(ValueError, match="sorted and unique"):
        _named(columns=("b", "a", "c"))
    with pytest.raises(ValueError, match="memory_sessions"):
        _named(memory_sessions=(("a", 10), ("b", 700)))
    with pytest.raises(ValueError, match="origin"):
        _named(origin=(("a", "price"), ("b", "smc"), ("d", "volume")))
    assert nb.MemberSet.from_json(ms.to_json()) == ms


def test_the_resolved_file_is_what_the_battery_runs(tmp_path) -> None:
    path = tmp_path / nb.MEMBER_SET_PATH
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(_named().to_json()))
    assert nb.active_member_set(tmp_path) == _named()
    # a file that carries only the two numbers does not name its members: refused, not guessed
    path.write_text('{"members": 240, "max_member_memory": 1500}')
    with pytest.raises(ValueError, match="names no"):
        nb.active_member_set(tmp_path)


def test_the_static_gate_is_the_gating_cells_static_level_and_market_mean() -> None:
    gate = nb.static_gate()
    gating = [sc for sc in nb.scenarios() if sc.name not in nb.DIAGNOSTIC_CELLS]
    assert gate.cell_rows == 1
    assert gate.static_sd == (max(sc.static_cell_sd for sc in gating),)
    assert gate.time_of_day == (max(abs(sc.market_mean) for sc in gating),)
    assert gate == nb.static_sizes.StaticGate(
        nb.__name__, 1, (2 * nb.MEASURED_STATIC_CELL_SD,), (nb.GATE_MARKET_MEAN,)
    )
    assert nb.GATE_MARKET_MEAN == 0.04
    # every cell carries the stress, the diagnostic one too; no cell is added or reordered
    assert {sc.market_mean for sc in nb.scenarios()} == {0.04}


def test_a_cells_null_panel_carries_the_market_mean_and_draws_nothing_more() -> None:
    sc = _cell(names=40, market_mean=nb.GATE_MARKET_MEAN)
    stressed, _ = nb.daily_null_panel(nb._daily(sc), 6)
    flat, _ = nb.daily_null_panel(nb._daily(_cell(names=40)), 6)
    finite = np.isfinite(flat)
    assert np.array_equal(finite, np.isfinite(stressed))
    # a pure add: the same draws, shifted by the market mean in every listed cell
    np.testing.assert_allclose(stressed[finite] - flat[finite], 0.04, rtol=0, atol=1e-12)
    xs_mean = np.nanmean(stressed, axis=1)
    assert abs(np.nanmean(xs_mean) - 0.04) < 0.01  # the cross-sectional mean, in expectation
    # the member stack does not see the market mean (members are independent of returns)
    assert np.array_equal(
        nb.member_stack(sc, 6, stressed),
        nb.member_stack(_cell(names=40), 6, flat),
        equal_nan=True,
    )


# --- inputs_mismatch: the family-level binding against the member-set file ------------------

_COLUMNS = ("price_percentile_slow", "rsi_slow")


def _family_spec(columns=_COLUMNS):
    from tests.unit.research.test_runner_feature_spec import feature_member, make_spec

    spec = make_spec([feature_member(f"m_{c}", column=c) for c in columns], horizon=nb.HORIZON)
    members = [
        m.model_copy(update={"signal": nb.MEMBER_SIGNAL, "params": {}}) for m in spec.members
    ]
    construction = spec.construction.model_copy(
        update={
            "coverage_floor": nb.COVERAGE_FLOOR,
            "vol_window_sessions": nb.VOL_WINDOW_SESSIONS,
            "vol_min_finite_fraction": 0.5,
            "direction": 1,
        }
    )
    scoring = spec.scoring.model_copy(update={"warmup_sessions": nb._WARMUP_SESSIONS})
    window = TargetWindow(**nb.TARGET_WINDOW, max_late_exit_share=0.005, max_unpriced_share=0.02)
    panel = spec.panel.model_copy(update={"target_window": window})
    return spec.model_copy(
        update={
            "panel": panel,
            "members": members,
            "construction": construction,
            "scoring": scoring,
        }
    )


def _member_set_of(spec) -> nb.MemberSet:
    memory = {m.input.column: m.declared_memory_rows for m in spec.members}
    origins = {c: "price" for c in memory}
    return nb.member_set_from_registry(memory, controls=(), origins=origins)


def test_inputs_mismatch_is_empty_for_the_member_set_and_names_each_difference(
    monkeypatch,
) -> None:
    spec = _family_spec()
    monkeypatch.setattr(nb, "active_member_set", lambda *_: _member_set_of(spec))
    assert nb.inputs_mismatch(spec) == []

    def differs(**update) -> list[str]:
        return nb.inputs_mismatch(spec.model_copy(update=update))

    def member(k=0, **update):
        members = list(spec.members)
        members[k] = members[k].model_copy(update=update)
        return members

    assert differs(horizon=21) == ["horizon: spec has 21, battery has 5"]
    assert differs(members=spec.members[:1])[0].startswith("members: spec has 1 columns")
    assert differs(members=spec.members[::-1])[0].startswith("members:")  # the set's order
    inp = spec.members[0].input
    for bad in (
        member(signal="src.intelligence.research.families.features.centred"),
        member(params={"sign": 1}),
        member(input=inp.model_copy(update={"tf": "1h"})),
        member(input=inp.model_copy(update={"max_age_rows": 2})),
        member(smoothing_half_life=5),
    ):
        assert differs(members=bad) == [
            f"member {spec.members[0].name}: not the certified 1d centred feature route"
        ]
    rows = spec.members[1].declared_memory_rows
    assert differs(members=member(1, declared_memory_rows=rows + 1)) == [
        f"member {spec.members[1].name}: declared memory {rows + 1}, the member set has {rows}"
    ]
    c, s = spec.construction, spec.scoring
    assert differs(construction=c.model_copy(update={"name": "vol_normalized"})) == [
        "construction: spec has vol_normalized, battery has rank_vol_neutral"
    ]
    assert differs(construction=c.model_copy(update={"coverage_floor": 30})) == [
        "coverage_floor: spec has 30, battery has 20"
    ]
    assert differs(construction=c.model_copy(update={"vol_window_sessions": 20}))[0].startswith(
        "vol_window_sessions"
    )
    assert differs(scoring=s.model_copy(update={"warmup_sessions": 100})) == [
        "warmup_sessions: spec has 100, battery has 252"
    ]


def test_an_unresolved_member_set_binds_nothing(monkeypatch) -> None:
    assert nb.active_member_set(nb._CODE_ROOT / "no-such-root") == nb.LEGACY_MEMBER_SET
    monkeypatch.setattr(nb, "active_member_set", lambda *_: nb.LEGACY_MEMBER_SET)
    message = nb.inputs_mismatch(_family_spec())
    assert any("member set is unresolved" in m for m in message)


def test_make_record_accepts_the_matching_family_and_names_each_difference(monkeypatch) -> None:
    from src.intelligence.research import battery_pass as bp

    spec = _family_spec()
    monkeypatch.setattr(nb, "active_member_set", lambda *_: _member_set_of(spec))
    cells = bp.battery_scenarios(nb.__name__)
    report = [
        {
            "cell": c["name"],
            "arm": "book_ridge",
            "sims": 1000,
            "levels": {str(a): {"rejected": 1, "bound": 999} for a in bp.ALPHAS},
        }
        for c in cells
    ]
    driver = {
        "schema": bp.SCHEMA,
        "battery": nb.__name__,
        "sims_per_cell": 1000,
        "scenarios": cells,
        "report": report,
        "failures": [],
        "commit": "abc",
        "dirty_tracked": [],
    }
    family_module = "src.intelligence.research.families.features"  # stands in for T5's module

    def make(s):
        return bp.make_record(
            [driver],
            spec=s,
            spec_hashes=["h"],
            battery_module=nb.__name__,
            family_module=family_module,
            driver_commit="abc",
            input_hash_then=bp.battery_input_hash(s),
            code_key_then=bp.battery_code_key(nb.__name__, family_module),
            dirty=[],
            recorded="2026-12-07",
        )

    assert make(spec)["binding"]["family"] == spec.family
    longer = spec.model_copy(update={"horizon": 21})
    with pytest.raises(bp.BatteryPassRefused, match="horizon: spec has 21, battery has 5"):
        make(longer)
    swapped = spec.model_copy(update={"members": spec.members[::-1]})
    with pytest.raises(bp.BatteryPassRefused, match="members:"):
        make(swapped)


@pytest.mark.parametrize("profile", ["mix", "fast", "slow"])
def test_every_profile_covers_the_member_count(profile) -> None:
    assert len(nb._taus(nb.CombinedScenario("p", tau_profile=profile))) == nb.MEMBERS


def test_cell_composition_follows_the_prereg_table() -> None:
    cells = {sc.name: sc for sc in nb.scenarios()}
    static = 2 * nb.MEASURED_STATIC_CELL_SD
    assert set(nb._taus(cells["cfr_slow"])) == {200}
    assert max(nb._taus(cells["cfr_fast"])) <= 20
    for name in ("cfr_hostile", "cfr_hostile_n600"):
        sc = cells[name]
        assert sc.tau_profile == "mix" and sc.s1 and sc.t4_noise and sc.vol_clustering
        assert sc.factor_sd == 0.5 and sc.late_fraction == 0.4 and sc.late_name
        assert sc.static_cell_sd == static
    assert cells["cfr_hostile_n600"].names == 600 and cells["cfr_static_n600"].names == 600
    diag = cells["cfr_static_vol_stress"]
    assert diag.tau_profile == "mix" and diag.static_cell_sd == 0.3 and diag.vol_clustering
    assert cells["cfr_late"].undefined_share == 0.2
    assert cells["cfr_static"].static_cell_sd == static
