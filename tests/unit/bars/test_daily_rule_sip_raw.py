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


def _derive(observations, policy=_ALPACA, splits=()):
    return derive_daily(
        observations,
        list(policy),
        list(splits),
        symbol="SITM",
        basis_window_sessions=5,
        basis_tolerance_bp=10.0,
    )


def test_a_raw_day_is_divided_by_the_split_and_served_as_sip_adj():
    raw = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA_RAW) for d in _DAYS]
    result = _derive(raw, splits=[_split()])
    assert [b.close for b in result.bars] == [150.0] * 4
    assert result.bars[0].volume == 3000  # volume multiplied by the same factor
    assert {(b.vendor, b.kind) for b in result.bars} == {ALPACA_RAW_PAIR}
    assert result.flags == [] and result.restated == []


def test_a_split_never_stales_a_raw_day_whatever_its_recorded_at():
    raw = [_obs(d, 450.0 if d <= _OLD else 150.0, ROUTE_ALPACA_RAW) for d in _DAYS]
    for source in ("nightly_overlap", "seam_audit", "massive_reference"):
        kw = {"inferred_by": source}
        result = _derive(raw, splits=[_split(**kw)])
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
    result = _derive([*rth, *raw], splits=[_split()])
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


def test_output_without_raw_rows_is_identical_to_the_pre_change_rule():
    """With no sip_raw row the output is what the rule produced before this change: sip_rth stale
    and current paths, a Massive row and its market split, and a calendar rescale. The expected
    values are the pre-change rule's answers, fixed by hand from the d2-v6 docstring."""
    stale_rth = [_obs(d, 450.0, ROUTE_ALPACA) for d in _DAYS[:2]]
    current_rth = [_obs(d, 150.0, ROUTE_ALPACA) for d in _DAYS[2:]]
    split = _split("nightly_overlap")
    result = _derive([*stale_rth, *current_rth], splits=[split])
    # the pre-split rows are stale: served last as pre_split_unrefetched under sip_rth
    assert [(b.bar_date, b.close, b.flags, b.kind) for b in result.bars] == [
        (_DAYS[0], 450.0, ("pre_split_unrefetched",), "sip_rth"),
        (_DAYS[1], 450.0, ("pre_split_unrefetched",), "sip_rth"),
        (_DAYS[2], 150.0, (), "sip_rth"),
        (_DAYS[3], 150.0, (), "sip_rth"),
    ]
    massive = [_obs(d, 450.0 if d <= _OLD else 150.0, "MASSIVE") for d in _DAYS]
    res_m = _derive(massive, _MASSIVE, [_split("massive_reference")])
    assert [b.close for b in res_m.bars] == [150.0] * 4
    assert {(b.vendor, b.kind) for b in res_m.bars} == {("massive", "sip_flat_adj")}
    assert res_m.bars[0].volume == 3000
