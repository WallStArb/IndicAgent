"""E17 fitted-book admission (plan 187-08 Task 3)."""

import pytest

from scripts.research.certify_fitted_books import book_cells, record_sessions
from src.intelligence.research import certificate as cert


def _holds(*cells):
    level = {"rejected": 50, "bound": 67, "holds": True}
    return {c: {"0.05": level, "0.01": {**level, "bound": 18, "rejected": 10}} for c in cells}


FP = {"x.py:f": "abc"}
RIDGE = {"window_sessions": 252, "refit_sessions": 21, "penalty": 1.0, "min_obs": 10_000}
GOOD = {
    "schema": cert.SCHEMA,
    "sessions": cert.REAL_SESSIONS,
    "code": FP,
    "ridge": RIDGE,
    "cells": _holds("ridge", "ridge_static", "kappa_0.2", "kappa_0.2_static"),
}


def test_required_cells():
    assert cert.required_cells("equal_weight", None) == ()
    assert cert.required_cells("ridge", None) == ("ridge", "ridge_static")
    assert cert.required_cells("equal_weight", 0.2) == ("kappa_0.2", "kappa_0.2_static")
    assert cert.required_cells("ridge", 0.5) == ("ridge_kappa",)  # nothing certifies it


def test_unfitted_books_and_synthetic_mode_are_always_open():
    assert cert.fitted_book_refusal("equal_weight", None, "real", None, FP) is None
    assert cert.fitted_book_refusal("ridge", 0.5, "synthetic", None, FP) is None


def test_a_certified_combination_is_admitted():
    assert cert.fitted_book_refusal("ridge", None, "real", GOOD, FP, RIDGE) is None
    assert cert.fitted_book_refusal("equal_weight", 0.2, "exploration", GOOD, FP) is None


@pytest.mark.parametrize(
    "certificate, kappa, word",
    [
        (None, None, "no E17 fitted-book certificate"),
        ({**GOOD, "schema": "old"}, None, "schema"),
        ({**GOOD, "sessions": 1500}, None, "1500 sessions"),
        ({**GOOD, "code": {"x.py:f": "changed"}}, None, "changed since the battery ran"),
        (GOOD, 0.5, "no certified battery cell kappa_0.5"),
        (
            {**GOOD, "cells": {**GOOD["cells"], "ridge_static": {"0.05": {"holds": False}}}},
            None,
            "ridge_static exceeds size at 0.05, 0.01",
        ),
    ],
)
def test_refusals(certificate, kappa, word):
    kind = "ridge" if kappa is None else "equal_weight"
    assert word in cert.fitted_book_refusal(kind, kappa, "real", certificate, FP, RIDGE)


def test_a_ridge_book_off_the_certified_configuration_is_refused():
    other = {**RIDGE, "window_sessions": 5}
    assert "not the certified" in cert.fitted_book_refusal("ridge", None, "real", GOOD, FP, other)


def test_fingerprint_hashes_named_code_only():
    src = "import os\n\n\ndef f():\n    return 1\n\n\ndef g():\n    return 2\n"
    edited_g = src.replace("return 2", "return 3")
    edited_f = src.replace("return 1", "return 4")
    entries = (("m.py", "f"),)
    orig = cert.CERTIFIED_CODE

    try:
        cert.CERTIFIED_CODE = entries
        a = cert.code_fingerprint(lambda p: src)
        assert cert.code_fingerprint(lambda p: edited_g) == a  # an unrelated edit
        assert cert.code_fingerprint(lambda p: edited_f) != a  # an edit to the certified code
    finally:
        cert.CERTIFIED_CODE = orig


def test_segments_include_decorators_and_constants():
    src = "import dataclasses\n\nCUT = 1e-3\n\n\n@dataclasses.dataclass(frozen=True)\nclass R:\n    k: float = 1.0\n"
    assert cert._segment(src, "CUT") == "CUT = 1e-3"
    assert cert._segment(src, "R").startswith("@dataclasses.dataclass(frozen=True)")
    with pytest.raises(LookupError):
        cert._segment(src, "missing")


def test_the_running_code_fingerprints():
    fp = cert.working_tree_fingerprint()
    assert set(fp) == {f"{p}:{n or '*'}" for p, n in cert.CERTIFIED_CODE}


def test_certificate_cells_come_from_book_arms():
    record = {
        "scenarios": [{"sessions": 4000}, {"sessions": 4000}],
        "report": [
            {"cell": "ridge", "arm": "mean1", "levels": {"0.05": {"rejected": 90, "bound": 67}}},
            {
                "cell": "ridge",
                "arm": "book_ridge_k1",
                "levels": {"0.05": {"rejected": 68, "bound": 67}},
            },
        ],
    }
    assert book_cells(record) == {"ridge": {"0.05": {"rejected": 68, "bound": 67, "holds": False}}}
    assert record_sessions(record) == 4000


def test_a_combiner_feature_needs_its_own_cell_at_its_own_value():
    assert cert.required_cells("equal_weight", None, ("min_members_2",)) == (
        "equal_weight_min_members_2",
    )
    refusal = cert.fitted_book_refusal(
        "equal_weight", None, "real", GOOD, FP, None, ("min_members_2",)
    )
    assert "no certified battery cell equal_weight_min_members_2" in refusal


# --- 442 plan task 4: a second certificate, keyed by combiner kind ---------------------------

import ast  # noqa: E402
import importlib  # noqa: E402
from pathlib import Path  # noqa: E402

from scripts.research import certify_fitted_books as writer  # noqa: E402
from src.intelligence.research import null_battery_combined_features as battery  # noqa: E402

MULTI_RIDGE = cert.ridge_multi_config(battery)
MULTI_GOOD = {
    "schema": cert.SCHEMA,
    "sessions": cert.REAL_SESSIONS,
    "code": FP,
    "ridge": MULTI_RIDGE,
    "cells": _holds(*battery.GATING_CELLS),
}


def test_a_ridge_multi_book_is_admitted_only_by_its_own_certificate():
    assert (
        cert.fitted_book_refusal("ridge_multi", None, "real", MULTI_GOOD, FP, MULTI_RIDGE) is None
    )
    # the 187-08 certificate has no ridge_multi cells, and its ridge config is another shape
    assert "no certified battery cell" in cert.fitted_book_refusal(
        "ridge_multi", None, "real", GOOD, FP, RIDGE
    )
    # the multi certificate does not admit the 187-08 ridge book (its cells are not there)
    assert "no certified battery cell ridge" in cert.fitted_book_refusal(
        "ridge", None, "real", MULTI_GOOD, FP, MULTI_RIDGE
    )
    assert cert.CERTIFICATE_PATHS["ridge"] == cert.CERTIFICATE_PATH
    assert cert.CERTIFICATE_PATHS["ridge_multi"] != cert.CERTIFICATE_PATH
    refusal = cert.fitted_book_refusal("ridge_multi", None, "real", None, FP, MULTI_RIDGE)
    assert cert.CERTIFICATE_PATHS["ridge_multi"] in refusal


def test_ridge_multi_config_binds_the_anchor_and_warmup_and_survives_a_json_round_trip():
    import json

    assert MULTI_RIDGE["refit_anchor"] == "2004-01-02"
    assert MULTI_RIDGE["warmup_sessions"] == 252
    assert MULTI_RIDGE == json.loads(json.dumps(MULTI_RIDGE))
    # a book at another anchor or warmup is refused by the settings comparison
    for field, value in (("refit_anchor", "2004-01-05"), ("warmup_sessions", 251)):
        other = {**MULTI_RIDGE, field: value}
        refusal = cert.fitted_book_refusal("ridge_multi", None, "real", MULTI_GOOD, FP, other)
        assert refusal is not None


def test_required_cells_for_ridge_multi_are_the_gating_cells():
    assert cert.required_cells("ridge_multi", None) == tuple(battery.GATING_CELLS)
    assert "cfr_static_vol_stress" not in cert.required_cells("ridge_multi", None)
    assert cert.required_cells("ridge_multi", 0.5) == ("ridge_multi_kappa",)  # nothing certifies it
    assert cert.required_cells("ridge", None) == ("ridge", "ridge_static")  # unchanged


def test_a_ridge_multi_book_of_another_width_or_reach_is_refused():
    assert {"members", "max_member_memory", "memory_sessions"} <= set(MULTI_RIDGE)
    assert MULTI_RIDGE["members"] == 199 and MULTI_RIDGE["memory_sessions"] == 1427
    for key, value in (("members", 240), ("memory_sessions", 1600), ("max_member_memory", 1500)):
        other = {**MULTI_RIDGE, key: value}
        refusal = cert.fitted_book_refusal("ridge_multi", None, "real", MULTI_GOOD, FP, other)
        assert refusal is not None and "ridge settings" in refusal


def test_the_writer_refuses_a_record_run_at_another_member_set():
    ran = {"scenarios": [{"name": "cfr_mix", "members": 240, "max_member_memory": 1500}]}
    with pytest.raises(SystemExit, match="active member set is 199 at 1164"):
        writer.check_member_set(ran, battery)
    ok = {"scenarios": [{"name": "cfr_mix", "members": 199, "max_member_memory": 1164}]}
    writer.check_member_set(ok, battery)


def test_the_certificate_pins_the_vol_window_and_the_coverage_floor():
    assert MULTI_RIDGE["vol_window_sessions"] == 60  # not the persistent battery's 20
    assert MULTI_RIDGE["coverage_floor"] == 20
    assert MULTI_RIDGE["lambda_grid"] == [0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]
    assert {"window_sessions", "refit_sessions", "inner_blocks", "min_obs_fraction"} <= set(
        MULTI_RIDGE
    )
    for key, value in (("vol_window_sessions", 20), ("coverage_floor", 10), ("min_members", 50)):
        other = {**MULTI_RIDGE, key: value}
        refusal = cert.fitted_book_refusal("ridge_multi", None, "real", MULTI_GOOD, FP, other)
        assert "not the certified" in refusal, key


def _direct_research_imports(module_path: Path) -> set[str]:
    out = set()
    for node in ast.parse(module_path.read_text()).body:
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("src.intelligence."):
            base = node.module.replace(".", "/")
            for alias in node.names:
                sub = Path(f"{base}/{alias.name}.py")
                out.add(str(sub) if (cert.CODE_ROOT / sub).exists() else f"{base}.py")
    return out


def test_every_module_the_cells_import_is_in_the_multi_fingerprint():
    battery_path = cert.CODE_ROOT / "src/intelligence/research/null_battery_combined_features.py"
    covered = {p for p, _ in cert.CERTIFIED_CODE_MULTI}
    missing = sorted(_direct_research_imports(battery_path) - covered)
    assert not missing, f"the multi fingerprint does not name {missing}"
    whole = {p for p, name in cert.CERTIFIED_CODE_MULTI if name is None}
    for module in (
        "combiner_multi",
        "null_battery_combined_features",
        "null_battery_persistent",
        "null_battery_daily_residual",
        "null_panels",
        "static_sizes",
    ):
        assert f"src/intelligence/research/{module}.py" in whole


def test_the_multi_fingerprint_names_the_functions_the_gating_cells_call():
    # review finding, 442 task 4: the gating arm runs timing_influence and hac_total_test, the
    # centred member calls centred_rank, and the two hostile cells run S1 on the null prices
    entries = set(cert.CERTIFIED_CODE_MULTI)
    for entry in (
        ("src/intelligence/research/timing.py", "timing_influence"),
        ("src/intelligence/statistics/hac.py", "hac_total_test"),
        ("src/intelligence/research/families/common.py", "centred_rank"),
        ("src/intelligence/research/runner.py", "compute_residuals"),
        ("src/intelligence/research/runner.py", "_s1_input"),
        ("src/intelligence/research/factors.py", None),
        ("src/intelligence/research/transforms.py", None),
        ("src/intelligence/research/panel.py", "forward_returns"),
        ("src/intelligence/research/panel.py", "bar_returns"),
    ):
        assert entry in entries, entry
    # every entry resolves to a real definition (a rename must not silently drop coverage)
    assert len(cert.working_tree_fingerprint(kind="ridge_multi")) == len(cert.CERTIFIED_CODE_MULTI)


def test_a_lazy_import_in_the_null_world_is_covered():
    # the daily null panel imports the runner's S1 path inside a function; the coverage test above
    # walks module-level imports only, so name this one: the whole-module null world's runner use
    daily = (
        cert.CODE_ROOT / "src/intelligence/research/null_battery_daily_residual.py"
    ).read_text()
    assert "from src.intelligence.research.runner import FACTOR_SPECS, compute_residuals" in daily
    assert ("src/intelligence/research/runner.py", "compute_residuals") in cert.CERTIFIED_CODE_MULTI
    assert ("src/intelligence/research/runner.py", "FACTOR_SPECS") in cert.CERTIFIED_CODE_MULTI


def test_the_187_08_list_and_file_are_read_unchanged():
    # The stored 187-08 certificate is already stale against the working tree on main (the
    # combiner moved since it was written, so a 187-08 ridge book is refused until recertified);
    # this test pins only that the kind-keyed readers leave that list and file as they were.
    assert cert.CERTIFIED_CODE_MULTI[: len(cert.CERTIFIED_CODE)] == cert.CERTIFIED_CODE
    assert cert.certified_code("ridge") is cert.CERTIFIED_CODE
    assert cert.certified_code("equal_weight") is cert.CERTIFIED_CODE
    assert cert.load_certificate() == cert.load_certificate(kind="ridge")
    assert set(cert.working_tree_fingerprint()) == {
        f"{p}:{n or '*'}" for p, n in cert.CERTIFIED_CODE
    }
    assert set(cert.working_tree_fingerprint(kind="ridge_multi")) == {
        f"{p}:{n or '*'}" for p, n in cert.CERTIFIED_CODE_MULTI
    }
    assert cert.certified_paths("ridge") == sorted({p for p, _ in cert.CERTIFIED_CODE})
    assert set(cert.certified_paths("ridge")) < set(cert.certified_paths("ridge_multi"))


def test_the_member_set_file_is_certified_and_may_be_absent(tmp_path):
    # review finding: the set file fixes the cells' width and L, so it is certified like code
    assert cert.MEMBER_SET_FILE == battery.MEMBER_SET_PATH
    assert (cert.MEMBER_SET_FILE, None) in cert.CERTIFIED_CODE_MULTI
    assert cert.MEMBER_SET_FILE in cert.certified_paths("ridge_multi")
    assert cert.MEMBER_SET_FILE not in cert.certified_paths("ridge")
    key = f"{cert.MEMBER_SET_FILE}:*"
    real = cert.CODE_ROOT

    def tree(member_set: str | None):
        def read(path: str) -> str | None:
            return member_set if path == cert.MEMBER_SET_FILE else (real / path).read_text()

        return cert.code_fingerprint(read, "ridge_multi")

    absent, written, edited = tree(None), tree('{"members": 150}'), tree('{"members": 151}')
    assert absent[key] == cert.ABSENT
    assert absent[key] != written[key] != edited[key]
    assert {k for k in absent if absent[k] != edited[k]} == {key}  # nothing else moves
    with pytest.raises(FileNotFoundError, match="combiner_multi.py"):
        cert.code_fingerprint(
            lambda p: None if p.endswith("combiner_multi.py") else (real / p).read_text(),
            "ridge_multi",
        )


def test_the_writer_refuses_a_record_from_another_battery():
    record = {"battery": "src.intelligence.research.null_battery"}
    with pytest.raises(SystemExit, match="not the battery"):
        writer.check_battery(record, "ridge_multi")
    record = {"battery": "src.intelligence.research.null_battery_combined_features"}
    with pytest.raises(SystemExit, match="not the battery"):
        writer.check_battery(record, "ridge")
    writer.check_battery(record, "ridge_multi")  # no error
    assert importlib.import_module(cert.CERTIFIED_BATTERY["ridge_multi"]) is battery
    assert cert.kind_of_battery(record["battery"]) == "ridge_multi"
