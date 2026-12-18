"""Earnings events: item 2.02 headings of 8-K filings and the window sessions after a filing date.

Pure: page bytes and records in, events and sessions out; no database, no file I/O, no clock. The
held text is Massive's `filings_8k_text` (one gzip JSON page per month; each record carries `cik`,
`ticker`, `accession_number`, `form_type`, `filing_date` and `items_text`). The event table and its
writer are separate (todo 742); this module only decides what counts as an earnings event and when
its window starts.

What counts. A filing is an earnings event when its form is exactly `8-K` and its item text opens an
item 2.02 section ("Results of Operations and Financial Condition"). Amendments (`8-K/A`) restate an
earlier filing and are not events. A heading is a line that begins with "Item" or "Items" followed by
item codes (`N.NN`, joined by commas, "and" or "&"); the word may be split from its number by
whitespace or a line break, and the title may follow the number with no space. A mention inside a
sentence ("... including Item 2.02, is furnished") is not a heading, and neither is a wrapped line that
begins "Item 2.02 of Form 8-K". Whether this rule finds the right filings is measured against a
hand-labelled sample before any look (todo 742), not assumed here.

Known limit, disclosed: a filing whose text names item 2.02 but has no 2.02 heading line is not an event
here. Measured on 2011-02, 2020-01 and 2022-07: about 1.3 to 1.9 percent of 8-K rows are rejected while
mentioning item 2.02; a hand-read of 30 such rejects found 17 true item 2.02 filings (text under 7.01 or
9.01 only, where the vendor dropped the 2.02 heading but the body still says "this Item 2.02") and 12
correct rejects. The preregistration defines the event as item 2.02, and the labelled-sample audit
reports this class.

Availability. `filing_date` is a date, not an acceptance time, so an event is available at the end of
its filing date; the window starts at the first session strictly after it (a filing after the close
and one before the open are the same event). The window length is a design value declared in the
preregistration and passed in, never defaulted here.
"""

from __future__ import annotations

import gzip
import json
import re
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

ITEM_EARNINGS_RESULTS = "2.02"
FORM_EARNINGS = "8-K"

_CODE = r"\d\.\d{2}"
_HEADING = re.compile(
    rf"^[|\s]*items?[.:]?\s+(?P<codes>{_CODE}(?:\s*(?:,|and|&)\s*{_CODE})*)(?!\d)(?!\s*of\s+form)",
    re.IGNORECASE | re.MULTILINE,
)
_CODE_RE = re.compile(_CODE)
_GZIP_MAGIC = b"\x1f\x8b"
_OTHER_FORMS = frozenset({"8-K/A"})  # amendments restate an earlier filing: not events


@dataclass(frozen=True)
class EarningsEvent:
    """One 8-K filing with an item 2.02 section, as the event table will hold it."""

    cik: str
    ticker: str | None
    accession_number: str
    filing_date: date


def parse_item_codes(items_text: str | None) -> tuple[str, ...]:
    """Item codes named by the headings of ``items_text``, in order of first appearance."""
    if not items_text:
        return ()
    codes: dict[str, None] = {}
    for match in _HEADING.finditer(items_text):
        for code in _CODE_RE.findall(match.group("codes")):
            codes.setdefault(code, None)
    return tuple(codes)


def _required(record: Mapping[str, Any], key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"earnings record has no {key}: {dict(record)!r}")
    return value.strip()


def _event_of(record: Mapping[str, Any]) -> EarningsEvent:
    raw_date = _required(record, "filing_date")
    try:
        filed = date.fromisoformat(raw_date)
    except ValueError as exc:
        raise ValueError(f"earnings record has a bad filing_date {raw_date!r}") from exc
    ticker = record.get("ticker")
    return EarningsEvent(
        cik=_required(record, "cik"),
        ticker=ticker.strip() if isinstance(ticker, str) and ticker.strip() else None,
        accession_number=_required(record, "accession_number"),
        filing_date=filed,
    )


# V103: the todo 742 event-table writer reads earnings_events and records_from_page_bytes.
def earnings_events(  # noqa: V103
    records: Iterable[Mapping[str, Any]],
) -> list[EarningsEvent]:
    """Events among ``records``, one per (accession, cik), ordered by (filing_date, accession, cik).

    A joint filing (a parent and its subsidiary) repeats one accession under several ciks; each cik
    keeps its event. The same (accession, cik) on two pages collapses to one.

    A record that is an event must carry a cik, an accession number and an ISO filing date, or the
    call raises; a record that is not an event is never validated.
    """
    events: dict[tuple[str, str], EarningsEvent] = {}
    for record in records:
        form = record.get("form_type")
        if form != FORM_EARNINGS:
            if form not in _OTHER_FORMS:
                raise ValueError(f"unexpected form_type {form!r}: {dict(record)!r}")
            continue
        if ITEM_EARNINGS_RESULTS not in parse_item_codes(record.get("items_text")):
            continue
        event = _event_of(record)
        events.setdefault((event.accession_number, event.cik), event)
    return sorted(events.values(), key=lambda e: (e.filing_date, e.accession_number, e.cik))


def records_from_page_bytes(  # noqa: V103
    body: bytes,
) -> list[Mapping[str, Any]]:
    """The `results` of one held page (gzip or plain JSON); a page without results gives []."""
    raw = gzip.decompress(body) if body[:2] == _GZIP_MAGIC else body
    page = json.loads(raw)
    if not isinstance(page, dict):
        raise ValueError(f"8-K page is not a JSON object: {type(page).__name__}")
    results = page.get("results") or []
    if not isinstance(results, list):
        raise ValueError(f"8-K page results is not a list: {type(results).__name__}")
    return results


def window_sessions(
    filing_date: date, sessions: Sequence[date], *, length: int
) -> tuple[date, ...]:
    """The ``length`` sessions that start at the first session strictly after ``filing_date``.

    ``sessions`` is the exchange calendar, strictly increasing. A calendar that ends inside the window
    is refused, never shortened.
    """
    if length < 1:
        raise ValueError(f"window length must be at least 1, got {length}")
    if any(later <= earlier for earlier, later in zip(sessions, sessions[1:], strict=False)):
        raise ValueError("session calendar is not sorted strictly increasing")
    start = bisect_right(sessions, filing_date)
    if start + length > len(sessions):
        raise ValueError(f"session calendar ends inside the window that starts after {filing_date}")
    return tuple(sessions[start : start + length])
