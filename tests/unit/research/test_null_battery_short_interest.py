"""The short interest H0 battery: causality, point-in-time availability and a short run."""

from __future__ import annotations

import dataclasses

import numpy as np

from src.intelligence.research import null_battery_short_interest as battery
from src.intelligence.research.families import short_interest


def _cell(name: str = "short_interest_static_means", **changes):
    cell = next(c for c in battery.scenarios() if c.name == name)
    return dataclasses.replace(cell, **changes)


def test_a_version_reads_no_return_after_its_settlement() -> None:
    sc = _cell(sessions=300, names=5)
    resid = np.random.default_rng(0).standard_normal((300, 5))
    changed = resid.copy()
    cut = 150
    changed[cut:] += 5.0
    before = battery.synthetic_versions(sc, resid, 7)
    after = battery.synthetic_versions(sc, changed, 7)
    days, _ = battery.calendar(300)
    for (settlement, _, value), (_, _, other) in zip(before, after, strict=True):
        early = settlement < days[cut]
        assert early.any() and (~early).any()
        np.testing.assert_array_equal(value[early], other[early])
        assert not np.allclose(value[~early], other[~early])


def test_a_figure_is_first_read_on_its_publication_session() -> None:
    days, decision = battery.calendar(100)
    rows = battery.settlement_rows(100)
    sc = _cell(sessions=100, names=1)
    ((settlement, available, _),) = battery.synthetic_versions(sc, np.ones((100, 1)), 1)
    assert list(settlement) == list(days[rows])
    first = rows[0] + 7  # the publication session: its row decides at the next open
    assert decision[first - 1] < available[0] <= decision[first]


def test_a_name_has_no_version_before_it_lists() -> None:
    resid = np.ones((100, 2))
    resid[:50, 1] = np.nan
    days, _ = battery.calendar(100)
    _, (settlement, _, _) = battery.synthetic_versions(_cell(sessions=100, names=2), resid, 3)
    assert settlement.min() >= days[50]


def test_the_spec_matches_and_every_arm_is_finite_and_repeatable() -> None:
    assert battery.inputs_mismatch(battery._spec()) == []
    sc = _cell(sessions=500, names=40)
    first = battery.simulate(sc, 11)
    assert set(first) == {"days_to_cover", "days_to_cover_change", "book_equal"}
    assert all(np.isfinite(v).all() for v in first.values())
    assert battery.simulate(sc, 11) == first


def test_the_gate_covers_the_declared_sizes() -> None:
    gating = [c for c in battery.scenarios() if c.name not in battery.DIAGNOSTIC_CELLS]
    assert len(gating) == 7
    assert battery.static_gate() is not None
    assert {c.horizon for c in battery.scenarios()} == {21}


def test_the_family_names_this_battery() -> None:
    assert short_interest.NULL_BATTERY == battery.__name__
