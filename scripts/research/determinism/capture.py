"""Take an Arm 2 capture (todo 746): run the workloads on this tree, replay them on the same tree
to prove they reproduce bit for bit, and only then write research/captures/<name>/manifest.json
with the small arrays beside it. Append-only: an existing manifest is never overwritten.

A capture is refused unless (1) its workloads replay on their own tree, (2) the one-ulp mutation
check proves each covered module, except a module the line-coverage rule covers instead, and
(3) every line the `--edits-ref` branch edits in `--edit-paths` was executed by the capture
(linecov.py). The executed line set and the mutation result are stored in the manifest.

Usage: python -m scripts.research.determinism.capture --name <code key> --edits-ref <ref>
           [--tree .] [--ids a,b] [--edit-paths p1,p2]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from scripts.research.determinism import linecov, mutation_check
from scripts.research.determinism import workloads as wl
from scripts.research.determinism.capture_common import compare, run_child

SCHEMA = 2
# The modules slot K edits that a one-ulp edit cannot prove (most sites break the run).
EDIT_PATHS = (
    "src/intelligence/research/panel.py",
    "src/intelligence/research/runner.py",
    "src/intelligence/research/spec.py",
    "src/intelligence/research/evaluate.py",
    "src/intelligence/research/construction.py",
)
# The disclosed gaps against slot K, as line numbers of the capture tree (`take` refuses one that
# no edit needs). runner.py: the lead's 2026-12-11 waiver, real-mode preflight and member-memory
# checks a database-free capture cannot reach; Arm 1 runs them at the K head or they are a named
# gap in the ledger. evaluate.py:233: a signature annotation of _run_shifts, no line event fires.
WAIVE = (
    "src/intelligence/research/runner.py:243,248,250,253-254,256,731,739,2061;"
    "src/intelligence/research/evaluate.py:233"
)


def take(
    tree: Path,
    name: str,
    ids: list[str],
    module: str | None = None,
    dest: Path | None = None,
    require_clean: bool = True,
    edits_ref: str | None = None,
    edit_paths: tuple[str, ...] = EDIT_PATHS,
    run_mutation_check: bool = True,
    waived: dict[str, list[list[int]]] | None = None,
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
        lines_first: dict[str, list[list[int]]] = {}
        lines_second: dict[str, list[list[int]]] = {}
        first = run_child(tree, Path(first_dir), ids, module, lines_out=lines_first)
        second = run_child(tree, Path(second_dir), ids, module, lines_out=lines_second)
        bad = [row for row in compare(first, second) if row[2] != "equal"]
        if bad:
            raise RuntimeError(f"the capture does not reproduce on its own tree: {bad[:5]}")
        lines = _union(lines_first, lines_second)
        edit_check = None
        if edits_ref:
            problems = linecov.uncovered_edits(tree, edits_ref, list(edit_paths), lines, waived)
            if problems:
                raise RuntimeError(f"edits of {edits_ref} the capture never executes: {problems}")
            edit_check = {"ref": edits_ref, "paths": list(edit_paths), "waived": waived or {}}
        manifest = {
            "schema": SCHEMA,
            "seed": wl.SEED,
            "module": module,
            "workloads": first,
            "lines": lines,
            "edit_check": edit_check,
        }
        if run_mutation_check:
            manifest["mutation_check"] = _mutation(tree, manifest, edit_check)
        commit = subprocess.run(
            ["git", "-C", str(tree), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dest.mkdir(parents=True)
        for workload in first:
            shutil.copytree(Path(first_dir) / workload, dest / workload)
        manifest["commit"] = commit
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return dest


def _union(a: dict, b: dict) -> dict[str, list[list[int]]]:
    return {
        f: linecov.to_ranges(linecov.from_ranges(a.get(f, [])) | linecov.from_ranges(b.get(f, [])))
        for f in sorted(set(a) | set(b))
    }


def _mutation(tree: Path, manifest: dict, edit_check: dict | None) -> list[dict]:
    """Run the one-ulp check; a module it cannot prove is accepted only when the line-coverage
    edit check passed for that very file. Raises when a covered module is proved by neither."""
    results = mutation_check.check(tree, manifest)
    held = set(edit_check["paths"]) if edit_check else set()
    rows, refused = [], []
    for workload, module_file, verdict, detail in results:
        path = module_file.partition("::")[0]
        by_lines = verdict != "caught" and path in held
        rows.append(
            {
                "workload": workload,
                "module": module_file,
                "verdict": verdict,
                "detail": detail,
                "accepted_by": (
                    "one_ulp" if verdict == "caught" else "line_coverage" if by_lines else None
                ),
            }
        )
        if verdict != "caught" and not by_lines:
            refused.append(f"{workload} / {module_file}: {detail}")
    if refused:
        raise RuntimeError(f"covered modules not proved by one ulp or line coverage: {refused}")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--tree", type=Path, default=Path.cwd())
    parser.add_argument("--ids", default="")
    parser.add_argument("--edits-ref", required=True, help="the branch whose edits must be covered")
    parser.add_argument("--waive", default=WAIVE, help="disclosed gaps: path:250,253-254;path2:7")
    parser.add_argument("--edit-paths", default=",".join(EDIT_PATHS))
    args = parser.parse_args(argv)
    ids = [i for i in args.ids.split(",") if i] or sorted(wl.WORKLOADS)
    paths = tuple(p for p in args.edit_paths.split(",") if p)
    made = take(
        args.tree.resolve(),
        args.name,
        ids,
        edits_ref=args.edits_ref,
        edit_paths=paths,
        waived=linecov.parse_waivers(args.waive),
    )
    print(f"capture written: {made}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
