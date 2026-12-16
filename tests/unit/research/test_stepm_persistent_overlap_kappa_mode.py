"""The persistent battery's `persistent_overlap_kappa` mode (todo 669 Part C): plain arms at their
own overlap with the block-length correction, persistent attempts at their stored lags."""

from __future__ import annotations

import dataclasses

from scripts.research import stepm_null_battery as driver
from src.intelligence.research import null_battery_persistent_h5_stepm as cell


def _args(studentize: str) -> tuple:
    sc = dataclasses.replace(cell.scenarios()[0], sessions=900, plain_horizons=(5, 21))
    return (cell.__name__, sc, 7, 20, 126.0, 0.05, studentize)


def test_both_persistent_modes_run_and_report_the_same_universe() -> None:
    plain_mode = driver.simulate_stepm(_args("persistent"))
    kappa_mode = driver.simulate_stepm(_args("persistent_overlap_kappa"))
    assert plain_mode[0] == kappa_mode[0]
    # the persistent universe is the same six attempts (the kappa mode also counts degenerate draws)
    assert plain_mode[3] == {k: v for k, v in kappa_mode[3].items() if k != "degenerate"}
    assert plain_mode[3]["attempts"] == 6
    # a different studentization: the adjusted p-values are not the same
    assert plain_mode[2] != kappa_mode[2]


def test_arm_horizons_reads_the_daily_arms_and_a_persistent_attempt_reads_one() -> None:
    assert cell.arm_horizons(["plain_a", "plain_h21_x", "persistent_core_tau20"]) == [1, 21, 1]


def test_the_kappa_record_hashes_the_persistent_closure() -> None:
    assert driver.stepm_source_sha256(True, "persistent_overlap_kappa") == (
        driver.stepm_source_sha256(True, "persistent")
    )
    assert driver.stepm_source_sha256(True, "persistent") != driver.stepm_source_sha256(
        False, "draw_overlap_kappa"
    )


def _captured(monkeypatch, studentize: str):
    """The keyword arguments `simulate_stepm` hands `stepm_persistent`, with its arms' names."""
    import numpy as np

    seen: dict = {}
    real = driver.stepm_persistent

    def spy(series, **kw):
        seen.update(kw)
        return real(series, **kw)

    monkeypatch.setattr(driver, "stepm_persistent", spy)
    sc = dataclasses.replace(cell.scenarios()[0], sessions=900, plain_horizons=(5, 21))
    series, lags = cell.simulate_series_lags(sc, 7)
    arms = sorted(series)
    driver.simulate_stepm((cell.__name__, sc, 7, 20, 126.0, 0.05, studentize))
    assert np.asarray(seen["persistent"]).shape == (len(arms),)
    return arms, lags, seen


def test_the_kappa_mode_maps_each_arm_to_its_own_lags(monkeypatch) -> None:
    arms, lags, seen = _captured(monkeypatch, "persistent_overlap_kappa")
    assert seen["bias_correct"] is True and seen["reject_degenerate"] is True
    for k, arm in enumerate(arms):
        got = (bool(seen["persistent"][k]), int(seen["overlap_lags"][k]))
        if arm.startswith("persistent_"):  # stored lags win
            assert got == (True, lags[arm][1]) and seen["persistence_lags"][k] == lags[arm][2]
        elif arm.startswith("plain_h"):
            h = int(arm.split("_")[1][1:])
            assert got == (h > 1, h - 1 if h > 1 else 0) and seen["persistence_lags"][k] == 0
        else:  # the plain cell's one-session arms
            assert got == (False, 0) and seen["persistence_lags"][k] == 0


def test_the_persistent_mode_keeps_plain_arms_at_the_plain_lag(monkeypatch) -> None:
    arms, lags, seen = _captured(monkeypatch, "persistent")
    assert not seen.get("bias_correct", False) and "reject_degenerate" not in seen
    for k, arm in enumerate(arms):
        assert (bool(seen["persistent"][k]), int(seen["overlap_lags"][k])) == lags[arm][:2]
        assert int(seen["persistence_lags"][k]) == lags[arm][2]


def test_a_degenerate_kappa_simulation_counts_as_a_rejection(monkeypatch) -> None:
    import numpy as np

    real = driver.stepm_persistent

    def inf_t(series, **kw):
        out = real(series, **kw)
        return dataclasses.replace(out, t=np.full_like(out.t, np.inf))

    monkeypatch.setattr(driver, "stepm_persistent", inf_t)
    sc = dataclasses.replace(cell.scenarios()[0], sessions=900, plain_horizons=(5,))
    args = (cell.__name__, sc, 7, 20, 126.0, 0.05, "persistent_overlap_kappa")
    name, selected, _, universe = driver.simulate_stepm(args)
    assert selected is True and universe["degenerate"] is True
