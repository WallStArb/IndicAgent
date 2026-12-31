"""The per-name position limit and the net-expectation series behind a promotion read (ledger
2026-12-26b condition 2): positions are clipped, never redistributed, and gross, turnover and
cost all come from the clipped positions."""

import dataclasses
import datetime
import json
import types
from pathlib import Path

import numpy as np
import pytest

from src.core import code_identity
from src.intelligence import position_cap
from src.intelligence.research import dividends, membership, runner
from src.intelligence.research import panel as panel_mod
from src.intelligence.research.construction import RankVolNeutral
from src.intelligence.research.spec import PositionLimitSpec
from src.intelligence.trading_cost import SpreadCalibrationSpec

CALIBRATION = SpreadCalibrationSpec.from_dict(
    json.loads(Path(position_cap.CALIBRATION_PATH).read_text())
)
CONFIG = PositionLimitSpec(
    book_gross_usd=1e6, max_position_adv_fraction=0.01, execution_window="open"
)


def _block(weights, fwd, dollar, *, has=None, tested=None, executable=None):
    n = len(weights)
    return position_cap.net_capped_block(
        weights,
        np.ones(n, dtype=bool) if has is None else has,
        fwd,
        fwd if executable is None else executable,
        dollar,
        np.ones(n, dtype=bool) if tested is None else tested,
        np.datetime64("2024-01-02") + np.arange(n),
        horizon_sessions=5,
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
    executable = np.log(np.array([[1.20, 1.00]]))
    dollar = np.array([[2e6, 1e9]])
    got = _block(weights, fwd, dollar, executable=executable)
    gross = {"gross_residual": 0.02 * 0.10 + -0.5 * -0.10, "gross_executable": 0.02 * 0.20}
    half = [CALIBRATION.half_spread_bp(usd, "open", 0.5) for usd in (2e6, 1e9)]
    cost = 2 * (0.02 * half[0] + 0.5 * half[1]) / 1e4
    assert got["mean_gross_per_session"] == pytest.approx(gross)
    assert got["mean_turnover_per_session"] == pytest.approx(2 * 0.52)
    assert got["mean_net_exposure"] == pytest.approx(0.02 - 0.5)
    assert got["clipped_weight_share"] == pytest.approx(0.48 / 1.0)
    at_median = got["quantiles"]["0.5"]
    assert at_median["mean_net_per_session"] == pytest.approx(
        {name: value - cost for name, value in gross.items()}
    )
    assert got["quantiles"]["0.75"]["mean_cost_per_session"] > cost
    assert got["series"]["cost"]["0.5"] == pytest.approx([cost])
    assert got["series"]["sessions"] == ["2024-01-02"] and got["horizon_sessions"] == 5


def test_means_and_series_are_over_tested_sessions_and_a_lost_return_still_pays():
    weights = np.array([[0.01, -0.01]] * 3)
    fwd = np.array([[0.0, np.nan], [0.0, 0.0], [0.0, 0.0]])
    dollar = np.full((3, 2), 1e9)
    got = _block(
        weights,
        fwd,
        dollar,
        has=np.array([True, False, True]),
        tested=np.array([True, True, False]),
    )
    half = CALIBRATION.half_spread_bp(1e9, "open", 0.5)
    one_row = 2 * 0.02 * half / 1e4
    assert got["quantiles"]["0.5"]["mean_cost_per_session"] == pytest.approx(one_row / 2)
    assert got["weight_without_return_share"]["gross_residual"] == pytest.approx(0.5)
    assert (got["tested_sessions"], got["positioned_sessions"]) == (2, 1)
    assert len(got["series"]["gross_residual"]) == 2


def test_the_block_sums_across_its_row_blocks(monkeypatch):
    rng = np.random.default_rng(0)
    weights, fwd = rng.normal(size=(9, 4)) / 10, rng.normal(size=(9, 4)) / 100
    dollar = rng.uniform(2e6, 1e9, size=(9, 4))
    whole = _block(weights, fwd, dollar)
    monkeypatch.setattr(position_cap, "_BLOCK_ROWS", 2)
    assert _block(weights, fwd, dollar) == whole


def test_rows_of_one_session_add_up_and_share_its_dollar_volume():
    weights, fwd = np.array([[0.5, -0.5]] * 4), np.zeros((4, 2))
    got = position_cap.net_capped_block(
        weights,
        np.ones(4, dtype=bool),
        fwd,
        fwd,
        np.array([[2e6, 1e9], [1e9, 1e9]]),
        np.ones(2, dtype=bool),
        np.array(["2024-01-02", "2024-01-03"], dtype="datetime64[D]"),
        horizon_sessions=1,
        config=CONFIG,
        calibration=CALIBRATION,
    )
    np.testing.assert_allclose(got["series"]["net_exposure"], [2 * (0.02 - 0.5), 0.0])
    assert got["mean_turnover_per_session"] == pytest.approx(2 * (2 * 0.52 + 2 * 1.0) / 2)
    assert got["positioned_sessions"] == 2


def test_the_rules_weights_have_a_gross_of_one_so_the_limit_is_a_share_of_the_book():
    rng = np.random.default_rng(1)
    forecast = rng.normal(size=(5, 30))
    weights, has = RankVolNeutral(1.0, 20).weights(
        forecast, vol=rng.lognormal(size=(5, 30)), fwd=None, plan=None
    )
    assert has.all()
    np.testing.assert_allclose(np.abs(weights).sum(axis=1), 1.0)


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
        PositionLimitSpec(**values | bad)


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
    block = position_cap.net_expectation()(
        CONFIG,
        np.array([[0.01, -0.01]]),
        np.ones(1, dtype=bool),
        np.zeros((1, 2)),
        np.zeros((1, 2)),
        np.full((1, 2), 1e9),
        np.ones(1, dtype=bool),
        np.array(["2024-01-02"], dtype="datetime64[D]"),
        horizon_sessions=5,
    )
    assert len(block["calibration_sha256"]) == 64


def test_a_total_return_split_keeps_each_names_dollar_volume_with_its_columns():
    n = 6
    base = panel_mod.daily_panel(np.full((n, 2), 10.0), symbols=("A", "B"))
    opens = np.full((n, 2), 10.0)
    volume = np.tile(np.array([[1e6, 2e6]], dtype=np.float32), (n, 1))
    panel = dataclasses.replace(
        base, open=opens, member=np.ones((n, 2), dtype=bool), dollar_volume=volume
    )
    grid = dividends.no_dividends(panel)
    suspect = grid.div_unconfirmed_yield.copy()
    suspect[3, 0] = 0.5  # splits A at session 3
    got = dividends.total_return(
        panel, dataclasses.replace(grid, div_unconfirmed_yield=suspect), 0.1
    )
    assert len(got.symbols) == 3 and got.symbols[2] == "B"
    np.testing.assert_array_equal(got.dollar_volume[0], [1e6, 1e6, 2e6])


def test_a_predicate_panel_without_every_dollar_volume_is_refused_before_any_statistic():
    spec = types.SimpleNamespace(panel=types.SimpleNamespace(eligibility=object()))
    member = np.array([[True, False]])
    ok = types.SimpleNamespace(member=member, dollar_volume=np.array([[1e6, np.nan]]))
    assert runner._position_limit_refusal(spec, ok) is None
    bad = types.SimpleNamespace(member=member, dollar_volume=np.array([[np.nan, 1.0]]))
    assert "1 member sessions" in runner._position_limit_refusal(spec, bad)
    none = types.SimpleNamespace(member=member, dollar_volume=None)
    assert runner._position_limit_refusal(spec, none) is not None
    spec.panel.eligibility = None
    assert runner._position_limit_refusal(spec, none) is None


@pytest.mark.parametrize("window", ["open", "mid_session", "close"])
@pytest.mark.parametrize("target", [None, object()])
def test_a_book_is_charged_where_its_target_fills(window, target):
    book = types.SimpleNamespace(
        book="b", position_limit=CONFIG.model_copy(update={"execution_window": window})
    )
    spec = types.SimpleNamespace(panel=types.SimpleNamespace(target_window=target))
    refused = runner._execution_window_refusal(book, spec) is not None
    assert refused == ((window == "mid_session") != (target is not None))
    book.position_limit = None
    assert runner._execution_window_refusal(book, spec) is None


def test_the_committed_calibration_is_measured_in_every_execution_window():
    for window in ("open", "mid_session", "close"):
        PositionLimitSpec(
            book_gross_usd=1e6, max_position_adv_fraction=0.01, execution_window=window
        )
        assert not CALIBRATION.windows[window].band_assumed
        assert CALIBRATION.half_spread_bp(1e6, window, 0.75) > 0


def test_a_member_month_without_a_dollar_volume_is_refused_from_the_ledger_rows():
    day = datetime.date(2024, 1, 31)
    inputs = types.SimpleNamespace(
        members_by_as_of={day: frozenset({"A", "B"})},
        dollar_volume_by_as_of={day: {"A": 2e6, "B": 3e6}},
    )
    assert runner._dollar_volume_refusal(inputs) is None
    inputs.dollar_volume_by_as_of = {day: {"A": 2e6, "B": float("nan")}}
    assert "1 member months" in runner._dollar_volume_refusal(inputs)
    inputs.dollar_volume_by_as_of = None
    assert "2 member months" in runner._dollar_volume_refusal(inputs)


def _priced_block(weights, *, close=None, cases=None, dollar=None, horizon=5):
    n, m = weights.shape
    if close is None:  # 1% up, 1% down: a daily sd of about 0.01 on every name
        close = 100.0 * np.tile(np.where(np.arange(n) % 2, 1.01, 1.0)[:, None], (1, m))
    return position_cap.net_capped_block(
        weights,
        np.ones(n, dtype=bool),
        np.zeros((n, m)),
        np.zeros((n, m)),
        np.full((n, m), 1e9) if dollar is None else dollar,
        np.ones(n, dtype=bool),
        np.datetime64("2024-01-02") + np.arange(n),
        horizon_sessions=horizon,
        config=CONFIG,
        calibration=CALIBRATION,
        close=close,
        exit_cases=cases,
    )


def _sigma(close, t):
    returns = np.diff(np.log(close), axis=0)[max(0, t - 60) : t]
    return returns.std(axis=0, ddof=1)


def test_impact_is_charged_on_the_change_of_position_at_each_rebalance():
    weights = np.zeros((40, 2))
    weights[25:] = [0.1, -0.1]  # held to the end: one opening per tranche slot, then nothing
    got = _priced_block(weights)
    close = 100.0 * np.tile(np.where(np.arange(40) % 2, 1.01, 1.0)[:, None], (1, 2))
    series = np.array(got["impact"]["series"]["1.0"])
    one = sum(0.1 * s * np.sqrt(0.1 * 1e6 / 5 / 1e9) for s in _sigma(close, 25))
    np.testing.assert_allclose(series[25], one)  # opens a 0.1 position in a tranche of 200,000
    np.testing.assert_allclose(series[30:35], 0.0)  # w[t] == w[t - 5]: no trade
    assert (series[35:] > 0).all()  # the last five tranches exit past the panel, still charged
    half = np.array(got["impact"]["series"]["0.5"])
    np.testing.assert_allclose(half, series / 2)
    assert got["impact"]["judged_coefficient"] == 1.0


def test_a_trade_without_a_volatility_or_a_volume_takes_the_worst_of_its_session():
    weights = np.zeros((40, 2))
    weights[25] = [0.1, -0.1]
    close = 100.0 * np.tile(np.where(np.arange(40) % 2, 1.01, 1.0)[:, None], (1, 2))
    close[:, 1] = 100.0 * np.where(np.arange(40) % 2, 1.03, 1.0)
    gap = close.copy()
    gap[:, 0] = np.nan  # no volatility of its own: the session's largest stands in
    got = _priced_block(weights, close=gap)
    worst = _sigma(close, 25)[1]
    expected = 2 * 0.1 * worst * np.sqrt(0.1 * 1e6 / 5 / 1e9)  # the entry, on two names
    np.testing.assert_allclose(got["impact"]["series"]["1.0"][25], expected)
    assert got["impact"]["stand_in_share"]["volatility"] > 0
    dollar = np.full((40, 2), 1e9)
    dollar[30, 0] = np.nan  # gone by the exit rebalance of row 25's tranche
    dollar[30, 1] = 2e8
    got = _priced_block(weights, close=close, dollar=dollar)
    exits = sum(0.1 * s * np.sqrt(0.1 * 1e6 / 5 / 2e8) for s in _sigma(close, 30))
    np.testing.assert_allclose(got["impact"]["series"]["1.0"][30], exits)


def test_the_sensitivity_lines_shock_only_the_named_exits():
    weights = np.zeros((40, 4))
    weights[25] = [0.1, -0.1, 0.1, -0.1]
    cases = {
        name: np.zeros((40, 4), dtype=bool) for name in ("stopped_trading", "halted_trades_again")
    }
    cases["stopped_trading"][25, :2] = True
    cases["halted_trades_again"][25, 2:] = True
    got = _priced_block(weights, cases=cases)["sensitivity"]
    assert got["exit_shock"] == 0.30

    def gross(line, side):
        return got["lines"][line][side]["mean_gross_per_session"]["gross_residual"] * 40

    np.testing.assert_allclose(gross("stopped", "long"), 0.1 * -0.3)
    np.testing.assert_allclose(gross("stopped", "short"), -0.1 * -0.3)  # a short gains
    np.testing.assert_allclose(gross("stopped", "book"), 0.0, atol=1e-12)
    np.testing.assert_allclose(gross("stopped_halted", "long"), 0.2 * -0.3)
    np.testing.assert_allclose(gross("against_own_side", "long"), 0.2 * -0.3)
    np.testing.assert_allclose(gross("against_own_side", "short"), -0.2 * 0.3)
    np.testing.assert_allclose(gross("against_own_side", "book"), -0.4 * 0.3)
    net = got["lines"]["against_own_side"]["book"]["mean_net_per_session"]["0.5"]
    assert (
        net["gross_residual"]
        < got["lines"]["against_own_side"]["book"]["mean_gross_per_session"]["gross_residual"]
    )
    assert got["lines"]["against_own_side"]["positions_shocked"] == 4


def test_a_book_without_a_window_price_has_no_impact_or_sensitivity_block():
    got = _block(np.array([[0.1, -0.1]]), np.zeros((1, 2)), np.full((1, 2), 1e9))
    assert "impact" not in got and "sensitivity" not in got
