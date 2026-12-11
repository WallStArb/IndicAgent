"""Arm 2 capture and replay contract (todo 746): a capture reproduces on its own tree, a replay
prints bit-identical on equal outputs, one ulp in one output fails that output only, a workload
that does not reproduce is refused at capture time, captures are append-only, and a code tree that
cannot supply the first-party modules is an error and not a pass."""

import json
from pathlib import Path

import pytest

from scripts.research.determinism import replay as replay_mod
from scripts.research.determinism.capture import take

TREE = Path(__file__).resolve().parents[3]
FAKE = "tests.unit.scripts.determinism_fake_workloads"


@pytest.fixture
def capture(tmp_path):
    return take(
        TREE,
        "t1",
        ["a", "b"],
        FAKE,
        dest=tmp_path / "captures",
        require_clean=False,
        run_mutation_check=False,
    )


def _replay(capture, tmp_path, tree=TREE):
    return replay_mod.replay(
        tree, capture / "manifest.json", tmp_path / "scratch", allow_module=True
    )


def test_an_equal_replay_prints_bit_identical_and_exits_zero(capture, tmp_path, capsys):
    assert _replay(capture, tmp_path) == 0
    assert "bit-identical" in capsys.readouterr().out


def test_the_manifest_holds_digests_and_the_small_arrays(capture):
    manifest = json.loads((capture / "manifest.json").read_text())
    assert sorted(manifest["workloads"]) == ["a", "b"]
    assert sorted(manifest["workloads"]["a"]) == ["x", "y"]
    assert (capture / "a" / "x.npy").exists()


def test_one_ulp_in_one_output_fails_that_output_only(capture, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_DET_ULP", "1")
    assert _replay(capture, tmp_path) == 1
    out = capsys.readouterr().out
    assert "differs  a/x" in out
    assert "equal    a/y" in out and "equal    b/z" in out
    assert "bit-identical" not in out.replace("NOT bit-identical", "")


def test_a_workload_that_does_not_reproduce_is_refused_at_capture(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_DET_NOISE", "1")
    with pytest.raises(RuntimeError, match="does not reproduce"):
        take(
            TREE,
            "noisy",
            ["b"],
            FAKE,
            dest=tmp_path / "captures",
            require_clean=False,
            run_mutation_check=False,
        )


def test_captures_are_append_only(capture, tmp_path):
    with pytest.raises(FileExistsError):
        take(
            TREE,
            "t1",
            ["a"],
            FAKE,
            dest=tmp_path / "captures",
            require_clean=False,
            run_mutation_check=False,
        )


def test_a_code_tree_without_the_modules_is_an_error_not_a_pass(capture, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _replay(capture, tmp_path, tree=empty) == 2


def test_the_real_workloads_capture_and_replay_bit_identically(tmp_path, capsys):
    made = take(
        TREE,
        "real",
        ["timing_e17", "persistent_hac"],
        dest=tmp_path / "captures",
        require_clean=False,
        run_mutation_check=False,
    )
    assert replay_mod.replay(TREE, made / "manifest.json", tmp_path / "scratch") == 0
    assert "bit-identical" in capsys.readouterr().out


def test_a_manifest_naming_a_workload_module_is_refused_at_replay(capture, tmp_path):
    assert replay_mod.replay(TREE, capture / "manifest.json", tmp_path / "s") == 2


def test_an_empty_manifest_is_an_error_not_a_pass(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"schema": 1, "workloads": {}}))
    assert replay_mod.replay(TREE, manifest, tmp_path / "s") == 2
    manifest.write_text(json.dumps({"schema": 1, "workloads": {"a": {}}}))
    assert replay_mod.replay(TREE, manifest, tmp_path / "s2") == 2
    manifest.write_text("{}")
    assert replay_mod.replay(TREE, manifest, tmp_path / "s3") == 2


def test_a_used_scratch_directory_is_refused(capture, tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    (scratch / "stale.txt").write_text("x")
    code = replay_mod.replay(TREE, capture / "manifest.json", scratch, allow_module=True)
    assert code == 2


def test_a_dirty_tree_is_refused_at_capture(tmp_path):
    import subprocess

    tree = tmp_path / "t"
    tree.mkdir()
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    (tree / "f.txt").write_text("a")
    subprocess.run(["git", "-C", str(tree), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
        check=True,
    )
    (tree / "f.txt").write_text("b")
    with pytest.raises(RuntimeError, match="tracked edits"):
        take(tree, "d", ["a"], FAKE, dest=tmp_path / "c")


def test_the_digest_separates_negative_zero_and_nan_sign():
    import numpy as np

    from scripts.research.determinism.capture_common import digest

    assert digest(np.array([0.0])) != digest(np.array([-0.0]))
    assert digest(np.array([np.nan])) != digest(np.array([-np.nan]))
