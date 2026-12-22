"""Per-quarter counts of 8-K records and item 2.02 events from held pages."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from scripts.research.earnings_event_files_by_quarter import by_quarter, main, quarter_of


def _record(accession: str, cik: str, filing_date: str, items: str) -> dict:
    return {
        "form_type": "8-K",
        "accession_number": accession,
        "cik": cik,
        "ticker": "T",
        "filing_date": filing_date,
        "items_text": items,
    }


def test_quarter_of() -> None:
    assert quarter_of("2020-03-31") == "2020Q1"
    assert quarter_of("2020-04-01") == "2020Q2"


def test_by_quarter_counts(tmp_path: Path) -> None:
    page = {
        "status": "OK",
        "results": [
            _record(
                "a1", "1", "2020-02-03", "Item 2.02 Results of Operations and Financial Condition"
            ),
            _record("a2", "2", "2020-02-04", "Item 5.02 Departure of Directors"),
            _record(
                "a3", "1", "2020-05-06", "Item 2.02 Results of Operations and Financial Condition"
            ),
        ],
    }
    with gzip.open(tmp_path / "2020-02__p0001.json.gz", "wt") as handle:
        json.dump(page, handle)
    with gzip.open(tmp_path / "2020-02__p0002.json.gz", "wt") as handle:
        json.dump(page, handle)  # the same page again: events collapse, 8-K records do not
    result = by_quarter(tmp_path)
    assert result["2020Q1"]["events_202"] == 1
    assert result["2020Q1"]["records_8k"] == 4
    assert result["2020Q1"]["ciks_with_event"] == 1
    assert result["2020Q2"] == {"records_8k": 2, "events_202": 1, "ciks_with_event": 1}


def test_event_files_main_rejects_a_missing_directory(tmp_path: Path) -> None:
    assert main([str(tmp_path / "none")]) == 2
