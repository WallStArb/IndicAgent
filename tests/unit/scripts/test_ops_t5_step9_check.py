"""The step 9 stop condition of todo 650's 1d switch (lead ruling 2026-12-26)."""

from __future__ import annotations

from datetime import date

from scripts.ops.bars import ops_t5_step9_check as mod
from src.intelligence.bars.write_contract import BarValues, WriteDelta

_CUT = date(2026, 11, 16)
_DAY = date(2026, 11, 2)


def _bar(price, volume=1000, vendor="massive"):
    return BarValues(price, price + 2, price - 2, price + 1, volume, vendor, "sip_flat")


def _rescaled(bar, factor):
    return BarValues(
        bar.open / factor,
        bar.high / factor,
        bar.low / factor,
        bar.close / factor,
        round(bar.volume * factor),
        bar.vendor,
        bar.kind,
    )


def _found(delta, splits=()):
    return mod.violations("X", delta, splits, _CUT)


def test_no_difference_before_the_seam_passes_whatever_happens_after_it():
    delta = WriteDelta(
        new={_CUT: _bar(10)},
        changed={date(2026, 11, 20): (_bar(11), _bar(10))},
        removed={date(2026, 12, 1): _bar(10)},
    )
    assert _found(delta) == []


def test_a_new_or_removed_bar_before_the_seam_stops_even_for_a_split_name():
    delta = WriteDelta(new={_DAY: _bar(10)}, removed={date(2026, 11, 3): _bar(10)})
    assert [v.kind for v in _found(delta, [(8.0, date(2026, 11, 19))])] == ["new", "removed"]


def test_a_changed_bar_of_a_name_without_a_new_split_row_stops():
    delta = WriteDelta(changed={_DAY: (_bar(11), _bar(10))})
    assert [v.kind for v in _found(delta)] == ["changed"]


def test_a_split_names_bar_divided_by_the_factor_passes():
    old = _bar(885.0)
    delta = WriteDelta(changed={_DAY: (_rescaled(old, 8.0), old)})
    assert _found(delta, [(8.0, date(2026, 11, 19))]) == []


def test_two_new_rows_compound_and_a_bar_after_a_rows_date_is_not_divided_by_it():
    old = _bar(100.0)
    splits = [(2.0, date(2026, 11, 13)), (5.0, date(2026, 11, 3))]
    both = WriteDelta(changed={_DAY: (_rescaled(old, 10.0), old)})
    later = WriteDelta(changed={date(2026, 11, 5): (_rescaled(old, 2.0), old)})
    assert _found(both, splits) == [] and _found(later, splits) == []


def test_a_wrong_factor_an_unscaled_volume_or_another_vendor_stops():
    old = _bar(100.0)
    good = _rescaled(old, 2.0)
    for new in (
        _rescaled(old, 3.0),
        good._replace(volume=old.volume),
        good._replace(vendor="alpaca"),
    ):
        delta = WriteDelta(changed={_DAY: (new, old)})
        assert [v.kind for v in _found(delta, [(2.0, date(2026, 11, 19))])] == ["changed"]
