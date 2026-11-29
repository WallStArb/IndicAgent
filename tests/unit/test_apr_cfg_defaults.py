"""Every cfg() call's default has the kind its key's schema type declares (todo 700).

services.batch_support.config.cfg returns the decoded APR value and raises TypeError when its
kind (bool, number, str, json) differs from the default's, so a default that disagrees with
config_schema.value_type is an outage waiting for the key to be read. This test finds every
call (any import alias) in services/, src/ and scripts/, resolves its key and default
statically, and checks them against the value types the migrations leave
(tests/unit/_apr_value_types.py). A call it cannot resolve fails: write the key as a literal,
a module constant, a prefix plus a literal, or an f-string over a literal tuple.

CI-clean: no DB, no network; an AST walk.
"""

from __future__ import annotations

import ast
import functools
from collections.abc import Iterator
from pathlib import Path

from tests.unit._apr_value_types import migration_value_types

_REPO_ROOT = Path(__file__).parent.parent.parent
_SEARCH_DIRS = ("services", "src", "scripts")
_CFG_MODULE = "services.batch_support.config"

_SCHEMA_KIND = {
    "int": "number",
    "float": "number",
    "bool": "bool",
    "str": "str",
    "string": "str",
    "json": "json",
}

# (file:key) -> reason: a call whose key has no config_schema row. Shrink only.
_UNSEEDED_ALLOW_LIST: dict[str, str] = {}


def _kind(value: object) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, (list, dict)):  # a tuple is not json to cfg() either
        return "json"
    return type(value).__name__


class _Module:
    """One module's cfg aliases and its constant bindings (module level and per function)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.tree = ast.parse(path.read_text())
        self.aliases = {
            alias.asname or alias.name
            for node in ast.walk(self.tree)
            if isinstance(node, ast.ImportFrom) and node.module == _CFG_MODULE
            for alias in node.names
            if alias.name == "cfg"
        }
        self.parents = {
            child: parent
            for parent in ast.walk(self.tree)
            for child in ast.iter_child_nodes(parent)
        }

    def _bindings(self, scope: ast.AST, name: str) -> list[ast.AST]:
        """Values assigned to `name` in `scope`, plus the literal iterables a loop or
        comprehension binds it over (as a list of constant nodes)."""
        found: list[ast.AST] = []
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets
            ):
                found.append(node.value)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id == name and node.value is not None:
                    found.append(node.value)
            elif isinstance(node, (ast.For, ast.comprehension)):
                target = node.target
                if isinstance(target, ast.Name) and target.id == name:
                    found.append(ast.Set(elts=list(getattr(node.iter, "elts", [None]))))
        return found

    def _scopes(self, node: ast.AST) -> Iterator[ast.AST]:
        while node in self.parents:
            node = self.parents[node]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
                yield node

    def values(self, node: ast.AST | None, at: ast.AST) -> list[object] | None:
        """Every value `node` can take, or None when it cannot be resolved statically."""
        if node is None:
            return None
        if isinstance(node, ast.Constant):
            return [node.value]
        if isinstance(node, ast.Set):  # a loop variable's literal iterable
            out: list[object] = []
            for elt in node.elts:
                got = self.values(elt, at)
                if got is None:
                    return None
                out.extend(got)
            return out
        if isinstance(node, ast.Name):
            for scope in self._scopes(at):
                bound = self._bindings(scope, node.id)
                if bound:
                    out = []
                    for value in bound:
                        got = self.values(value, at)
                        if got is None:
                            return None
                        out.extend(got)
                    return out
            return None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = self.values(node.left, at), self.values(node.right, at)
            if left is None or right is None:
                return None
            return [a + b for a in left for b in right]  # type: ignore[operator]
        if isinstance(node, ast.JoinedStr):
            parts: list[list[str]] = []
            for piece in node.values:
                got = self.values(
                    piece.value if isinstance(piece, ast.FormattedValue) else piece, at
                )
                if got is None:
                    return None
                parts.append([str(g) for g in got])
            out = [""]
            for options in parts:
                out = [prefix + option for prefix in out for option in options]
            return out
        try:
            return [ast.literal_eval(node)]
        except ValueError:
            return None

    def calls(self) -> Iterator[ast.Call]:
        for node in ast.walk(self.tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in self.aliases
                and len(node.args) == 3
            ):
                yield node


@functools.cache
def _sites() -> tuple[list[tuple[str, str, str]], list[str]]:
    """([(location, key, default kind)], [unresolved locations])."""
    sites: list[tuple[str, str, str]] = []
    unresolved: list[str] = []
    for root in _SEARCH_DIRS:
        for path in sorted((_REPO_ROOT / root).rglob("*.py")):
            module = _Module(path)
            if not module.aliases:
                continue
            rel = path.relative_to(_REPO_ROOT).as_posix()
            for call in module.calls():
                where = f"{rel}:{call.lineno}"
                keys = module.values(call.args[1], call)
                defaults = module.values(call.args[2], call)
                if not keys or not defaults or len({_kind(d) for d in defaults}) != 1:
                    unresolved.append(where)
                    continue
                kind = _kind(defaults[0])
                if kind == "number" and type(defaults[0]) is int:
                    kind = "int"
                for key in keys:
                    sites.append((where, str(key), kind))
    return sites, unresolved


def test_the_scan_finds_the_known_call_sites():
    """Guard against a scanner that silently finds nothing (an alias or module rename)."""
    sites, _ = _sites()
    files = {where.rsplit(":", 1)[0] for where, _, _ in sites}
    assert "services/batch_support/bulk_load.py" in files
    assert "services/bar_reconciliation_audit.py" in files
    assert len(sites) > 50


def test_every_cfg_call_resolves_statically():
    _, unresolved = _sites()
    assert not unresolved, (
        "cfg() calls whose key or default this test cannot resolve; write the key as a literal, "
        f"a module constant, a prefix plus a literal, or an f-string over a literal tuple: {unresolved}"
    )


def test_every_cfg_default_matches_its_keys_schema_type():
    types = migration_value_types()
    wrong, unseeded = [], []
    for where, key, default_kind in _sites()[0]:
        value_type = types.get(key)
        if value_type is None:
            if f"{where.rsplit(':', 1)[0]}:{key}" not in _UNSEEDED_ALLOW_LIST:
                unseeded.append(f"{where} {key}")
            continue
        if _SCHEMA_KIND.get(value_type) != default_kind.replace("int", "number"):
            wrong.append(f"{where} {key}: schema {value_type}, default {default_kind}")
        elif value_type == "float" and default_kind == "int":
            # cfg() returns the schema's float, so an int default hides a float reaching an int
            # use (range(), an array size, a window).
            wrong.append(f"{where} {key}: schema float, default int")
    assert not wrong, f"cfg() defaults whose kind disagrees with config_schema: {wrong}"
    assert not unseeded, f"cfg() reads keys no migration seeds: {unseeded}"


def test_unseeded_allow_list_has_no_stale_entries():
    seen = {f"{where.rsplit(':', 1)[0]}:{key}" for where, key, _ in _sites()[0]}
    types = migration_value_types()
    stale = [
        entry
        for entry in _UNSEEDED_ALLOW_LIST
        if entry not in seen or entry.split(":", 1)[1] in types
    ]
    assert not stale, f"stale _UNSEEDED_ALLOW_LIST entries: {stale}"
