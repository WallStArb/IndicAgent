"""tools/check_data_dictionary.py: kernel outputs against UCR feature rows, baseline only shrinks."""

import json
from pathlib import Path

import pytest

from tools import check_data_dictionary as cdd

LONG = "x" * cdd.MIN_DESCRIPTION_CHARS


def test_underscore_outputs_need_no_row():
    assert cdd.find_gaps({"_mask", "_is_none"}, {}) == []


def test_a_public_output_without_a_row_is_a_missing_row():
    assert cdd.find_gaps({"rsi", "_x"}, {}) == [cdd.Gap(cdd.MISSING_ROW, "rsi")]


def test_a_thin_description_on_a_live_output_is_a_gap_and_the_floor_is_inclusive():
    rows = {"a": "x" * (cdd.MIN_DESCRIPTION_CHARS - 1), "b": LONG, "c": "  "}
    assert cdd.find_gaps({"a", "b", "c"}, rows) == [
        cdd.Gap(cdd.THIN_DESCRIPTION, "a"),
        cdd.Gap(cdd.THIN_DESCRIPTION, "c"),
    ]


def test_a_row_without_a_live_output_is_never_a_gap():
    assert cdd.find_gaps(set(), {"old_feature": "short"}) == []


def test_an_underscore_output_with_a_thin_row_still_counts_when_the_row_exists():
    assert cdd.find_gaps({"_x"}, {"_x": "short"}) == [cdd.Gap(cdd.THIN_DESCRIPTION, "_x")]


def test_new_gaps_are_those_outside_the_baseline():
    gaps = [cdd.Gap(cdd.MISSING_ROW, "a"), cdd.Gap(cdd.THIN_DESCRIPTION, "b")]
    baseline = {cdd.MISSING_ROW: {"a"}, cdd.THIN_DESCRIPTION: set()}
    assert cdd.new_gaps(gaps, baseline) == [cdd.Gap(cdd.THIN_DESCRIPTION, "b")]
    # the same name under the other kind is a different gap
    assert cdd.new_gaps([cdd.Gap(cdd.THIN_DESCRIPTION, "a")], baseline) != []


def test_the_baseline_shrinks_and_never_grows():
    baseline = {cdd.MISSING_ROW: {"a", "b"}, cdd.THIN_DESCRIPTION: {"c"}}
    gaps = [cdd.Gap(cdd.MISSING_ROW, "a")]
    assert cdd.resolved(gaps, baseline) == {cdd.MISSING_ROW: ["b"], cdd.THIN_DESCRIPTION: ["c"]}
    assert cdd.shrunk_baseline(gaps, baseline) == {cdd.MISSING_ROW: ["a"], cdd.THIN_DESCRIPTION: []}
    with pytest.raises(ValueError, match="only shrinks"):
        cdd.shrunk_baseline([*gaps, cdd.Gap(cdd.MISSING_ROW, "new")], baseline)


def test_initial_baseline_lists_every_gap_by_kind():
    gaps = [
        cdd.Gap(cdd.MISSING_ROW, "b"),
        cdd.Gap(cdd.MISSING_ROW, "a"),
        cdd.Gap(cdd.THIN_DESCRIPTION, "c"),
    ]
    assert cdd.initial_baseline(gaps) == {cdd.MISSING_ROW: ["a", "b"], cdd.THIN_DESCRIPTION: ["c"]}


def test_load_baseline_rejects_an_unknown_kind(tmp_path: Path):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"surprise": ["x"]}))
    with pytest.raises(ValueError, match="unknown gap kinds"):
        cdd.load_baseline(path)
    assert cdd.load_baseline(tmp_path / "missing.json") == {k: set() for k in cdd.GAP_KINDS}


def test_the_committed_baseline_parses_and_holds_only_the_known_kinds():
    baseline = cdd.load_baseline()
    assert set(baseline) == set(cdd.GAP_KINDS)


def test_offline_run_validates_the_baseline_only(capsys):
    assert cdd.main([]) == 0
    assert "baseline valid" in capsys.readouterr().out
    assert cdd.main(["--report"]) == 2


def test_init_baseline_refuses_an_existing_file(tmp_path: Path):
    path = tmp_path / "b.json"
    path.write_text("{}")
    assert cdd.main(["--live", "--init-baseline", "--baseline", str(path)]) == 2


def test_the_tool_writes_no_database_row():
    source = Path(cdd.__file__).read_text()
    for forbidden in ("INSERT ", "UPDATE ", "DELETE ", "COPY "):
        assert forbidden not in source.replace("--update-baseline", "")
    assert "default_transaction_read_only=on" in source
