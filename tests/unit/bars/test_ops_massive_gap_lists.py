import json
from datetime import UTC, date, datetime

import pytest

from scripts.ops.bars import ops_massive_identity_check as identity
from scripts.ops.bars import ops_massive_load as loader
from scripts.ops.bars import ops_massive_split_gap as split_gap

D = date.fromisoformat


def test_listing_mismatch_uses_the_most_specific_comparable_identifier():
    ids = {"share_class_figi": {"S1"}, "cik_ticker": {"0000000020:AAA"}}
    assert identity.listing_mismatch(ids, {"share_class_figi": "S1", "cik": "0000000099"}) is None
    assert identity.listing_mismatch(ids, {"share_class_figi": "S2"}) == "share_class_figi"
    assert identity.listing_mismatch(ids, {"cik": "20"}) is None
    assert identity.listing_mismatch(ids, {"cik": "21"}) == "cik_ticker"
    assert identity.listing_mismatch(ids, {}) is None


def test_reappeared_needs_both_the_gap_and_the_jump():
    gap = [None] * identity.GAP_SESSIONS
    assert identity.reappeared([10.0, *gap, 40.0])
    assert not identity.reappeared([10.0, *gap, 11.0])  # came back at its own price
    assert not identity.reappeared([10.0, None, 40.0])  # a move, not a gap
    assert not identity.reappeared([None, *gap, 40.0])  # a new name has no price before


def test_doubtful_names_the_symbol_of_the_flagged_span():
    days = [{"AAA": 10.0, "BBB": 5.0}]
    found = identity.doubtful(
        [("AAA~1", "AAA"), ("BBB", "BBB")],
        {"AAA~1": {"composite_figi": {"F1"}}},
        {"AAA": {"composite_figi": "F2"}},
        days,
    )
    assert found == {"AAA~1": "AAA: listing differs on composite_figi"}


def test_split_gap_matches_on_factor_near_the_execution_date():
    split = {"ticker": "AAA", "execution_date": "2026-11-20", "split_from": 1, "split_to": 8}
    spans = [("AAA~1", "AAA", D("2020-01-01"), None)]

    def gap(recorded, **changes):
        return split_gap.unrecorded([split | changes], spans, recorded, {"AAA~1"}, D("2026-12-23"))

    assert gap({})[0][0]["factor"] == 8 and gap({})[0][0]["active"] is True
    assert gap({"AAA~1": [(D("2026-11-13"), 8.0)]}) == ([], [])  # dated for the seam
    assert len(gap({"AAA~1": [(D("2026-11-13"), 2.0)]})[0]) == 1
    assert len(gap({"AAA~1": [(D("2024-11-13"), 8.0)]})[0]) == 1
    assert gap({}, ticker="ZZZ")[1] and not gap({}, ticker="ZZZ")[0]
    assert gap({}, execution_date="2027-01-04") == ([], [])


def test_the_gap_file_says_what_it_covers_and_when_it_was_made(tmp_path):
    path = tmp_path / "gap.csv"
    made = datetime(2026, 12, 24, 12, tzinfo=UTC)
    split_gap.write_gap(path, [], since=D("2026-11-16"), generated_at=made, unmapped=74)
    first, header = path.read_text().splitlines()
    assert first.startswith("# ") and json.loads(first[2:]) == {
        "since": "2026-11-16",
        "generated_at": "2026-12-24T12:00:00+00:00",
        "unmapped": 74,
        "rows": 0,
    }
    assert header == ",".join(split_gap.FIELDS)


def test_a_gap_file_cut_short_raises(tmp_path):
    path = tmp_path / "gap.csv"
    rows = [dict.fromkeys(split_gap.FIELDS, "x") for _ in range(2)]
    made = datetime(2026, 12, 24, 12, tzinfo=UTC)
    split_gap.write_gap(path, rows, since=D("2026-11-16"), generated_at=made, unmapped=0)
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:-1]))
    with pytest.raises(ValueError, match="holds 1 rows"):
        split_gap.read_gap(path)


def test_read_exclude_file_accepts_an_empty_list(tmp_path):
    path = tmp_path / "x.txt"
    path.write_text("# none\n")
    assert loader.read_exclude_file(path) == set()
    path.write_text("A  # why\nB~1\n")
    assert loader.read_exclude_file(path) == {"A", "B~1"}
