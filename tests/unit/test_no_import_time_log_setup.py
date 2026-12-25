"""A module another module imports never configures logging at import.

`setup_service_logging` keeps the first path it is given, so an import-time call takes over
the importer's log: the bar reconciliation audit wrote its findings to
backfill_feature_factory.log for ten days this way.
"""

from __future__ import annotations

import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_PACKAGES = ("src", "services", "scripts")


def _modules() -> dict[str, ast.Module]:
    return {
        ".".join(path.relative_to(_ROOT).with_suffix("").parts): ast.parse(path.read_text())
        for package in _PACKAGES
        for path in (_ROOT / package).rglob("*.py")
    }


def _configures_at_import(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and getattr(node.value.func, "id", None) == "setup_service_logging"
        for node in tree.body
    )


def _imported(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def test_no_imported_module_configures_logging_at_import():
    modules = _modules()
    configuring = {name for name, tree in modules.items() if _configures_at_import(tree)}
    offenders = {
        f"{imported} (imported by {name})"
        for name, tree in modules.items()
        for imported in _imported(tree) & configuring
        if imported != name
    }
    assert not offenders, sorted(offenders)
