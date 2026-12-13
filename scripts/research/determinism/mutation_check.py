"""The one-ulp mutation check of an Arm 2 capture (todo 746): a manifest is accepted only when,
for every covered module, moving one float literal of that module by one ulp changes the replay.

Usage: python -m scripts.research.determinism.mutation_check --manifest <path> [--tree .]
           [--max-tries 25]

A covered entry is a path, or `path::function` to restrict the edits to one function.

A capture proves nothing about a module its workloads never reach: replaying it would stay
bit-identical whatever the module does. For each (workload, module) of `workloads.COVERED` the
check copies the tracked python files of the tree into a scratch directory, replaces one float
literal of the module by the next float up, runs that workload on the copy and compares it with
the manifest. The first edit that changes an output is the proof (float literals first, then the
value of each `name = value` assignment wrapped in `numpy.nextafter` for a module with no float
literal); an edit that stops the run is inconclusive. A module where no tried edit changes the
replay is reported as NOT covered and the check exits 1. The tree under
test is never edited (the edit is in the copy), and the workload definitions run are the copy's
own, so the check grades the same code the replay does. Exit 2 on an error.
"""

from __future__ import annotations

import argparse
import ast
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from scripts.research.determinism.capture_common import compare, run_child, tree_covered


def float_literals(source: str) -> list[tuple[int, int, int, float]]:
    """(line, col, end_col, value) of each single-line float literal outside a docstring, in
    source order. Columns are UTF-8 byte offsets, as ast gives them."""
    tree = ast.parse(source)
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and type(node.value) is float
            and np.isfinite(node.value)
            and node.value != 0.0
            and node.end_lineno == node.lineno
        ):
            found.append((node.lineno, node.col_offset, node.end_col_offset, node.value))
    return sorted(found)


def bump(source: str, literal: tuple[int, int, int, float]) -> str:
    """`source` with that literal replaced by the next float toward +inf (repr round-trips)."""
    line, col, end, value = literal
    lines = source.split("\n")
    raw = lines[line - 1].encode()
    new = repr(float(np.nextafter(value, np.inf))).encode()
    lines[line - 1] = (raw[:col] + new + raw[end:]).decode()
    return "\n".join(lines)


def assigned_values(source: str) -> list[tuple[int, int, int, float]]:
    """(line, col, end_line, end_col) of the value of each `name = value` assignment or `return value`, in source
    order (multi-line values included): the edit sites for modules whose arithmetic has no float
    literal. The fourth field of a float literal site is its value, so the two share a shape
    only by position; `wrap` reads these as four integers."""
    sites = []
    for node in ast.walk(ast.parse(source)):
        plain = isinstance(node, ast.Assign) and (
            len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        )
        if (plain or isinstance(node, ast.AnnAssign | ast.Return)) and node.value is not None:
            v = node.value
            sites.append((v.lineno, v.col_offset, v.end_lineno, v.end_col_offset))
    return sorted(sites)


def wrap(source: str, site: tuple) -> str:
    """`source` with the value at `site` moved one ulp up (`numpy.nextafter(value, inf)`); a
    value that is not a float breaks the run, which the caller treats as inconclusive."""
    line, col, end_line, end_col = site
    lines = source.split("\n")
    head = lines[line - 1].encode()[:col].decode()
    tail = lines[end_line - 1].encode()[end_col:].decode()
    value = "\n".join(
        [
            lines[line - 1].encode()[col:].decode(),
            *lines[line : end_line - 1],
            lines[end_line - 1].encode()[:end_col].decode(),
        ]
        if end_line > line
        else [lines[line - 1].encode()[col:end_col].decode()]
    )
    lines[line - 1 : end_line] = [
        f'{head}__import__("numpy").nextafter({value}, __import__("numpy").inf){tail}'
    ]
    return "\n".join(lines)


def spread(sites: list, count: int) -> list:
    """At most `count` sites evenly spread over the list, in order (a long module's exercised
    function is not always among its first sites)."""
    if len(sites) <= count:
        return sites
    return [sites[i * len(sites) // count] for i in range(count)]


def function_lines(source: str, name: str) -> tuple[int, int]:
    """The line range of the function `name` (a whole module when `name` is empty)."""
    if not name:
        return 1, 10**9
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name:
            return node.lineno, node.end_lineno or node.lineno
    raise ValueError(f"no function {name!r} in the covered module")


def copy_tracked(tree: Path, dest: Path) -> None:
    names = subprocess.run(
        [
            "git",
            "-C",
            str(tree),
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "*.py",
            "research",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")
    for name in filter(None, names):
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tree / name, target)


def check_module(
    copy: Path,
    manifest: dict,
    workload: str,
    module_file: str,
    module: str | None,
    max_tries: int,
) -> tuple[str, str]:
    """("caught", where) when a one-ulp edit changes `workload`'s outputs, else ("uncovered", why)."""
    module_file, _, function = module_file.partition("::")
    path = copy / module_file
    original = path.read_text()
    low, high = function_lines(original, function)
    literals = [x for x in float_literals(original) if low <= x[0] <= high]
    values = [x for x in assigned_values(original) if low <= x[0] <= high]
    sites = [(bump, x) for x in spread(literals, max_tries)]
    sites += [(wrap, x) for x in spread(values, max_tries)]
    broke = 0
    try:
        for edit, site in sites:
            path.write_text(edit(original, site))
            with tempfile.TemporaryDirectory() as out:
                try:
                    fresh = run_child(copy, Path(out), [workload], module)
                except RuntimeError:
                    broke += 1  # the edit stopped the run: inconclusive, try the next site
                    continue
            rows = compare({workload: manifest["workloads"][workload]}, fresh)
            if any(verdict != "equal" for _, _, verdict in rows):
                return "caught", f"line {site[0]} ({edit.__name__})"
        return "uncovered", f"{len(sites)} sites tried, {broke} broke the run, none changed it"
    finally:
        path.write_text(original)


def check(tree: Path, manifest: dict, max_tries: int = 25) -> list[tuple[str, str, str, str]]:
    """(workload, module, verdict, detail) for every covered module of the manifest, run from a
    copy of `tree` whose own workloads and COVERED registry are used. Raises ValueError when the
    unedited copy does not replay the manifest."""
    module = manifest.get("module")
    covered = tree_covered(tree, module)
    recorded = manifest["workloads"]
    missing = sorted(set(recorded) - set(covered))
    if missing:
        raise ValueError(f"workloads with no covered module declared: {missing}")
    results = []
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch)
        copy_tracked(tree, copy)
        # The unedited copy must replay the manifest bit for bit first: otherwise any edit
        # would look like a catch (a different commit, an untracked file, a stale input).
        with tempfile.TemporaryDirectory() as base:
            fresh = run_child(copy, Path(base), sorted(recorded), module)
        drift = [r for r in compare(recorded, fresh) if r[2] != "equal"]
        if drift:
            raise ValueError(f"the unedited copy does not replay the manifest: {drift[:3]}")
        for workload in sorted(recorded):
            for module_file in covered[workload]:
                verdict, detail = check_module(
                    copy, manifest, workload, module_file, module, max_tries
                )
                results.append((workload, module_file, verdict, detail))
    return results


def run(tree: Path, manifest_path: Path, max_tries: int = 25) -> int:
    try:
        results = check(tree, json.loads(manifest_path.read_text()), max_tries)
    except (
        RuntimeError,
        OSError,
        ValueError,
        KeyError,
        SyntaxError,
        json.JSONDecodeError,
    ) as error:
        print(f"mutation check error: {error}", file=sys.stderr)
        return 2
    for workload, module_file, verdict, detail in results:
        print(f"{verdict:9} {workload} / {module_file}: {detail}")
    bad = [r for r in results if r[2] != "caught"]
    if bad:
        print(f"NOT accepted: {len(bad)} of {len(results)} covered modules not proved")
        return 1
    print(f"accepted: {len(results)} covered modules each changed the replay by one ulp")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--tree", type=Path, default=Path.cwd())
    parser.add_argument("--max-tries", type=int, default=25)
    args = parser.parse_args(argv)
    return run(args.tree.resolve(), args.manifest, args.max_tries)


if __name__ == "__main__":
    raise SystemExit(main())
