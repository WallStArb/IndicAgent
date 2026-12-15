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
    assert plain_mode[3] == kappa_mode[3]  # the persistent universe is the same six attempts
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
