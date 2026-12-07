"""Capture declared member memories under the default APR windows (todo 442, plan 2 T2).

    .venv/bin/python scripts/research/capture_member_memory.py <names.txt> <out.json> --pin <sha>

`names.txt` holds one column a line. The file carries two maps under names that say which is
which (plan 2 nit b, 2026-12-07): `reach_bars`, each column's reach
`feature_inputs.column_memory_bars(column, config, default_registry(), "1d")` in 1d bars, and
`member_memory_sessions`, the member memory the tau classes, the member set and L use (lead
ruling R8): the reach through `member_memory.feature_member_memory_sessions` at the certified
route (1d source and book, `max_age_rows` 1, no smoothing, no slot history), which is the
reach plus `max_age_rows`. The resolver (`resolve_combined_member_set.py`) reads
`member_memory_sessions` from this file and refuses any other shape. The default config
is `FeatureFactoryConfig.from_values` with every key at its default, never the live
`config_state`. No return, target or stored
value is read: the input is a list of names (the 199 non-control concepts the 1d sweep recorded,
read from `research_run` joined to `concept_registry`, names only). `--pin` names the commit
whose registry the capture stands for; the fixture's header records it, the capture's own commit
and the name source.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import typing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.intelligence.features.contract.registry import default_registry  # noqa: E402
from src.intelligence.features.feature_factory_config import FeatureFactoryConfig  # noqa: E402
from src.intelligence.features.kernels._hmm import HmmConfig  # noqa: E402
from src.intelligence.research import provenance  # noqa: E402
from src.intelligence.research.feature_inputs import column_memory_bars  # noqa: E402
from src.intelligence.research.member_memory import feature_member_memory_sessions  # noqa: E402

# The certified member route (null_battery_combined_features.member_route_mismatch): a stored 1d
# column on a 1d book, max_age_rows 1, unsmoothed, no slot history.
_ROUTE = dict(
    source_bars_per_session=1,
    max_age_rows=1,
    smoothing_half_life=None,
    slot_history_sessions=0,
    book_bars_per_session=1,
)


def _config(hmm_sample: dict) -> FeatureFactoryConfig:
    """Every feature window at its default. The HMM keys have no default by design (they move
    regime labels only); they are filled with a placeholder, and `capture` proves the memories
    do not depend on it."""
    hints = typing.get_type_hints(HmmConfig)
    hmm = {f.metadata["apr_key"]: hmm_sample[hints[f.name]] for f in dataclasses.fields(HmmConfig)}
    return FeatureFactoryConfig.from_values(lambda key, default: hmm.get(key, default))


# Two HMM placeholders: the capture runs under both and refuses if a memory moves.
_HMM_SAMPLES = ({int: 3, float: 0.25, str: "diag"}, {int: 7, float: 0.75, str: "full"})


def capture(names: list[str], registry) -> dict[str, int]:
    runs = [
        {n: int(column_memory_bars(n, _config(sample), registry, "1d")) for n in sorted(names)}
        for sample in _HMM_SAMPLES
    ]
    if runs[0] != runs[1]:
        moved = sorted(n for n in runs[0] if runs[0][n] != runs[1][n])
        raise SystemExit(f"declared memory depends on the HMM placeholder: {moved[:10]}")
    return runs[0]


def member_memory(reach: dict[str, int]) -> dict[str, int]:
    """Each column's member memory at the certified route, from its reach (the runner's own
    member-memory function, never the sum written out)."""
    return {
        n: feature_member_memory_sessions(source_memory_bars=r, **_ROUTE) for n, r in reach.items()
    }


def effective(names: list[str], registry) -> dict[str, int]:
    config = _config(_HMM_SAMPLES[0])
    return {
        n: int(registry.effective_memory_bars(registry.by_output(n).name, config))
        for n in sorted(names)
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names")
    parser.add_argument("out")
    parser.add_argument("--pin", required=True, help="the commit whose registry this stands for")
    parser.add_argument("--source", default="", help="where the names came from")
    args = parser.parse_args(argv)
    names = [ln.strip() for ln in Path(args.names).read_text().splitlines() if ln.strip()]
    head = provenance.head_commit(provenance.repo_root(Path(__file__).parent))
    registry = default_registry()
    body = {
        "_header": {
            "script": "scripts/research/capture_member_memory.py",
            "captured_at_commit": head,
            "registry_pin": args.pin,
            "config": "FeatureFactoryConfig.from_values at every default (no config_state read)",
            "names_source": args.source,
        },
        "reach_bars": (reach := capture(names, registry)),
        "member_memory_sessions": member_memory(reach),
        # The kernel's effective memory alone (a builder pass-through declares 0), without the
        # definition warmup feature_memory_bars adds (todo 674). Kept beside the declared
        # memory because the prereg's tau histogram was computed from this one (plan 2 T2).
        "effective_memory_bars": effective(names, registry),
    }
    Path(args.out).write_text(json.dumps(body, indent=1, sort_keys=True) + "\n")
    print(f"{len(names)} columns: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
