"""Short interest: FINRA publication calendar parsing and point-in-time versions.

The fixtures are the schedule tables of real FINRA pages as archived by the Internet Archive
(tests/fixtures/finra_schedule/<capture id>.html, trimmed to the tables). The known dates are
FINRA's own, read from those pages.
"""

from __future__ import annotations

import gzip
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.short_interest import (
    MassiveCaptureRecord,
    ShortInterestRecord,
    build_versions,
    effective_publication_date,
    parse_massive_page,
    parse_schedule,
    publication_available_at,
    resolve_calendar,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "finra_schedule"


def _page(capture_id: str) -> bytes:
    return (FIXTURES / f"{capture_id}.html").read_bytes()


def _calendar():
    captures = [
        (path.stem, parse_schedule(path.read_bytes())) for path in sorted(FIXTURES.glob("*.html"))
    ]
    return resolve_calendar(captures)


# (settlement, publication) as FINRA published them; the comment says why each is here.
KNOWN = [
    ("2018-11-30", "2018-12-11"),  # 6 NYSE sessions: FINRA counted 2018-12-05 (Bush mourning)
    ("2018-12-31", "2019-01-10"),  # due and publication roll into the next year
    ("2019-01-15", "2019-01-25"),  # MLK day skipped
    ("2020-12-31", "2021-01-12"),  # "January 12, 2021" printed with a year
    ("2021-06-30", "2021-07-12"),  # July 5 observed holiday skipped
    ("2021-12-15", "2021-12-27"),  # moved: 2021-12-24 in the 2021-01 page, 12-27 by 2022-03
    ("2024-12-31", "2025-01-10"),  # FINRA counted 2025-01-09 (Carter mourning)
    ("2025-01-15", "2025-01-27"),  # "6:00 p.m." format
    ("2026-11-13", "2026-11-24"),  # the live schedule's first row on 2026-12-04
    ("2026-12-15", "2026-12-24"),
]


@pytest.mark.parametrize(("settlement", "publication"), KNOWN)
def test_calendar_reproduces_finra_publication_dates(settlement: str, publication: str) -> None:
    calendar, _ = _calendar()
    entry = calendar[date.fromisoformat(settlement)]
    assert entry.publication_date == date.fromisoformat(publication)


def test_every_parsed_row_is_ordered_and_covers_each_year() -> None:
    calendar, _ = _calendar()
    by_year: dict[int, int] = {}
    for entry in calendar.values():
        assert entry.settlement_date < entry.due_date < entry.publication_date
        by_year[entry.settlement_date.year] = by_year.get(entry.settlement_date.year, 0) + 1
    # FINRA has 24 settlement dates a year; the fixtures hold 2019, 2021, 2025 and 2026 whole
    for year in (2019, 2021, 2025, 2026):
        assert by_year[year] == 24, year


def test_a_moved_date_is_reported_as_a_change() -> None:
    _, changes = _calendar()
    moved = [c for c in changes if c.settlement_date == date(2021, 12, 15)]
    assert len(moved) == 1
    assert moved[0].before == (date(2021, 12, 17), date(2021, 12, 24))
    assert moved[0].after == (date(2021, 12, 17), date(2021, 12, 27))
    assert (moved[0].before_capture, moved[0].after_capture) == (
        "20210116171648",
        "20220317232910",
    )


def test_gzip_page_parses_like_plain() -> None:
    raw = _page("20181213144404")
    assert parse_schedule(gzip.compress(raw)) == parse_schedule(raw)


def test_captures_must_be_ordered() -> None:
    rows = parse_schedule(_page("20181213144404"))
    with pytest.raises(ValueError, match="oldest first"):
        resolve_calendar([("20220317232910", rows), ("20181213144404", rows)])


def test_availability_is_the_end_of_the_publication_day_in_new_york() -> None:
    # EST: midnight New York is 05:00 UTC; EDT: 04:00 UTC
    assert publication_available_at(date(2026, 11, 24)) == datetime(2026, 11, 25, 5, tzinfo=UTC)
    assert publication_available_at(date(2021, 7, 12)) == datetime(2021, 7, 13, 4, tzinfo=UTC)


def _effective(calendar, buffer_sessions: int = 1):
    sessions = sorted(nyse_sessions(date(2017, 1, 1), date(2028, 1, 31)))
    return {
        settlement: effective_publication_date(entry, sessions, buffer_sessions)
        for settlement, entry in calendar.items()
    }


def _rec(ticker: str, settlement: str, si: int = 100) -> ShortInterestRecord:
    return ShortInterestRecord(ticker, date.fromisoformat(settlement), si, 50, 2.0)


def _capture(
    capture_id: str, fetched: datetime, *records: ShortInterestRecord
) -> MassiveCaptureRecord:
    return MassiveCaptureRecord(capture_id, fetched, [(f"{r.ticker}@active", r) for r in records])


def test_versions_use_publication_never_settlement_and_revisions_wait_for_capture() -> None:
    calendar, _ = _calendar()
    first = datetime(2026, 11, 10, 15, tzinfo=UTC)
    later = datetime(2026, 12, 4, 11, tzinfo=UTC)
    versions = build_versions(
        [
            _capture("20261110", first, _rec("AAA", "2025-01-15"), _rec("BBB", "2025-01-15")),
            _capture(
                "20261204",
                later,
                _rec("AAA", "2025-01-15"),  # unchanged: no new version
                _rec("BBB", "2025-01-15", si=120),  # revised
                _rec("CCC", "2018-11-30"),  # an old date first served later: not a revision
            ),
        ],
        calendar,
        _effective(calendar),
    )
    by_key = {(v.record.ticker, v.capture_id): v for v in versions}
    assert len(versions) == 4
    published = publication_available_at(date(2025, 1, 27))
    assert by_key[("AAA", "20261110")].available_at == published
    assert by_key[("AAA", "20261110")].available_at > datetime(2025, 1, 15, tzinfo=UTC)
    assert by_key[("BBB", "20261204")].revision
    assert by_key[("BBB", "20261204")].available_at == later
    ccc = by_key[("CCC", "20261204")]
    assert not ccc.revision
    assert ccc.publication_date == date(2018, 12, 11)
    assert ccc.available_at == publication_available_at(date(2018, 12, 11))


def test_a_settlement_date_without_a_publication_date_is_refused() -> None:
    calendar, _ = _calendar()
    with pytest.raises(ValueError, match="no FINRA publication date"):
        build_versions(
            [_capture("20261110", datetime(2026, 11, 10, tzinfo=UTC), _rec("AAA", "2016-01-15"))],
            calendar,
            _effective(calendar),
        )


def test_a_key_served_twice_is_one_record_unless_the_values_differ() -> None:
    calendar, _ = _calendar()
    rec = _rec("AAA", "2025-01-15")
    when = datetime(2026, 11, 10, tzinfo=UTC)
    (version,) = build_versions(
        [_capture("20261110", when, rec, rec)], calendar, _effective(calendar)
    )
    assert version.file_key == "AAA@active"
    with pytest.raises(ValueError, match="twice, differing"):
        build_versions(
            [_capture("20261110", when, rec, _rec("AAA", "2025-01-15", si=1))],
            calendar,
            _effective(calendar),
        )


def test_massive_page_parse_is_strict() -> None:
    good = {
        "status": "OK",
        "results": [
            {
                "settlement_date": "2025-01-15",
                "ticker": "AAA",
                "short_interest": 10,
                "avg_daily_volume": 5,
                "days_to_cover": 2,
            }
        ],
    }
    (record,) = parse_massive_page(good, "AAA@active")
    assert record.values == (10, 5, 2.0)
    with pytest.raises(ValueError, match="next page"):
        parse_massive_page({**good, "next_url": "https://x"}, "AAA@active")
    bad = {"status": "OK", "results": [{**good["results"][0], "short_interest": "10"}]}
    with pytest.raises(ValueError, match="not an integer"):
        parse_massive_page(bad, "AAA@active")
    with pytest.raises(ValueError, match="status"):
        parse_massive_page({"status": "ERROR"}, "AAA@active")


def test_ticker_and_values_are_checked() -> None:
    row = {
        "settlement_date": "2025-01-15",
        "ticker": "AAA",
        "short_interest": 10,
        "avg_daily_volume": 5,
        "days_to_cover": 2.5,
    }
    with pytest.raises(ValueError, match="not the file"):
        parse_massive_page({"status": "OK", "results": [row]}, "BBB@2020-01-02")
    for field, bad in (("short_interest", -1), ("days_to_cover", float("nan"))):
        with pytest.raises(ValueError):
            parse_massive_page({"status": "OK", "results": [{**row, field: bad}]}, "AAA@active")


def test_confirmation_needs_a_capture_after_the_publication_date() -> None:
    calendar, _ = _calendar()
    # listed last by the 2026-07-17 capture, published 2026-11-24: not yet confirmed there
    nov = calendar[date(2026, 11, 13)]
    assert (nov.capture_id, nov.confirmed) == ("20260717170724", False)
    # 2021-12-15 is listed last by the 2022-03 capture, after its 2021-12-27 publication
    assert calendar[date(2021, 12, 15)].confirmed
    effective = _effective(calendar)
    assert effective[date(2021, 12, 15)] == date(2021, 12, 27)
    assert effective[date(2026, 11, 13)] == date(2026, 11, 25)  # one session later
    assert _effective(calendar, 0)[date(2026, 11, 13)] == date(2026, 11, 24)


def _page(*sections: str) -> bytes:
    return ("<html><body>" + "".join(sections) + "</body></html>").encode()


def test_a_two_year_heading_dates_each_row_by_its_weekdays() -> None:
    rows = parse_schedule(
        _page(
            "<h3>2015/2016 Short Interest Reporting Dates</h3><table>",
            "<tr><td>December 15 Tuesday</td><td>December 17 - 6 p.m. Thursday</td>"
            "<td>December 24 Thursday</td></tr>",
            "<tr><td>January 15 Friday</td><td>January 20 - 6 p.m. Wednesday</td>"
            "<td>January 27 Wednesday</td></tr></table>",
        )
    )
    assert [r.settlement_date for r in rows] == [date(2015, 12, 15), date(2016, 1, 15)]


def test_a_section_dated_to_the_wrong_year_is_refused() -> None:
    # the 2021 rows under a 2022 heading: no printed weekday agrees
    rows = (
        "<tr><td>January 15 (Friday)</td><td>January 20 - 6 p.m. (Wednesday)</td>"
        "<td>January 27 (Wednesday)</td></tr>"
        "<tr><td>January 29 (Friday)</td><td>February 2 - 6 p.m. (Tuesday)</td>"
        "<td>February 9 (Tuesday)</td></tr>"
    )
    assert len(parse_schedule(_page("<h3>2021 Short Interest Reporting Dates</h3>", rows))) == 2
    with pytest.raises(ValueError, match="wrong year"):
        parse_schedule(_page("<h3>2022 Short Interest Reporting Dates</h3>", rows))


def test_a_row_the_pattern_misses_is_refused() -> None:
    with pytest.raises(ValueError, match="1 rows parsed, 2 deadlines"):
        parse_schedule(
            _page(
                "<h3>2021 Short Interest Reporting Dates</h3>",
                "<tr><td>January 15 (Friday)</td><td>January 20 - 6 p.m. (Wednesday)</td>"
                "<td>January 27 (Wednesday)</td></tr>",
                "<tr><td>Jan. 29 (Friday)</td><td>Feb. 2 - 6 p.m. (Tuesday)</td>"
                "<td>Feb. 9 (Tuesday)</td></tr>",
            )
        )


def test_a_page_without_a_schedule_has_no_rows() -> None:
    assert parse_schedule(_page("<p>Service unavailable</p>")) == []
