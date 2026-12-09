"""The 669 book-timing path hands the combiner the row session dates (todo 442, plan task 2).

`persistent_book_timing` hard-coded `row_session_dates=None`; the anchored-refit combiners (the
multi-input ridge at the calendar anchor, todo 442) need the dates passed through. The stub
combiner records what it was handed.
"""

import numpy as np
import pytest

from src.intelligence.research.construction import RankVolNeutral
from src.intelligence.research.timing_persistence import persistent_book_timing


class _RecordingCombiner:
    def __init__(self) -> None:
        self.seen: list = []

    def combine(self, stack, target, *, row_session_dates=None):
        self.seen.append(
            None if row_session_dates is None else np.array(row_session_dates, copy=True)
        )
        return stack[:, :, 0]  # a real-valued forecast so the rule holds positions


@pytest.fixture
def _args():
    rng = np.random.default_rng(3)
    n, m = 90, 6  # E17's min_history_sessions is 60: the panel needs tested sessions
    return dict(
        stack=rng.standard_normal((n, m, 3)),
        fwd=rng.standard_normal((n, m)),
        vol=np.abs(rng.standard_normal((n, m))) + 0.1,
        trade=np.ones(n, dtype=bool),  # one flag per row-session, as the path reshapes it
    )


def _rule() -> RankVolNeutral:
    return RankVolNeutral(direction=1, coverage_floor=2)


def test_the_combiner_sees_the_dates_passed_in(_args) -> None:
    dates = np.arange(90)
    combiner = _RecordingCombiner()
    persistent_book_timing(
        combiner=combiner,
        rule=_rule(),
        bars_per_session=1,
        warmup_sessions=5,
        memory_sessions=10,
        row_session_dates=dates,
        **_args,
    )
    assert combiner.seen and combiner.seen[-1] is not None
    np.testing.assert_array_equal(combiner.seen[-1], dates)


def test_the_combiner_sees_none_when_no_dates_are_passed(_args) -> None:
    combiner = _RecordingCombiner()
    persistent_book_timing(
        combiner=combiner,
        rule=_rule(),
        bars_per_session=1,
        warmup_sessions=5,
        memory_sessions=10,
        **_args,
    )
    assert combiner.seen == [None]


def test_the_real_path_still_scores(monkeypatch, _args) -> None:
    """The certified combiner through the real path: the added parameter changes nothing for a
    combiner that ignores the dates."""
    from src.intelligence.research.combiner import EqualWeight

    combiner = EqualWeight(signs=(1.0, 1.0, 1.0))
    before = persistent_book_timing(
        combiner=combiner,
        rule=_rule(),
        bars_per_session=1,
        warmup_sessions=5,
        memory_sessions=10,
        **_args,
    )
    dates = np.arange(90)
    after = persistent_book_timing(
        combiner=combiner,
        rule=_rule(),
        bars_per_session=1,
        warmup_sessions=5,
        memory_sessions=10,
        row_session_dates=dates,
        **_args,
    )
    assert before.timing.series.shape == after.timing.series.shape
    np.testing.assert_array_equal(before.timing.series, after.timing.series)
