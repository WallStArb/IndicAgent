"""Opening-slot weights for the timing kill test, outside the runner (kill test only).

DISCLOSURE: these weights are an exploration artefact. They are not produced by the research
runner, no `research_run` row is written, and nothing here is counted by the runner. They feed
`scripts/research/timing_kill_test.py` and no other test; the timing grid, if it is filed,
reconfirms on the runner's weights after todo 457 lands (`docs/plans/2026-12-22-timing-kill-test-
prereg-draft.md`, section 8).

Every input that feeds the gate, in order:
1. the panel snapshot (`--snapshot`, a stored panel of the 233 compute-eligible names on the 15m
   grid, built before `alpha.validation.oos_start`; the loader refuses a panel that passes it);
2. the spec (`--spec`, `research/specs/family1_h2.yaml`): factor spec, members, coverage floor,
   direction, volatility window;
3. S1 residual bar returns from `compute_residuals` (the runner's own function; its forward
   return output is not read here);
4. the members `same_slot_mean5` and `same_slot_mean20` from `compute_members` (the kernels of
   `src/intelligence/research/families/intraday_periodicity.py`);
5. R1's trailing volatility from the runner's `_vol`;
6. the gate `gated_weights` of `scripts/research/family1_conviction_gating.py`, the definition
   the counted runs must reproduce (design `docs/plans/2026-12-22-family1-slot-subset-
   construction-design.md`): centred rank over volatility, names strictly between `keep` and
   `1 - keep` in rank fraction dropped, each side scaled to 0.5.

The opening slot of session d trades on the alpha at the previous session's last row
(d * bars_per_session - 1): the weights are fixed before the open from earlier sessions only.
The weights use earlier sessions' same-slot returns, as the family defines them; no return of
the scored session and no profit and loss is read. Known differences from the counted route:
the runner's keep gate does not exist yet (the prototype's gate is the stated reference), and
the trade mask and warm-up of the runner's scoring are not applied (no session of the scored
span is within a warm-up).

Not run: reading the snapshot is file reads only, but the snapshot itself comes from the
database. Output: one CSV per member, columns day,name,weight, only rows with a nonzero weight.

    .venv/bin/python -m scripts.research.timing_exploration_weights --spec \
        research/specs/family1_h2.yaml --snapshot logs/research/snapshots/panel_<hash> \
        --start 2025-09-29 --end 2025-12-22 --out-dir logs/lead/timing-weights
"""

from __future__ import annotations

import argparse
import csv
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import numpy as np

KEEP = 0.1
MEMBERS = ("same_slot_mean5", "same_slot_mean20")


def opening_weight_rows(
    weights: np.ndarray,
    has_position: np.ndarray,
    session_dates: np.ndarray,
    symbols: Sequence[str],
    *,
    bars_per_session: int,
    start: date,
    end: date,
) -> list[tuple[str, str, float]]:
    """(day, name, weight) for each session in [start, end] with a position, read at the
    previous session's last row; session 0 has no earlier row and is skipped."""
    out: list[tuple[str, str, float]] = []
    for d in range(1, len(session_dates)):
        day = session_dates[d].astype("datetime64[D]").astype(date)
        if not start <= day <= end:
            continue
        row = d * bars_per_session - 1
        if not has_position[row]:
            continue
        for j in np.flatnonzero(weights[row] != 0.0):
            out.append((day.isoformat(), symbols[j], float(weights[row, j])))
    return out


def write_weights(path: Path, rows: Sequence[tuple[str, str, float]]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["day", "name", "weight"])
        writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--keep", type=float, default=KEEP)
    args = parser.parse_args(argv)

    from scripts.research.family1_conviction_gating import gated_weights
    from src.intelligence.research import panel as panel_mod
    from src.intelligence.research import transforms
    from src.intelligence.research.runner import (
        FACTOR_SPECS,
        _prepare_panel,
        _vol,
        compute_members,
        compute_residuals,
    )
    from src.intelligence.research.spec import load_spec_from_file

    spec = load_spec_from_file(Path(args.spec)).model
    panel, _ = _prepare_panel(
        spec, panel_mod.load(Path(args.snapshot)), source_hash=None, symbols=None
    )
    bps = panel.bars_per_session
    res = compute_residuals(
        panel,
        horizon=spec.horizon,
        factor_spec=FACTOR_SPECS[spec.factor_spec],
        transform=transforms.resolve(spec.panel.transform),
    )
    members = compute_members(spec, res.bar, bars_per_session=bps)
    vol = _vol(spec, res.bar, bps)
    session_dates = panel.timestamps.reshape(-1, bps)[:, 0].astype("datetime64[D]")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name in MEMBERS:
        weights, has_position, _ = gated_weights(
            members[name],
            vol,
            keep=args.keep,
            coverage_floor=spec.construction.coverage_floor,
            direction=float(spec.construction.direction),
        )
        rows = opening_weight_rows(
            weights,
            has_position,
            session_dates,
            panel.symbols,
            bars_per_session=bps,
            start=args.start,
            end=args.end,
        )
        write_weights(args.out_dir / f"{name}.csv", rows)
        print(f"{name}: {len(rows)} weights over {len({r[0] for r in rows})} sessions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
