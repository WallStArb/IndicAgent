"""The split price-scale rule over captured fetches (plan 188-02)."""

import math
from datetime import date, timedelta

import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.price_scale import FetchRecord, RecordedSplitRecord, on_one_scale

SESSIONS = nyse_sessions(date(2027, 1, 4), date(2027, 3, 31))
DAYS = list(SESSIONS)
EFF = 20  # DAYS[20] is the last session on the old scale
TRUE = {day: 100.0 * 1.003**i for i, day in enumerate(DAYS)}  # one basis: the new scale


def _night(i):
    return SESSIONS[DAYS[i]][1] + timedelta(hours=3)


def _fetch(night, first=None, adjusted=None, factor=2.0, eff=EFF, reflects=()):
    """Bars `first`..`night` as served on that night; by default adjusted once the split is past."""
    adjusted = night > eff if adjusted is None else adjusted
    first = night if first is None else first
    closes = {
        DAYS[i]: TRUE[DAYS[i]] * (factor if i <= eff and not adjusted else 1.0)
        for i in range(first, night + 1)
    }
    return FetchRecord(_night(night), closes, frozenset(reflects))


def _split(recorded=EFF + 1, factor=2.0, eff=EFF, action="a"):
    return RecordedSplitRecord(action, DAYS[eff], factor, _night(recorded))


def _scale(fetches, splits=None, cutoff=40):
    return on_one_scale(fetches, splits or [_split()], _night(cutoff), tolerance=0.01)


def _is_true(got):
    return got is not None and got == pytest.approx({day: TRUE[day] for day in got})


def test_a_split_long_after_the_base_applies_though_no_tail_reaches_the_base():
    base = _fetch(5, first=0)
    got, *_ = _scale([base, *(_fetch(i) for i in range(6, 30))])
    assert _is_true(got) and len(got) == 6


def test_every_night_around_the_split_lands_on_one_basis():
    nights = [_fetch(i) for i in range(10, 30)] + [_fetch(EFF + 2, first=12)]
    assert all(_is_true(got) for got in _scale(nights))


@pytest.mark.parametrize("adjusted", [True, False])
def test_a_catch_up_between_the_adjustment_and_our_record_is_read_from_the_tail(adjusted):
    catch_up = _fetch(EFF + 1, first=15, adjusted=adjusted)
    fetches = [catch_up, _fetch(EFF - 1), _fetch(EFF + 9, first=12)]
    assert _is_true(_scale(fetches, [_split(recorded=EFF + 8)])[0])


def test_a_split_recorded_late_applies_once_and_not_before_it_is_known():
    fetches = [_fetch(EFF - 1), _fetch(EFF + 9, first=12)]
    split = [_split(recorded=EFF + 8)]
    assert _is_true(_scale(fetches, split)[0])
    before = _scale(fetches[:1], split, cutoff=EFF + 7)[0]
    assert before == fetches[0].closes


def test_a_tail_not_yet_adjusted_refuses_and_is_never_read_as_already_adjusted():
    late = _fetch(EFF + 1, first=15, adjusted=False)
    tail = _fetch(EFF + 2, first=12, adjusted=False)
    old = _fetch(EFF - 1)
    assert _scale([late, tail, old]) == [None, None, None]


def test_a_fetch_after_the_split_without_a_tail_refuses_only_itself():
    fetches = [_fetch(EFF, first=EFF - 2), _fetch(EFF - 5)]
    got = _scale(fetches, cutoff=EFF + 1)
    assert got[0] is None and _is_true(got[1])


def test_a_ratio_matching_neither_refuses():
    odd = _fetch(EFF, first=EFF - 2)
    odd = FetchRecord(odd.fetched_at, {d: p * 1.3 for d, p in odd.closes.items()})
    got = _scale([odd, _fetch(EFF - 1), _fetch(EFF + 2, first=12)])
    assert got[0] is None and _is_true(got[1]) and _is_true(got[2])


def test_a_split_the_base_already_reflects_is_not_applied_again():
    base = _fetch(30, first=0, reflects={"a"})
    assert _is_true(_scale([base])[0])


def _two_splits(second):

    def served(night, first):
        closes = {
            DAYS[i]: TRUE[DAYS[i]]
            * (2.0 if i <= EFF and night <= EFF else 1.0)
            * (0.1 if i <= second and night <= second else 1.0)
            for i in range(first, night + 1)
        }
        return FetchRecord(_night(night), closes)

    fetches = [served(4, 0)] + [served(i, i - 10) for i in range(12, second + 12)]
    splits = [
        _split(recorded=second + 1, factor=0.1, eff=second, action="b"),
        _split(),
    ]
    return _scale(fetches, splits, cutoff=second + 12)


def test_two_splits_multiply_and_are_each_applied_once():
    assert all(_is_true(got) for got in _two_splits(EFF + 15))


@pytest.mark.parametrize("gap", [1, 3, 8])
def test_two_splits_close_together_may_refuse_but_never_mis_scale(gap):
    got = _two_splits(EFF + gap)
    assert _is_true(got[0])  # the base
    assert all(closes is None or _is_true(closes) for closes in got)


def test_a_split_not_yet_executed_is_not_applied():
    fetch = _fetch(10)
    got = _scale([fetch], [_split(recorded=5)], cutoff=EFF)
    assert got == [fetch.closes]


def test_a_factor_that_cannot_be_told_from_one_refuses():
    fetches = [_fetch(EFF, first=15, factor=1.005), _fetch(EFF - 1, factor=1.005)]
    fetches.append(_fetch(EFF + 2, first=12))
    assert _scale(fetches, [_split(factor=1.005)])[0] is None


def test_an_unusable_close_is_not_the_comparison_and_stays_missing():
    late = _fetch(EFF + 1, first=15, adjusted=False)
    late = FetchRecord(late.fetched_at, {**late.closes, DAYS[EFF]: math.nan})
    got = _scale([late, _fetch(EFF - 1), _fetch(EFF + 2, first=12)])[0]
    assert math.isnan(got.pop(DAYS[EFF])) and _is_true(got)


def test_a_fetch_after_the_cutoff_refuses():
    with pytest.raises(ValueError, match="cutoff"):
        _scale([_fetch(30)], cutoff=29)


@pytest.mark.parametrize("factor", [0.0, -2.0, math.nan])
def test_an_unusable_factor_refuses(factor):
    with pytest.raises(ValueError, match="factor"):
        _split(factor=factor)
