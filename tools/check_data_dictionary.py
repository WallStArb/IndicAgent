#!/usr/bin/env python3
"""Data dictionary check: every public kernel output has a unified concept registry row with a description.

The kernel registry (`default_registry()`) declares the outputs; `concept_registry` (UCR, domain
`feature`) holds each feature's definition, status and group. This tool compares them and fails on
a gap that is not in the committed baseline, so the baseline only shrinks:

- a public kernel output (a name not starting with an underscore; underscore outputs are
  intermediates and masks that need no row) with no UCR row;
- a UCR row whose live output has a description shorter than `MIN_DESCRIPTION_CHARS`.

Two guards, two jobs. The committed snapshot `docs/reference/data-dictionary.json` (the UCR feature rows
with their kernel and inputs) and its rendered page `docs/reference/data-dictionary.md` are checked
offline by a CI unit test, which guards NEW kernel outputs only: a public output absent from the
snapshot, or with a description under the floor, fails until its UCR row exists and the page is
regenerated. `--live` guards STALENESS: it compares the snapshot with the live UCR rows and fails on any
difference, so run it at every landing that touches UCR feature rows or kernels.

Usage:
    python tools/check_data_dictionary.py --live                    # compare with the live database
    python tools/check_data_dictionary.py --live --report           # print every gap
    python tools/check_data_dictionary.py --live --update-baseline  # shrink the baseline (never grows it)
    python tools/check_data_dictionary.py --live --init-baseline    # first baseline only (refuses if it exists)
    python tools/check_data_dictionary.py --live --write-page       # regenerate the snapshot and page (refuses an empty read)

Exit codes: 0 clean; 1 a gap outside the baseline, or a baseline entry that is no longer a gap (run
--update-baseline); 2 usage or a refusal (the baseline would grow or be written empty from an empty
read, a missing or malformed baseline); 3 environment failure (registry import or database). The
database read is read only. Offline (no `--live`) the tool only validates the baseline file; the
comparison itself needs the registry rows, which live in the database.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = REPO_ROOT / "tools" / "data_dictionary_baseline.json"
SNAPSHOT_PATH = REPO_ROOT / "docs" / "reference" / "data-dictionary.json"
PAGE_PATH = REPO_ROOT / "docs" / "reference" / "data-dictionary.md"

# Shortest description that says more than the feature's own name or a bare formula. A
# preregistered-style constant of this tool, not an APR key: it is a hygiene floor for the
# dictionary, not a research threshold. Measured 2026-12-19: the 73 restated names and bare
# formulas (for example 'CCI at mid scale', '(C-O)/(H-L)') are all under it; a row at or over
# it states what the output measures.
MIN_DESCRIPTION_CHARS = 25

EXIT_GAP = 1  # a gap outside the baseline, or a baseline entry that is no longer a gap
EXIT_REFUSED = 2  # usage, a refusal, or a missing or malformed baseline
EXIT_ENVIRONMENT = 3  # registry import or database failure

MISSING_ROW = "missing_row"
THIN_DESCRIPTION = "thin_description"
# A deprecated row whose output is still computed: the registry says retired, the code says live.
DEPRECATED_BUT_LIVE = "deprecated_but_live"
GAP_KINDS = (MISSING_ROW, THIN_DESCRIPTION, DEPRECATED_BUT_LIVE)
DEPRECATED = "deprecated"

# Public kernel outputs that deliberately have no UCR feature row: categorical regime labels, not
# measured features. A row would make the IC sweep recorder treat the column as registered
# (`ic_sweep_recorder._admitted`: a column with a feature row is admitted, one without is
# excluded), which changes what the next counted sweep records. Decision 2026-12-19 (todo 806a):
# revisit with the key-move batch or when a counted test reads them. The tool fails when an entry
# gains a row or loses its output, so the list cannot rot.
LABEL_OUTPUTS_WITHOUT_ROW = frozenset({"regime", "regime_volatility"})

_UCR_FEATURE_SQL = (
    "SELECT name, description, status FROM concept_registry WHERE domain = 'feature' ORDER BY name"
)


@dataclass(frozen=True)
class Gap:
    kind: str
    name: str


def is_public(output: str) -> bool:
    """Underscore-prefixed outputs are intermediates and masks: no dictionary row needed."""
    return not output.startswith("_")


def find_gaps(outputs: set[str], rows: Mapping[str, tuple[str, str]]) -> list[Gap]:
    """Gaps between kernel outputs and UCR rows. `rows` maps a feature name to (description, status).

    A public output with no row is a `missing_row`; a row whose output is live (public or not)
    and whose description is shorter than the floor is a `thin_description`; a deprecated row
    whose output is live is `deprecated_but_live`. A row with no live output (a deprecated
    feature) is never a gap.
    """
    gaps = [
        Gap(MISSING_ROW, o)
        for o in sorted(outputs)
        if is_public(o) and o not in rows and o not in LABEL_OUTPUTS_WITHOUT_ROW
    ]
    for name, (description, status) in sorted(rows.items()):
        if name not in outputs:
            continue
        if len((description or "").strip()) < MIN_DESCRIPTION_CHARS:
            gaps.append(Gap(THIN_DESCRIPTION, name))
        if status == DEPRECATED:
            gaps.append(Gap(DEPRECATED_BUT_LIVE, name))
    return gaps


def stale_allowlist(outputs: set[str], rows: Mapping[str, tuple[str, str]]) -> list[str]:
    """Allow-list entries that are no longer a public output with no row (so the list cannot rot)."""
    return sorted(
        name
        for name in LABEL_OUTPUTS_WITHOUT_ROW
        if name not in outputs or not is_public(name) or name in rows
    )


def load_baseline(
    path: Path = BASELINE_PATH, *, allow_missing: bool = False
) -> dict[str, set[str]]:
    """The committed baseline: a JSON object of gap kind -> list of names. A missing file is an
    error unless `allow_missing` (only `--init-baseline`)."""
    if not path.exists():
        if allow_missing:
            return {kind: set() for kind in GAP_KINDS}
        raise ValueError(f"{path} is missing (only --init-baseline may create it)")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    unknown = set(data) - set(GAP_KINDS)
    if unknown:
        raise ValueError(f"{path}: unknown gap kinds {sorted(unknown)}")
    for kind, names in data.items():
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError(f"{path}: {kind} must be a list of strings")
    return {kind: set(data.get(kind, [])) for kind in GAP_KINDS}


def new_gaps(gaps: list[Gap], baseline: Mapping[str, set[str]]) -> list[Gap]:
    """Gaps the baseline does not hold: the failures."""
    return [g for g in gaps if g.name not in baseline.get(g.kind, set())]


def resolved(gaps: list[Gap], baseline: Mapping[str, set[str]]) -> dict[str, list[str]]:
    """Baseline entries that are no longer gaps: the baseline can shrink by these."""
    current = {(g.kind, g.name) for g in gaps}
    return {
        kind: sorted(name for name in baseline.get(kind, set()) if (kind, name) not in current)
        for kind in GAP_KINDS
    }


def shrunk_baseline(gaps: list[Gap], baseline: Mapping[str, set[str]]) -> dict[str, list[str]]:
    """The baseline with its resolved entries removed; raises if a gap is outside it (never grows)."""
    outside = new_gaps(gaps, baseline)
    if outside:
        raise ValueError(
            "the baseline only shrinks; gaps outside it: "
            + ", ".join(f"{g.kind}:{g.name}" for g in outside)
        )
    current = {(g.kind, g.name) for g in gaps}
    return {
        kind: sorted(name for name in baseline.get(kind, set()) if (kind, name) in current)
        for kind in GAP_KINDS
    }


def initial_baseline(gaps: list[Gap]) -> dict[str, list[str]]:
    """The first baseline: every current gap. Written once, by `--init-baseline`."""
    return {kind: sorted(g.name for g in gaps if g.kind == kind) for kind in GAP_KINDS}


# The registries and what each owns (one line each; the glossary and `.claude/rules/registries.md` rule).
REGISTRY_INDEX = (
    (
        "APR",
        "`config_schema`, `config_state` (ConfigService)",
        "tunable parameters: thresholds, weights, periods, counts",
    ),
    (
        "ITR",
        "`tag_vocabulary`, `instrument_tags`",
        "what an instrument is or how it behaves (tags, human and empirical)",
    ),
    ("CVR", "`controlled_vocabulary` (VocabularyService)", "valid codes per namespace"),
    (
        "SCH",
        "`classification_node`, `instrument_classification`",
        "point-in-time asset class, sector and industry",
    ),
    (
        "UCR",
        "`concept_registry`",
        "the definition and lifecycle of features, families, members and books",
    ),
    (
        "Kernel registry",
        "`default_registry()` (`src/intelligence/features/kernels/`)",
        "the compute contract of a feature: inputs, memory, warmup",
    ),
    (
        "Glossary",
        "`docs/foundation/glossary.md`",
        "one definition per domain term and its banned synonyms (`tools/check_glossary.py`)",
    ),
)


def build_snapshot(
    today: str,
    n_kernels: int,
    n_public: int,
    kernel_of: Mapping[str, tuple[str, tuple[str, ...]]],
    rows: Mapping[str, tuple[str, str, str | None]],
) -> dict:
    """The committed snapshot: one entry per UCR feature row, sorted, with a generated-from header."""
    features = []
    for name in sorted(rows):
        description, status, group = rows[name]
        kernel, inputs = kernel_of.get(name, ("", ()))
        features.append(
            {
                "name": name,
                "group": group or "",
                "status": status,
                "kernel": kernel,
                "inputs": list(inputs),
                "description": description,
            }
        )
    return {
        "generated": {
            "date": today,
            "registry_kernels": n_kernels,
            "public_outputs": n_public,
            "ucr_feature_rows": len(features),
        },
        "features": features,
    }


def render_page(snapshot: Mapping) -> str:
    """The dictionary page, rendered only from the snapshot (a test pins page == render(snapshot))."""
    g = snapshot["generated"]
    lines = [
        "# Data dictionary",
        "",
        f"Generated {g['date']} by `tools/check_data_dictionary.py --live --write-page` from the live unified concept "
        f"registry ({g['ucr_feature_rows']} feature rows) and the kernel registry ({g['registry_kernels']} kernels, "
        f"{g['public_outputs']} public outputs). Do not edit by hand; the machine-readable copy is "
        "`data-dictionary.json`.",
        "",
        "## Registries",
        "",
        "| Registry | Where | Owns |",
        "|---|---|---|",
    ]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in REGISTRY_INDEX]
    lines += [
        "",
        "## Features",
        "",
        "| Feature | Group | Status | Kernel | Inputs | Definition |",
        "|---|---|---|---|---|---|",
    ]
    for f in snapshot["features"]:
        inputs = ", ".join(f["inputs"])
        lines.append(
            f"| `{f['name']}` | {f['group']} | {f['status']} | {f['kernel']} | {inputs} | "
            f"{f['description'].replace('|', chr(92) + '|')} |"
        )
    return "\n".join(lines) + "\n"


def snapshot_gaps(snapshot: Mapping, outputs: set[str]) -> list[Gap]:
    """The CI unit gate: public outputs absent from the snapshot or thin in it (label outputs exempt)."""
    rows = {f["name"]: (f["description"], f["status"]) for f in snapshot["features"]}
    return find_gaps(outputs, rows)


def snapshot_differs(snapshot: Mapping, rows: Mapping[str, tuple[str, str]]) -> list[str]:
    """Names whose (description, status) differ between the snapshot and the live rows (or are on one side only)."""
    snap = {f["name"]: (f["description"], f["status"]) for f in snapshot["features"]}
    return sorted(
        n
        for n in set(snap) | set(rows)
        if snap.get(n) != tuple(rows.get(n, ())) or n not in snap or n not in rows
    )


def load_live_details() -> tuple[int, dict, dict]:
    """(kernel count, output -> (kernel, inputs), name -> (description, status, group)) for the page."""
    import psycopg  # noqa: PLC0415

    from src.config.settings import Settings  # noqa: PLC0415
    from src.intelligence.features.contract.registry import default_registry  # noqa: PLC0415

    kernels = default_registry().kernels
    kernel_of = {o: (k.name, tuple(k.inputs)) for k in kernels for o in k.outputs}
    with psycopg.connect(
        Settings().database_url, options="-c default_transaction_read_only=on"
    ) as conn:
        rows = {
            name: (description, status, group)
            for name, description, status, group in conn.execute(
                "SELECT name, description, status, group_name FROM concept_registry "
                "WHERE domain = 'feature' ORDER BY name"
            )
        }
    return len(kernels), kernel_of, rows


def load_live() -> tuple[set[str], dict[str, tuple[str, str]]]:
    """(kernel outputs, UCR feature rows as name -> (description, status)) from the registry and the database."""
    import psycopg  # noqa: PLC0415 (only the live comparison needs a database)

    from src.config.settings import Settings  # noqa: PLC0415
    from src.intelligence.features.contract.registry import default_registry  # noqa: PLC0415

    outputs = {o for kernel in default_registry().kernels for o in kernel.outputs}
    with psycopg.connect(
        Settings().database_url, options="-c default_transaction_read_only=on"
    ) as conn:
        rows = {
            name: (description, status)
            for name, description, status in conn.execute(_UCR_FEATURE_SQL)
        }
    return outputs, rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", action="store_true", help="compare the registry with the database")
    ap.add_argument("--report", action="store_true", help="print every gap, baselined or not")
    ap.add_argument(
        "--update-baseline", action="store_true", help="remove resolved entries (never adds)"
    )
    ap.add_argument(
        "--init-baseline",
        action="store_true",
        help="write the first baseline (refuses if it exists)",
    )
    ap.add_argument(
        "--write-page",
        action="store_true",
        help="regenerate the snapshot and page from the live rows",
    )
    ap.add_argument("--baseline", type=Path, default=BASELINE_PATH)
    args = ap.parse_args(argv)

    if args.init_baseline and args.baseline.exists():
        print(
            f"{args.baseline} exists; the baseline only shrinks (use --update-baseline)",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    try:
        baseline = load_baseline(args.baseline, allow_missing=args.init_baseline)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"baseline refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    if not args.live:
        if args.report or args.update_baseline or args.init_baseline or args.write_page:
            print(
                "--report, --update-baseline, --init-baseline and --write-page need --live",
                file=sys.stderr,
            )
            return EXIT_REFUSED
        held = sum(len(v) for v in baseline.values())
        print(f"baseline valid: {held} held gap(s); the comparison needs --live")
        return 0

    sys.path.insert(0, str(REPO_ROOT))
    try:
        outputs, rows = load_live()
    except (
        Exception
    ) as exc:  # noqa: BLE001 (any import or database failure is an environment failure)
        print(f"environment failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT
    if not outputs or not rows:
        print(
            f"refused: the live read returned {len(outputs)} kernel outputs and {len(rows)} UCR feature rows",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    if args.write_page:
        import datetime  # noqa: PLC0415

        n_kernels, kernel_of, detail = load_live_details()
        if not detail or not kernel_of:
            print("refused: the live read is empty; no page written", file=sys.stderr)
            return EXIT_REFUSED
        public = sum(1 for o in kernel_of if is_public(o))
        snap = build_snapshot(
            datetime.datetime.now(datetime.UTC).date().isoformat(),
            n_kernels,
            public,
            kernel_of,
            detail,
        )
        SNAPSHOT_PATH.write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8")
        PAGE_PATH.write_text(render_page(snap), encoding="utf-8")
        print(f"page written: {len(snap['features'])} feature rows, {n_kernels} kernels")
        return 0
    rot = stale_allowlist(outputs, rows)
    if rot:
        print(
            f"FAILED: LABEL_OUTPUTS_WITHOUT_ROW entries gained a row or lost their output: {rot}",
            file=sys.stderr,
        )
        return EXIT_GAP
    gaps = find_gaps(outputs, rows)
    if args.report:
        for g in gaps:
            held = "held" if g.name in baseline.get(g.kind, set()) else "NEW"
            print(f"{held} {g.kind} {g.name}")
    if args.init_baseline:
        data = initial_baseline(gaps)
        args.baseline.write_text(
            json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"baseline created: {sum(len(v) for v in data.values())} held gap(s)")
        return 0
    if args.update_baseline:
        try:
            data = shrunk_baseline(gaps, baseline)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return EXIT_REFUSED
        args.baseline.write_text(
            json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"baseline written: {sum(len(v) for v in data.values())} held gap(s)")
        return 0
    if SNAPSHOT_PATH.exists():
        differs = snapshot_differs(json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8")), rows)
        if differs:
            print(
                f"FAILED: the committed snapshot differs from the live UCR rows ({len(differs)}): "
                f"{differs[:8]}; run --live --write-page",
                file=sys.stderr,
            )
            return EXIT_GAP
    outside = new_gaps(gaps, baseline)
    stale = {kind: names for kind, names in resolved(gaps, baseline).items() if names}
    if outside or stale:
        if outside:
            print(f"FAILED: {len(outside)} gap(s) outside the baseline", file=sys.stderr)
            for g in outside:
                print(f"  {g.kind}: {g.name}", file=sys.stderr)
        if stale:
            count = sum(len(v) for v in stale.values())
            print(
                f"FAILED: {count} baseline entr{'y' if count == 1 else 'ies'} no longer a gap; "
                "run --update-baseline",
                file=sys.stderr,
            )
        return EXIT_GAP
    print(f"OK: {len(gaps)} held gap(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
