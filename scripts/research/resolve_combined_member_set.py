"""Resolve the combined-feature book's member set from the registry (todo 442).

    .venv/bin/python scripts/research/resolve_combined_member_set.py <memory.json> [--dsn <dsn>]

`memory.json` maps each candidate member column to its declared memory in sessions (what the
landed spec generator reads from `feature_memory_bars`). The columns `concept_registry.is_control`
flags are dropped (never a name list); the member count and the longest memory that remain are
written to research/certificates/e17_member_set_ridge_multi.json, which the battery cells, its
admission check and the certificate read (null_battery_combined_features.active_member_set).
Run it on the landed head before the battery; commit the file with the certificate.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402
from src.intelligence.research import null_battery_combined_features as battery  # noqa: E402

_CONTROLS_SQL = """
SELECT name FROM concept_registry
WHERE domain = 'feature' AND is_control AND name = ANY($1::text[])
"""


async def registry_controls(dsn: str, columns: list[str]) -> set[str]:
    conn = await connect_with_codecs(dsn)
    try:
        return {r["name"] for r in await conn.fetch(_CONTROLS_SQL, columns)}
    finally:
        await conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("memory_json")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()
    memory = {k: int(v) for k, v in json.loads(Path(args.memory_json).read_text()).items()}
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    controls = asyncio.run(registry_controls(dsn, sorted(memory)))
    member_set = battery.member_set_from_registry(memory, controls)
    out = battery._CODE_ROOT / battery.MEMBER_SET_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "members": member_set.members,
                "max_member_memory": member_set.max_member_memory,
                "candidates": len(memory),
                "controls_excluded": sorted(controls),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    print(f"{member_set.members} members, longest memory {member_set.max_member_memory}: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
