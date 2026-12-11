"""Shared pieces of the Arm 2 capture and replay (todo 746): digest, child run, comparison.

A digest is sha256 over the dtype string, the shape and the C-contiguous bytes, so one flipped ulp
changes it. The workloads run in a child process whose PYTHONPATH is the tree under test; the
parent verifies every first-party module the child loaded resolves inside that tree."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np


def digest(array: np.ndarray) -> str:
    array = np.ascontiguousarray(array)
    head = f"{array.dtype.str}|{array.shape}|".encode()
    return hashlib.sha256(head + array.tobytes()).hexdigest()


def run_child(
    tree: Path,
    out: Path,
    ids: list[str],
    module: str | None = None,
    python: str | None = None,
    workloads_file: Path | None = None,
    lines_out: dict[str, list[list[int]]] | None = None,
) -> dict[str, dict[str, str]]:
    """Run the workloads under `tree`; return {workload: {output: digest}}. Raises when the child
    fails or loaded a first-party module from outside `tree`."""
    if not ids:
        raise ValueError("no workloads to run")
    # `workloads_file` lets the replay run the merge base's workload definitions on the changed
    # tree's src, so an edit to the definitions cannot grade itself.
    entry = (
        ["-m", "scripts.research.determinism.workloads"]
        if workloads_file is None
        else [str(workloads_file)]
    )
    command = [
        python or sys.executable,
        "-P",  # no script-directory entry: the tree's PYTHONPATH alone decides what is imported
        *entry,
        "--out",
        str(out),
        "--ids",
        ",".join(ids),
    ]
    if module:
        command += ["--module", module]
    if lines_out is not None:
        command.append("--cover")
    # One BLAS thread, as the certified runs and the battery launchers pin it: a threaded
    # reduction's summation order is not fixed, so a capture on it would not replay.
    pinned = dict.fromkeys(("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"), "1")
    pinned["PYTHONDONTWRITEBYTECODE"] = "1"  # a stale .pyc of an earlier edit must never run
    env = (
        {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        | pinned
        | {"PYTHONPATH": str(tree)}
    )
    try:
        done = subprocess.run(
            command, cwd=tree, env=env, capture_output=True, text=True, timeout=600
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"workload child timed out after {error.timeout} s") from error
    if done.returncode != 0:
        raise RuntimeError(f"workload child exited {done.returncode}: {done.stderr[-600:]}")
    lines = done.stdout.strip().splitlines()
    if not lines:
        raise RuntimeError("workload child printed no module report")
    report = json.loads(lines[-1])
    loaded = report["modules"]
    if lines_out is not None:
        lines_out.update(report["lines"])
    root = str(tree.resolve())
    if not any(f.startswith(f"{root}{os.sep}src{os.sep}") for f in loaded):
        raise RuntimeError(f"no src module of {root} was loaded: nothing was proved")
    outside = [f for f in loaded if f and not f.startswith(root + os.sep)]
    if outside:
        raise RuntimeError(f"first-party modules loaded from outside {root}: {outside[:3]}")
    fresh = {
        workload: {
            f.stem: digest(np.load(f, allow_pickle=False))
            for f in sorted((out / workload).glob("*.npy"))
        }
        for workload in ids
        if (out / workload).is_dir()
    }
    empty = [w for w in ids if not fresh.get(w)]
    if empty:
        raise RuntimeError(f"workloads with no outputs: {empty}")
    return fresh


def tree_covered(tree: Path, module: str | None = None) -> dict[str, list[str]]:
    """The COVERED registry of the workloads the tree itself defines (not the running checkout's)."""
    code = (
        "import importlib, json, sys; "
        "m = importlib.import_module(sys.argv[1]); print(json.dumps(m.COVERED))"
    )
    name = module or "scripts.research.determinism.workloads"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"PYTHONPATH": str(tree)}
    done = subprocess.run(
        [sys.executable, "-P", "-c", code, name],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if done.returncode != 0:
        raise RuntimeError(f"cannot read COVERED from {tree}: {done.stderr[-300:]}")
    return json.loads(done.stdout.strip().splitlines()[-1])


def compare(
    recorded: dict[str, dict[str, str]], fresh: dict[str, dict[str, str]]
) -> list[tuple[str, str, str]]:
    """(workload, output, verdict) for every output of the manifest: equal, differs or missing."""
    rows = []
    for workload, outputs in sorted(recorded.items()):
        for name, want in sorted(outputs.items()):
            got = fresh.get(workload, {}).get(name)
            rows.append(
                (
                    workload,
                    name,
                    "missing" if got is None else "equal" if got == want else "differs",
                )
            )
    return rows
