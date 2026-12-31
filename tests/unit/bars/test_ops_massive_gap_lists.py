import json
from datetime import UTC, date, datetime, timedelta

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
    days = {date(2026, 12, 1): {"AAA": 10.0, "BBB": 5.0}}
    found = identity.doubtful(
        [("AAA~1", "AAA"), ("BBB", "BBB")],
        {"AAA~1": {"composite_figi": {"F1"}}},
        {"AAA": {"composite_figi": "F2"}},
        days,
        {},
    )
    assert found == {"AAA~1": "AAA: listing differs on composite_figi"}


def _days(*closes):
    return {date(2026, 12, 1) + timedelta(days=i): day for i, day in enumerate(closes)}


def _doubt(listed, days=({"SYY": 80.0},), cleared=None):
    ids = {"SYY": {"share_class_figi": {"OLD"}}}
    cleared = cleared or identity.read_cleared(identity.CLEARED_PATH)
    return identity.doubtful([("SYY", "SYY")], ids, {"SYY": listed}, _days(*days), cleared)


_SYY = {"share_class_figi": "BBG025NYZ837", "composite_figi": "BBG025NYZ800", "cik": "0002134688"}


def test_a_cleared_name_is_cleared_for_the_reviewed_identifiers_only():
    assert _doubt(_SYY) == {}
    for field in _SYY:
        assert "SYY" in _doubt(_SYY | {field: "OTHER"})


def test_a_cleared_name_still_flags_a_return_at_another_price():
    gap = [{}] * identity.GAP_SESSIONS
    found = _doubt(_SYY, [{"SYY": 80.0}, *gap, {"SYY": 10.0}])
    assert found == {"SYY": "SYY: back after a gap at another price on 2026-12-07"}


def test_a_reviewed_return_is_cleared_and_a_later_one_flags_again():
    gap = [{}] * identity.GAP_SESSIONS
    reviewed = identity.read_cleared(identity.CLEARED_PATH)["SYY"]
    cleared = {"SYY": reviewed._replace(gap_through=date(2026, 12, 7))}
    once = [{"SYY": 80.0}, *gap, {"SYY": 10.0}]
    assert _doubt(_SYY, once, cleared) == {}
    again = [*once, *gap, {"SYY": 80.0}]
    assert _doubt(_SYY, again, cleared) == {
        "SYY": "SYY: back after a gap at another price on 2026-12-13"
    }


def test_wfrd_redomestication_is_cleared_against_its_irish_identifiers():
    listed = {
        "share_class_figi": "BBG026PZ49Z7",
        "composite_figi": "BBG026PZ49Y8",
        "cik": "0001603923",
    }
    found = identity.doubtful(
        [("WFRD", "WFRD")],
        {"WFRD": {"share_class_figi": {"BBG00R4SQJS4"}}},
        {"WFRD": listed},
        {date(2026, 12, 1): {"WFRD": 85.0}},
        identity.read_cleared(identity.CLEARED_PATH),
    )
    assert found == {}


def test_a_cleared_row_without_evidence_refuses(tmp_path):
    path = tmp_path / "c.csv"
    path.write_text("symbol,share_class_figi,composite_figi,cik,gap_through,evidence\nA,S,,,,\n")
    with pytest.raises(ValueError, match="evidence"):
        identity.read_cleared(path)


def test_split_gap_needs_the_factor_and_the_session_before_execution():
    split = {"ticker": "AAA", "execution_date": "2026-11-20", "split_from": 1, "split_to": 8}
    spans = [("AAA~1", "AAA", D("2020-01-01"), None)]

    def gap(recorded, *, splits=None, **changes):
        listed = splits or [split | changes]
        return split_gap.unrecorded(listed, spans, recorded, {"AAA~1"}, D("2026-12-23"))

    row = gap({})[0][0]
    assert (row["factor"], row["active"], row["status"]) == (8, True, split_gap.UNRECORDED)
    assert gap({"AAA~1": [(D("2026-11-19"), 8.0)]}) == ([], [])
    misdated = gap({"AAA~1": [(D("2026-11-13"), 8.0)]})[0][0]  # dated for the Alpaca seam (SNDK)
    assert (misdated["status"], misdated["recorded_date"]) == (split_gap.MISDATED, D("2026-11-13"))
    on_execution = gap({"AAA~1": [(D("2026-11-20"), 8.0)]})[0]
    assert on_execution[0]["status"] == split_gap.MISDATED
    for other in ((D("2026-11-19"), 2.0), (D("2024-11-19"), 8.0)):
        assert gap({"AAA~1": [other]})[0][0]["status"] == split_gap.UNRECORDED
    assert gap({}, ticker="ZZZ")[1] and not gap({}, ticker="ZZZ")[0]
    assert gap({}, execution_date="2027-01-04") == ([], [])


def test_a_recorded_split_answers_one_listed_split():
    def listed(day):
        return {"ticker": "AAA", "execution_date": day, "split_from": 1, "split_to": 8}

    spans = [("AAA", "AAA", D("2020-01-01"), None)]
    rows, _ = split_gap.unrecorded(
        [listed("2026-11-20"), listed("2026-11-20"), listed("2026-11-25")],
        spans,
        {"AAA": [(D("2026-11-19"), 8.0)]},
        set(),
        D("2026-12-23"),
    )
    assert [r["execution_date"] for r in rows] == [D("2026-11-25")]


def test_an_exact_date_takes_its_row_before_an_earlier_near_split():
    splits = [
        {"ticker": "AAA", "execution_date": day, "split_from": 1, "split_to": 8}
        for day in ("2026-11-19", "2026-11-20")
    ]
    rows, _ = split_gap.unrecorded(
        splits,
        [("AAA", "AAA", D("2020-01-01"), None)],
        {"AAA": [(D("2026-11-19"), 8.0)]},
        set(),
        D("2026-12-23"),
    )
    assert [(r["execution_date"], r["status"]) for r in rows] == [
        (D("2026-11-19"), split_gap.UNRECORDED)
    ]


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


def test_an_open_span_whose_ticker_is_not_listed_is_unlisted_and_never_flagged():
    spans = [("GONE~1", "GONE"), ("AAA", "AAA")]
    listing = {"AAA": {"cik": "1"}}
    ids = {"AAA": {"cik_ticker": {"1:AAA"}}}
    assert identity.unlisted(spans, listing, ids, {}) == {
        "GONE~1": "GONE: not in the active listing"
    }
    assert identity.doubtful(spans, {}, listing, {date(2026, 12, 1): {"AAA": 1.0}}, {}) == {}


def test_a_listed_name_with_nothing_to_compare_is_unresolved_not_the_same_security():
    # BN: the listing gives a CIK and we hold only FIGIs and an ISIN the listing does not carry
    spans = [("BN", "BN")]
    listing = {"BN": {"cik": "0002161815"}}
    ids = {"BN": {"isin": {"CA11271J1075"}, "share_class_figi": {"BBG001S5N8T1"}}}
    assert identity.unlisted(spans, listing, ids, {}) == {
        "BN": "BN: no identifier to compare with the listing"
    }
    assert identity.doubtful(spans, ids, listing, {}, {}) == {}  # loaded, not excluded
    reviewed = {"BN": identity.Cleared(("", "", "0002161815"), None)}
    assert identity.unlisted(spans, listing, ids, reviewed) == {}


def test_the_identity_result_round_trips_and_an_old_one_is_refused(tmp_path):
    now = datetime(2026, 12, 28, 12, tzinfo=UTC)
    check = identity.IdentityCheck(
        now, {"BAD": "doubt"}, {"BAD": "gone", "GONE": "gone"}, date(2026, 12, 27)
    )
    path = tmp_path / "check.json"
    identity.write_check(path, check)
    assert identity.read_check(path, now) == check
    assert check.unresolved == {"BAD": "doubt", "GONE": "gone"}  # the doubt is the reason kept
    with pytest.raises(ValueError, match="run the identity check again"):
        identity.read_check(path, now + timedelta(days=1))


def _listed(day):
    return {"ticker": "AAA", "execution_date": day, "split_from": 1, "split_to": 8}


def _statuses(days, rows):
    found, _ = split_gap.unrecorded(
        [_listed(day) for day in days],
        [("AAA", "AAA", D("2020-01-01"), None)],
        {"AAA": [(D(day), 8.0) for day in rows]},
        set(),
        D("2026-12-23"),
    )
    return [(r["status"], r["recorded_date"]) for r in found]


@pytest.mark.parametrize(
    ("days", "rows", "expected"),
    [
        # the properly dated row added beside the seam-dated one (SNDK)
        (["2026-11-20"], ["2026-11-13", "2026-11-19"], [(split_gap.DUPLICATE, "2026-11-13")]),
        (["2026-11-20"], ["2026-11-19", "2026-11-19"], [(split_gap.DUPLICATE, "2026-11-19")]),
        (
            ["2026-11-20"],
            ["2026-11-13", "2026-11-18"],
            [(split_gap.MISDATED, "2026-11-18"), (split_gap.DUPLICATE, "2026-11-13")],
        ),
        (["2026-11-20", "2026-11-25"], ["2026-11-19", "2026-11-24"], []),
    ],
)
def test_a_row_left_over_after_every_listed_split_has_one_is_a_duplicate(days, rows, expected):
    assert _statuses(days, rows) == [(status, D(day)) for status, day in expected]


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql):
        return iter(self.rows)


def test_only_rows_that_divide_massive_are_market_split_rows():
    day = D("2026-11-19")
    conn = _Rows(
        [
            ("AAA", day, 8.0, "calendar_market", True),
            ("AAA", day, 8.0, "calendar_audit", True),  # a route correction
            ("BBB", day, 2.0, "calendar_audit", True),
            ("CCC", day, 3.0, "massive_reference", False),
        ]
    )
    assert split_gap.market_split_rows(conn) == {"AAA": [(day, 8.0)], "CCC": [(day, 3.0)]}


def test_one_split_listed_in_two_terms_is_one_split():
    day = "2026-11-20"
    terms = [_listed(day) | {"split_from": a, "split_to": b} for a, b in ((20, 21), (1, 1.05))]
    rows, _ = split_gap.unrecorded(
        terms,
        [("AAA", "AAA", D("2020-01-01"), None)],
        {"AAA": [(D("2026-11-19"), 1.05)]},
        set(),
        D("2026-12-23"),
    )
    assert rows == []


def test_two_rows_of_one_factor_close_together_are_a_duplicate_without_any_list():
    day = D("2019-03-01")
    near, far = day + timedelta(days=10), day + timedelta(days=11)
    assert split_gap.duplicate_rows({"A": [(near, 2.0), (day, 2.0)]}).keys() == {"A"}
    assert split_gap.duplicate_rows({"A": [(day, 2.0), (day, 3.0), (day, 2.0)]}).keys() == {"A"}
    assert not split_gap.duplicate_rows({"A": [(day, 2.0), (far, 2.0), (near, 3.0)]})


def test_a_split_on_a_rename_day_stays_with_the_name_and_a_dead_name_takes_none():
    day = D("2026-12-22")
    split = {"execution_date": "2026-12-22", "split_from": 30, "split_to": 1}
    listed = [split | {"ticker": "OLD"}, split | {"ticker": "NEW"}]  # under both, still one split
    renamed = [("AAA~1", "OLD", D("2020-01-01"), day), ("AAA~1", "NEW", day, None)]
    for splits in (listed, listed[:1], listed[1:]):
        rows, unmapped = split_gap.unrecorded(splits, renamed, {}, set(), day)
        assert [r["symbol"] for r in rows] == ["AAA~1"] and not unmapped
    rows, unmapped = split_gap.unrecorded(listed[:1], renamed[:1], {}, set(), day)
    assert not rows and unmapped == listed[:1]
