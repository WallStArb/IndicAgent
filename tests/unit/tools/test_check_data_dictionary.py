"""tools/check_data_dictionary.py: kernel outputs against UCR feature rows, baseline only shrinks."""

import json
from pathlib import Path

import pytest

from tools import check_data_dictionary as cdd

LONG = "x" * cdd.MIN_DESCRIPTION_CHARS


REAL_ALLOW_LIST = cdd.LABEL_OUTPUTS_WITHOUT_ROW
REAL_SNAPSHOT_PATH = cdd.SNAPSHOT_PATH
REAL_PAGE = cdd.PAGE_PATH


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    """Tests use their own output names, allow-list and snapshot; the real ones have their own tests."""
    monkeypatch.setattr(cdd, "LABEL_OUTPUTS_WITHOUT_ROW", frozenset())
    monkeypatch.setattr(cdd, "SNAPSHOT_PATH", tmp_path / "no-snapshot.json")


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


def _snapshot_rows():
    return json.loads(REAL_SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_the_committed_page_is_rendered_from_the_committed_snapshot(monkeypatch):
    snap = _snapshot_rows()
    assert REAL_PAGE.read_text(encoding="utf-8") == cdd.render_page(snap)
    assert [f["name"] for f in snap["features"]] == sorted(f["name"] for f in snap["features"])
    assert snap["generated"]["ucr_feature_rows"] == len(snap["features"])


def test_every_public_kernel_output_is_in_the_committed_snapshot_with_a_definition(monkeypatch):
    """The CI gate for a NEW kernel output: it needs a UCR row, a description at the floor and a regenerated page."""
    monkeypatch.setattr(cdd, "LABEL_OUTPUTS_WITHOUT_ROW", REAL_ALLOW_LIST)
    from src.intelligence.features.contract.registry import default_registry

    outputs = {o for k in default_registry().kernels for o in k.outputs}
    gaps = cdd.snapshot_gaps(_snapshot_rows(), outputs)
    assert gaps == [], (
        "a public kernel output has no definition in docs/reference/data-dictionary.json: add its UCR row with a "
        "description, then run tools/check_data_dictionary.py --live --write-page: "
        + ", ".join(f"{g.kind}:{g.name}" for g in gaps)
    )
    assert (
        cdd.stale_allowlist(outputs, {f["name"]: ("", "") for f in _snapshot_rows()["features"]})
        == []
    )


def test_build_snapshot_sorts_rows_and_stamps_the_header():
    snap = cdd.build_snapshot(
        "2026-12-19",
        2,
        1,
        {"b": ("k", ("close",))},
        {"b": (LONG, "active", "volume"), "a": (LONG, "candidate", None)},
    )
    assert [f["name"] for f in snap["features"]] == ["a", "b"]
    assert snap["features"][1]["kernel"] == "k" and snap["features"][1]["inputs"] == ["close"]
    assert snap["generated"] == {
        "date": "2026-12-19",
        "registry_kernels": 2,
        "public_outputs": 1,
        "ucr_feature_rows": 2,
    }


def test_snapshot_differs_names_every_stale_row():
    snap = {
        "features": [
            {"name": "a", "description": LONG, "status": "active"},
            {"name": "b", "description": LONG, "status": "active"},
        ]
    }
    live = {"a": (LONG, "active"), "b": ("changed", "active"), "c": (LONG, "active")}
    assert cdd.snapshot_differs(snap, live) == ["b", "c"]
    assert cdd.snapshot_differs(snap, {"a": (LONG, "active")}) == ["b"]


def test_a_stale_snapshot_fails_the_live_check(tmp_path: Path, monkeypatch):
    snap = tmp_path / "snap.json"
    snap.write_text(
        json.dumps({"features": [{"name": "a", "description": LONG, "status": "active"}]})
    )
    monkeypatch.setattr(cdd, "SNAPSHOT_PATH", snap)
    _live(monkeypatch, {"a"}, {"a": ("a different live description here", "active")})
    assert cdd.main(["--live", "--baseline", str(_baseline(tmp_path))]) == cdd.EXIT_GAP
    _live(monkeypatch, {"a"}, {"a": (LONG, "active")})
    assert cdd.main(["--live", "--baseline", str(_baseline(tmp_path))]) == 0
