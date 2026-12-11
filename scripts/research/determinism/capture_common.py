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
    tree: Path, out: Path, ids: list[str], module: str | None = None, python: str | None = None
) -> dict[str, dict[str, str]]:
    """Run the workloads under `tree`; return {workload: {output: digest}}. Raises when the child
    fails or loaded a first-party module from outside `tree`."""
    command = [
        python or sys.executable,
        "-m",
        "scripts.research.determinism.workloads",
        "--out",
        str(out),
        "--ids",
        ",".join(ids),
    ]
    if module:
        command += ["--module", module]
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"PYTHONPATH": str(tree)}
    done = subprocess.run(command, cwd=tree, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"workload child exited {done.returncode}: {done.stderr[-600:]}")
    loaded = json.loads(done.stdout.strip().splitlines()[-1])["modules"]
    root = str(tree.resolve())
    outside = [f for f in loaded if f and not f.startswith(root + os.sep)]
    if outside:
        raise RuntimeError(f"first-party modules loaded from outside {root}: {outside[:3]}")
    return {
        d.name: {f.stem: digest(np.load(f, allow_pickle=False)) for f in sorted(d.glob("*.npy"))}
        for d in sorted(out.iterdir())
        if d.is_dir()
    }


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
