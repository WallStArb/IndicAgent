"""The restatement probe counts key-set and value differences between two captures."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from scripts.research.short_interest_restatement_probe import compare, load_capture, main


def _write(directory: Path, ticker: str, rows: list[tuple[str, int, int, float]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    body = {
        "status": "OK",
        "results": [
            {
                "settlement_date": d,
                "ticker": ticker,
                "short_interest": si,
                "avg_daily_volume": adv,
                "days_to_cover": dtc,
            }
            for d, si, adv, dtc in rows
        ],
    }
    with gzip.open(directory / f"{ticker}%40active__p0001.json.gz", "wt") as handle:
        json.dump(body, handle)


def _captures(tmp_path: Path) -> tuple[Path, Path]:
    early, late = tmp_path / "early", tmp_path / "late"
    _write(early, "AAA", [("2026-01-15", 100, 10, 10.0), ("2026-01-30", 200, 10, 20.0)])
    _write(early, "BBB", [("2026-01-15", 50, 5, 10.0)])
    _write(
        late,
        "AAA",
        [("2026-01-15", 100, 10, 10.0), ("2026-01-30", 220, 10, 22.0), ("2026-02-13", 5, 5, 1.0)],
    )
    _write(late, "CCC", [("2026-01-15", 7, 7, 1.0)])
    return early, late


def test_compare_counts_keys_and_differences(tmp_path: Path) -> None:
    early_dir, late_dir = _captures(tmp_path)
    early, early_counts = load_capture(early_dir)
    late, _ = load_capture(late_dir)
    assert early_counts["files"] == 2 and early_counts["records"] == 3
    result = compare(early, late)
    assert result["shared_keys"] == 2
    assert result["only_early"] == 1  # BBB
    assert result["only_late"] == 2  # CCC (inside the span) and AAA 2026-02-13 (new)
    assert result["only_early_of_absent_tickers"] == 1
    assert result["only_late_inside_of_new_tickers"] == 1
    assert result["only_late_after_early_end"] == 1
    assert result["only_late_inside"] == 1
    assert result["shared_keys_changed"] == 1
    assert result["changed_by_field"] == {
        "short_interest": 1,
        "avg_daily_volume": 0,
        "days_to_cover": 1,
    }
    assert result["relative_difference"]["short_interest"]["max"] == 0.1
    assert result["changed_by_settlement_year"] == {2026: 2}


def test_identical_captures_report_no_change(tmp_path: Path) -> None:
    early_dir, _ = _captures(tmp_path)
    records, _ = load_capture(early_dir)
    result = compare(records, dict(records))
    assert result["shared_keys_changed"] == 0
    assert result["only_early"] == result["only_late"] == 0
    assert result["relative_difference"]["short_interest"]["max"] is None


def test_main_rejects_a_missing_directory(tmp_path: Path) -> None:
    assert main([str(tmp_path / "none"), str(tmp_path)]) == 2
