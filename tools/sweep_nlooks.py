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

    .venv/bin/python tools/sweep_nlooks.py --tf 1d --exclude-recorded   # the NEW looks only

`--exclude-recorded` (todo 732, ledger 2026-12-09b) subtracts the cells the ledger already holds. A
record under a new run hashes `panels_key`, `features_key` and the feature names into every block
spec, so a full 1d record would recount the 1,624 recorded looks as new ones; only the columns with
an unrecorded cell are recorded, with `--features`. A cell is (concept, horizon, direction); the
recorded ones are the `research_run` rows (kind evidence, mode real, not a result-less failure)
whose `spec_path` is `research/sweeps/<tf>_h<horizon>_<direction>_<digest>.json`, the path
`ic_sweep_recorder.block_spec` writes. The report names the `--features` list (every column with
an unrecorded cell) and the increment: `new_looks` is the count the subset record declares,
`len(DIRECTIONS) x new columns x horizons` when a column is wholly new. Without the flag the
output is unchanged.

`--features a,b` (todo 775) plans those columns only, as the recorder's `--features` does. With
`--exclude-recorded`, `--resume-commit <sha> --resume-run <run>` keeps in the batch the rows recorded
at that commit, since that corpus run was created, whose block lists exactly the planned columns: a
record stopped part way resumes at its commit with the same list and declares the same count. Any
other recorded cell (an earlier run, another commit, or another column list, each of which the
recorder hashes into a new spec and counts again) shows as `new_looks < plan_n_looks`. The launcher's precheck requires the two
equal before it judges the declared count.

Draft ledger increment (the lead writes the entry; this is the shape): "Increment. The 1d record
on run <run> measures the <N> columns with no recorded 1d cell, with --features, over horizons
<H>: n_looks <new_looks> = 2 signs x <N> x <len(H)>. It adds <new_looks> looks to the vintage, now
<recorded + new_looks> (the <recorded> recorded looks stand; no recorded column is re-measured)."

Read only. Exit 0 with the report; 2 on a usage or read error (an empty plan included). The registry
is the code the checkout imports, so a chain precheck runs this from the worktree at its pinned head
and passes the same `--horizons` the recorder gets.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import json
import re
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
from src.intelligence.research.ledger import (  # noqa: E402
    RESULTLESS_FAILURE_SQL,
    SWEEP_SPEC_PATH_PREFIX,
)

# The bar timestamp, raw or as a datetime: a column whose kernel closure reads nothing else is the
# same for every name at a bar.
TIMESTAMP_INPUTS = frozenset({"ts", "ts_dt"})

NO_CONCEPT = "no_feature_concept"
INADMISSIBLE = "inadmissible"
NOT_APPLICABLE = "not_applicable"
TIMESTAMP_ONLY = "timestamp_only"


Cell = tuple[str, int, str]  # (concept, horizon, direction)

# `research/sweeps/<tf>_h<horizon>_<direction>_<digest12>.json`, as block_spec writes it
_SPEC_PATH = re.compile(
    r"^research/sweeps/(?P<tf>[^_/]+)_h(?P<h>\d+)_(?P<d>[a-z]+)_[0-9a-f]{12}\.json$"
)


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


@dataclasses.dataclass(frozen=True)
class Increment:
    """The cells of a derivation the ledger does not hold yet."""

    derivation: Derivation
    recorded_cells: int  # recorded cells of this tf, in the plan or not
    new_cells: tuple[Cell, ...]

    @property
    def new_looks(self) -> int:
        return len(self.new_cells)

    @property
    def features(self) -> tuple[str, ...]:
        """The `--features` list: every column with at least one unrecorded cell."""
        return tuple(sorted({c for c, _h, _d in self.new_cells}))

    @property
    def partial(self) -> tuple[str, ...]:
        """Columns recorded at some planned cell but not all: the subset record would re-measure
        their recorded cells' siblings under a new spec, so a human reads these before declaring."""
        planned = len(self.derivation.horizons) * len(DIRECTIONS)
        count: dict[str, int] = {}
        for c, _h, _d in self.new_cells:
            count[c] = count.get(c, 0) + 1
        return tuple(sorted(c for c, n in count.items() if n < planned))

    @property
    def recorded_outside_plan(self) -> int:
        return self.recorded_cells - (self.derivation.n_looks - self.new_looks)


def parse_recorded(tf: str, rows: Collection[tuple[str, str]]) -> set[Cell]:
    """(concept name, spec_path) rows to the recorded cells at `tf`; a path that is not a sweep
    block of this tf is skipped, one that is a sweep path of an unknown shape is an error."""
    out: set[Cell] = set()
    for name, path in rows:
        if not path.startswith(f"{SWEEP_SPEC_PATH_PREFIX}/{tf}_"):
            continue
        match = _SPEC_PATH.match(path)
        if match is None or match["tf"] != tf:
            raise ValueError(f"unrecognised sweep spec path {path!r}")
        out.add((name, int(match["h"]), match["d"]))
    return out


def exclude_recorded(derivation: Derivation, recorded: Collection[Cell]) -> Increment:
    """The planned cells (measurable x horizons x directions) minus the recorded ones."""
    held = set(recorded)
    planned = [
        (name, h, d)
        for name in derivation.measurable
        for h in derivation.horizons
        for d in DIRECTIONS
    ]
    new = tuple(cell for cell in planned if cell not in held)
    return Increment(derivation, len(held), new)


def read_recorded(
    conn: Any, tf: str, resume: tuple[str, str, Sequence[str]] | None = None
) -> set[Cell]:
    """The counted cells of `tf` in the ledger: evidence, real, not a result-less failure.
    `resume` is (commit, corpus run, planned columns): rows written at that commit, since that run
    was created, by a block of exactly those columns are left out, since they belong to the record
    being resumed. An earlier run's rows are recorded cells whatever their commit and columns: its
    panels hash into another spec, so measuring them again is a new look."""
    params = [f"{SWEEP_SPEC_PATH_PREFIX}/{tf}\\_%"]
    other_commit = ""
    if resume:
        commit, run_id, names = resume
        other_commit = (
            " AND NOT (code_commit = %s AND spec_blob::jsonb -> 'feature_names' = %s::jsonb"
            " AND COALESCE(started_at >= (SELECT created_at FROM corpus_run WHERE run_id = %s),"
            " false))"
        )
        params += [commit, json.dumps(sorted(names)), run_id]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT c.name, r.spec_path FROM concept_registry c JOIN ("
            "SELECT run_id, concept_id, spec_path FROM research_run "
            "WHERE kind = 'evidence' AND mode = 'real' AND spec_path LIKE %s "
            f"AND NOT ({RESULTLESS_FAILURE_SQL} AND NOT EXISTS "
            "(SELECT 1 FROM research_run_series s WHERE s.run_id = research_run.run_id))"
            f"{other_commit}) r ON r.concept_id = c.concept_id",
            params,
        )
        return parse_recorded(tf, cur.fetchall())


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


def report_increment(increments: Sequence[Increment]) -> str:
    lines = []
    for inc in increments:
        d = inc.derivation
        lines.append(
            f"{d.tf}: new_looks {inc.new_looks} of the plan's {d.n_looks} "
            f"({inc.recorded_cells} cells recorded); {len(inc.features)} columns with an "
            f"unrecorded cell, horizons {list(d.horizons)}"
        )
        if inc.recorded_outside_plan:
            lines.append(
                f"  {inc.recorded_outside_plan} recorded cells are outside the plan "
                "(a column or horizon the pin no longer measures); they stay counted"
            )
        if inc.partial:
            lines.append(f"  PARTIAL (some cells recorded, read before declaring): {inc.partial}")
        lines.append(f"  --features {' '.join(inc.features)}")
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
    parser.add_argument(
        "--features",
        type=lambda v: [f for f in v.split(",") if f],
        help="plan these columns only (comma separated), as the recorder's --features does",
    )
    parser.add_argument(
        "--resume-commit",
        help="with --exclude-recorded and --resume-run: that run's rows at this commit stay in "
        "the batch",
    )
    parser.add_argument(
        "--resume-run",
        help="the corpus run being resumed (with --resume-commit): earlier rows are recorded cells",
    )
    parser.add_argument(
        "--exclude-recorded",
        action="store_true",
        help="count only the cells the ledger does not hold (the increment of a --features record)",
    )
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
    if bool(args.resume_commit) != bool(args.resume_run):
        print("sweep_nlooks: --resume-commit and --resume-run go together", file=sys.stderr)
        return 2
    import psycopg

    from src.config.settings import Settings

    try:
        # stdout is the report alone: the imported readers log to stdout, and the launcher parses --json
        with contextlib.redirect_stdout(sys.stderr):
            with psycopg.connect(Settings().database_url, autocommit=True) as conn:
                stored, concepts, apr = read_inputs(conn, args.feature_table)
            plan = resolve_plan(args.tf, args.horizons, apr)
            if args.features is not None:
                wanted = set(args.features)
                stored = [n for n in stored if n in wanted]
            registry = default_registry()
            derivations = [derive(tf, hz, stored, concepts, registry) for tf, hz in plan]
            increments = []
            if args.exclude_recorded:
                with psycopg.connect(Settings().database_url, autocommit=True) as conn:
                    increments = [
                        exclude_recorded(
                            d,
                            read_recorded(
                                conn,
                                d.tf,
                                (
                                    (args.resume_commit, args.resume_run, d.measurable)
                                    if args.resume_commit
                                    else None
                                ),
                            ),
                        )
                        for d in derivations
                    ]
    except (KeyError, ValueError, psycopg.Error) as error:
        print(f"sweep_nlooks: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if args.exclude_recorded:
        if args.json:
            print(
                json.dumps(
                    [
                        {
                            "tf": i.derivation.tf,
                            "new_looks": i.new_looks,
                            "plan_n_looks": i.derivation.n_looks,
                            "horizons": list(i.derivation.horizons),
                            "recorded_cells": i.recorded_cells,
                            "features": list(i.features),
                            "partial": list(i.partial),
                        }
                        for i in increments
                    ],
                    indent=1,
                )
            )
        else:
            print(report_increment(increments))
    elif args.json:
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
