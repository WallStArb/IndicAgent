"""Item 2.02 parser, event selection and window sessions (todo 742). Fixtures only: no DB, no files."""

from __future__ import annotations

import gzip
import json
from datetime import date

import pytest

from src.intelligence.earnings_event import (
    EarningsEvent,
    earnings_events,
    parse_item_codes,
    records_from_page_bytes,
    window_sessions,
)


def _rec(
    items_text,
    *,
    form="8-K",
    filed="2020-01-31",
    acc="0001731122-20-000079",
    cik="0001550603",
    ticker="MLVF",
):
    return {
        "cik": cik,
        "ticker": ticker,
        "accession_number": acc,
        "form_type": form,
        "filing_date": filed,
        "items_text": items_text,
    }


class TestParseItemCodes:
    def test_plain_heading(self):
        assert parse_item_codes(
            "Item 2.02 Results of Operations and Financial Condition.\nOn January 30"
        ) == ("2.02",)

    def test_no_space_after_code_and_wrapped_heading(self):
        assert parse_item_codes(
            "Item 2.02Results of Operations\n    and Financial Condition.\nOn Jan"
        ) == ("2.02",)
        assert parse_item_codes(
            "Item\n                          5.02Departure\n   of Directors"
        ) == ("5.02",)

    def test_case_and_trailing_period(self):
        assert parse_item_codes("ITEM 2.02. RESULTS OF OPERATIONS") == ("2.02",)

    def test_plural_header_lists_each_code(self):
        assert parse_item_codes("Items 2.02 and 9.01. Results and Exhibits") == ("2.02", "9.01")
        assert parse_item_codes("Items 2.02, 7.01 and 9.01\nText") == ("2.02", "7.01", "9.01")

    def test_several_headings_in_order_without_duplicates(self):
        text = "Item 2.02 Results.\nbody\nItem 9.01 Financial Statements and Exhibits.\nItem 2.02 again"
        assert parse_item_codes(text) == ("2.02", "9.01")

    def test_mid_line_reference_is_not_a_heading(self):
        text = "Item 7.01 Regulation FD.\nThe information in this report, including Item 2.02, is furnished."
        assert parse_item_codes(text) == ("7.01",)

    def test_wrapped_reference_to_form_is_not_a_heading(self):
        text = "Item 7.01 Regulation FD.\nItem 2.02 of Form 8-K is furnished, not filed."
        assert parse_item_codes(text) == ("7.01",)

    def test_dotted_and_table_heading_shapes(self):
        assert parse_item_codes("Item. 2.02 Results of Operations") == ("2.02",)
        assert parse_item_codes("|  | Items 2.02 |\nText") == ("2.02",)
        assert parse_item_codes("Item: 2.02") == ("2.02",)

    def test_empty_or_missing_text(self):
        assert parse_item_codes("") == ()
        assert parse_item_codes(None) == ()

    def test_year_or_amount_after_item_word_is_not_a_code(self):
        assert parse_item_codes("Item 12 is 2.02 percent") == ()


class TestEarningsEvents:
    def test_selects_form_8k_with_item_202_only(self):
        recs = [
            _rec("Item 2.02 Results of Operations", acc="a1"),
            _rec("Item 5.02 Departure", acc="a2"),
            _rec("Item 2.02 Results", form="8-K/A", acc="a3"),
            _rec("Item 7.01 Regulation FD\nItem 2.02 Results", acc="a4", filed="2020-02-03"),
        ]
        got = earnings_events(recs)
        assert [e.accession_number for e in got] == ["a1", "a4"]
        assert got[0] == EarningsEvent(
            cik="0001550603",
            ticker="MLVF",
            accession_number="a1",
            filing_date=date(2020, 1, 31),
        )

    def test_duplicates_by_accession_collapse_and_order_is_date_then_accession(self):
        recs = [
            _rec("Item 2.02 R", acc="b2", filed="2020-02-05"),
            _rec("Item 2.02 R", acc="b1", filed="2020-02-05"),
            _rec("Item 2.02 R", acc="b1", filed="2020-02-05"),
            _rec("Item 2.02 R", acc="b0", filed="2020-02-01"),
        ]
        assert [e.accession_number for e in earnings_events(recs)] == ["b0", "b1", "b2"]

    def test_co_registrants_on_one_accession_each_keep_an_event(self):
        recs = [
            _rec("Item 2.02 R", acc="c1", cik="0000000001", ticker=None),
            _rec("Item 2.02 R", acc="c1", cik="0000000002", ticker="SUBS"),
            _rec("Item 2.02 R", acc="c1", cik="0000000002", ticker="SUBS"),
        ]
        got = earnings_events(recs)
        assert [(e.cik, e.ticker) for e in got] == [("0000000001", None), ("0000000002", "SUBS")]

    def test_unexpected_form_type_is_refused_and_amendments_are_skipped(self):
        with pytest.raises(ValueError, match="form_type"):
            earnings_events([_rec("Item 2.02 R", form=None)])
        with pytest.raises(ValueError, match="form_type"):
            earnings_events([_rec("Item 2.02 R", form="8-k ")])
        assert earnings_events([_rec("Item 2.02 R", form="8-K/A")]) == []

    def test_missing_identity_or_bad_date_is_refused(self):
        with pytest.raises(ValueError, match="accession_number"):
            earnings_events([_rec("Item 2.02 R", acc="")])
        with pytest.raises(ValueError, match="filing_date"):
            earnings_events([_rec("Item 2.02 R", filed="2020-13-45")])
        with pytest.raises(ValueError, match="cik"):
            earnings_events([_rec("Item 2.02 R", cik=None)])

    def test_ticker_is_not_required(self):
        got = earnings_events([_rec("Item 2.02 R", ticker=None)])
        assert got[0].ticker is None

    def test_rows_that_are_not_item_202_are_not_validated(self):
        assert earnings_events([_rec("Item 5.02 X", acc=""), _rec(None, filed="bad")]) == []


class TestRecordsFromPageBytes:
    def test_gzip_page(self):
        body = gzip.compress(
            json.dumps({"status": "OK", "results": [_rec("Item 2.02 R")]}).encode()
        )
        assert len(records_from_page_bytes(body)) == 1

    def test_plain_json_page_and_empty_results(self):
        assert records_from_page_bytes(json.dumps({"results": None}).encode()) == []
        assert records_from_page_bytes(json.dumps({"status": "OK"}).encode()) == []

    def test_results_must_be_a_list(self):
        with pytest.raises(ValueError, match="list"):
            records_from_page_bytes(json.dumps({"results": {"a": 1}}).encode())

    def test_non_object_page_is_refused(self):
        with pytest.raises(ValueError, match="page"):
            records_from_page_bytes(b"[1, 2]")


class TestWindowSessions:
    SESSIONS = [
        date(2020, 1, 30),
        date(2020, 1, 31),
        date(2020, 2, 3),
        date(2020, 2, 4),
        date(2020, 2, 5),
        date(2020, 2, 6),
    ]

    def test_window_starts_at_first_session_after_the_filing_date(self):
        assert window_sessions(date(2020, 1, 31), self.SESSIONS, length=3) == (
            date(2020, 2, 3),
            date(2020, 2, 4),
            date(2020, 2, 5),
        )

    def test_weekend_filing_starts_on_next_session(self):
        assert window_sessions(date(2020, 2, 1), self.SESSIONS, length=2)[0] == date(2020, 2, 3)

    def test_filing_before_the_first_session_starts_at_the_first_session(self):
        assert window_sessions(date(2020, 1, 1), self.SESSIONS, length=1) == (date(2020, 1, 30),)

    def test_calendar_that_ends_inside_the_window_is_refused(self):
        with pytest.raises(ValueError, match="calendar"):
            window_sessions(date(2020, 2, 5), self.SESSIONS, length=3)

    def test_length_must_be_positive_and_is_not_defaulted(self):
        with pytest.raises(ValueError, match="length"):
            window_sessions(date(2020, 1, 31), self.SESSIONS, length=0)
        with pytest.raises(TypeError):
            window_sessions(date(2020, 1, 31), self.SESSIONS)  # type: ignore[call-arg]

    def test_unsorted_or_duplicate_calendar_is_refused(self):
        with pytest.raises(ValueError, match="sorted"):
            window_sessions(date(2020, 1, 31), [date(2020, 2, 3), date(2020, 2, 3)], length=1)
