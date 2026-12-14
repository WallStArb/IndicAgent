"""Line coverage of an Arm 2 capture child (todo 746), and the check that every line a later
edit touches was executed.

The child records, with `sys.monitoring` (no third-party package), the lines executed in each
first-party `src/` file of the tree it runs from. The manifest stores them as line ranges. At
capture time `uncovered_edits` compares them with the diff between the capture tree and a
reference ref (the slot K branch): an old-side line the diff changes or deletes must have run, and
a block inserted inside a function needs that function to have run. A module-level insertion has
no old code to run and is reported, not required. Reachability alone (the one-ulp mutation check)
does not prove that the edited lines were executed; this does.

tools/gate.py (todo 779) applies the same rules to a later change: `translate_lines` moves a
manifest's lines from its capture commit's numbering to the merge base's and judges the change's
hunks with `uncovered_hunks`.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

_TOOL = sys.monitoring.COVERAGE_ID
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)

Hunk = tuple[int, int, int, int]  # old start, old count, new start, new count


class Recorder:
    """Collects executed (file, line) pairs for files under `root/src` until `stop`."""

    def __init__(self, root: Path):
        self.root = str(root.resolve()) + "/"
        self.prefix = f"{self.root}src/"
        self.lines: dict[str, set[int]] = {}

    def start(self) -> None:
        sys.monitoring.use_tool_id(_TOOL, "arm2-linecov")
        sys.monitoring.register_callback(_TOOL, sys.monitoring.events.LINE, self._line)
        sys.monitoring.set_events(_TOOL, sys.monitoring.events.LINE)

    def _line(self, code, line):  # noqa: ANN001
        if code.co_filename.startswith(self.prefix):
            self.lines.setdefault(code.co_filename, set()).add(line)
        # A line need be seen once per code object location: stop its events.
        return sys.monitoring.DISABLE

    def stop(self) -> dict[str, list[list[int]]]:
        sys.monitoring.set_events(_TOOL, 0)
        sys.monitoring.free_tool_id(_TOOL)
        return {f[len(self.root) :]: to_ranges(s) for f, s in sorted(self.lines.items())}


def to_ranges(lines: set[int]) -> list[list[int]]:
    out: list[list[int]] = []
    for n in sorted(lines):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def from_ranges(ranges: list[list[int]]) -> set[int]:
    return {n for a, b in ranges for n in range(a, b + 1)}


def executable_lines(source: str) -> set[int]:
    """Lines that carry code (what a line event can fire on), docstring lines excluded."""
    found: set[int] = set()

    def walk(code) -> None:  # noqa: ANN001
        for _, _, line in code.co_lines():
            if line:
                found.add(line)
        for const in code.co_consts:
            if hasattr(const, "co_lines"):
                walk(const)

    walk(compile(source, "<src>", "exec"))
    return found


def enclosing_function(source: str, line: int) -> tuple[int, int] | None:
    """(first body line, last line) of the innermost function whose header or body holds `line`.
    The def and decorator lines run at import, so they never show that the function ran."""
    best = None
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            end = node.end_lineno or node.lineno
            if first <= line <= end and (best is None or node.lineno >= best[2]):
                best = (node.body[0].lineno, end, node.lineno)
    return None if best is None else (best[0], best[1])


def diff_hunks(tree: Path, path: str, *revisions: str) -> list[Hunk]:
    """The hunks of `git diff -U0 <revisions> -- path` (one revision: against the working tree).
    A count of 0 is a pure insertion or deletion after that line of the other side."""
    command = ["git", "-C", str(tree), "diff", "-U0", "--no-ext-diff", "--no-renames"]
    text = subprocess.run(
        [*command, "--inter-hunk-context=0", *revisions, "--", path],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [
        (int(a), int(b) if b else 1, int(c), int(d) if d else 1)
        for a, b, c, d in _HUNK.findall(text)
    ]


def parse_waivers(text: str) -> dict[str, list[list[int]]]:
    """`path:250,253-254;path2:7` into {path: [[250, 250], [253, 254]], ...}."""
    waived: dict[str, list[list[int]]] = {}
    for part in filter(None, text.split(";")):
        path, _, spans = part.partition(":")
        for span in filter(None, spans.split(",")):
            a, _, b = span.partition("-")
            waived.setdefault(path, []).append([int(a), int(b or a)])
    return waived


def uncovered_hunks(
    path: str, source: str, hunks: list[Hunk], ran: set[int], waive: set[int]
) -> tuple[list[str], set[int]]:
    """(what `hunks` edit in `source` that never ran, the waived lines that were needed). `ran`,
    `waive` and the hunks' old side are all in `source`'s line numbers."""
    problems: list[str] = []
    used: set[int] = set()
    code_lines = executable_lines(source)
    for start, count, _, _ in hunks:
        span = range(start, start + max(count, 1))
        if count == 0:  # an insertion after old line `start`
            scopes = {enclosing_function(source, start)}
        else:
            scopes = {enclosing_function(source, n) for n in span}
        for scope in scopes - {None}:
            if not any(scope[0] <= n <= scope[1] for n in ran):
                if start in waive:
                    used.add(start)
                else:
                    problems.append(
                        f"{path}: edit at old line {start} is in a function that never ran"
                    )
        if count:
            missed = {n for n in span if n in code_lines and n not in ran}
            used |= missed & waive
            missed -= waive
            if missed:
                problems.append(f"{path}: edited lines never executed: {to_ranges(missed)}")
    return problems, used


def stray_waivers(path: str, waive: set[int], used: set[int]) -> list[str]:
    stray = waive - used
    return [f"{path}: waived lines no edit needs: {to_ranges(stray)}"] if stray else []


def uncovered_edits(
    tree: Path,
    ref: str,
    paths: list[str],
    recorded: dict[str, list[list[int]]],
    waived: dict[str, list[list[int]]] | None = None,
) -> list[str]:
    """What `ref` edits in `paths` that the capture did not execute (empty when covered). A line
    in `waived` (named by the lead, recorded in the manifest) is a disclosed gap, not a pass."""
    problems = []
    for path in paths:
        waive = from_ranges((waived or {}).get(path, []))
        found, used = uncovered_hunks(
            path,
            (tree / path).read_text(),
            diff_hunks(tree, path, "HEAD", ref),
            from_ranges(recorded.get(path, [])),
            waive,
        )
        problems += found + stray_waivers(path, waive, used)
    return problems
