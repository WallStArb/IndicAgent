"""The n_looks an IC sweep record declares, per timeframe, before it measures (todo 732).

A sweep record refuses before any write when the ledger's declared n_looks differs from its batch
(E21 rule 6), but only after the measurement: on 2026-12-03 the 1d record refused on 1,888 != 1,624
after 3 h 19 min. This tool derives the count up front, so the ledger line is right before the run.

    n_looks(tf) = len(DIRECTIONS) x measurable columns at tf x horizons at tf

The record's own admission is imported, never copied: the stored numeric feature columns
(`ic_measure.feature_names`), the `feature`-domain concept rows (`ic_sweep_recorder._concept_names`)
and `ic_sweep_recorder._inadmissible`. Horizons come from APR through `ic_measure.horizons_for`,
as the record reads them. Two further exclusions predict cells the record leaves unmeasured from
its data ("no tested session"), which no recorder predicate states, so they come from the kernel
registry: a column declared `not_applicable` at the timeframe, and a timestamp-only column (every
root input of its kernel closure is the bar timestamp), which is constant across names at a bar,
so its cross-sectional rank IC is undefined. A data-dependent unmeasured column beyond these
(too few finite names) is not predicted; the record's own refusal stays the backstop.

    .venv/bin/python tools/sweep_nlooks.py                 # every tf in alpha.ic_measure.horizons
    .venv/bin/python tools/sweep_nlooks.py --tf 1d --json  # one tf, machine-readable

Read only. Exit 0 with the report; 2 on a usage or read error (an empty plan included). The registry
is the code the checkout imports, so a chain precheck runs this from the worktree at its pinned head
and passes the same `--horizons` the recorder gets.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ic_measure import (  # noqa: E402
    HORIZONS_KEY,
    apr_keys_read,
    feature_names,
    horizons_for,
)
from services.ic_sweep_recorder import (  # noqa: E402
    DIRECTIONS,
    _concept_names,
    _inadmissible,
)
from src.intelligence.features.contract.registry import (  # noqa: E402
    KernelRegistry,
    KernelRegistryError,
    default_registry,
)

# The bar timestamp, raw or as a datetime: a column whose kernel closure reads nothing else is the
# same for every name at a bar.
TIMESTAMP_INPUTS = frozenset({"ts", "ts_dt"})

NO_CONCEPT = "no_feature_concept"
INADMISSIBLE = "inadmissible"
NOT_APPLICABLE = "not_applicable"
TIMESTAMP_ONLY = "timestamp_only"


@dataclasses.dataclass(frozen=True)
class Derivation:
    tf: str
    horizons: tuple[int, ...]
    measurable: tuple[str, ...]
    excluded: Mapping[str, tuple[str, ...]]  # column -> its reasons, in the order above

    @property
    def n_looks(self) -> int:
        return len(DIRECTIONS) * len(self.measurable) * len(self.horizons)

    def by_reason(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for name, reasons in sorted(self.excluded.items()):
            for reason in reasons:
                out.setdefault(reason, []).append(name)
        return out


def timestamp_only(columns: Collection[str], registry: KernelRegistry) -> frozenset[str]:
    """The columns whose kernel closure has only the bar timestamp as a root input."""
    out = set()
    for column in columns:
        try:
            closure = registry.topological_order([column])
        except KernelRegistryError:  # a column the registry does not know has no known inputs
            continue
        produced = {o for kernel in closure for o in kernel.outputs}
        roots = {i for kernel in closure for i in kernel.inputs if i not in produced}
        if roots and roots <= TIMESTAMP_INPUTS:
            out.add(column)
    return frozenset(out)


def derive(
    tf: str,
    horizons: Sequence[int],
    stored: Sequence[str],
    concepts: Collection[str],
    registry: KernelRegistry,
) -> Derivation:
    """Which stored columns the record at `tf` measures, and why each other one is left out."""
    registered = [n for n in stored if n in concepts]
    refused = _inadmissible(registered, registry)
    admitted = [n for n in registered if n not in refused]
    not_applicable = registry.not_applicable_outputs(tf)
    clock = timestamp_only(admitted, registry)
    excluded: dict[str, tuple[str, ...]] = {n: (NO_CONCEPT,) for n in stored if n not in concepts}
    excluded.update({n: (INADMISSIBLE,) for n in refused})
    measurable = []
    for name in admitted:
        reasons = tuple(
            r
            for r, hit in (
                (NOT_APPLICABLE, name in not_applicable),
                (TIMESTAMP_ONLY, name in clock),
            )
            if hit
        )
        if reasons:
            excluded[name] = reasons
        else:
            measurable.append(name)
    return Derivation(tf, tuple(int(h) for h in horizons), tuple(measurable), excluded)


def read_inputs(conn: Any, feature_table: str) -> tuple[list[str], set[str], dict[str, Any]]:
    """The stored columns, the concept names and the APR the record reads, from one connection."""
    from services.batch_support.db import load_config_service_sync

    cfg = load_config_service_sync(conn)
    missing = object()
    keys = {HORIZONS_KEY}
    for tf in cfg.get_sync(HORIZONS_KEY, {}) or {}:
        keys.update(apr_keys_read(tf))
    apr = {k: v for k in keys if (v := cfg.get_sync(k, missing)) is not missing}
    return feature_names(conn, feature_table), _concept_names(conn), apr


def report(derivations: Sequence[Derivation]) -> str:
    lines = []
    for d in derivations:
        lines.append(
            f"{d.tf}: n_looks {d.n_looks} = {len(DIRECTIONS)} x {len(d.measurable)} measurable "
            f"x {len(d.horizons)} horizons {list(d.horizons)}"
        )
        for reason, names in d.by_reason().items():
            lines.append(f"  {reason} ({len(names)}): {', '.join(names)}")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--tf",
        action="append",
        help="a timeframe (repeatable); default every tf in the horizons APR",
    )
    parser.add_argument(
        "--horizons",
        type=int,
        nargs="+",
        help="override the APR horizons, as the recorder's --horizons does (needs exactly one --tf)",
    )
    parser.add_argument("--feature-table", default="feature_vectors")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    return parser.parse_args(argv)


def resolve_plan(
    tfs: Sequence[str] | None, horizons: Sequence[int] | None, apr: dict[str, Any]
) -> list[tuple[str, Sequence[int]]]:
    """The (tf, horizons) pairs to derive; refuses an empty plan so a precheck cannot pass vacuously."""
    chosen = list(tfs or apr.get(HORIZONS_KEY) or {})
    if not chosen:
        raise ValueError(f"no timeframe to derive: pass --tf or set {HORIZONS_KEY}")
    if horizons is not None:
        if len(chosen) != 1:
            raise ValueError("--horizons needs exactly one --tf")
        return [(chosen[0], horizons)]
    return [(tf, horizons_for(apr, tf)) for tf in chosen]


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    import psycopg

    from src.config.settings import Settings

    try:
        with psycopg.connect(Settings().database_url, autocommit=True) as conn:
            stored, concepts, apr = read_inputs(conn, args.feature_table)
        plan = resolve_plan(args.tf, args.horizons, apr)
        registry = default_registry()
        derivations = [derive(tf, hz, stored, concepts, registry) for tf, hz in plan]
    except (KeyError, ValueError, psycopg.Error) as error:
        print(f"sweep_nlooks: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "tf": d.tf,
                        "n_looks": d.n_looks,
                        "horizons": list(d.horizons),
                        "measurable": len(d.measurable),
                        "excluded": d.by_reason(),
                    }
                    for d in derivations
                ],
                indent=1,
            )
        )
    else:
        print(report(derivations))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
