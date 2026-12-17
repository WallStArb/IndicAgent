"""sip_raw 1d in the daily rule (todo 770, design section C and K): an as-traded Alpaca day row
enters as a Massive day row does, on its own route, and the sip_rth path is unchanged."""

from __future__ import annotations

from datetime import UTC, date, datetime

from services.bar_derivation import split_record
from src.intelligence.bars.daily_rule import (
    ALPACA_RAW_PAIR,
    PRIMARY_PAIR,
    RAW_DAILY_SERIES,
    RAW_DAILY_SESSION_ZONE,
    PolicyRow,
    derive_daily,
    is_primary_pair,
    observation_from_raw,
)
from src.intelligence.bars.derivation import Observation
from src.intelligence.bars.sources import ROUTE_ALPACA, ROUTE_ALPACA_RAW

_FETCHED = datetime(2026, 12, 8, 20, 0, tzinfo=UTC)
_RECORDED = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)  # after the fetch: would stale a sip_rth row
_OLD = date(2026, 12, 1)  # last old-scale session
_DAYS = [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
_ALPACA = (PolicyRow("1d", None, date(1990, 1, 1), None, "observed", "alpaca", None),)
_ALL = date(1990, 1, 1)  # a cutover in force for every session
_MASSIVE = (PolicyRow("1d", None, date(1990, 1, 1), None, "observed", "massive", None),)


def _obs(day: date, close: float, route: str, volume: int = 1000, fetched=_FETCHED) -> Observation:
    return Observation(
        f"{route}-{day}", route, day, close, close, close, close, volume, fetched, False
    )


def _split(inferred_by: str = "nightly_overlap", factor: float = 3.0):
    return split_record(
        {
            "effective_date": _OLD,
            "recorded_at": _RECORDED,
            "factor": factor,
            "evidence_request_ids": [],
            "inferred_by": inferred_by,
            "unadjusted_routes": None,
            "calendar_adjusted_step": None,
            "operator_rows_file": False,
        }
    )


def _derive(observations, policy=_ALPACA, splits=(), cutover_from=None):
    return derive_daily(
        observations,
        list(policy),
        list(splits),
        symbol="SITM",
        basis_window_sessions=5,
        basis_tolerance_bp=10.0,
        cutover_from=cutover_from,
    )


def test_a_raw_day_is_divided_by_the_split_and_served_as_sip_adj():
    raw = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA_RAW) for d in _DAYS]
    result = _derive(raw, splits=[_split()], cutover_from=_ALL)
    assert [b.close for b in result.bars] == [150.0] * 4
    assert result.bars[0].volume == 3000  # volume multiplied by the same factor
    assert {(b.vendor, b.kind) for b in result.bars} == {ALPACA_RAW_PAIR}
    assert result.flags == [] and result.restated == []


def test_a_split_never_stales_a_raw_day_whatever_its_recorded_at():
    raw = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA_RAW) for d in _DAYS]
    for source in ("nightly_overlap", "seam_audit", "massive_reference"):
        kw = {"inferred_by": source}
        result = _derive(raw, splits=[_split(**kw)], cutover_from=_ALL)
        assert result.flags == [] and result.stale_only == []
        assert [b.close for b in result.bars] == [150.0] * 4


def test_the_split_adjusted_route_is_unchanged_and_never_divided_by_a_market_split():
    adjusted = [_obs(d, 150.0, ROUTE_ALPACA) for d in _DAYS]
    result = _derive(adjusted, splits=[_split("massive_reference")])
    assert [b.close for b in result.bars] == [150.0] * 4
    assert {(b.vendor, b.kind) for b in result.bars} == {PRIMARY_PAIR["alpaca"]}


def test_raw_and_split_observations_of_one_session_are_not_one_routes_restatement():
    # sip_rth served before the split was recorded is stale; the raw row of the same session is
    # current and wins. The two are different routes, so no restatement is read between them.
    rth = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA) for d in _DAYS]
    raw = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA_RAW) for d in _DAYS]
    result = _derive([*rth, *raw], splits=[_split()], cutover_from=_ALL)
    assert [b.close for b in result.bars] == [150.0] * 4
    assert {(b.vendor, b.kind) for b in result.bars} == {ALPACA_RAW_PAIR}
    assert result.flags == [] and result.restated == []


def test_the_raw_series_are_registered_with_their_session_zone():
    assert ("alpaca", "sip_raw") in RAW_DAILY_SERIES
    assert RAW_DAILY_SESSION_ZONE[("alpaca", "sip_raw")] == "America/New_York"
    assert is_primary_pair("alpaca", ALPACA_RAW_PAIR)
    assert is_primary_pair("alpaca", PRIMARY_PAIR["alpaca"])
    assert not is_primary_pair("massive", ALPACA_RAW_PAIR)
    obs = observation_from_raw(
        request_id="r",
        vendor="alpaca",
        kind="sip_raw",
        bar_date=_DAYS[0],
        open=1.0,
        high=1.0,
        low=1.0,
        close=1.0,
        volume=1,
        served_at=_FETCHED,
        legacy=False,
    )
    assert obs.route == ROUTE_ALPACA_RAW


def _main_rule():
    """daily_rule.py of origin/main, loaded as a module of its own."""
    import importlib.util
    import subprocess
    import sys

    src = subprocess.run(
        ["git", "show", "origin/main:src/intelligence/bars/daily_rule.py"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    spec = importlib.util.spec_from_loader("daily_rule_main", loader=None)
    module = importlib.util.module_from_spec(spec)
    sys.modules["daily_rule_main"] = module
    exec(compile(src, "daily_rule_main", "exec"), module.__dict__)  # noqa: S102
    return module


def test_output_without_raw_rows_equals_main_on_a_mixed_fixture():
    main = _main_rule()
    rows = [
        *[_obs(d, 450.0, ROUTE_ALPACA) for d in _DAYS[:2]],
        *[_obs(d, 150.0, ROUTE_ALPACA) for d in _DAYS[2:]],
        *[_obs(d, 450.0 if d <= _OLD else 150.0, "MASSIVE") for d in _DAYS],
    ]
    for policy in (_ALPACA, _MASSIVE):
        for splits in ([], [_split("nightly_overlap")], [_split("massive_reference")]):
            kw = dict(symbol="SITM", basis_window_sessions=5, basis_tolerance_bp=10.0)
            new = derive_daily(rows, list(policy), splits, **kw)
            old = main.derive_daily(rows, list(policy), splits, **kw)
            assert [vars(b) for b in new.bars] == [vars(b) for b in old.bars]
            assert [vars(f) for f in new.flags] == [vars(f) for f in old.flags]
            assert (new.stale_only, new.restated, new.zero_volume) == (
                old.stale_only,
                old.restated,
                old.zero_volume,
            )


def test_the_kind_gate_reads_one_kind_per_session():
    cut = date(2026, 12, 2)
    rth = [_obs(d, 150.0 if d > _OLD else 150.0, ROUTE_ALPACA) for d in _DAYS]
    raw = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA_RAW) for d in _DAYS]
    kw = dict(splits=[_split()])
    # no record: sip_raw ignored, output is the sip_rth rule's
    none = _derive([*rth, *raw], cutover_from=None, **kw)
    assert {b.kind for b in none.bars} == {"sip_rth"}
    # from 12-02: sip_rth ignored from there, sip_raw ignored before it
    gated = _derive([*rth, *raw], cutover_from=cut, **kw)
    assert [(b.bar_date, b.kind) for b in gated.bars] == [
        (_DAYS[0], "sip_rth"),
        (_DAYS[1], "sip_rth"),
        (_DAYS[2], "sip_adj"),
        (_DAYS[3], "sip_adj"),
    ]
    # no fallback: a post-cutover session with only sip_rth has no bar
    only_rth = _derive(rth, cutover_from=cut, **kw)
    assert [b.bar_date for b in only_rth.bars] == _DAYS[:2]


def test_sip_raw_is_no_rescalable_series_and_the_calendar_audit_list_is_unchanged():
    import pytest

    from src.intelligence.bars.daily_rule import RESCALABLE_SERIES, rescale_routes

    assert sorted(RESCALABLE_SERIES) == [("alpaca", "sip_rth"), ("ibkr", "smart_trades")]
    with pytest.raises(ValueError, match="no rescalable"):
        rescale_routes("alpaca", "sip_raw")


def test_two_raw_answers_of_one_session_on_different_bases_are_a_loud_anomaly():
    import pytest

    a = _obs(_DAYS[0], 450.0, ROUTE_ALPACA_RAW)
    b = _obs(_DAYS[0], 150.0, ROUTE_ALPACA_RAW, fetched=_RECORDED)
    with pytest.raises(ValueError, match="basis change"):
        _derive([a, b], cutover_from=_ALL)
    twin = _obs(_DAYS[0], 450.0, ROUTE_ALPACA_RAW, fetched=_RECORDED)
    assert len(_derive([a, twin], cutover_from=_ALL).bars) == 1
