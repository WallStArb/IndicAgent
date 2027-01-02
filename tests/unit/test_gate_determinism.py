"""tools/gate.py determinism step (todo 746): replay every committed capture from the merge base's
comparator, append-only captures, the Arm 1 report requirement."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts.research.determinism import arm1_sides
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


def test_arm1_is_asked_for_the_price_path_only():
    assert gate.classify(["src/intelligence/research/panel.py"]).needs_arm1
    assert not gate.classify(["src/intelligence/research/runner.py"]).needs_arm1


def _arm1_repo(tmp_path):
    """A repo whose merge base holds the comparator, and one commit on top: (cwd, base, head)."""

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t", *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    folder = tmp_path / "scripts/research/determinism"
    folder.mkdir(parents=True)
    git("init", "-q")
    real = Path(arm1_sides.__file__).parent
    for name in arm1_sides.COMPARATOR_FILES:
        (folder / name).write_bytes((real / name).read_bytes())
    git("add", "-A")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    for name in arm1_sides.COMPARATOR_FILES:
        (folder / name).write_text(f"# {name} as the change leaves it\n")
    git("commit", "-qam", "change")
    return tmp_path, base, git("rev-parse", "HEAD")


def _arm1_report(sha, comparator):
    horizons = [1, 5, 10, 20]
    names = [f"f{i}" for i in range(gate.ARM1_CELLS // 8)]
    columns = [names[i : i + 16] for i in range(0, len(names), 16)]
    assert len(columns) == gate.ARM1_BLOCKS
    blocks = {
        str(i): {
            "features": {n: "d" for n in block},
            "cells": {
                f"{n}|{h}|{d}": "d" for n in block for h in horizons for d in ("long", "short")
            },
        }
        for i, block in enumerate(columns)
    }
    return {
        "worktree_head": sha,
        "comparator_sha": comparator,
        "scope": {
            "code_commit": gate.ARM1_SOURCE_COMMIT,
            "n_blocks": gate.ARM1_BLOCKS,
            "horizons": horizons,
            "features": columns,
        },
        "panel": {"close": "d"},
        "masks": {"present": "d"},
        "targets": {"1": "d"},
        "blocks": blocks,
    }


def _arm1(tmp_path, cwd, base, head, comparator_of, edit=lambda b, h: None):
    files = [
        subprocess.run(
            ["git", "-C", str(cwd), "show", f"{comparator_of}:scripts/research/determinism/{n}"],
            check=True,
            capture_output=True,
        ).stdout
        for n in arm1_sides.COMPARATOR_FILES
    ]
    sha = arm1_sides.comparator_digest(files)
    reports = _arm1_report(base, sha), _arm1_report(head, sha)
    edit(*reports)
    paths = []
    for name, report in zip(("base", "head"), reports):
        paths.append(tmp_path / f"{name}.json")
        paths[-1].write_text(json.dumps(report))
    return gate.arm1_problem(cwd, base, *paths)


def test_arm1_takes_equal_sides_made_by_the_merge_bases_comparator(tmp_path):
    cwd, base, head = _arm1_repo(tmp_path / "repo")
    assert _arm1(tmp_path, cwd, base, head, comparator_of=base) is None
    assert "comparator" in _arm1(tmp_path, cwd, base, head, comparator_of=head)
    assert "no Arm 1" in gate.arm1_problem(cwd, base, None, None)


def test_arm1_refuses_sides_that_differ(tmp_path):
    cwd, base, head = _arm1_repo(tmp_path / "repo")
    found = _arm1(tmp_path, cwd, base, head, base, lambda b, h: h["panel"].update(close="e"))
    assert "differ" in found


def test_the_gate_names_the_comparators_files():
    assert gate.ARM1_COMPARATOR == arm1_sides.COMPARATOR_FILES


@pytest.mark.parametrize(
    "edit",
    [
        lambda s: s["features"][0].__setitem__(0, s["features"][0][1]),
        lambda s: s.update(horizons=[1, 5, 10]),
        lambda s: s["features"][0].__setitem__(0, "another"),
    ],
)
def test_arm1_refuses_equal_sides_over_a_narrower_or_malformed_scope(tmp_path, edit):
    cwd, base, head = _arm1_repo(tmp_path / "repo")

    def both(b, h):
        edit(b["scope"])
        edit(h["scope"])

    assert _arm1(tmp_path, cwd, base, head, base, both) is not None


def test_arm1_without_a_comparator_on_the_merge_base_stays_unproven(tmp_path):
    cwd, _base, head = _arm1_repo(tmp_path / "repo")
    empty = subprocess.run(
        ["git", "-C", str(cwd), "hash-object", "-t", "tree", "/dev/null"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    (tmp_path / "b.json").write_text("{}")
    assert "no comparator" in gate.arm1_problem(
        cwd, empty, tmp_path / "b.json", tmp_path / "b.json"
    )
