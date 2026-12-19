"""tools/check_data_dictionary.py: kernel outputs against UCR feature rows, baseline only shrinks."""

import json
from pathlib import Path

import pytest

from tools import check_data_dictionary as cdd

LONG = "x" * cdd.MIN_DESCRIPTION_CHARS


@pytest.fixture(autouse=True)
def _no_allow_list(monkeypatch):
    """Tests use their own output names; the real allow-list is exercised in its own tests."""
    monkeypatch.setattr(cdd, "LABEL_OUTPUTS_WITHOUT_ROW", frozenset())


def test_underscore_outputs_need_no_row():
    assert cdd.find_gaps({"_mask", "_is_none"}, {}) == []


def test_a_public_output_without_a_row_is_a_missing_row():
    assert cdd.find_gaps({"rsi", "_x"}, {}) == [cdd.Gap(cdd.MISSING_ROW, "rsi")]


def test_a_thin_description_on_a_live_output_is_a_gap_and_the_floor_is_inclusive():
    rows = {
        "a": ("x" * (cdd.MIN_DESCRIPTION_CHARS - 1), "active"),
        "b": (LONG, "active"),
        "c": ("  ", "active"),
    }
    assert cdd.find_gaps({"a", "b", "c"}, rows) == [
        cdd.Gap(cdd.THIN_DESCRIPTION, "a"),
        cdd.Gap(cdd.THIN_DESCRIPTION, "c"),
    ]


def test_a_row_without_a_live_output_is_never_a_gap():
    assert cdd.find_gaps(set(), {"old_feature": ("short", "deprecated")}) == []


def test_an_underscore_output_with_a_thin_row_still_counts_when_the_row_exists():
    assert cdd.find_gaps({"_x"}, {"_x": ("short", "active")}) == [
        cdd.Gap(cdd.THIN_DESCRIPTION, "_x")
    ]


def test_new_gaps_are_those_outside_the_baseline():
    gaps = [cdd.Gap(cdd.MISSING_ROW, "a"), cdd.Gap(cdd.THIN_DESCRIPTION, "b")]
    baseline = {cdd.MISSING_ROW: {"a"}, cdd.THIN_DESCRIPTION: set()}
    assert cdd.new_gaps(gaps, baseline) == [cdd.Gap(cdd.THIN_DESCRIPTION, "b")]
    # the same name under the other kind is a different gap
    assert cdd.new_gaps([cdd.Gap(cdd.THIN_DESCRIPTION, "a")], baseline) != []


def test_the_baseline_shrinks_and_never_grows():
    baseline = {cdd.MISSING_ROW: {"a", "b"}, cdd.THIN_DESCRIPTION: {"c"}}
    gaps = [cdd.Gap(cdd.MISSING_ROW, "a")]
    assert cdd.resolved(gaps, baseline) == {
        cdd.MISSING_ROW: ["b"],
        cdd.THIN_DESCRIPTION: ["c"],
        cdd.DEPRECATED_BUT_LIVE: [],
    }
    assert cdd.shrunk_baseline(gaps, baseline) == {
        cdd.MISSING_ROW: ["a"],
        cdd.THIN_DESCRIPTION: [],
        cdd.DEPRECATED_BUT_LIVE: [],
    }
    with pytest.raises(ValueError, match="only shrinks"):
        cdd.shrunk_baseline([*gaps, cdd.Gap(cdd.MISSING_ROW, "new")], baseline)


def test_initial_baseline_lists_every_gap_by_kind():
    gaps = [
        cdd.Gap(cdd.MISSING_ROW, "b"),
        cdd.Gap(cdd.MISSING_ROW, "a"),
        cdd.Gap(cdd.THIN_DESCRIPTION, "c"),
    ]
    assert cdd.initial_baseline(gaps) == {
        cdd.MISSING_ROW: ["a", "b"],
        cdd.THIN_DESCRIPTION: ["c"],
        cdd.DEPRECATED_BUT_LIVE: [],
    }


def test_load_baseline_rejects_an_unknown_kind(tmp_path: Path):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"surprise": ["x"]}))
    with pytest.raises(ValueError, match="unknown gap kinds"):
        cdd.load_baseline(path)
    with pytest.raises(ValueError, match="missing"):
        cdd.load_baseline(tmp_path / "missing.json")
    assert cdd.load_baseline(tmp_path / "missing.json", allow_missing=True) == {
        k: set() for k in cdd.GAP_KINDS
    }


@pytest.mark.parametrize("content", ["[]", '{"missing_row": "rsi"}', '{"missing_row": [1]}'])
def test_load_baseline_type_checks_the_contents(tmp_path: Path, content: str):
    path = tmp_path / "b.json"
    path.write_text(content)
    with pytest.raises(ValueError):
        cdd.load_baseline(path)


def test_a_deprecated_row_whose_output_is_live_is_a_gap():
    rows = {"old": (LONG, "deprecated"), "new": (LONG, "active")}
    assert cdd.find_gaps({"old", "new"}, rows) == [cdd.Gap(cdd.DEPRECATED_BUT_LIVE, "old")]


def test_the_committed_baseline_parses_and_holds_only_the_known_kinds():
    baseline = cdd.load_baseline()
    assert set(baseline) == set(cdd.GAP_KINDS)


def test_offline_run_validates_the_baseline_only(capsys):
    assert cdd.main([]) == 0
    assert "baseline valid" in capsys.readouterr().out
    assert cdd.main(["--report"]) == cdd.EXIT_REFUSED


def test_init_baseline_refuses_an_existing_file(tmp_path: Path):
    path = tmp_path / "b.json"
    path.write_text("{}")
    assert cdd.main(["--live", "--init-baseline", "--baseline", str(path)]) == cdd.EXIT_REFUSED


def test_a_missing_baseline_fails_offline_too(tmp_path: Path):
    assert cdd.main(["--baseline", str(tmp_path / "none.json")]) == cdd.EXIT_REFUSED


def _live(monkeypatch, outputs, rows):
    monkeypatch.setattr(cdd, "load_live", lambda: (outputs, rows))


def _baseline(tmp_path: Path, **kinds) -> Path:
    path = tmp_path / "b.json"
    path.write_text(json.dumps(kinds))
    return path


def test_a_gap_outside_the_baseline_exits_1(tmp_path: Path, monkeypatch):
    _live(monkeypatch, {"rsi"}, {"other": (LONG, "active")})
    assert cdd.main(["--live", "--baseline", str(_baseline(tmp_path))]) == cdd.EXIT_GAP


def test_a_resolved_baseline_entry_fails_the_check_until_the_baseline_is_updated(
    tmp_path: Path, monkeypatch, capsys
):
    _live(monkeypatch, {"rsi"}, {"rsi": (LONG, "active")})
    path = _baseline(tmp_path, missing_row=["rsi"])
    assert cdd.main(["--live", "--baseline", str(path)]) == cdd.EXIT_GAP
    assert "run --update-baseline" in capsys.readouterr().err
    assert cdd.main(["--live", "--update-baseline", "--baseline", str(path)]) == 0
    assert cdd.main(["--live", "--baseline", str(path)]) == 0


def test_update_baseline_refuses_to_grow_it(tmp_path: Path, monkeypatch):
    _live(monkeypatch, {"rsi", "macd"}, {"x": (LONG, "active")})
    path = _baseline(tmp_path, missing_row=["rsi"])
    assert cdd.main(["--live", "--update-baseline", "--baseline", str(path)]) == cdd.EXIT_REFUSED
    assert json.loads(path.read_text()) == {"missing_row": ["rsi"]}


@pytest.mark.parametrize(("outputs", "rows"), [(set(), {"a": (LONG, "active")}), ({"a"}, {})])
def test_an_empty_live_read_is_refused_and_never_written_as_a_baseline(
    tmp_path: Path, monkeypatch, outputs, rows
):
    _live(monkeypatch, outputs, rows)
    path = _baseline(tmp_path)
    assert cdd.main(["--live", "--update-baseline", "--baseline", str(path)]) == cdd.EXIT_REFUSED
    assert cdd.main(["--live", "--baseline", str(path)]) == cdd.EXIT_REFUSED


def test_an_environment_failure_exits_3(tmp_path: Path, monkeypatch):
    def boom():
        raise OSError("no database")

    monkeypatch.setattr(cdd, "load_live", boom)
    assert cdd.main(["--live", "--baseline", str(_baseline(tmp_path))]) == cdd.EXIT_ENVIRONMENT


def test_the_tool_writes_no_database_row():
    source = Path(cdd.__file__).read_text()
    for forbidden in ("INSERT ", "UPDATE ", "DELETE ", "COPY "):
        assert forbidden not in source.replace("--update-baseline", "")
    assert "default_transaction_read_only=on" in source


def test_label_outputs_are_not_missing_rows(monkeypatch):
    monkeypatch.setattr(
        cdd, "LABEL_OUTPUTS_WITHOUT_ROW", frozenset({"regime", "regime_volatility"})
    )
    assert cdd.find_gaps({"regime", "regime_volatility"}, {}) == []
    assert cdd.find_gaps({"rsi"}, {}) == [cdd.Gap(cdd.MISSING_ROW, "rsi")]


def test_the_allow_list_cannot_rot(monkeypatch):
    monkeypatch.setattr(
        cdd, "LABEL_OUTPUTS_WITHOUT_ROW", frozenset({"regime", "regime_volatility"})
    )
    assert cdd.stale_allowlist({"regime", "regime_volatility"}, {}) == []
    # an entry that gains a row, or loses its output, is stale
    assert cdd.stale_allowlist({"regime", "regime_volatility"}, {"regime": (LONG, "active")}) == [
        "regime"
    ]
    assert cdd.stale_allowlist({"regime_volatility"}, {}) == ["regime"]


def test_a_stale_allow_list_fails_the_live_check(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(cdd, "LABEL_OUTPUTS_WITHOUT_ROW", frozenset({"regime"}))
    _live(monkeypatch, {"regime"}, {"regime": (LONG, "active")})
    assert cdd.main(["--live", "--baseline", str(_baseline(tmp_path))]) == cdd.EXIT_GAP
