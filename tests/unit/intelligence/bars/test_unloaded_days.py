"""The standing unloaded-days check (todo 843): every traded ticker-day is loaded or has a reason."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from scripts.ops.bars.ops_unloaded_days import excluded_symbols, main, missing_sessions
from src.intelligence.bars.unloaded_days import (
    AFTER_LAST_SPAN,
    BEFORE_FIRST_SPAN,
    BETWEEN_SPANS,
    EXCLUDED,
    HELD,
    MISSTAMPED,
    NO_SPAN,
    POLICY,
    QUARANTINED,
    UNEXPLAINED,
    Tally,
    classify,
    rises,
)

SPANS = {"HPQ": [(date(2015, 11, 2), date(2020, 1, 2), "HPQ"), (date(2021, 1, 4), None, "HPQ~2")]}


def _classify(day: date, ticker: str = "HPQ", loaded=frozenset(), held=None, policy=None):
    return classify(
        day, ticker, spans=SPANS, loaded=set(loaded), held=held or {}, policy=policy or {}
    )


def test_a_loaded_day_is_not_a_gap() -> None:
    assert _classify(date(2016, 1, 4), loaded={"HPQ"}) is None


def test_days_no_span_holds_are_named_by_where_they_fall() -> None:
    assert _classify(date(2016, 1, 4), "ZZZ") == ("ZZZ", NO_SPAN)
    assert _classify(date(2010, 1, 4)) == ("HPQ", BEFORE_FIRST_SPAN)
    assert _classify(date(2020, 1, 2)) == ("HPQ", f"{BETWEEN_SPANS}:2020-01-02")
    closed = {"OLD": [(date(2010, 1, 4), date(2011, 1, 3), "OLD")]}
    assert classify(date(2012, 1, 3), "OLD", spans=closed, loaded=set(), held={}, policy={}) == (
        "OLD",
        f"{AFTER_LAST_SPAN}:2011-01-03",
    )


def test_a_placed_day_without_a_bar_is_explained_only_by_a_hold_or_policy() -> None:
    day = date(2021, 3, 1)
    period = {"HPQ~2": [(date(2021, 1, 1), None)]}
    assert _classify(day) == ("HPQ~2", UNEXPLAINED)
    assert _classify(day, held=period) == ("HPQ~2", HELD)
    assert _classify(day, policy=period) == ("HPQ~2", POLICY)
    assert _classify(day, loaded={"HPQ"}) == ("HPQ~2", UNEXPLAINED)  # another security's bar


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"misstamped": True}, MISSTAMPED),
        ({"quarantined": {"HPQ~2"}}, QUARANTINED),
        ({"excluded": {"HPQ~2"}}, EXCLUDED),
    ],
)
def test_loader_and_selection_exclusions_are_written_reasons(kwargs, reason) -> None:
    got = classify(date(2021, 3, 1), "HPQ", spans=SPANS, loaded=set(), held={}, policy={}, **kwargs)
    assert got == ("HPQ~2", reason)


def _gaps(*rows: tuple[date, str]):
    tally = Tally()
    for day, name in rows:
        tally.add(day, (name, NO_SPAN))
    return tally.gaps


def test_rise_is_an_unrecorded_day_in_the_covered_range_or_a_new_name_after_it() -> None:
    through, kept, other, later = (
        date(2026, 1, 30),
        date(2026, 1, 5),
        date(2026, 1, 6),
        date(2026, 2, 2),
    )
    baseline = _gaps((kept, "A"))
    assert rises(_gaps((kept, "A"), (later, "A")), baseline, through) == []
    # one day filled and another lost: the count is unchanged, the rise is not
    assert rises(_gaps((other, "A")), baseline, through) == [("A", NO_SPAN, 1, other.toordinal())]
    assert rises(_gaps((later, "B")), baseline, through) == [("B", NO_SPAN, 1, later.toordinal())]


def test_relabelling_is_not_a_rise_and_a_new_quarantine_always_is() -> None:
    through, day, later = date(2026, 1, 30), date(2026, 1, 5), date(2026, 2, 2)
    baseline = {("A", NO_SPAN): [day.toordinal()], ("A", QUARANTINED): [day.toordinal()]}
    assert rises({("A", BEFORE_FIRST_SPAN): [day.toordinal()]}, baseline, through) == []
    grown = {("A", QUARANTINED): [day.toordinal(), later.toordinal()]}
    assert rises(grown, baseline, through) == [("A", QUARANTINED, 1, later.toordinal())]


def test_the_script_refuses_without_a_baseline_and_reports_unreadable_input(tmp_path) -> None:
    assert main(["--data-root", str(tmp_path)]) == 2
    bad = tmp_path / "base.gz"
    bad.write_text("not gzip")
    assert main(["--data-root", str(tmp_path), "--baseline", str(bad)]) == 2


def test_a_due_session_without_a_file_is_listed() -> None:
    monday, tuesday = date(2026, 12, 21), date(2026, 12, 22)
    assert missing_sessions([monday], monday, tuesday) == [tuesday]
    assert excluded_symbols(Path("/nonexistent")) == set()
