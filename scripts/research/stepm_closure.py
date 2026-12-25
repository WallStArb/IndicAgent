"""What the persistent StepM attestation is bound to (todo 820).

The wide hash took the whole import closure, so any edit to the runner or the spec voided the
attestation and cost a rerun of both Part C blocks (about 35 hours). This one hashes, by normalized
source:

- every module of the battery's and `stepm_persistent`'s import closure, whole, except the OPAQUE
  orchestration modules, which are named but not walked;
- the definitions of the OPAQUE modules and of the driver that the simulation and its pass rule run
  (STATISTIC_DEFINITIONS), with the import bindings those definitions read.

A definition that reaches a name neither hashed nor listed in UNEXECUTED, or a hashed module that
imports an unlisted name from an OPAQUE module, raises: a new call path is reviewed, never silent.
So does any import of this repo's code from
outside the walked packages (a sibling script, `scripts`, `tools`, `tests`), a new `sys.path` edit,
and any shape the walk cannot hash: a listed or read name bound more than once or other than by
its definition or a top-level import, `import *`, a dotted `import a.b`, a first-party package taken
as an object, and `globals`/`vars`/`eval`/`exec` in a module hashed by definition. None is followed.
"""

from __future__ import annotations

import ast
import hashlib
from collections import Counter
from pathlib import Path

from src.core import code_identity

_R = "src.intelligence.research."
DRIVER = "scripts.research.stepm_null_battery"
ENTRIES = (_R + "null_battery_persistent_h5_stepm", "src.intelligence.statistics.stepm_persistent")
# Orchestration: database reads, ledger, plumbing. Named in the hash, neither hashed nor walked.
OPAQUE = (_R + "runner", _R + "spec", _R + "snapshot", _R + "battery_pass")
# What the hashed runner definitions call, reached only through the runner.
EXTRA_ENTRIES = (_R + "transforms", _R + "factors", _R + "membership")

STATISTIC_DEFINITIONS: dict[str, tuple[str, ...]] = {
    # S1, which the plain cells residualize through
    _R + "runner": ("FACTOR_SPECS", "Residuals", "_s1_input", "compute_residuals"),
    _R + "spec": ("TIMING_STATISTIC_PERSISTENT",),
    # the simulation, the seeds and per-cell counts (main), the pass rule and the cell reuse
    DRIVER: (
        "BLOCK_MEAN_KEY",
        "CELL_SCHEMA",
        "DEFAULT_BATTERY",
        "OVERLAP_STUDENTIZE",
        "PERSISTENT_STUDENTIZE",
        "REAL_SESSIONS",
        "_BATTERY_CELLS",
        "_BOUND_QUANTILE",
        "_MAX_HORIZON_SESSIONS",
        "_POOLED_TOLERANCE",
        "cell_expectation",
        "cell_result",
        "main",
        "pooled_rate",
        "resolve_block_mean",
        "simulate_stepm",
        "simulated_horizons",
        "summarize",
        "with_plain_horizons",
    ),
}

# What a hashed definition (`module.name`) or whole-hashed module reads that is deliberately outside
# the hash, keyed by that reader so that no other reader may take it: none computes a simulated
# number. They are the hashing itself, the cell files, the worker pool and APR reads (the record
# carries the values read, and select_books checks them), and spec types that a simulation never
# constructs. The wide hash did not cover the driver's imports either.
UNEXECUTED: dict[str, frozenset[str]] = {
    f"{DRIVER}.main": frozenset(
        {
            f"{DRIVER}.stepm_source_sha256",
            f"{DRIVER}.cell_code_identity",
            f"{DRIVER}._apr_value",
            "scripts.research.e17_null_battery._lock_cell_dir",
            "services.batch_support.pool.make_worker_pool",
        }
    ),
    f"{DRIVER}.cell_result": frozenset(
        {
            "scripts.research.e17_null_battery._check_cell_file",
            "scripts.research.e17_null_battery._write_atomic",
        }
    ),
    f"{DRIVER}.with_plain_horizons": frozenset(
        {"services.ic_measure.HORIZONS_KEY", "services.ic_measure.horizons_for"}
    ),
    _R + "construction": frozenset({_R + "spec.BookSpec", _R + "spec.FamilySpec"}),
}

# where an import of this repo's own code can resolve from: the root, and beside the driver
_REPO = Path(__file__).resolve().parents[2]
_IMPORT_DIRS = (_REPO, _REPO / "scripts" / "research")
_MAIN_GUARD = "if __name__ == '__main__':\n    raise SystemExit(main())"
# the driver's one path edit, which _IMPORT_DIRS covers; any other would let code in unseen
_DRIVER_PATH = "sys.path.insert(0, '.')"
# builtins that bind or read module names the walk cannot see
_DYNAMIC = frozenset({"eval", "exec", "globals", "vars"})


class ClosureRefused(RuntimeError):
    """The inventory no longer describes the code."""


def _in_repo(target: str) -> bool:
    """Whether an import names this repo's own code. Decided by the name on disk, not by what
    resolves here: a sibling script is importable only when the driver runs as a script. The walk
    follows code_identity.FIRST_PARTY_PACKAGES only, so any other such root is never walked."""
    root = target.partition(".")[0]
    return any((d / root).is_dir() or (d / f"{root}.py").is_file() for d in _IMPORT_DIRS)


def _boundary() -> tuple[str, ...]:
    return (*code_identity.IO_BOUNDARY_MODULES, *OPAQUE)


def _modules() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(every module of the closure, those hashed whole: OPAQUE and I/O boundary by name only)."""
    modules = code_identity.import_closure([*ENTRIES, *EXTRA_ENTRIES], io_boundary=_boundary())
    return modules, tuple(m for m in modules if m not in _boundary())


def _definitions(tree: ast.Module) -> dict[str, ast.stmt]:
    out: dict[str, ast.stmt] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            out[node.name] = node
        elif isinstance(node, ast.Assign):
            out.update({t.id: node for t in node.targets if isinstance(t, ast.Name)})
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out[node.target.id] = node
    return out


def _imports(tree: ast.AST, module: str) -> list[tuple[str, str]]:
    """(local name, dotted target) of every import under `tree`, relative ones resolved against
    `module`. Every pair is kept: two imports may share a local name."""
    package = module if code_identity._is_package(module) else module.rpartition(".")[0]
    out: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = code_identity._absolute_base(node, module, package)
            for alias in node.names:
                if alias.name == "*":
                    raise ClosureRefused(f"{module}: `from {base} import *` cannot be hashed")
                out.append((alias.asname or alias.name, f"{base}.{alias.name}"))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.partition(".")[0]
                if alias.asname is None and top != alias.name and _in_repo(top):
                    raise ClosureRefused(f"{module}: `import {alias.name}` cannot be hashed")
                out.append((alias.asname or top, alias.name))
    return out


def _module_bindings(tree: ast.Module) -> Counter[str]:
    """How often each name is bound in module scope at run time, however deeply nested in module
    statements, plus every `global` declaration (a rebinding from inside a function)."""
    bound: Counter[str] = Counter()
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            bound[node.name] += 1
            bound.update(n for g in ast.walk(node) if isinstance(g, ast.Global) for n in g.names)
            # decorators, defaults and bases run in module scope
            stack.extend(c for c in ast.iter_child_nodes(node) if not isinstance(c, ast.stmt))
            continue
        if isinstance(node, ast.If) and code_identity._is_type_checking(node.test):
            stack.extend(node.orelse)
            continue
        if isinstance(node, ast.AnnAssign) and node.value is None:
            continue
        if isinstance(node, ast.Import | ast.ImportFrom):
            bound.update(a.asname or a.name.partition(".")[0] for a in node.names)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            bound[node.id] += 1
        elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and node.name:
            bound[node.name] += 1
        elif isinstance(node, ast.MatchMapping) and node.rest:
            bound[node.rest] += 1
        stack.extend(ast.iter_child_nodes(node))
    return bound


def _exempt(reader: str, target: str) -> bool:
    return target in UNEXECUTED.get(reader, ())


def _refuse_evasions(where: str, tree: ast.AST) -> None:
    """Two ways past the import checks: a `sys.path` edit, and an exempt name taken as an
    attribute of a hashed module that imports it."""
    borrowable = {
        target.rpartition(".")[2]
        for reader, targets in UNEXECUTED.items()
        if not reader.startswith(f"{DRIVER}.")
        for target in targets
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "sys":
            if any(a.name == "path" for a in node.names):
                raise ClosureRefused(f"{where} takes sys.path")
        if not isinstance(node, ast.Attribute):
            continue
        if node.attr == "path" and getattr(node.value, "id", None) == "sys":
            raise ClosureRefused(f"{where} touches sys.path")
        if node.attr in borrowable:
            raise ClosureRefused(f"{where} takes {node.attr} from a module; it is exempt")


def _covered(reader: str, target: str, walked: tuple[str, ...]) -> bool:
    """Whether a name `reader` imports is in the hash (or deliberately outside it)."""
    if not _in_repo(target) or _exempt(reader, target):
        return True
    if code_identity._is_package(target):  # as an object it reaches any submodule
        return False
    owner, _, name = target.rpartition(".")
    if target in walked or name in STATISTIC_DEFINITIONS.get(owner, ()):
        return True
    # a name of a hashed module; a package's submodules are not its names
    if owner not in walked or code_identity._is_package(owner):
        return False
    # a re-export is judged by where it comes from, or an exemption could be borrowed through it
    tree = ast.parse(code_identity.source_path(owner).read_bytes())
    origin = dict(_imports(tree, owner)).get(name)
    return origin in (None, target) or _covered(reader, origin, walked)


def _inert(node: ast.Assign | ast.AnnAssign) -> bool:
    """Whether an assignment only binds names: no call or walrus in it, no item or attribute
    target, so it cannot mutate an object it reads."""
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    names = all(isinstance(t, ast.Name) for t in targets)
    return names and not any(isinstance(n, ast.Call | ast.NamedExpr) for n in ast.walk(node))


def _check_statements(module: str, tree: ast.Module, listed: set[str]) -> None:
    """No other top-level statement may touch a hashed name (the exact `__main__` guard aside)."""
    definitions = _definitions(tree)
    exempt = {
        id(node)
        for name, node in definitions.items()
        if name in listed or not isinstance(node, ast.Assign | ast.AnnAssign) or _inert(node)
    }
    for node in tree.body:
        if id(node) in exempt or isinstance(node, ast.Import | ast.ImportFrom):
            continue
        if isinstance(node, ast.If) and ast.unparse(node) == _MAIN_GUARD:
            continue
        touched = listed & {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        if touched:
            raise ClosureRefused(f"{module} touches {sorted(touched)} outside its definition")


def _definitions_digest(module: str, walked: tuple[str, ...]) -> bytes:
    tree = ast.parse(code_identity.source_path(module).read_bytes())
    dynamic = _DYNAMIC & {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    if dynamic:
        raise ClosureRefused(f"{module} uses {sorted(dynamic)}, which the walk cannot follow")
    definitions = _definitions(tree)
    imports = [n for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)]
    top = dict(_imports(ast.Module(body=imports, type_ignores=[]), module))
    _imports(tree, module)  # refuses `import *` and dotted imports anywhere in the module
    if module == DRIVER:  # the other modules are opaque: only their listed definitions run
        statements = [n for n in tree.body if ast.unparse(n) != _DRIVER_PATH]
        _refuse_evasions(module, ast.Module(body=statements, type_ignores=[]))
    bound = _module_bindings(tree)
    listed = STATISTIC_DEFINITIONS[module]
    _check_statements(module, tree, set(listed))
    digest = hashlib.sha256(module.encode())
    read: set[str] = set()
    for name in sorted(listed):
        if name not in definitions:
            raise ClosureRefused(f"{module} has no top-level definition {name!r}")
        node = definitions[name]
        reader = f"{module}.{name}"
        imported: set[str] = set()  # the top-level imports this definition reads
        if bound[name] != 1:
            raise ClosureRefused(f"{module} binds {name} more than once")
        for used in {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}:
            if not bound[used] or _exempt(reader, f"{module}.{used}"):
                continue
            if bound[used] > 1:
                raise ClosureRefused(f"{module}.{name} reads {used}, bound more than once")
            if used in top:
                imported.add(used)
            elif used not in definitions:
                raise ClosureRefused(
                    f"{module}.{name} reads {used}, bound by neither a definition nor an import"
                )
            elif used not in listed:
                raise ClosureRefused(f"{module}.{name} reads {used}, which is not hashed")
        _refuse_evasions(reader, node)
        lazy = [target for _, target in _imports(node, module)]
        for target in [*lazy, *(top[n] for n in sorted(imported))]:
            if not _covered(reader, target, walked):
                raise ClosureRefused(f"{module}.{name} reaches {target}, which is not hashed")
        read |= imported
        # normalized the same way as a whole module: docstrings blanked, comments absent
        source = ast.unparse(node).encode()
        digest.update(name.encode() + b"\x00" + code_identity.normalized_source_for_hash(source))
    for used in sorted(read):
        digest.update(f"{used}<-{top[used]}".encode() + b"\x01")
    return digest.digest()


def _judged(target: str, walked: tuple[str, ...]) -> bool:
    """Whether a whole-hashed module's import of `target` must be covered: a package as an object,
    or a name of an opaque or hashed module (which may be a re-export). A name taken from a hashed
    package's `__init__` is not: code_identity walks such a re-export to its module."""
    if _in_repo(target) and code_identity._is_package(target):
        return True
    owner = target.rpartition(".")[0]
    return owner in OPAQUE or (owner in walked and not code_identity._is_package(owner))


def _check_walked(walked: tuple[str, ...]) -> None:
    for module in walked:
        tree = ast.parse(code_identity.source_path(module).read_bytes())
        _refuse_evasions(module, tree)
        for local, target in _imports(tree, module):
            root = target.partition(".")[0]
            if _in_repo(target) and root not in code_identity.FIRST_PARTY_PACKAGES:
                raise ClosureRefused(f"{module} imports {target}, which is not hashed")
            if target in OPAQUE:  # `from pkg import runner`: every attribute it takes
                taken = [
                    n
                    for n in ast.walk(tree)
                    if isinstance(n, ast.Attribute) and getattr(n.value, "id", None) == local
                ]
                for node in taken:
                    if not _covered(module, f"{target}.{node.attr}", walked):
                        raise ClosureRefused(f"{module} reads {target}.{node.attr}, not hashed")
                uses = sum(isinstance(n, ast.Name) and n.id == local for n in ast.walk(tree))
                if uses != len(taken):
                    raise ClosureRefused(f"{module} passes the module {target} around")
            elif _judged(target, walked) and not _covered(module, target, walked):
                raise ClosureRefused(f"{module} imports {target}, which is not hashed")


def narrow_sha256() -> str:
    """The persistent attestation's code hash."""
    modules, walked = _modules()
    _check_walked(walked)
    digest = hashlib.sha256(code_identity.code_key(modules, io_boundary=_boundary()).encode())
    for module in sorted(STATISTIC_DEFINITIONS):
        digest.update(_definitions_digest(module, walked))
    return digest.hexdigest()
