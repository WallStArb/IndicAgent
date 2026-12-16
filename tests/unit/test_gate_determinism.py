"""tools/gate.py determinism step (todo 746): replay every committed capture from the merge base's
comparator, append-only captures, the Arm 1 report requirement."""

from __future__ import annotations

import pytest

from tools import gate

PY = "python"


def _steps(plan, **kw):
    return gate.build_steps(
        plan, PY, repro_dir="/r", logs="/l", compare_all=False, integration=(), **kw
    )


def test_captures_and_research_paths_trigger_the_replay():
    for path in (
        "src/intelligence/research/panel.py",
        "src/intelligence/statistics/x.py",
        "scripts/research/determinism/replay.py",
        "research/captures/k/manifest.json",
    ):
        assert gate.classify([path]).needs_repro
    assert not gate.classify(["docs/x.md"]).needs_repro


def test_repro_frozen_is_gone_and_no_capture_fails_loudly():
    plan = gate.classify(["src/intelligence/research/x.py"])
    names = [s.name for s in _steps(plan)]
    assert "repro_frozen" not in names and "determinism_replay" in names
    step = next(s for s in _steps(plan) if s.name == "determinism_replay")
    assert step.argv[:2] == (PY, "-c") and "unsatisfied" in step.argv[2]


def test_every_committed_manifest_is_replayed_by_the_merge_base_comparator():
    plan = gate.classify(["src/intelligence/research/x.py"])
    manifests = ["research/captures/a/manifest.json", "research/captures/b/manifest.json"]
    steps = [
        s
        for s in _steps(plan, manifests=manifests, base_tree="/base", code_tree="/work")
        if s.name.startswith("determinism_replay")
    ]
    assert [s.name for s in steps] == ["determinism_replay:a", "determinism_replay:b"]
    for step in steps:
        assert "/base/scripts/research/determinism/replay.py" in step.argv  # comparator: base
        assert "PYTHONPATH=/base" in step.argv  # the comparator imports only the base tree
        assert step.argv[step.argv.index("--code-tree") + 1] == "/work"  # code under test
        assert step.argv[step.argv.index("--scratch") + 1].startswith("/r/")
        assert step.expect == "bit-identical" and step.locked


def test_manifests_on_lists_only_manifest_files_under_captures():
    listing = [
        "research/captures/a/manifest.json",
        "research/captures/a/out.npz",
        "research/specs/x.yaml",
    ]
    assert gate.manifests_on(listing) == ["research/captures/a/manifest.json"]


def test_captures_are_append_only():
    ok = ["A\tresearch/captures/new/manifest.json", "M\tdocs/x.md"]
    assert gate.capture_problems(ok) == []
    for line in (
        "M\tresearch/captures/a/manifest.json",
        "D\tresearch/captures/a/out.npz",
        "R100\tresearch/captures/a/m.json\tresearch/captures/b/m.json",
    ):
        assert len(gate.capture_problems([line])) == 1


def test_arm1_paths_need_a_report_at_this_head():
    assert gate.classify(["src/intelligence/research/panel.py"]).needs_arm1
    assert not gate.classify(["src/intelligence/research/runner.py"]).needs_arm1
    good = {
        "ok": True,
        "replay_head": True,
        "worktree_head": "abc",
        "identity": {"tf": "1d", "code_commit": gate.ARM1_SOURCE_COMMIT},
        "sample": {"blocks": list(range(gate.ARM1_BLOCKS))},
        "recorded_cells": gate.ARM1_CELLS,
        "recorded_cells_compared": gate.ARM1_CELLS,
        "features_digest": {"recorded": "d1", "recomputed": "d1"},
    }
    assert gate.arm1_report_problem(good, "abc") is None
    assert "no Arm 1 report" in gate.arm1_report_problem(None, "abc")
    assert "not ok" in gate.arm1_report_problem({**good, "ok": False}, "abc")
    assert "replay-head" in gate.arm1_report_problem({**good, "replay_head": False}, "abc")
    assert "not HEAD" in gate.arm1_report_problem(good, "def")


@pytest.mark.parametrize(
    ("change", "label"),
    [
        ({"identity": {"tf": "1h", "code_commit": gate.ARM1_SOURCE_COMMIT}}, "tf"),
        ({"identity": {"tf": "1d", "code_commit": "f" * 40}}, "source commit"),
        ({"sample": {"blocks": [1]}}, "fetch blocks"),
        ({"sample": {"blocks": [0, 1, 2]}}, "fetch blocks"),
        ({"recorded_cells": 64, "recorded_cells_compared": 64}, "stored cells"),
        ({"recorded_cells_compared": gate.ARM1_CELLS - 1}, "stored cells compared"),
        ({"recorded_cells": None}, "stored cells"),
        ({"features_digest": None}, "features digest"),
        ({"features_digest": {"recorded": "d1", "recomputed": "d2"}}, "features digest"),
        ({"features_digest": {"recorded": None, "recomputed": None}}, "features digest"),
    ],
)
def test_arm1_refuses_a_narrower_report(change, label):
    report = {
        "ok": True,
        "replay_head": True,
        "worktree_head": "abc",
        "identity": {"tf": "1d", "code_commit": gate.ARM1_SOURCE_COMMIT},
        "sample": {"blocks": list(range(gate.ARM1_BLOCKS))},
        "recorded_cells": gate.ARM1_CELLS,
        "recorded_cells_compared": gate.ARM1_CELLS,
        "features_digest": {"recorded": "d1", "recomputed": "d1"},
    }
    assert gate.arm1_report_problem(report, "abc") is None
    assert label in gate.arm1_report_problem(report | change, "abc")
