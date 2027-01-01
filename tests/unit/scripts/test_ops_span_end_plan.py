"""The ends planner's files: with renames held back, ends.csv carries none of them (todo 857)."""

import csv
from datetime import date

from scripts.ops.bars import ops_span_end_plan as planner
from src.intelligence.bars.span_end_plan import SpanEndRecord, SpanEndResult

PLAN = SpanEndResult(
    (
        SpanEndRecord("BURU", "BURU", date(2026, 12, 11), "delisted", ""),
        SpanEndRecord("VBND", "VBND", date(2026, 12, 31), "renamed", "AUSB"),
    ),
    {},
)


def names(path):
    return [row["symbol"] for row in csv.DictReader(path.open())]


def test_renames_are_applied_with_the_ends_by_default(tmp_path):
    planner.write_plan(PLAN, tmp_path / "p")
    assert names(tmp_path / "p" / "ends.csv") == ["BURU", "VBND"]
    assert not (tmp_path / "p" / "renames.csv").exists()


def test_proposed_renames_are_left_out_of_the_ends(tmp_path):
    digest = planner.write_plan(PLAN, tmp_path / "p", propose_renames=True)
    assert names(tmp_path / "p" / "ends.csv") == ["BURU"]
    assert names(tmp_path / "p" / "renames.csv") == ["VBND"]
    assert len(digest) == 64
