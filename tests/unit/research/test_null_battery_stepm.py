"""The plain StepM attestation's cells (todo 669, lead ruling 2026-11-28): the 20 plain cells, each
also simulating the plain daily family at every 1d horizon of the vintage, and the driver that
records those horizons."""

from __future__ import annotations

import dataclasses
import json
import sys

import numpy as np
import pytest

from scripts.research import stepm_null_battery as driver
from src.intelligence.research import null_battery as plain
from src.intelligence.research import null_battery_daily_residual as daily
from src.intelligence.research import null_battery_persistent_h5_stepm as mixture
from src.intelligence.research import null_battery_stepm as cell

VINTAGE_HORIZONS = (1, 5, 21, 63)


def test_the_cell_grid_is_the_plain_batterys_so_the_bonferroni_count_stays_20() -> None:
    cells = cell.scenarios()
    assert [c.name for c in cells] == [c.name for c in plain.scenarios()]
    assert [c.plain for c in cells] == list(plain.scenarios())
    assert len(cells) == driver._BATTERY_CELLS == 20
    assert cell.DIAGNOSTIC_CELLS == plain.DIAGNOSTIC_CELLS
    from scripts.research.select_books import ATTESTED_BATTERY

    assert driver.DEFAULT_BATTERY == ATTESTED_BATTERY == cell.__name__


def test_a_cell_simulates_one_session_and_every_plain_horizon() -> None:
    sc = dataclasses.replace(cell.scenarios()[0], plain_horizons=(5, 21, 63))
    assert sc.horizons == (1, 5, 21, 63) and sc.max_horizon_sessions == 63
    assert driver.simulated_horizons((sc,)) == [1, 5, 21, 63]
    # a battery whose cells do not declare horizons attests none
    assert driver.simulated_horizons(plain.scenarios()) is None


def test_the_plain_arms_are_the_earlier_batterys_draws_and_each_horizon_its_own_panel() -> None:
    sc = dataclasses.replace(cell.scenarios()[0], sessions=900, plain_horizons=(5, 21))
    series = cell.simulate_series(sc, 11)
    for arm, values in plain.simulate_series(
        dataclasses.replace(plain.scenarios()[0], sessions=900), 11
    ).items():
        np.testing.assert_array_equal(series[f"plain_{arm}"], values)
    for h in (5, 21):
        want = daily.simulate_series(
            dataclasses.replace(daily.scenarios()[0], sessions=900, horizon=h),
            11 + cell._DAILY_SEED_OFFSET + h * cell._HORIZON_SEED_STRIDE,
        )
        for arm, values in want.items():
            np.testing.assert_array_equal(series[f"plain_h{h}_{arm}"], values)
    assert len(series) == 5 + 2 * 4
    assert len({len(v) for v in series.values()}) == 1  # one calendar


def test_the_persistent_mixture_holds_the_same_plain_arms() -> None:
    sc = dataclasses.replace(cell.scenarios()[0], sessions=900, plain_horizons=(5,))
    mix = dataclasses.replace(mixture.scenarios()[0], sessions=900, plain_horizons=(5,))
    want = cell.simulate_series(sc, 3)
    got, lags = mixture.simulate_series_lags(mix, 3)
    for arm, values in want.items():
        np.testing.assert_array_equal(got[arm], values)
        assert lags[arm] == (False, 0, 0)
    assert mixture.HORIZONS_KEY == cell.HORIZONS_KEY


def test_a_cell_without_the_vintage_horizons_is_refused() -> None:
    with pytest.raises(ValueError, match="alpha.ic_measure.horizons"):
        cell.simulate_series(dataclasses.replace(cell.scenarios()[0], sessions=900), 1)


def test_the_driver_sets_the_plain_universe_horizons_from_the_apr_1d_entry() -> None:
    apr = {"alpha.ic_measure.horizons": {"5m": [6, 12, 39], "1d": list(VINTAGE_HORIZONS)}}
    cells = driver.with_plain_horizons(cell.scenarios(), cell, apr.__getitem__)
    assert {c.plain_horizons for c in cells} == {VINTAGE_HORIZONS}
    assert driver.simulated_horizons(cells) == list(VINTAGE_HORIZONS)


def test_the_driver_runs_a_plain_cell_end_to_end_at_the_longest_horizons_block_rule() -> None:
    sc = dataclasses.replace(cell.scenarios()[0], sessions=1200, plain_horizons=VINTAGE_HORIZONS)
    name, hit, p = driver.simulate_stepm((cell.__name__, sc, 3, 20, 126.0, 0.05, "draw"))
    assert name == "gaussian" and isinstance(hit, bool) and 0.0 <= p <= 1.0
    with pytest.raises(ValueError, match="must exceed the longest holding horizon 63"):
        driver.simulate_stepm((cell.__name__, sc, 3, 20, 63.0, 0.05, "draw"))


def test_the_record_carries_the_simulated_horizons(monkeypatch, tmp_path) -> None:
    out = tmp_path / "record.json"
    monkeypatch.setattr(
        driver,
        "_apr_value",
        lambda dsn, key: {"5m": [6], "1d": [1, 5]} if key == cell.HORIZONS_KEY else 126,
    )
    argv = [
        "stepm_null_battery.py",
        str(out),
        "--sims",
        "1",
        "--reps",
        "20",
        "--workers",
        "1",
        "--sessions",
        "700",
        "--cells",
        "gaussian",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    driver.main()
    record = json.loads(out.read_text())
    assert record["battery"] == cell.__name__ and record["studentize"] == "draw"
    assert record["horizons"] == [1, 5] and record["block_mean"] == 126.0
    assert record["complete"] is False  # a --cells run is not an attestation
