"""The unrecorded-split verdicts (todo 781): ratio direction, the witness step and the scope."""

from __future__ import annotations

import math
from datetime import date

import pytest

from src.intelligence.bars import split_record_gap as gap

_PARAMS = gap.GapParams(45, 0.10, 0.25, 7, 60, 1.5, 62, 397, 1.5)
_FRI, _MON = date(2004, 4, 23), date(2004, 4, 26)


def _verdict(factor, before, after, after_day=_MON):
    return gap.classify_step(factor, (_FRI, before), (after_day, after), _PARAMS)


def test_forward_and_reverse_splits_read_in_the_row_convention():
    assert _verdict(2.0, 14.31, 6.96) == "confirmed"  # CALM 2-for-1
    assert _verdict(1 / 3, 1.24, 3.70) == "confirmed"  # 1-for-3: the price rises


def test_an_inverted_factor_is_not_a_witness():
    assert _verdict(0.5, 14.31, 6.96) == "no_step"


def test_an_already_adjusted_series_gives_no_step():
    assert _verdict(2.0, 7.10, 6.96) == "no_step"


def test_a_step_off_the_tolerance_is_visible_but_never_confirmed():
    assert _verdict(0.1, 1.42, 11.82) == "near"  # ETFC 10:1, 20 percent off
    assert _verdict(2.0, 14.31, 6.96, date(2004, 5, 26)) == "near"  # a month's gap


def test_visibility_does_not_depend_on_the_split_direction():
    assert _verdict(0.1, 0.5538, 4.30) == "near"  # BIOR: the ratio and a 23 percent fall


def test_unjudgeable_cases():
    assert _verdict(1.25, 10.0, 8.0) == "small_ratio"
    assert gap.classify_step(2.0, None, (_MON, 5.0), _PARAMS) == "no_bar"


def test_membership_window_and_record_window():
    assert gap.touches_membership([date(2004, 12, 31)], _MON, _PARAMS)
    assert not gap.touches_membership([date(2008, 1, 31)], _MON, _PARAMS)
    assert gap.has_record([date(2004, 6, 1)], _MON, _PARAMS)
    assert not gap.has_record([date(2004, 7, 1)], _MON, _PARAMS)


def test_a_missing_apr_key_raises():
    with pytest.raises(KeyError, match="680"):
        gap.params_from_apr({})


def test_a_witnessed_split_under_a_large_move_is_visible():
    mcom = (0.02, (_FRI, 17.505), (_MON, 549.0), _PARAMS)  # 1-for-50 on a 37 percent fall
    assert gap.classify_step(*mcom) == "no_step"
    assert gap.classify_step(*mcom, witnessed=True) == "near"
    flat = (0.02, (_FRI, 549.0), (_MON, 540.0), _PARAMS)  # already adjusted: still nothing
    assert gap.classify_step(*flat, witnessed=True) == "no_step"


def test_tape_and_vendor_alone_see_a_move_within_the_residual_bound():
    iron = (0.1, (_FRI, 1.35), (_MON, 19.89), _PARAMS)  # residual e^0.39, past visible_tol
    assert gap.classify_step(*iron) == "near"
    rgse = (1 / 30, (_FRI, 1.0), (_MON, 20.0), _PARAMS)  # exactly 1.5
    assert gap.classify_step(*rgse) == "near"
    assert gap.within_residual(math.log(20.0) + math.log(1 / 30), 1.5)


def test_only_a_witnessed_split_in_an_identity_hole_is_judged_across_a_long_gap():
    avtx = (1 / 240, (_FRI, 0.07), (date(2004, 6, 30), 4.65), _PARAMS)
    assert gap.classify_step(*avtx, witnessed=True) == "no_step"
    assert gap.classify_step(*avtx, across_hole=True) == "no_step"
    assert gap.classify_step(*avtx, witnessed=True, across_hole=True) == "near"
