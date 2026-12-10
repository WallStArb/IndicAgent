"""Capture declared member memories under the stored 1d batches' config (todo 442, plan 2 T2).

    .venv/bin/python scripts/research/capture_member_memory.py <names.txt> <out.json> \
        --pin <sha> --config-projection-hash <hash>

`names.txt` holds one column a line. The file carries two maps under names that say which is
which (plan 2 nit b, 2026-12-07): `reach_bars`, each column's reach
`feature_inputs.column_memory_bars(column, config, default_registry(), "1d")` in 1d bars, and
`member_memory_sessions`, the member memory the tau classes, the member set and L use (lead
ruling R8): the reach through `member_memory.feature_member_memory_sessions` at the certified
route (1d source and book, `max_age_rows` 1, no smoothing, no slot history), which is the
reach plus `max_age_rows`. The resolver (`resolve_combined_member_set.py`) reads
`member_memory_sessions` from this file and refuses any other shape.

The config is the one the runner reads (lead ruling R18): the stored 1d `feature_vectors`
batches' provenance, through the runner's own reader, `feature_inputs.PROVENANCE_SQL`, then
`feature_inputs.provenance_pin` (one code key, one FeatureFactoryConfig projection, the pin
equal to its hash), then `feature_inputs.feature_config`. Never the code defaults and never
`config_state`. `--config-projection-hash` is the pin the generator writes into every member;
the capture refuses when the stored projection's hash differs. The pin is judged over every
completed batch the panel span returns: the symbols are the union of the batches' symbols and
the span starts at the latest batch start, so every returned batch is a covering batch and must
agree (at least as strict as any span the runner reads). The header records the projection
and its hash, so a test rebuilds the config without a database (`feature_config` re-checks the
hash). The one read is that SELECT of provenance rows: no return, target or feature value.
`--pin` names the commit whose registry the capture stands for.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.research.generate_combined_feature_spec import (  # noqa: E402
    END_EXCLUSIVE,
    PANEL_START,
)
from src.intelligence.features.contract.registry import default_registry  # noqa: E402
from src.intelligence.features.feature_factory_config import FeatureFactoryConfig  # noqa: E402
from src.intelligence.research import feature_inputs, provenance  # noqa: E402
from src.intelligence.research.member_memory import feature_member_memory_sessions  # noqa: E402

TF = "1d"
# The certified member route (null_battery_combined_features.member_route_mismatch): a stored 1d
# column on a 1d book, max_age_rows 1, unsmoothed, no slot history.
_ROUTE = dict(
    source_bars_per_session=1,
    max_age_rows=1,
    smoothing_half_life=None,
    slot_history_sessions=0,
    book_bars_per_session=1,
)


def _day(d) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def provenance_block(batches: Iterable[Mapping[str, Any]], pin: str) -> dict:
    """The runner's provenance block over every given batch (`provenance_pin`), or its refusal."""
    rows = list(batches)
    if not rows:
        raise feature_inputs.FeatureInputRefused(f"no completed {TF} provenance batch (B1f)")
    return feature_inputs.provenance_pin(
        rows,
        symbols=sorted({s for b in rows for s in b["symbols"]}),
        span_start=max(b["range_start"] for b in rows),
        span_end=_day(END_EXCLUSIVE),
        pinned_config_projection_hash=pin,
    )


def config_of(block: Mapping[str, Any]) -> FeatureFactoryConfig:
    """The runner's one config for a provenance block (the hash is re-checked)."""
    return feature_inputs.feature_config(block)


async def read_batches(dsn: str) -> list[dict]:
    """The completed 1d feature batches over the panel span (the runner's provenance SQL)."""
    from src.intelligence.research.snapshot import read_only_pool

    pool = await read_only_pool(dsn)
    try:
        rows = await pool.fetch(
            feature_inputs.PROVENANCE_SQL,
            feature_inputs.FEATURE_TABLE,
            TF,
            _day(PANEL_START),
            _day(END_EXCLUSIVE),
        )
    finally:
        await pool.close()
    return [dict(r) for r in rows]


def capture(names: list[str], registry, config: FeatureFactoryConfig) -> dict[str, int]:
    return {
        n: int(feature_inputs.column_memory_bars(n, config, registry, TF)) for n in sorted(names)
    }


def member_memory(reach: dict[str, int]) -> dict[str, int]:
    """Each column's member memory at the certified route, from its reach (the runner's own
    member-memory function, never the sum written out)."""
    return {
        n: feature_member_memory_sessions(source_memory_bars=r, **_ROUTE) for n, r in reach.items()
    }


def effective(names: list[str], registry, config: FeatureFactoryConfig) -> dict[str, int]:
    return {
        n: int(registry.effective_memory_bars(registry.by_output(n).name, config))
        for n in sorted(names)
    }


def body(names: list[str], block: Mapping[str, Any], header: Mapping[str, str]) -> dict:
    """The capture file for `names` under the block's config (pure)."""
    registry, config = default_registry(), config_of(block)
    return {
        "_header": {
            **header,
            "config": "the stored 1d batches' provenance projection (lead ruling R18)",
            "config_projection_hash": block["projection_hash"],
            "config_projection": block["projection"],
        },
        "reach_bars": (reach := capture(names, registry, config)),
        "member_memory_sessions": member_memory(reach),
        # The kernel's effective memory alone (a builder pass-through declares 0), without the
        # definition warmup feature_memory_bars adds (todo 674). Kept beside the declared
        # memory because the prereg's tau histogram was computed from this one (plan 2 T2).
        "effective_memory_bars": effective(names, registry, config),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names")
    parser.add_argument("out")
    parser.add_argument("--pin", required=True, help="the commit whose registry this stands for")
    parser.add_argument(
        "--config-projection-hash", required=True, help="the members' provenance pin"
    )
    parser.add_argument("--source", default="", help="where the names came from")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args(argv)
    names = [ln.strip() for ln in Path(args.names).read_text().splitlines() if ln.strip()]
    if args.dsn is None:
        from src.config.settings import Settings

        dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    else:
        dsn = args.dsn
    block = provenance_block(asyncio.run(read_batches(dsn)), args.config_projection_hash)
    header = {
        "script": "scripts/research/capture_member_memory.py",
        "captured_at_commit": provenance.head_commit(provenance.repo_root(Path(__file__).parent)),
        "registry_pin": args.pin,
        "names_source": args.source,
    }
    Path(args.out).write_text(
        json.dumps(body(names, block, header), indent=1, sort_keys=True) + "\n"
    )
    print(f"{len(names)} columns under {block['projection_hash']}: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
