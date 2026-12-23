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

A record taken under the wide hash is carried over by a re-attestation
(research/certificates/attestations/): it names the record and the commit it ran at, and holds only
while the wide hash at that commit is the record's and the narrow hash there is today's.

    .venv/bin/python scripts/research/stepm_closure.py hashes [<commit> ...]
    .venv/bin/python scripts/research/stepm_closure.py attest <record.json> <commit>
"""

from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.core import code_identity  # noqa: E402
from src.intelligence.research.battery_pass import sources_at  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ATTESTATION_DIR = ROOT / "research" / "certificates" / "attestations"
SCHEMA = "stepm_reattestation_v1"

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

# Names a hashed definition or module reads that are deliberately outside the hash, none of which
# computes a simulated number: the hashing itself, the cell files, the worker pool and APR reads
# (the record carries the values read, and select_books checks them), and spec types that a
# simulation never constructs. The wide hash did not cover the driver's imports either.
UNEXECUTED: frozenset[str] = frozenset(
    {
        f"{DRIVER}.stepm_source_sha256",
        f"{DRIVER}.cell_code_identity",
        f"{DRIVER}._apr_value",
        "scripts.research.e17_null_battery._check_cell_file",
        "scripts.research.e17_null_battery._lock_cell_dir",
        "scripts.research.e17_null_battery._write_atomic",
        "services.batch_support.pool.make_worker_pool",
        "services.ic_measure.HORIZONS_KEY",
        "services.ic_measure.horizons_for",
        _R + "spec.BookSpec",
        _R + "spec.FamilySpec",
    }
)

_FIRST_PARTY = ("src", "services", "scripts")


class ClosureRefused(RuntimeError):
    """The inventory no longer describes the code, or a record cannot be carried over."""


def _boundary() -> tuple[str, ...]:
    return (*code_identity.IO_BOUNDARY_MODULES, *OPAQUE)


def walked_modules() -> tuple[str, ...]:
    """The modules hashed whole (OPAQUE and I/O boundary modules appear by name)."""
    modules = code_identity.import_closure([*ENTRIES, *EXTRA_ENTRIES], io_boundary=_boundary())
    return tuple(m for m in modules if m not in _boundary())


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


def _bindings(tree: ast.AST) -> dict[str, str]:
    """{local name: dotted target} of every import under `tree`."""
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                out[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                out[alias.asname or alias.name.partition(".")[0]] = alias.name
    return out


def _covered(target: str, walked: tuple[str, ...]) -> bool:
    """Whether an imported name is in the hash (or deliberately outside it)."""
    owner, _, name = target.rpartition(".")
    if target.partition(".")[0] not in _FIRST_PARTY or target in UNEXECUTED:
        return True
    return target in walked or owner in walked or name in STATISTIC_DEFINITIONS.get(owner, ())


def _check_statements(module: str, tree: ast.Module, listed: set[str]) -> None:
    """No other top-level statement may touch a hashed name (the `__main__` guard aside)."""
    definitions = set(map(id, _definitions(tree).values()))
    for node in tree.body:
        if id(node) in definitions or isinstance(node, ast.Import | ast.ImportFrom):
            continue
        if isinstance(node, ast.If) and "__name__" in ast.unparse(node.test):
            continue
        touched = listed & {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        if touched:
            raise ClosureRefused(f"{module} touches {sorted(touched)} outside its definition")


def _definitions_digest(module: str, walked: tuple[str, ...]) -> bytes:
    tree = ast.parse(code_identity.source_path(module).read_bytes())
    definitions = _definitions(tree)
    imports = [n for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)]
    top = _bindings(ast.Module(body=imports, type_ignores=[]))
    listed = STATISTIC_DEFINITIONS[module]
    _check_statements(module, tree, set(listed))
    digest = hashlib.sha256(module.encode())
    read: set[str] = set()
    for name in sorted(listed):
        if name not in definitions:
            raise ClosureRefused(f"{module} has no top-level definition {name!r}")
        node = definitions[name]
        lazy = _bindings(node)
        for used in {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}:
            if used in definitions:
                if used not in listed and f"{module}.{used}" not in UNEXECUTED:
                    raise ClosureRefused(f"{module}.{name} reads {used}, which is not hashed")
            elif used in top:
                read.add(used)
        for target in [*lazy.values(), *(top[n] for n in read if n in top)]:
            if not _covered(target, walked):
                raise ClosureRefused(f"{module}.{name} reaches {target}, which is not hashed")
        # normalized the same way as a whole module: docstrings blanked, comments absent
        source = ast.unparse(node).encode()
        digest.update(name.encode() + b"\x00" + code_identity.normalized_source_for_hash(source))
    for used in sorted(read):
        digest.update(f"{used}<-{top[used]}".encode() + b"\x01")
    return digest.digest()


def _check_walked(walked: tuple[str, ...]) -> None:
    for module in walked:
        tree = ast.parse(code_identity.source_path(module).read_bytes())
        for local, target in _bindings(tree).items():
            owner = target.rpartition(".")[0]
            if owner in OPAQUE and not _covered(target, walked):
                raise ClosureRefused(f"{module} imports {target}, which is not hashed")
            if target in OPAQUE:  # `from pkg import runner`: every attribute it takes
                for node in ast.walk(tree):
                    if (
                        isinstance(node, ast.Attribute)
                        and isinstance(node.value, ast.Name)
                        and node.value.id == local
                        and not _covered(f"{target}.{node.attr}", walked)
                    ):
                        raise ClosureRefused(f"{module} reads {target}.{node.attr}, not hashed")


def narrow_sha256() -> str:
    """The persistent attestation's code hash."""
    modules = code_identity.import_closure([*ENTRIES, *EXTRA_ENTRIES], io_boundary=_boundary())
    walked = tuple(m for m in modules if m not in _boundary())
    _check_walked(walked)
    digest = hashlib.sha256(code_identity.code_key(modules, io_boundary=_boundary()).encode())
    for module in sorted(STATISTIC_DEFINITIONS):
        digest.update(_definitions_digest(module, walked))
    return digest.hexdigest()


def _wide_sha256() -> str:
    """`stepm_source_sha256(persistent=True)` as records before todo 820 carry it."""
    digest = hashlib.sha256(code_identity.code_key(code_identity.import_closure(ENTRIES)).encode())
    source = code_identity.source_path(DRIVER).read_bytes()
    digest.update(code_identity.normalized_source_for_hash(source))
    return digest.hexdigest()


def wide_sha256_at(commit: str) -> str:
    with sources_at(commit, ROOT):
        return _wide_sha256()


def narrow_sha256_at(commit: str) -> str:
    with sources_at(commit, ROOT):
        return narrow_sha256()


def _record_sha256(record: dict) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def _carries(record: dict, commit: str) -> str | None:
    """Why the record run at `commit` does not attest today's statistic (None: it does)."""
    if wide_sha256_at(commit) != record.get("stepm_sha256"):
        return f"the record did not run on the code of {commit}"
    if narrow_sha256_at(commit) != narrow_sha256():
        return f"the statistic changed since {commit}"
    return None


def write_attestation(record: dict, commit: str, directory: Path = ATTESTATION_DIR) -> Path:
    reason = _carries(record, commit)
    if reason:
        raise ClosureRefused(reason)
    directory.mkdir(parents=True, exist_ok=True)
    sha = _record_sha256(record)
    path = directory / f"{sha}.json"
    body = {"schema": SCHEMA, "record_sha256": sha, "record_commit": commit}
    path.write_text(json.dumps(body, indent=1) + "\n")
    return path


def reattested(record: dict, directory: Path = ATTESTATION_DIR) -> bool:
    """Whether a filed re-attestation carries `record` over to today's code. Both hashes are
    recomputed from the commit: the file is a pointer, never evidence."""
    sha = _record_sha256(record)
    path = directory / f"{sha}.json"
    if not path.exists():
        return False
    body = json.loads(path.read_text())
    if body.get("schema") != SCHEMA or body.get("record_sha256") != sha:
        return False
    return _carries(record, body["record_commit"]) is None


def main(argv: list[str]) -> int:
    if argv[:1] == ["hashes"]:
        print(f"worktree wide={_wide_sha256()[:12]} narrow={narrow_sha256()[:12]}")
        for commit in argv[1:]:
            line = f"{commit} wide={wide_sha256_at(commit)[:12]}"
            try:
                print(f"{line} narrow={narrow_sha256_at(commit)[:12]}")
            except ClosureRefused as error:
                print(f"{line} narrow refused: {error}")
        return 0
    if len(argv) == 3 and argv[0] == "attest":
        print(write_attestation(json.loads(Path(argv[1]).read_text()), argv[2]))
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
