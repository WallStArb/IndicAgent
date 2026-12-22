"""The coverage read joins events to universe name-quarters on a fixture; no database."""

from __future__ import annotations

from datetime import date

from scripts.research.earnings_event_coverage_read import (
    coverage,
    quarter_of,
    resolve_symbol,
    scored_quarters,
)
from src.intelligence.earnings_event import EarningsEvent


def _event(ticker: str | None, day: date, accession: str = "a") -> EarningsEvent:
    return EarningsEvent(cik="1", ticker=ticker, accession_number=accession, filing_date=day)


def test_scored_quarters_stop_before_oos_start() -> None:
    quarters = scored_quarters([2025], date(2025, 12, 24))
    assert quarters == [(2025, 1), (2025, 2), (2025, 3), (2025, 4)]
    assert scored_quarters([2025], date(2025, 10, 1)) == [(2025, 1), (2025, 2), (2025, 3)]


def test_resolve_symbol_uses_the_span_holding_the_day() -> None:
    spans = {"OLD": [("AAA", date(2010, 1, 1), date(2020, 1, 1))]}
    assert resolve_symbol(spans, "OLD", date(2019, 12, 31)) == "AAA"
    assert resolve_symbol(spans, "OLD", date(2020, 1, 1)) is None
    assert resolve_symbol(spans, None, date(2015, 1, 1)) is None


def test_coverage_counts_name_quarters_and_unresolved_events() -> None:
    members = {date(2020, 3, 31): {"AAA", "BBB", "CCC"}, date(2020, 6, 30): {"AAA", "BBB"}}
    spans = {
        "AAA": [("AAA", date(2000, 1, 1), None)],
        "BBB": [("BBB", date(2000, 1, 1), None)],
    }
    events = [
        _event("AAA", date(2020, 5, 5), "a1"),
        _event("AAA", date(2020, 5, 6), "a2"),  # a second event does not count twice
        _event("ZZZ", date(2020, 5, 7), "a3"),  # no span: unresolved
        _event("BBB", date(2020, 8, 4), "a4"),
    ]
    result = coverage([(2020, 2), (2020, 3)], members, spans, events)
    q2, q3 = result["quarters"]["2020Q2"], result["quarters"]["2020Q3"]
    assert (q2["name_quarters"], q2["with_event"], q2["unresolved_events"]) == (3, 1, 1)
    assert (q3["name_quarters"], q3["with_event"]) == (2, 1)
    assert result["name_quarters"] == 5 and result["with_event"] == 2
    assert result["share"] == 0.4
    assert quarter_of(date(2020, 5, 5)) == (2020, 2)
