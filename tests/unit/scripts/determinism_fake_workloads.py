"""Fake workloads for the Arm 2 capture contract tests: FAKE_DET_ULP=1 moves one value of one
output by one ulp, FAKE_DET_NOISE=1 makes a workload nondeterministic."""

import os

import numpy as np

import src.core.stream_keys  # noqa: F401  (a first-party module, so the loaded-module check has one)


def _a(seed: int) -> dict[str, np.ndarray]:
    x = np.random.default_rng(seed).normal(size=50) * 1.5
    if os.environ.get("FAKE_DET_ULP"):
        x[7] = np.nextafter(x[7], np.inf)
    return {"x": x, "y": np.arange(5, dtype=np.float64)}


def _b(seed: int) -> dict[str, np.ndarray]:
    z = np.random.default_rng(seed + 1).normal(size=10) * 2.5
    if os.environ.get("FAKE_DET_NOISE"):
        z = z + np.frombuffer(os.urandom(80), dtype=np.uint8)[:10] * 1e-9
    return {"z": z}


def _c(seed: int) -> dict[str, np.ndarray]:
    return {"w": np.random.default_rng(seed + 2).normal(size=5)}


WORKLOADS = {"a": _a, "b": _b, "c": _c}
COVERED = {
    "a": ("tests/unit/scripts/determinism_fake_workloads.py",),
    "b": ("tests/unit/scripts/determinism_fake_workloads.py",),
    "c": ("tests/unit/scripts/determinism_fake_unused.py",),
}
