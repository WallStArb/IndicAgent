"""What tools/gate.py requires of a changed research file before a replay means anything (todo 779):
the pure part, over the old and new source, the diff hunks and the old lines a capture ran.

Every need is a set of old (merge base) line numbers: the need is met by waiving them, so the
`--waive` string built from all needs is exact.

- an edited or deleted executable line that never ran;
- a function (matched by qualified name; decorators, arguments, defaults and returns included) that
  differs and of whose old body no line ran: its def line, which then covers its lines;
- a function whose body did run but where a parameter's default changed or was dropped: defaults
  are read at import, and a workload that passes the argument never uses them;
- a new function, at the old line it is inserted after;
- a module or class level import name that now comes from somewhere else; one that is gone while
  the module (or builtins, or a star import) still holds the name; a new one that rebinds such a
  name; an added or removed star import. Other added, removed and reordered imports need nothing
  (a reader left without its name raises);
- an added, changed or removed module or class body statement (a constant, a dataclass field, a
  class header), at its old line (an added one: the line it is inserted after): it ran at import,
  which shows nothing about the code that reads it;
- a file no capture ran: line 0.

Comment, docstring and layout edits need nothing. No need shows that an added line runs: those
are listed, not judged.
"""

from __future__ import annotations

import ast
import builtins
import copy
import dataclasses
import difflib
import io
import tokenize
from collections.abc import Sequence

from scripts.research.determinism import linecov

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_LAYOUT = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.ENCODING, tokenize.ENDMARKER}


@dataclasses.dataclass(frozen=True)
class Need:
    lines: frozenset[int]
    why: str


def translate_lines(lines: set[int], hunks: Sequence[linecov.Hunk]) -> set[int]:
    """Old-side line numbers as new-side numbers. A line a hunk changed or deleted is dropped,
    and a line a hunk added is never in the result: no record says either of them ran."""
    moved, offset, pending = set(), 0, sorted(lines)
    i = 0
    for start, count, _, added in hunks:
        first = start if count else start + 1
        while i < len(pending) and pending[i] < first:
            moved.add(pending[i] + offset)
            i += 1
        while i < len(pending) and pending[i] < first + count:
            i += 1
        offset += added - count
    moved.update(n + offset for n in pending[i:])
    return moved


def _is_string_statement(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


class _Strip(ast.NodeTransformer):
    """Drops docstrings (any bare string statement); with `functions`, function definitions too."""

    def __init__(self, functions: bool = False):
        self.functions = functions

    def visit_Expr(self, node: ast.Expr) -> ast.AST | None:
        return None if _is_string_statement(node) else node

    def visit_FunctionDef(self, node: ast.AST) -> ast.AST | None:
        return None if self.functions else self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef


def _dump(node: ast.AST, *, functions: bool = False) -> str:
    # a copy: the transformer edits in place
    return ast.dump(_Strip(functions).visit(copy.deepcopy(node)))


def _functions(tree: ast.AST, prefix: str = "") -> list[tuple[str, ast.FunctionDef]]:
    """(qualified name, node) of every function, outer ones first."""
    found = []
    for node in ast.iter_child_nodes(tree):
        name = prefix
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            name = f"{prefix}{node.name}."
            if not isinstance(node, ast.ClassDef):
                found.append((name[:-1], node))
        found += _functions(node, name)
    return found


def _statements(body: list[ast.stmt], scope: str = "") -> dict[str, list[tuple[str, ast.stmt]]]:
    """{module or class qualified name: (dump, node) of each statement that runs at import and is
    not a def, an import or a docstring}; a class is its header here and a scope of its own."""
    found: dict[str, list[tuple[str, ast.stmt]]] = {scope: []}
    for node in body:
        if isinstance(node, (*_FUNCTIONS, ast.Import, ast.ImportFrom)) or _is_string_statement(
            node
        ):
            continue
        if isinstance(node, ast.ClassDef):
            header = ast.ClassDef(
                name=node.name,
                bases=node.bases,
                keywords=node.keywords,
                body=[ast.Pass()],
                decorator_list=node.decorator_list,
                type_params=node.type_params,
            )
            found[scope].append((_dump(header), node))
            for name, statements in _statements(node.body, f"{scope}{node.name}.").items():
                found.setdefault(name, []).extend(statements)
        else:
            found[scope].append((_dump(node, functions=True), node))
    return found


def _defaults(node: ast.FunctionDef) -> dict[str, str]:
    """{parameter name: dump of its default}, for the parameters that have one."""
    args = node.args
    positional = [*args.posonlyargs, *args.args]
    pairs = [
        *zip(positional[len(positional) - len(args.defaults) :], args.defaults, strict=True),
        *zip(args.kwonlyargs, args.kw_defaults, strict=True),
    ]
    return {a.arg: ast.dump(d) for a, d in pairs if d is not None}


Binding = dict[tuple[str, str], tuple[str, int]]


def _imports(body: list[ast.stmt], scope: str = "") -> tuple[Binding, dict[tuple[str, str], int]]:
    """The imports of a module or class body: {(class qualified name, bound name): (where it comes
    from, line)}, the last binding of a name winning, and {(class qualified name, module): line} of
    the star imports."""
    found: Binding = {}
    stars: dict[tuple[str, str], int] = {}
    for node in body:
        if isinstance(node, ast.ClassDef):
            inner, inner_stars = _imports(node.body, f"{scope}{node.name}.")
            found |= inner
            stars |= inner_stars
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            for alias in node.names:
                if alias.name == "*":
                    stars[scope, module] = node.lineno
                else:
                    source = f"from {module} import {alias.name}"
                    found[scope, alias.asname or alias.name] = (source, node.lineno)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                target = alias.name if alias.asname else alias.name.split(".")[0]
                found[scope, alias.asname or target] = (f"import {target}", node.lineno)
    return found, stars


def _bound(body: list[ast.stmt]) -> set[str]:
    """The names a module body binds other than by a top level import: definitions, assignments
    and imports inside a compound statement (if, try)."""
    names = set()
    for node in body:
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            names.add(node.name)
        elif not isinstance(node, (ast.Import, ast.ImportFrom)):
            for child in ast.walk(node):
                if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                    names.add(child.id)
                elif isinstance(child, ast.alias):
                    names.add(child.asname or child.name.split(".")[0])
    return names


def _import_needs(
    old_tree: ast.Module, new_tree: ast.Module, changed: Sequence[linecov.Hunk]
) -> list[Need]:
    was, old_stars = _imports(old_tree.body)
    now, new_stars = _imports(new_tree.body)
    defined = _bound(old_tree.body) | set(dir(builtins))
    starred = {scope for scope, _ in old_stars.keys() | new_stars.keys()}
    needs = []
    for (scope, name), (source, line) in was.items():
        if (scope, name) in now:
            silent = now[scope, name][0] != source
        else:  # gone: a reader left behind raises, unless something else holds the name
            silent = name in defined or scope in starred
        if silent:
            why = f"import of {scope}{name} changed or removed (old line {line})"
            needs.append(Need(frozenset({line}), why))
    for (scope, name), (_, line) in now.items():
        if (scope, name) not in was and not scope and name in defined:
            why = f"import added that rebinds {name} (new line {line})"
            needs.append(Need(frozenset({_anchor(changed, line) or 0}), why))
    for key in old_stars.keys() - new_stars.keys():
        why = f"import of * from {key[1]} removed (old line {old_stars[key]})"
        needs.append(Need(frozenset({old_stars[key]}), why))
    for key in new_stars.keys() - old_stars.keys():
        why = f"import of * from {key[1]} added (new line {new_stars[key]})"
        needs.append(Need(frozenset({_anchor(changed, new_stars[key]) or 0}), why))
    return needs


def _tokens(source: str) -> list[tuple[int, int, int, str]]:
    """(first line, last line, type, text) of each token that is not a comment, a docstring or a
    line break. INDENT and DEDENT stay (a dedent changes what runs), without their width."""
    docstrings = {
        (node.lineno, node.col_offset)
        for node in ast.walk(ast.parse(source))
        if _is_string_statement(node)
    }
    found = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type in _LAYOUT or (token.type == tokenize.STRING and token.start in docstrings):
            continue
        text = "" if token.type == tokenize.INDENT else token.string
        found.append((token.start[0], token.end[0], token.type, text))
    return found


def _side(tokens: list[tuple[int, int, int, str]], start: int, count: int) -> list[tuple[int, str]]:
    """The tokens on any of `count` lines from `start` (a multi-line string is on all of its own)."""
    if not count:
        return []
    return [(kind, text) for a, b, kind, text in tokens if a < start + count and b >= start]


def code_hunks(old: str, new: str, hunks: Sequence[linecov.Hunk]) -> list[linecov.Hunk]:
    """The hunks whose two sides differ in code: not in comments, docstrings or line breaks."""
    before, after = _tokens(old), _tokens(new)
    return [h for h in hunks if _side(before, h[0], h[1]) != _side(after, h[2], h[3])]


def _anchor(hunks: Sequence[linecov.Hunk], line: int) -> int | None:
    """The old line after (or at) which new line `line` was put in, when a hunk added it."""
    return next((a for a, _, c, d in hunks if c <= line < c + d), None)


def _new_line(
    line: int, hunks: Sequence[linecov.Hunk], old_defs: list[int], new_defs: list[int]
) -> int | None:
    """Where old def line `line` is now. A def line a hunk rewrote corresponds to the def of the
    same name at its position in that hunk, only when both sides of the hunk hold as many: with
    one more on the new side, nothing says which of them is the old one."""
    moved = translate_lines({line}, hunks)
    if moved:
        return moved.pop()
    for a, b, c, d in hunks:
        if a <= line < a + b:
            before = [n for n in old_defs if a <= n < a + b]
            after = [n for n in new_defs if c <= n < c + d]
            return after[before.index(line)] if len(before) == len(after) else None
    return None


def file_needs(
    old: str, new: str, hunks: Sequence[linecov.Hunk], ran: set[int]
) -> tuple[list[Need], set[int]]:
    """(what the change `old` -> `new` of one file needs waived, the added executable new-side
    lines). `ran` is in `old`'s numbers. An empty `old` is a new file, an empty `new` a deleted one.
    """
    old_tree, new_tree = ast.parse(old), ast.parse(new)
    if _dump(old_tree) == _dump(new_tree):
        return [], set()
    changed = code_hunks(old, new, hunks)
    runnable = linecov.executable_lines(new)
    added = {n for _, _, c, d in changed for n in range(c, c + d) if n in runnable}
    if not ran:  # a new file, or one no capture ran
        return [Need(frozenset({0}), "no capture ran this file")], added

    needs: list[Need] = []
    covered_by_def: set[int] = set()
    old_functions: dict[str, list] = {}
    new_functions: dict[str, list] = {}
    for table, tree in ((old_functions, old_tree), (new_functions, new_tree)):
        for name, node in _functions(tree):
            table.setdefault(name, []).append(node)
    added_functions: list[tuple[str, ast.FunctionDef]] = []
    for name, nodes in new_functions.items():
        was = old_functions.get(name, [])
        remaining = [(_dump(n), n) for n in nodes]
        unmatched = []
        for node in was:
            dump = _dump(node)
            same = next((i for i, (d, _) in enumerate(remaining) if d == dump), None)
            if same is None:
                unmatched.append(node)
            else:
                del remaining[same]
        # what is left is new, unless it is where an unmatched old def now is (all hunks, comment
        # ones included: they shift lines too)
        now = {n.lineno: n for _, n in remaining}
        paired: list[tuple[ast.FunctionDef, ast.FunctionDef | None]] = []
        for node in unmatched:
            line = _new_line(node.lineno, hunks, [n.lineno for n in was], [n.lineno for n in nodes])
            paired.append((node, now.pop(line, None)))
        added_functions += [(name, n) for n in now.values()]
        for node, successor in paired:
            body = node.body[0].lineno
            # a body on the def line runs at import, which shows nothing
            if body == node.lineno or not any(body <= n <= (node.end_lineno or body) for n in ran):
                needs.append(
                    Need(
                        frozenset({node.lineno}),
                        f"function {name} changed and none of its old body ran",
                    )
                )
                first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                covered_by_def |= set(range(first, (node.end_lineno or first) + 1))
            elif successor and not _defaults(node).items() <= _defaults(successor).items():
                why = f"a default of function {name} changed or was dropped"
                needs.append(Need(frozenset({node.lineno}), why))
    for name, node in added_functions:
        # nested in another new function: that one's need names it
        if any(o.lineno < node.lineno <= (o.end_lineno or 0) for _, o in added_functions):
            continue
        anchor = _anchor(changed, node.lineno)
        if anchor is None:  # the diff kept its def line: the first hunk inside it, else line 0
            end = node.end_lineno or node.lineno
            anchor = next(
                (a for a, _, c, d in changed if c <= end and c + d > node.lineno),
                0,
            )
        needs.append(Need(frozenset({anchor}), f"new function {name} ran in no capture"))

    before, after = _statements(old_tree.body), _statements(new_tree.body)
    for scope in sorted(before.keys() | after.keys()):  # a deleted class has no scope after
        was, now = before.get(scope, []), after.get(scope, [])
        matcher = difflib.SequenceMatcher(
            None, [d for d, _ in was], [d for d, _ in now], autojunk=False
        )
        level = f"{scope.rstrip('.') or 'module'} level statement"
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue
            for _, node in was[i1:i2]:
                why = f"{level} changed or removed (old line {node.lineno})"
                needs.append(Need(frozenset({node.lineno}), why))
            for _, node in now[j1:j2] if i1 == i2 else ():  # a pure insertion
                line = _anchor(changed, node.lineno) or 0
                why = f"{level} added (new line {node.lineno})"
                needs.append(Need(frozenset({line}), why))

    needs += _import_needs(old_tree, new_tree, changed)

    code_lines = linecov.executable_lines(old)
    for start, count, _, _ in changed:
        missed = {
            n
            for n in range(start, start + count)
            if n in code_lines and n not in ran and n not in covered_by_def
        }
        if missed:
            needs.append(Need(frozenset(missed), "edited lines never executed"))
    return needs, added


def judge(path: str, needs: Sequence[Need], waive: set[int]) -> list[str]:
    """The needs `waive` does not meet, and the waived lines no need asks for."""
    problems = [
        f"{path}: {need.why}: waive {linecov.to_ranges(set(need.lines - waive))}"
        for need in needs
        if not need.lines <= waive
    ]
    stray = waive - set().union(*(n.lines for n in needs))
    if stray:
        problems.append(f"{path}: waived lines no edit needs: {linecov.to_ranges(stray)}")
    return problems


def spans(lines: set[int]) -> str:
    """`3,7-9`, the line list --waive takes."""
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in linecov.to_ranges(lines))
