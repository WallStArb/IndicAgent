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


def replay(code_tree: Path, manifest: Path, scratch: Path) -> int:
    recorded = json.loads(manifest.read_text())
    ids = sorted(recorded["workloads"])
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        fresh = run_child(code_tree, scratch, ids, recorded.get("module"))
    except (RuntimeError, OSError, ValueError) as error:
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
