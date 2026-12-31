"""Write the synthetic panel the ridge_multi book smoke runs on (todo 442, plan 2 T13).

    .venv/bin/python scripts/research/write_book_smoke_panel.py \\
        --book-spec research/specs/combined_features_book_h5.yaml \\
        --projection <capture.json> --out <dir> [--names 300]

Lead ruling 2026-12-07: the smoke runs at a small synthetic shape, never full shape; the memory
estimator (T10, `member_store.book_run_estimate`) covers full shape. The panel is laid out the way
S0 saves a 1d snapshot and `run_spec._synthetic_panel` attaches it (`InputSources` over the panel
directory): the panel arrays plus one `feature__1d__<column>` float32 [n, m] array per member of
the book's family, saved through `panel.save` so its content hash verifies on load.

Shape. Members: one array per member of the family spec, in spec order. The spec's members must
be the member-set file's columns (runner admission), so K is the file's, never chosen here.
Sessions: the NYSE sessions of the family's [panel.start, panel.end_exclusive), the real span
(about 5,530 sessions for 2004-01-02 to 2025-12-23), so the spec's refit anchor, trading start and
sub-periods hold unchanged and the smoke tests from the real first tested session. Names: 300 by
default, the one dimension the ruling makes small (at K 199 the member arrays are about 1.3 GB).

The manifest carries the members' provenance (`sources.1d`: the pinned projection hash, the
projection itself and a smoke code key), so the runner computes each member's memory under the
config the spec pins; the projection file (the member-memory capture, whose
`_header.config_projection` holds it, or a bare projection mapping) must hash to every member's
`config_projection_hash`, or the writer refuses.

Deterministic: every draw comes from one generator seeded by the smoke bases together,
`SeedSequence((SMOKE_POWER_SEED, SMOKE_CALIBRATION_SEED))` (6,462,000 and 6,463,000, run_spec's
smoke-only bases), a stream neither base gives alone. Synthetic: no database, no real bar, no
feature value is read, so no look is taken. Prints the saved panel directory, the launcher's
`book-smoke` <panel_dir>.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")

from scripts.research.run_spec import (  # noqa: E402
    SMOKE_CALIBRATION_SEED,
    SMOKE_POWER_SEED,
)
from src.intelligence.bars.sessions import nyse_sessions  # noqa: E402
from src.intelligence.research import clock, feature_inputs, snapshot  # noqa: E402
from src.intelligence.research import panel as panel_mod  # noqa: E402
from src.intelligence.research.panel import Panel  # noqa: E402
from src.intelligence.research.spec import (  # noqa: E402
    BookSpec,
    FamilySpec,
    load_spec_from_file,
)

TF = "1d"
DEFAULT_NAMES = 300
MISSING_FRACTION = 0.1  # member cells left NaN, so presence counts vary as on stored features
SMOKE_CODE_KEY = "book-smoke"


class SmokePanelRefused(RuntimeError):
    """A spec or projection the writer will not build a smoke panel for."""


def projection_of(raw: Mapping) -> dict:
    """The provenance projection: a capture file's `_header.config_projection`, else the mapping."""
    header = raw.get("_header")
    if isinstance(header, Mapping) and "config_projection" in header:
        return dict(header["config_projection"])
    return dict(raw)


def _members(family: FamilySpec) -> tuple[list[str], str]:
    """(the members' stored 1d columns in spec order, their one pinned projection hash)."""
    columns, pins = [], set()
    for m in family.members:
        inp = m.input
        if inp is None or inp.kind != "feature" or inp.tf != TF:
            raise SmokePanelRefused(f"member {m.name} is not a stored {TF} feature member")
        columns.append(inp.column)
        pins.add(inp.config_projection_hash)
    if len(pins) != 1:
        raise SmokePanelRefused(f"the members pin {len(pins)} projection hashes, not one")
    return columns, pins.pop()


def sessions_of(family: FamilySpec) -> list[datetime.date]:
    start = datetime.date.fromisoformat(str(family.panel.start))
    end = datetime.date.fromisoformat(str(family.panel.end_exclusive))
    return [d for d in sorted(nyse_sessions(start, end)) if d < end]


def build(
    family: FamilySpec, projection: Mapping, *, names: int = DEFAULT_NAMES
) -> tuple[Panel, dict[str, np.ndarray]]:
    """(the panel, {array name: float32 [n, m] member values}) of the smoke shape."""
    if names < 2:
        raise SmokePanelRefused(f"names must be at least 2, got {names}")
    if family.panel.tf != TF or family.panel.bars_per_session != 1:
        raise SmokePanelRefused(f"the smoke panel is {TF}, one bar a session")
    columns, pin = _members(family)
    digest = feature_inputs.config_projection_hash(dict(projection))
    if digest != pin:
        raise SmokePanelRefused(
            f"the projection hashes to {digest[:12]}, the members pin {pin[:12]}"
        )
    days = sessions_of(family)
    if not days:
        raise SmokePanelRefused("the spec's span holds no session")
    rng = np.random.default_rng(np.random.SeedSequence((SMOKE_POWER_SEED, SMOKE_CALIBRATION_SEED)))
    n = len(days)
    times = np.array([np.datetime64(d, "ns") for d in days], dtype="datetime64[ns]")
    symbols = [f"SMK{j:04d}" for j in range(names)]
    log_close = np.cumsum(rng.normal(0.0, 0.02, (n, names)), axis=0) + np.log(50.0)
    close = np.exp(log_close)
    open_ = close * np.exp(rng.normal(0.0, 0.005, (n, names)))
    volume = rng.integers(10_000, 1_000_000, (n, names)).astype(np.float64)
    bars = {s: (times, open_[:, j], close[:, j], volume[:, j]) for j, s in enumerate(symbols)}
    grid = snapshot.build_grid(bars, TF)
    manifest = {
        "sources": {
            TF: {
                "config_hash": pin,
                "provenance": {
                    "projection": dict(projection),
                    "projection_hash": pin,
                    "code_key": SMOKE_CODE_KEY,
                },
                "probe_symbols": [],
            }
        }
    }
    panel = dataclasses.replace(
        grid,
        closes_at=clock.closes_at(grid.timestamps, grid.valid, TF, grid.bars_per_session),
        manifest=manifest,
        # a synthetic stand-in: a smoke reads no session_window_price
        window_price=None if family.panel.target_window is None else grid.close.copy(),
    )
    arrays = {}
    for column in columns:
        values = rng.standard_normal((n, names)).astype(np.float32)
        values[rng.random((n, names)) < MISSING_FRACTION] = np.nan
        arrays[feature_inputs.feature_array_name(TF, column)] = values
    return panel, arrays


def write(family: FamilySpec, projection: Mapping, out: Path, *, names: int) -> Path:
    """Save the smoke panel under `out`; returns its content-hashed directory."""
    panel, arrays = build(family, projection, names=names)
    return panel_mod.save(panel, out, arrays)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--book-spec", required=True, help="the ridge_multi book spec (repo path)")
    parser.add_argument(
        "--projection", required=True, help="the members' provenance projection (capture JSON)"
    )
    parser.add_argument("--out", required=True, help="directory the panel directory goes under")
    parser.add_argument("--names", type=int, default=DEFAULT_NAMES)
    args = parser.parse_args(argv)
    loaded = load_spec_from_file(Path(args.book_spec), root=Path.cwd())
    if not isinstance(loaded.model, BookSpec) or len(loaded.families) != 1:
        raise SmokePanelRefused(f"{args.book_spec} is not a one-family book")
    family = loaded.families[0].model
    projection = projection_of(json.loads(Path(args.projection).read_text()))
    path = write(family, projection, Path(args.out), names=args.names)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
