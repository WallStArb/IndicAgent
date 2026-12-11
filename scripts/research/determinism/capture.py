"""Take an Arm 2 capture (todo 746): run the workloads on this tree, replay them on the same tree
to prove they reproduce bit for bit, and only then write research/captures/<name>/manifest.json
with the small arrays beside it. Append-only: an existing manifest is never overwritten.

Usage: python -m scripts.research.determinism.capture --name <code key> [--tree .] [--ids a,b]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from scripts.research.determinism import workloads as wl
from scripts.research.determinism.capture_common import compare, run_child

SCHEMA = 1


def take(
    tree: Path,
    name: str,
    ids: list[str],
    module: str | None = None,
    dest: Path | None = None,
    require_clean: bool = True,
) -> Path:
    dest = (dest or tree / "research" / "captures") / name
    if (dest / "manifest.json").exists():
        raise FileExistsError(f"{dest}/manifest.json exists: captures are append-only")
    dirty = subprocess.run(
        ["git", "-C", str(tree), "status", "--porcelain", "--untracked-files=no"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if dirty and require_clean:
        raise RuntimeError(f"{tree} has tracked edits: a capture is taken on a clean commit")
    with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
        first = run_child(tree, Path(first_dir), ids, module)
        second = run_child(tree, Path(second_dir), ids, module)
        bad = [row for row in compare(first, second) if row[2] != "equal"]
        if bad:
            raise RuntimeError(f"the capture does not reproduce on its own tree: {bad[:5]}")
        commit = subprocess.run(
            ["git", "-C", str(tree), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dest.mkdir(parents=True)
        for workload in first:
            shutil.copytree(Path(first_dir) / workload, dest / workload)
        manifest = {
            "schema": SCHEMA,
            "commit": commit,
            "seed": wl.SEED,
            "module": module,
            "workloads": first,
        }
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--tree", type=Path, default=Path.cwd())
    parser.add_argument("--ids", default="")
    args = parser.parse_args(argv)
    ids = [i for i in args.ids.split(",") if i] or sorted(wl.WORKLOADS)
    print(f"capture written: {take(args.tree.resolve(), args.name, ids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
