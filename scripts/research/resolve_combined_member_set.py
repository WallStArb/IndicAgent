"""Resolve the combined-feature book's member set from the registry (todo 442).

    bash scripts/ops/member_set_launch.sh <batch_worktree> <capture.json>   (the database reads)

`capture.json` is the file `capture_member_memory.py` writes; the resolver reads its
`member_memory_sessions` map and the provenance `config_projection_hash` it was captured under
(R18: the stored 1d batches' config the runner reads; a capture without it is refused), which
it writes into the member-set file for the spec generator's pin. The map holds each candidate
column's member memory in sessions: the column's reach (`feature_memory_bars`) plus
`max_age_rows`, the member's `declared_memory_rows` at 1d and the one definition the tau
classes and L use (lead ruling R8, 2026-12-07). Any other shape is refused, so the capture's
`reach_bars` (one session short) can never be read as member memory. The candidates are the
stored 1d columns the sweep recorder's admission rules admit (plan 2, T1: prereg 4.1's rule with "recorded on
0380ad27" replaced by "admitted on the landed registry"). The resolver refuses, loudly, a
candidate the kernel registry does not know, one the recorder refuses
(`ic_sweep_recorder._inadmissible`) and one with no stored 1d row. The columns
`concept_registry.is_control` flags are dropped (never a name list). Each member's origin is its
kernel registry origin. The names, memories, origins, count and longest memory are written to
research/certificates/e17_member_set_ridge_multi.json, which the battery cells, its admission
check and the certificate read (null_battery_combined_features.active_member_set). Run it on the
landed head before the battery; commit the file with the certificate.

The stored-row probe reads presence only (`IS NOT NULL`), no value: it is not a look. It is a
full-table scan per column of the feature table, so it runs only in the heavy slot: through
scripts/ops/member_set_launch.sh (host_gate, then run_guarded; scripts/ops/heavy_jobs.txt lists
it), and the database path refuses when that launcher did not start it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Callable, Collection, Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.intelligence.research import null_battery_combined_features as battery  # noqa: E402

_CONTROLS_SQL = """
SELECT name FROM concept_registry
WHERE domain = 'feature' AND is_control AND name = ANY($1::text[])
"""
_TABLE_COLUMNS_SQL = """
SELECT column_name FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = $1 AND column_name = ANY($2::text[])
"""
_TF = "1d"
MEMORY_KEY = "member_memory_sessions"  # the capture file's member-memory map
# The provenance projection hash the memories were captured under (capture header, R18); the
# member-set file carries it and the spec generator pins every member to it.
PROJECTION_KEY = "config_projection_hash"
# run_guarded's stage label for this job (scripts/ops/member_set_launch.sh); its environment
# carries it, so the database path can refuse a start outside the heavy slot.
GUARDED_STAGE = "member_set"


def read_capture(raw) -> tuple[dict[str, int], str]:
    """(member-memory map, provenance projection hash) of a capture file
    (`capture_member_memory.py`), or ValueError for any other shape: a flat map does not say
    whether it holds reach or member memory, and a capture without the projection hash it was
    taken under is a code-defaults capture the runner would refuse (lead ruling R18)."""
    if not isinstance(raw, dict) or not isinstance(raw.get(MEMORY_KEY), dict):
        raise ValueError(
            f"the memory file must be capture_member_memory.py's output with a {MEMORY_KEY!r} map "
            "(member memory: reach plus max_age_rows); a flat map or a reach map is refused"
        )
    projection_hash = (raw.get("_header") or {}).get(PROJECTION_KEY)
    if not isinstance(projection_hash, str) or not projection_hash:
        raise ValueError(
            f"the capture names no {PROJECTION_KEY}: it was not taken under the stored 1d "
            "batches' provenance config the runner reads (R18); rerun capture_member_memory.py"
        )
    return {k: int(v) for k, v in raw[MEMORY_KEY].items()}, projection_hash


def require_heavy_slot(guarded_stage: str) -> None:
    """Refuse the database reads unless member_set_launch.sh started this job under run_guarded
    (`Settings.guarded_stage`, the GUARDED_STAGE label run_guarded exports)."""
    if guarded_stage != GUARDED_STAGE:
        raise SystemExit(
            "the stored-row probe scans the feature table once per column: run it in the heavy "
            "slot, bash scripts/ops/member_set_launch.sh <batch_worktree> <capture.json>"
        )


def resolve(
    memory: Mapping[str, int],
    *,
    controls: Collection[str],
    origins: Mapping[str, str],
    stored: Collection[str],
    inadmissible: Collection[str],
) -> battery.MemberSet:
    """The member set of the candidates, or ValueError naming every refused column. `origins`
    holds the kernel registry's origin of every column it knows (a missing column is unknown),
    `stored` the candidates with at least one stored 1d row, `inadmissible` the candidates the
    recorder refuses. Controls are dropped by their registry flag."""
    refused, held = set(inadmissible), set(stored)
    problems = []
    for label, bad in (
        ("not in the kernel registry", [c for c in memory if c not in origins]),
        ("refused by the sweep recorder", [c for c in memory if c in refused]),
        ("with no stored 1d row", [c for c in memory if c not in held]),
    ):
        if bad:
            problems.append(f"{len(bad)} candidate(s) {label}: {sorted(bad)[:10]}")
    if problems:
        raise ValueError("; ".join(problems))
    return battery.member_set_from_registry(memory, controls, origins)


def write(
    member_set: battery.MemberSet, out: Path, *, candidates: int, controls, projection_hash: str
) -> None:
    body = {
        **member_set.to_json(),
        "candidates": candidates,
        "controls_excluded": sorted(controls),
        PROJECTION_KEY: projection_hash,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")


def registry_origins(columns: Collection[str], registry) -> dict[str, str]:
    """{column: kernel origin} for the columns the kernel registry knows."""
    from src.intelligence.features.contract.registry import KernelRegistryError

    out = {}
    for c in columns:
        try:
            out[c] = registry.by_output(c).origin
        except KernelRegistryError:
            continue
    return out


def recorder_inadmissible(columns: Collection[str], registry) -> set[str]:
    """The sweep recorder's own refusals (path dependent, a pass-through of a path-dependent
    builder, regime origin)."""
    from services.ic_sweep_recorder import _inadmissible

    return _inadmissible(list(columns), registry)


async def registry_reads(
    dsn: str, columns: list[str], allowed: Collection[str]
) -> tuple[set[str], set[str]]:
    """(controls, stored): the is_control flags, and the columns with at least one non-null 1d
    row in the feature table (presence only, one EXISTS probe a column). Only a column in
    `allowed` (the registry's feature columns, the research SQL allow-list) and in the table's
    catalog is ever quoted into SQL."""
    from src.core.database_manager import connect_with_codecs
    from src.intelligence.research.feature_inputs import FEATURE_TABLE

    conn = await connect_with_codecs(dsn)
    try:
        controls = {r["name"] for r in await conn.fetch(_CONTROLS_SQL, columns)}
        known = {
            r["column_name"] for r in await conn.fetch(_TABLE_COLUMNS_SQL, FEATURE_TABLE, columns)
        }
        stored = set()
        for c in sorted(known & set(allowed)):  # allow-listed and in the catalog
            probe = (
                f'SELECT EXISTS (SELECT 1 FROM {FEATURE_TABLE} WHERE tf = $1 AND "{c}" IS NOT NULL)'
            )
            if await conn.fetchval(probe, _TF):
                stored.add(c)
        return controls, stored
    finally:
        await conn.close()


def main(argv: list[str] | None = None, reads: Callable | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture_json", help="capture_member_memory.py's output")
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--out", default=None, help="default: the battery's MEMBER_SET_PATH")
    args = parser.parse_args(argv)
    memory, projection_hash = read_capture(json.loads(Path(args.capture_json).read_text()))
    columns = sorted(memory)
    from src.intelligence.features.contract.registry import default_registry

    registry = default_registry()
    if reads is None:
        from src.config.settings import Settings

        settings = Settings()
        require_heavy_slot(settings.guarded_stage)
        dsn = args.dsn or settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
        allowed = registry.feature_columns()
        controls, stored = asyncio.run(registry_reads(dsn, columns, allowed))
    else:
        controls, stored = reads(columns)
    member_set = resolve(
        memory,
        controls=controls,
        origins=registry_origins(columns, registry),
        stored=stored,
        inadmissible=recorder_inadmissible(columns, registry),
    )
    out = Path(args.out) if args.out else battery._CODE_ROOT / battery.MEMBER_SET_PATH
    write(
        member_set,
        out,
        candidates=len(memory),
        controls=controls,
        projection_hash=projection_hash,
    )
    print(f"{member_set.members} members, longest memory {member_set.max_member_memory}: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
