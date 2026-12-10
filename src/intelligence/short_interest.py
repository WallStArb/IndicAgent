"""Short interest: FINRA's publication calendar and point-in-time versions of Massive's records.

Pure: page bytes and file bodies in, calendar entries and record versions out; no database, no
I/O. The writer is services/short_interest_writer.py; the capture of FINRA's schedule pages is
scripts/infrastructure/finra/finra_schedule_capture.py.

Availability. A short-interest figure is public on FINRA's publication date for its settlement
date (the "Publication Date" of FINRA's schedule, the seventh business day after settlement),
never on the settlement date. Massive serves no publication date, so it comes from FINRA's own
schedule tables, captured as pages. The calendar is
data, never derived: two published dates are not the seventh NYSE session (2018-12-11 and
2025-01-10, after the unscheduled closures of 2018-12-05 and 2025-01-09), and FINRA moved one
date after first listing it (settlement 2021-12-15: 2021-12-24 on the January 2021 page,
2021-12-27 from early 2021 on). A settlement date missing from the calendar is refused, never
guessed. Because a date can move until it has passed, an entry is confirmed only by a capture
taken after its publication date; an unconfirmed entry is made available a buffer of exchange
sessions later (`feature.short_interest.unconfirmed_buffer_sessions`).

Before 2022 the schedule's column is the "Exchange Receipt Date": the date FINRA delivers the
figures to the exchanges, which publish them. That the figures were public by the end of that day
is an assumption, disclosed: a figure public only the next morning is still seen by a decision at
that session's close, but not by a decision at its open.

FINRA does not state the hour of publication, so a figure is available at the end of its
publication date: midnight America/New_York starting the next day. A decision on the close of the
publication day cannot see it; the next session's can.

Versions. A (ticker, settlement date) is recorded once per distinct value set, oldest capture
first. The first version is available at its publication time, also when a later capture adds an
old settlement date (a ticker Massive added later: the figure was public on its date). A later
version with different values is a revision whose timing is unknown, so it is available no
earlier than the capture that first served it.
"""

from __future__ import annotations

import gzip
import html
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")

_MONTHS = {
    name: number
    for number, name in enumerate(
        (
            "January February March April May June July August September October November "
            "December"
        ).split(),
        1,
    )
}
_MONTH = "(" + "|".join(_MONTHS) + ")"
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# One schedule row: settlement (with an optional footnote digit) and weekday, the due date with
# its 6 p.m. deadline and weekday, the publication date and weekday. Weekdays may be bare or in
# parentheses; the due and publication dates may carry a year when they roll into January.
_ROW = re.compile(
    _MONTH
    + r" (\d{1,2})(?: \d)? \(?(\w+)\)? "
    + _MONTH
    + r" (\d{1,2})(?:, (\d{4}))? ?[\u2013-] ?6(?::00)? p\.m\. \(?(\w+)\)? "
    + _MONTH
    + r" (\d{1,2})(?:, (\d{4}))? \(?(\w+)\)?"
)
_DEADLINE = re.compile(r"6(?::00)? p\.m\.")
# "2019 Short Interest Reporting Dates" or, on the 2016 pages, "2015/2016 ..."
_HEADING = re.compile(r"(\d{4})(?:/(\d{4}))? Short Interest Reporting Dates")


@dataclass(frozen=True)
class ScheduleEntry:
    """One row of a FINRA short interest reporting schedule."""

    settlement_date: date
    due_date: date
    publication_date: date


@dataclass(frozen=True)
class CalendarEntry:
    """The publication date in force for one settlement date, and the capture that last said so.
    `confirmed` is true when a capture taken on or after the publication date lists these dates:
    FINRA can move a date until it has passed (2021-12-15 moved from 12-24 to 12-27)."""

    settlement_date: date
    due_date: date
    publication_date: date
    capture_id: str
    confirmed: bool


@dataclass(frozen=True)
class CalendarChangeRecord:
    """A settlement date whose published dates differ between two captures."""

    settlement_date: date
    before: tuple[date, date]
    after: tuple[date, date]
    before_capture: str
    after_capture: str


def page_text(raw: bytes) -> str:
    """The visible text of a schedule page (gzip as served or plain), whitespace collapsed."""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    source = raw.decode("utf-8", errors="replace")
    source = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", source)
    text = html.unescape(re.sub(r"<[^>]+>", " ", source)).replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.replace("( ", "(").replace(" )", ")")


def _year_after(year: int, from_month: int, to_month: int) -> int:
    return year + 1 if to_month < from_month else year


def _dated(m: re.Match[str], year: int) -> tuple[ScheduleEntry, int] | None:
    """The row read with settlement year `year` and how many of its three printed weekdays
    agree, or None when a date does not exist in that year (February 29)."""
    s_month, d_month, p_month = _MONTHS[m.group(1)], _MONTHS[m.group(4)], _MONTHS[m.group(8)]
    d_year = int(m.group(6)) if m.group(6) else _year_after(year, s_month, d_month)
    p_year = int(m.group(10)) if m.group(10) else _year_after(year, s_month, p_month)
    try:
        row = ScheduleEntry(
            settlement_date=date(year, s_month, int(m.group(2))),
            due_date=date(d_year, d_month, int(m.group(5))),
            publication_date=date(p_year, p_month, int(m.group(9))),
        )
    except ValueError:
        return None
    printed = (m.group(3), m.group(7), m.group(11))
    actual = (row.settlement_date, row.due_date, row.publication_date)
    agree = sum(_WEEKDAYS[d.weekday()] == w for d, w in zip(actual, printed, strict=True))
    return row, agree


def parse_schedule(raw: bytes) -> list[ScheduleEntry]:
    """Every schedule row on one page. A page with no schedule heading has no rows.

    Each row is dated by its section heading: one year, or two on the 2016 pages ("2015/2016").
    FINRA's printed weekdays carry typos (2022-01-31 printed Friday; 2025-04-25 and the January
    2027 rows a day off), so they date a row by majority, not exactly: under a two-year heading a
    row takes the one year where at least two of its three weekdays agree, and in every section at
    least 90 percent of the rows must agree that way, which a table dated to the wrong year cannot
    reach. A section whose rows do not all parse (fewer rows than 6 p.m. deadlines) raises, so a
    row is never skipped quietly."""
    text = page_text(raw)
    headings = list(_HEADING.finditer(text))
    rows: list[ScheduleEntry] = []
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        section = text[heading.end() : end]
        name = heading.group(0)
        years = [int(y) for y in heading.groups() if y]
        matches = list(_ROW.finditer(section))
        deadlines = len(_DEADLINE.findall(section))
        if len(matches) != deadlines or not matches:
            raise ValueError(f"section {name!r}: {len(matches)} rows parsed, {deadlines} deadlines")
        agreeing = 0
        for m in matches:
            read = [r for year in years if (r := _dated(m, year)) is not None]
            if len(years) > 1:
                read = [r for r in read if r[1] >= 2]
                if len(read) != 1:
                    raise ValueError(
                        f"section {name!r}: row {m.group(0)!r} dates under {len(read)} of {years}"
                    )
            if not read:
                raise ValueError(f"section {name!r}: row {m.group(0)!r} is not a date in {years}")
            row, agree = read[0]
            agreeing += agree >= 2
            if not row.settlement_date < row.due_date < row.publication_date:
                raise ValueError(f"schedule row out of order: {row}")
            rows.append(row)
        if agreeing < 0.9 * len(matches):
            raise ValueError(
                f"section {name!r}: only {agreeing} of {len(matches)} rows agree with their "
                "printed weekdays; the section is dated to the wrong year"
            )
    return rows


def resolve_calendar(
    captures: Sequence[tuple[str, Sequence[ScheduleEntry]]],
) -> tuple[dict[date, CalendarEntry], list[CalendarChangeRecord]]:
    """The calendar in force: for each settlement date, the dates of the latest capture that lists
    it, confirmed when that capture was taken after the publication date it states. `captures`
    is ordered oldest first by capture id (a 14-digit UTC timestamp); every change between
    captures is returned so the writer records it."""
    ids = [capture_id for capture_id, _ in captures]
    if ids != sorted(ids) or len(set(ids)) != len(ids):
        raise ValueError("schedule captures must be unique and ordered oldest first")
    calendar: dict[date, CalendarEntry] = {}
    changes: list[CalendarChangeRecord] = []
    for capture_id, rows in captures:
        seen: dict[date, ScheduleEntry] = {}
        for row in rows:
            if row.settlement_date in seen and seen[row.settlement_date] != row:
                raise ValueError(
                    f"capture {capture_id} lists {row.settlement_date} twice with different dates"
                )
            seen[row.settlement_date] = row
        for settlement, row in seen.items():
            old = calendar.get(settlement)
            new = (row.due_date, row.publication_date)
            if old is not None and (old.due_date, old.publication_date) != new:
                changes.append(
                    CalendarChangeRecord(
                        settlement,
                        (old.due_date, old.publication_date),
                        new,
                        old.capture_id,
                        capture_id,
                    )
                )
            taken = date(int(capture_id[:4]), int(capture_id[4:6]), int(capture_id[6:8]))
            confirmed = taken > row.publication_date
            calendar[settlement] = CalendarEntry(settlement, *new, capture_id, confirmed)
    return calendar, changes


def effective_publication_date(
    entry: CalendarEntry, sessions: Sequence[date], buffer_sessions: int
) -> date:
    """The date availability is computed from. A confirmed entry: its publication date. An
    unconfirmed one (no capture after its publication date; FINRA might still have moved it):
    the `buffer_sessions`-th exchange session after it. `sessions` is sorted and must reach past
    the result, or this raises."""
    if entry.confirmed:
        return entry.publication_date
    later = [d for d in sessions if d > entry.publication_date]
    if len(later) < buffer_sessions:
        raise ValueError(f"no session calendar past {entry.publication_date}")
    return later[buffer_sessions - 1] if buffer_sessions > 0 else entry.publication_date


def publication_available_at(publication_date: date) -> datetime:
    """When a figure published on `publication_date` is known: midnight New York time starting
    the next day, in UTC."""
    local = datetime.combine(publication_date + timedelta(days=1), time(0), tzinfo=NEW_YORK)
    return local.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class ShortInterestRecord:
    """One Massive short interest record, as served."""

    ticker: str
    settlement_date: date
    short_interest: int
    avg_daily_volume: int
    days_to_cover: float

    @property
    def key(self) -> tuple[str, date]:
        return self.ticker, self.settlement_date

    @property
    def values(self) -> tuple[int, int, float]:
        return self.short_interest, self.avg_daily_volume, self.days_to_cover


def _int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} is not an integer: {value!r}")
    if value < 0:
        raise ValueError(f"{what} is negative: {value!r}")
    return value


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} is not a number: {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{what} is not a finite non-negative number: {value!r}")
    return float(value)


def parse_massive_page(body: Mapping[str, Any], file_key: str) -> list[ShortInterestRecord]:
    """The records of one Massive short interest page (`file_key` is `<ticker>@<listing>`). A
    malformed record, or one for another ticker than the file's, raises: the file is the record,
    so a value is never dropped or coerced quietly."""
    file_ticker = file_key.rsplit("@", 1)[0]
    if body.get("status") != "OK":
        raise ValueError(f"{file_key}: status {body.get('status')!r}")
    if body.get("next_url"):
        raise ValueError(f"{file_key}: a next page exists and is not loaded")
    out = []
    for raw in body.get("results") or []:
        what = f"{file_key} {raw.get('ticker')} {raw.get('settlement_date')}"
        ticker = raw.get("ticker")
        if ticker != file_ticker:
            raise ValueError(f"{what}: ticker is not the file's {file_ticker!r}")
        out.append(
            ShortInterestRecord(
                ticker=ticker,
                settlement_date=date.fromisoformat(raw["settlement_date"]),
                short_interest=_int(raw.get("short_interest"), f"{what} short_interest"),
                avg_daily_volume=_int(raw.get("avg_daily_volume"), f"{what} avg_daily_volume"),
                days_to_cover=_number(raw.get("days_to_cover"), f"{what} days_to_cover"),
            )
        )
    return out


@dataclass(frozen=True)
class MassiveCaptureRecord:
    """One Massive capture's records: id (the capture date directory), when its pages were
    fetched (the latest page), and every record with the file key that served it. `records` is
    read once, so a reader can stream it."""

    capture_id: str
    fetched_at: datetime
    records: Iterable[tuple[str, ShortInterestRecord]]


@dataclass(frozen=True, slots=True)
class ShortInterestVersionRecord:
    """One distinct value set of a (ticker, settlement date), with its availability."""

    record: ShortInterestRecord
    file_key: str
    capture_id: str
    publication_date: date
    available_at: datetime
    revision: bool


def build_versions(
    captures: Iterable[MassiveCaptureRecord],
    calendar: Mapping[date, CalendarEntry],
    effective: Mapping[date, date],
) -> list[ShortInterestVersionRecord]:
    """Every distinct version, oldest capture first (see the module docstring for the timing).
    `effective` maps each settlement date to the date its availability is computed from
    (`effective_publication_date`). Captures are consumed one at a time, so a reader can stream
    them. A record whose settlement date the calendar lacks raises, as does a key served twice in
    one capture."""
    latest: dict[tuple[str, date], tuple[int, int, float]] = {}
    versions: list[ShortInterestVersionRecord] = []
    missing: set[date] = set()
    previous: str | None = None
    for capture in captures:
        if previous is not None and capture.capture_id <= previous:
            raise ValueError("Massive captures must be unique and ordered oldest first")
        previous = capture.capture_id
        seen: dict[tuple[str, date], tuple[int, int, float]] = {}
        for file_key, rec in capture.records:
            if rec.key in seen:
                # a ticker listed under two files (active and a delisted date, 198 keys of the
                # 20261126 capture) serves the same figures twice; differing figures are refused
                if seen[rec.key] != rec.values:
                    raise ValueError(
                        f"capture {capture.capture_id} serves {rec.key} twice, differing"
                    )
                continue
            seen[rec.key] = rec.values
            entry = calendar.get(rec.settlement_date)
            if entry is None:
                missing.add(rec.settlement_date)
                continue
            before = latest.get(rec.key)
            if before == rec.values:
                continue
            published = publication_available_at(effective[rec.settlement_date])
            revision = before is not None
            versions.append(
                ShortInterestVersionRecord(
                    record=rec,
                    file_key=file_key,
                    capture_id=capture.capture_id,
                    publication_date=entry.publication_date,
                    available_at=max(published, capture.fetched_at) if revision else published,
                    revision=revision,
                )
            )
            latest[rec.key] = rec.values
    if missing:
        raise ValueError(
            f"{len(missing)} settlement date(s) have no FINRA publication date, first "
            f"{sorted(missing)[:5]}; capture the schedule page that lists them"
        )
    return versions
