"""Unit tests for split_feed_auditor and massive_splits (todo 649). CI-clean: no DB, no network."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[3]))

from services.split_feed_auditor import (
    _CANDIDATE_COLUMNS,
    AuditError,
    candidate_rows,
    check_capture_age,
    judge_splits,
    write_candidates,
)
from src.intelligence.bars.corporate_actions import SplitRatioRule
from src.intelligence.bars.massive_splits import (
    CaptureError,
    MappedSplit,
    VendorSplitRecord,
    load_split_capture,
    map_splits,
)

D = date.fromisoformat
TODAY = D("2026-12-24")
RULE = SplitRatioRule(max_numerator=1000, max_denominator=4, rel_tol=0.002)


def _split(symbol="AAA", ex="2026-12-23", old=1, new=8, kind="forward_split") -> MappedSplit:
    return MappedSplit(symbol, VendorSplitRecord(symbol, D(ex), old, new, kind))


def _judge(splits, active=("AAA",), recorded=None, spin_offs=(), unmapped=(), members=(), names=()):
    instruments = {s.symbol: False for s in splits} | {n: False for n in names}
    instruments |= {n: True for n in active}
    return judge_splits(
        splits,
        list(unmapped),
        instruments,
        set(members),
        recorded or {},
        TODAY,
        rule=RULE,
        spin_offs=set(spin_offs),
        window_start=D("2026-11-16"),
        record_lookback_days=7,
        row_grace_days=2,
        rel_tol=0.02,
        archive_end=D("2026-11-13"),
    )


def test_an_active_gap_is_pending_then_overdue_and_only_overdue_fails():
    fresh, old = _split(), _split(ex="2026-11-20")  # older than any lookback, still listed
    judged = _judge([fresh, old])
    assert judged.pending == [fresh] and judged.overdue == [old] and judged.failed
    assert not _judge([fresh]).failed and _judge([fresh]).warns


def test_an_inactive_gap_is_held_and_does_not_fail_or_warn():
    judged = _judge([_split(ex="2026-11-20")], active=())
    assert len(judged.held) == 1 and not judged.failed and not judged.warns


def test_spin_off_ratios_are_never_split_gaps_and_stock_dividends_are():
    odd = _split(ex="2026-11-20", old=1000, new=1973)
    assert _judge([odd]).review == [odd] and not _judge([odd]).failed
    assert _judge([odd], spin_offs={("AAA", D("2026-11-21"))}).spin_off == [odd]
    stock = _split(ex="2026-11-20", old=100, new=105, kind="stock_dividend")
    assert _judge([stock]).overdue == [stock]


def test_a_row_dated_for_the_seam_counts_and_an_old_one_does_not():
    split = [_split(ex="2026-12-10")]
    assert _judge(split, recorded={"AAA": [(D("2026-11-13"), 8.0)]}).recorded == split
    assert _judge(split, recorded={"AAA": [(D("2024-11-13"), 8.0)]}).overdue == split
    assert _judge(split, recorded={"AAA": [(D("2026-11-13"), 2.0)]}).overdue == split


def test_one_row_satisfies_one_split():
    first, second = _split(ex="2026-11-18"), _split(ex="2026-12-10")
    row = [(D("2026-11-17"), 8.0)]
    judged = _judge([first, second], recorded={"AAA": row})
    assert judged.recorded == [first] and judged.overdue == [second]
    pair = row + [(D("2026-11-18"), 8.0)]  # the same split from a second source
    assert _judge([first, second], recorded={"AAA": pair}).overdue == [second]
    both = _judge([first, second], recorded={"AAA": row + [(D("2026-12-09"), 8.0)]})
    assert both.recorded == [first, second] and not both.failed
    assert _judge([first, first], recorded={"AAA": row}).overdue == []  # listed twice


def test_a_split_before_the_window_takes_its_own_row_first():
    before, after = _split(ex="2026-11-10"), _split(ex="2026-12-10")
    judged = _judge([before, after], recorded={"AAA": [(D("2026-11-09"), 8.0)]})
    assert judged.overdue == [after] and not judged.recorded


def test_an_unrecorded_member_is_named_and_warns_without_failing():
    split = _split(ex="2026-11-20")
    judged = _judge([split], active=(), members=("AAA",))
    assert judged.held_member == [split] and not judged.held
    assert not judged.warns and not judged.failed  # its own class and log line
    record = VendorSplitRecord("AAA", D("2026-12-10"), 1, 2, "forward_split")
    unspanned = _judge([], active=(), names=("AAA",), members=("AAA",), unmapped=[record])
    assert unspanned.unspanned_member == [record] and not unspanned.failed


def test_an_unmapped_ticker_of_an_active_name_fails():
    record = VendorSplitRecord("AAA", D("2026-12-10"), 1, 2, "forward_split")
    assert _judge([], unmapped=[record]).unspanned_active == [record]
    assert _judge([], unmapped=[record]).failed
    quiet = _judge([], active=(), names=("AAA~1",), unmapped=[record])
    assert quiet.unmapped_named == [record] and not quiet.failed
    assert _judge([], active=("AAA~1",), unmapped=[record]).failed  # the `~` name is AAA
    listed = _judge([], unmapped=[record], spin_offs={("AAA", D("2026-12-08"))})
    assert not listed.failed
    other = _judge([], active=("BBB",), unmapped=[record])
    assert other.unmapped == [record] and not other.unmapped_named and not other.failed


def test_a_reused_ticker_is_not_credited_to_a_dead_name():
    spans = [("OLD", "AAA", D("2010-01-01"), None), ("NEW", "AAA", D("2026-12-01"), None)]
    record = VendorSplitRecord("AAA", D("2026-12-10"), 1, 2, "forward_split")
    mapped, unmapped = map_splits([record], spans, {"OLD": D("2025-06-30")})
    assert [m.symbol for m in mapped] == ["NEW"] and not unmapped
    mapped, unmapped = map_splits([record], spans[:1], {"OLD": D("2025-06-30")})
    assert not mapped and unmapped == [record]


def _capture(root: Path, pages: list[dict], *, day="2026-12-24", corrupt=False) -> None:
    (root / "manifest").mkdir(parents=True, exist_ok=True)
    (root / "splits").mkdir(exist_ok=True)
    lines = []
    for number, body in enumerate(pages, start=1):
        data = json.dumps(body).encode()
        path = f"splits/{day}_p{number}.json.gz"
        (root / path).write_bytes(gzip.compress(data))
        lines.append(
            {
                "endpoint": "splits",
                "key": "all",
                "page": number,
                "status": 200,
                "path": path,
                "sha256": "0" * 64 if corrupt else hashlib.sha256(data).hexdigest(),
                "fetched_at": f"{day}T13:00:00+00:00",
            }
        )
    (root / "manifest" / f"{day}.jsonl").write_text("\n".join(map(json.dumps, lines)))


def _page(next_url=None):
    result = {
        "ticker": "AAA",
        "execution_date": "2026-12-10",
        "split_from": 1,
        "split_to": 2,
        "adjustment_type": "forward_split",
    }
    body = {"status": "OK", "results": [result]}
    return body | ({"next_url": next_url} if next_url else {})


def test_capture_reads_the_newest_complete_one(tmp_path):
    _capture(tmp_path, [_page()], day="2026-12-01")
    _capture(tmp_path, [_page("x"), _page()])
    capture = load_split_capture(tmp_path)
    assert capture.captured_on == TODAY and len(capture.splits) == 2


@pytest.mark.parametrize("pages,corrupt", [([_page("x")], False), ([_page()], True)])
def test_a_partial_or_altered_capture_raises_and_no_older_one_stands_in(tmp_path, pages, corrupt):
    _capture(tmp_path, [_page()], day="2026-12-01")
    _capture(tmp_path, pages, corrupt=corrupt)
    with pytest.raises(CaptureError):
        load_split_capture(tmp_path)


def test_no_capture_and_a_stale_one_raise(tmp_path):
    with pytest.raises(CaptureError):
        load_split_capture(tmp_path)
    check_capture_age(D("2026-12-21"), TODAY, 3)
    with pytest.raises(AuditError):
        check_capture_age(D("2026-12-20"), TODAY, 3)


def test_candidate_rows_are_in_the_calendar_market_format(tmp_path):
    split = _split(ex="2026-12-10", old=2, new=1, kind="reverse_split")
    rows = candidate_rows([split], {("AAA", D("2026-12-10")): D("2026-11-13")})
    path = tmp_path / "c.csv"
    write_candidates(path, rows)
    with path.open() as handle:
        (row,) = list(csv.DictReader(handle))
    assert tuple(row) == _CANDIDATE_COLUMNS
    assert row["factor"] == "0.5" and row["effective_date"] == "2026-11-13"
