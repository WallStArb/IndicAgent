"""The combined-feature book's H0 battery (todo 442, certificate plan Task 3). Small panels:
the full 4,000 x 60 x 199 cells belong to the run."""

import json

import numpy as np
import pytest

from src.intelligence.research import null_battery_combined_features as nb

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
    assert nb.cell_memory_sessions(nb.CombinedScenario("x")) == 1164 + 5 + 258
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


def test_inputs_mismatch_names_what_differs() -> None:
    class Spec:
        members = tuple(range(nb.MEMBERS))
        horizon = nb.HORIZON
        max_member_memory = nb.CombinedScenario.max_member_memory
        embargo = nb.HORIZON + 1
        window_rows = nb.RIDGE_WINDOW_SESSIONS
        refit_rows = nb.RIDGE_REFIT_SESSIONS
        lambda_grid = nb.LAMBDA_GRID
        inner_blocks = nb.INNER_BLOCKS
        min_obs_fraction = nb.MIN_OBS_FRACTION
        min_members = nb.MIN_MEMBERS
        vol_window_sessions = nb.VOL_WINDOW_SESSIONS
        coverage_floor = nb.COVERAGE_FLOOR

    assert nb.inputs_mismatch(Spec) is None
    Spec.vol_window_sessions = 20
    Spec.members = tuple(range(198))
    Spec.max_member_memory = 660
    message = nb.inputs_mismatch(Spec)
    assert all(f in message for f in ("vol_window_sessions", "members", "max_member_memory"))


def test_the_old_set_is_the_199_members_at_memory_1164_with_no_resolved_file() -> None:
    assert nb.active_member_set(nb._CODE_ROOT / "no-such-root") == nb.LEGACY_MEMBER_SET
    assert (nb.LEGACY_MEMBER_SET.members, nb.LEGACY_MEMBER_SET.max_member_memory) == (199, 1164)
    for sc in nb.scenarios(nb.LEGACY_MEMBER_SET):
        assert (sc.members, sc.max_member_memory) == (199, 1164)
    assert nb.cell_memory_sessions(nb.scenarios(nb.LEGACY_MEMBER_SET)[0]) == 1427  # 1164 + 5 + 258


def test_a_larger_member_set_flows_into_every_cell_and_the_admission_check(monkeypatch) -> None:
    wide = nb.MemberSet(240, 1500)
    monkeypatch.setattr(nb, "active_member_set", lambda *_: wide)
    cells = nb.scenarios()
    assert {(sc.members, sc.max_member_memory) for sc in cells} == {(240, 1500)}
    taus = nb._taus(cells[0])
    assert len(taus) == 240 and set(taus) == {1, 5, 20, 60, 200}
    assert set(nb._taus(cells[2])) == {200}  # cfr_slow stays tau 200 at any count
    assert nb.certified_inputs() == {
        "members": 240,
        "max_member_memory": 1500,
        "memory_sessions": nb.cell_memory_sessions(cells[0]),
    }

    class Spec:  # the old 199-member spec against the 240-member battery
        members = tuple(range(199))
        horizon = nb.HORIZON
        max_member_memory = 1164
        embargo = nb.HORIZON + 1
        window_rows = nb.RIDGE_WINDOW_SESSIONS
        refit_rows = nb.RIDGE_REFIT_SESSIONS
        lambda_grid = nb.LAMBDA_GRID
        inner_blocks = nb.INNER_BLOCKS
        min_obs_fraction = nb.MIN_OBS_FRACTION
        min_members = nb.MIN_MEMBERS
        vol_window_sessions = nb.VOL_WINDOW_SESSIONS
        coverage_floor = nb.COVERAGE_FLOOR

    message = nb.inputs_mismatch(Spec)
    assert "members: spec has 199, battery has 240" in message
    assert "max_member_memory: spec has 1164, battery has 1500" in message
    Spec.members, Spec.max_member_memory = tuple(range(240)), 1500
    assert nb.inputs_mismatch(Spec) is None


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


def test_static_gate_is_the_unstressed_zero_until_a_run_passes() -> None:
    gate = nb.static_gate()
    assert gate.static_sd == (0.0,) and gate.time_of_day == (0.0,)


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
