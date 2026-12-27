"""The per-name position limit and the net-expectation series behind a promotion read (ledger
2026-12-26b condition 2): positions are clipped, never redistributed, and gross, turnover and
cost all come from the clipped positions."""

import json
from pathlib import Path

import numpy as np
import pytest

from src.core import code_identity
from src.intelligence import position_cap
from src.intelligence.research import membership
from src.intelligence.trading_cost import SpreadCalibrationSpec

CALIBRATION = SpreadCalibrationSpec.from_dict(
    json.loads(Path(position_cap.CALIBRATION_PATH).read_text())
)
CONFIG = position_cap.NetCapConfig(
    book_gross_usd=1_000_000.0, max_position_adv_fraction=0.01, execution_window="open"
)


def _block(weights, fwd, dollar, *, has=None, trade=None, bps=1):
    n = len(weights)
    return position_cap.net_capped_block(
        weights,
        np.ones(n, dtype=bool) if has is None else has,
        fwd,
        dollar,
        np.ones(n, dtype=bool) if trade is None else trade,
        bars_per_session=bps,
        config=CONFIG,
        calibration=CALIBRATION,
    )


def test_a_position_is_clipped_to_its_share_of_dollar_volume_and_not_redistributed():
    weights = np.array([[0.5, -0.5]])
    dollar = np.array([[2e6, 1e9]])  # 1% of 2e6 is 20,000 USD: 0.02 of a 1,000,000 book
    got = position_cap.clipped(weights, dollar, CONFIG)
    np.testing.assert_allclose(got, [[0.02, -0.5]])
    np.testing.assert_array_equal(weights, [[0.5, -0.5]])


def test_gross_turnover_and_cost_all_come_from_the_clipped_positions():
    weights = np.array([[0.5, -0.5]])
    fwd = np.log(np.array([[1.10, 0.90]]))
    dollar = np.array([[2e6, 1e9]])
    got = _block(weights, fwd, dollar)
    gross = 0.02 * 0.10 + -0.5 * -0.10
    half = [
        CALIBRATION.half_spread_bp(2e6, "open", 0.5),
        CALIBRATION.half_spread_bp(1e9, "open", 0.5),
    ]
    cost = 2 * (0.02 * half[0] + 0.5 * half[1]) / 1e4
    assert got["mean_gross_per_session"] == pytest.approx(gross)
    assert got["turnover_per_session"] == pytest.approx(2 * 0.52)
    assert got["clipped_weight_share"] == pytest.approx(0.48 / 1.0)
    assert got["quantiles"]["0.5"]["mean_net_per_session"] == pytest.approx(gross - cost)
    assert got["quantiles"]["0.75"]["mean_net_per_session"] < gross - cost
    assert got["execution_window"] == "open" and got["book_gross_usd"] == 1e6


def test_unpositioned_and_untraded_rows_cost_nothing_and_a_lost_return_still_pays():
    weights = np.array([[0.01, -0.01]] * 3)
    fwd = np.array([[0.0, np.nan], [0.0, 0.0], [0.0, 0.0]])
    dollar = np.full((3, 2), 1e9)
    got = _block(
        weights,
        fwd,
        dollar,
        has=np.array([True, False, True]),
        trade=np.array([True, True, False]),
    )
    half = CALIBRATION.half_spread_bp(1e9, "open", 0.5)
    one_row = 2 * 0.02 * half / 1e4
    assert got["quantiles"]["0.5"]["mean_net_per_session"] == pytest.approx(-one_row / 2)
    assert got["weight_without_return_share"] == pytest.approx(0.5)


def test_a_position_without_a_dollar_volume_is_refused():
    with pytest.raises(ValueError, match="dollar volume"):
        _block(np.array([[0.1, 0.0]]), np.zeros((1, 2)), np.full((1, 2), np.nan))


@pytest.mark.parametrize(
    "bad",
    [
        {"book_gross_usd": 0.0},
        {"max_position_adv_fraction": 0.0},
        {"max_position_adv_fraction": 2.0},
        {"execution_window": "lunch"},
    ],
)
def test_the_settings_are_validated(bad):
    values = dict(book_gross_usd=1e6, max_position_adv_fraction=0.01, execution_window="close")
    with pytest.raises(ValueError):
        position_cap.NetCapConfig(**values | bad)


def test_dollar_volume_is_the_value_decided_at_the_latest_earlier_month_end():
    sessions = np.array(["2024-01-31", "2024-02-01", "2024-03-01"], dtype="datetime64[D]")
    by_as_of = {
        np.datetime64("2024-01-31").item(): {"A": 1e6},
        np.datetime64("2024-02-29").item(): {"A": 2e6, "B": 3e6},
    }
    got = membership.member_values(sessions, ["A", "B"], by_as_of)
    np.testing.assert_array_equal(got, [[np.nan, np.nan], [1e6, np.nan], [2e6, 3e6]])


@pytest.mark.parametrize(
    "module",
    [
        "src.intelligence.research.power",
        "src.intelligence.research.null_battery_combined_features",
        "src.intelligence.research.timing_persistence",
        "src.intelligence.research.construction",
    ],
)
def test_the_statistic_power_and_certificate_paths_do_not_reach_the_cap(module):
    closure = set(code_identity.import_closure([module]))
    assert not any(name.endswith(("position_cap", "trading_cost")) for name in closure)


def test_the_injected_callable_records_the_calibration_it_charged():
    block = position_cap.net_expectation(CONFIG)(
        np.array([[0.01, -0.01]]),
        np.ones(1, dtype=bool),
        np.zeros((1, 2)),
        np.full((1, 2), 1e9),
        np.ones(1, dtype=bool),
        bars_per_session=1,
    )
    assert len(block["calibration_sha256"]) == 64
