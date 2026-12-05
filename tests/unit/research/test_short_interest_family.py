"""Short interest kernels: no look before availability, staleness edge, revisions, change."""

import numpy as np

from src.intelligence.research.families.short_interest import (
    short_interest_asof,
    short_interest_panel,
)

D = np.datetime64


def _at(*days):
    return np.array([D(d) for d in days], dtype="datetime64[s]")


def test_figure_invisible_before_available_at():
    decision = _at("2024-02-01T14:30", "2024-02-02T14:30")
    level, change = short_interest_asof(
        decision,
        np.array([D("2024-01-15")]),
        _at("2024-02-02T05:00"),  # available after the first decision
        np.array([10.0]),
        max_age_days=45,
    )
    assert np.isnan(level[0]) and level[1] == 10.0 and np.isnan(change).all()


def test_staleness_edge():
    settle = np.array([D("2024-01-01")])
    avail = _at("2024-01-12T05:00")
    ok = _at("2024-02-15T14:30")  # 45 days after settlement
    stale = _at("2024-02-16T14:30")
    assert short_interest_asof(ok, settle, avail, np.array([3.0]), max_age_days=45)[0][0] == 3.0
    assert np.isnan(
        short_interest_asof(stale, settle, avail, np.array([3.0]), max_age_days=45)[0][0]
    )


def test_change_uses_previous_settlement_and_revision_waits():
    settle = np.array([D("2024-01-15"), D("2024-01-31"), D("2024-01-31")])
    avail = _at("2024-01-25T05:00", "2024-02-10T05:00", "2024-02-20T05:00")
    value = np.array([2.0, 3.0, 4.0])  # third row revises the second
    decision = _at("2024-02-05T14:30", "2024-02-12T14:30", "2024-02-22T14:30")
    level, change = short_interest_asof(decision, settle, avail, value, max_age_days=45)
    assert level[0] == 2.0 and np.isnan(change[0])
    assert level[1] == 3.0 and np.isclose(change[1], 0.5)
    assert level[2] == 4.0 and np.isclose(change[2], 1.0)


def test_change_nan_when_previous_not_positive_or_gap_too_long():
    decision = _at("2024-03-01T14:30")
    avail = _at("2024-01-12T05:00", "2024-02-20T05:00")
    zero = short_interest_asof(
        decision,
        np.array([D("2024-02-01"), D("2024-02-15")]),
        _at("2024-02-10T05:00", "2024-02-25T05:00"),
        np.array([0.0, 5.0]),
        max_age_days=45,
    )
    assert zero[0][0] == 5.0 and np.isnan(zero[1][0])
    gap = short_interest_asof(
        decision,
        np.array([D("2023-12-01"), D("2024-02-15")]),
        avail,
        np.array([1.0, 5.0]),
        max_age_days=45,
    )
    assert gap[0][0] == 5.0 and np.isnan(gap[1][0])


def test_panel_empty_name_is_nan_and_order_independent():
    decision = _at("2024-02-12T14:30")
    s = np.array([D("2024-01-15"), D("2024-01-31")])
    a = _at("2024-01-25T05:00", "2024-02-10T05:00")
    v = np.array([2.0, 3.0])
    empty = (np.array([], dtype="datetime64[D]"), _at(), np.array([]))
    level, change = short_interest_panel(
        decision, [(s, a, v), (s[::-1], a[::-1], v[::-1]), empty], max_age_days=45
    )
    assert level[0, 0] == level[0, 1] == 3.0 and np.isnan(level[0, 2])
    assert np.isclose(change[0, 0], 0.5) and np.isclose(change[0, 1], 0.5)


def test_members_rank_lower_for_higher_short_interest_and_mask_thin_rows():
    from src.intelligence.research.families.short_interest import (
        days_to_cover_change_member,
        days_to_cover_member,
    )

    x = np.array([[1.0, 2.0, 3.0, np.nan], [1.0, np.nan, np.nan, np.nan]])
    for fn in (days_to_cover_member, days_to_cover_change_member):
        out = fn(x, bars_per_session=1, coverage_floor=3)
        assert out[0, 0] > out[0, 1] > out[0, 2] and np.isnan(out[0, 3]) and np.isnan(out[1]).all()
