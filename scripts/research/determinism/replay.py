"""Replay Arm 2 captures (todo 746). The contract tools/gate.py fixes:

    env PYTHONPATH=<merge-base tree> python <merge-base>/scripts/research/determinism/replay.py \\
        --code-tree <changed tree> --manifest <path> --scratch <dir>

This file is imported from the merge base, never from the tree under test, so an edit to it cannot
grade itself. The workloads run in a child process on the changed tree (every first-party module
must resolve inside it); digests are compared here. Prints `bit-identical` and exits 0 when every
manifest output matches; exit 1 with a per-output verdict on any difference; exit 2 on an error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scripts.research.determinism.capture_common import compare, run_child


def replay(code_tree: Path, manifest: Path, scratch: Path, *, allow_module: bool = False) -> int:
    """`allow_module` is for the contract tests only: a committed manifest never names a module."""
    try:
        recorded = json.loads(manifest.read_text())
        ids = sorted(recorded["workloads"])
        module = recorded.get("module")
        if module and not allow_module:
            raise ValueError(f"manifest names workload module {module!r}: refused")
        if not ids or not all(recorded["workloads"][i] for i in ids):
            raise ValueError("manifest holds no workload outputs: nothing to replay")
        if scratch.exists() and any(scratch.iterdir()):
            raise ValueError(f"scratch {scratch} is not empty")
        scratch.mkdir(parents=True, exist_ok=True)
        # the merge base's workload definitions (this file's sibling), run on the changed tree's src
        mine = Path(__file__).with_name("workloads.py") if module is None else None
        fresh = run_child(code_tree, scratch, ids, module, workloads_file=mine)
    except (RuntimeError, OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"replay error: {error}", file=sys.stderr)
        return 2
    rows = compare(recorded["workloads"], fresh)
    bad = [row for row in rows if row[2] != "equal"]
    for workload, name, verdict in rows:
        print(f"{verdict:8} {workload}/{name}")
    if bad:
        print(f"NOT bit-identical: {len(bad)} of {len(rows)} outputs differ or are missing")
        return 1
    print(f"bit-identical: {len(rows)} outputs, manifest {manifest}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code-tree", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args(argv)
    return replay(args.code_tree.resolve(), args.manifest, args.scratch)


if __name__ == "__main__":
    raise SystemExit(main())
