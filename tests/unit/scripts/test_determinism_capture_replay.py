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
    return take(TREE, "t1", ["a", "b"], FAKE, dest=tmp_path / "captures")


def _replay(capture, tmp_path, tree=TREE):
    return replay_mod.replay(tree, capture / "manifest.json", tmp_path / "scratch")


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
        take(TREE, "noisy", ["b"], FAKE, dest=tmp_path / "captures")


def test_captures_are_append_only(capture, tmp_path):
    with pytest.raises(FileExistsError):
        take(TREE, "t1", ["a"], FAKE, dest=tmp_path / "captures")


def test_a_code_tree_without_the_modules_is_an_error_not_a_pass(capture, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _replay(capture, tmp_path, tree=empty) == 2


def test_the_real_workloads_capture_and_replay_bit_identically(tmp_path, capsys):
    made = take(TREE, "real", ["timing_e17", "persistent_hac"], dest=tmp_path / "captures")
    assert replay_mod.replay(TREE, made / "manifest.json", tmp_path / "scratch") == 0
    assert "bit-identical" in capsys.readouterr().out
