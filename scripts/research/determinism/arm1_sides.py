"""Arm 1, base against head on the same data (ledger 2026-12-31b; lead ruling 2027-01-02).

A recorded split rescales stored history, so a replay against a recorded sweep fails on data, not
code. This writes, for ONE clean worktree, a report of digests of everything the 1d sweep computes:
the panel, valid_grid, present, the targets, every feature column and every cell, each over name,
dtype, shape, order (C, in grid.symbols order) and bytes. Two reports, one at the merge base and one
at HEAD, are equal or they are not; `tools/gate.py` takes the pair. No value and no statistic is
printed or stored, and `cell_series` cuts at oos_start, so a report is no look.

Run the MERGE BASE's copy of this file for both sides, so a change cannot grade itself, with
PYTHONPATH set to the side's worktree (the code under test; every src and services module must load
from it). Both sides need the same data and the same scope. A heavy job (scripts/ops/heavy_jobs.txt):

    PYTHONPATH=<side> .venv/bin/python <base>/scripts/research/determinism/arm1_sides.py side \\
        --worktree <side> --features "$(cat logs/lead/rerecord-features.txt)" --out <report.json>
    .venv/bin/python <base>/.../arm1_sides.py compare base.json head.json [--base-again again.json]

A report is written after every fetch block, so a stopped run resumes; blocks kept from before the
stop may be from older data, which can only make the sides differ. Equal digests cannot come from
data moving between the sides, so equal passes. On a difference, run base again for the blocks
that differ (`--only`): unlike its first run, the data moved and the pair proves nothing; the same,
the code differs.

Exit: 0 equal (or side written), 1 the code differs, 2 refused, data moved or not yet judged, 3 any
other error.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.util
import json
import sys
import traceback
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
# the files whose bytes are the comparator: this one and the session opener it loads beside itself
# tools/gate.py loads the merge base's copy by path and calls these
__all__ = ["comparator_digest", "gate_problem"]
COMPARATOR_FILES = ("arm1_sides.py", "ic_sweep_recheck.py")

EQUAL = "equal"
CODE_DIFFERS = "the code differs"
DATA_MOVED = "the data moved: base is unlike its first run"
UNJUDGED = "differs; run base again for the blocks that differ"

_NOT_ARRAYS = (
    "symbols",
    "sources",
    "manifest",
)  # manifest is hashed as a whole, sources is plumbing


def digest(name: str, array: Any) -> str:
    a = np.asarray(array)
    if a.dtype.hasobject:
        raise TypeError(f"{name}: an object array has no stable bytes")
    hasher = hashlib.sha256(f"{name}\0{a.dtype.str}\0{a.shape}\0C\0".encode())
    hasher.update(np.ascontiguousarray(a).reshape(-1).view(np.uint8))
    return hasher.hexdigest()


def _text(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def panel_digests(panels: Sequence[Any], grid: Any) -> dict[str, str]:
    """Every array of every panel, per symbol in grid order where it has a symbol axis (so how the
    symbols were chunked does not show), and the union grid itself."""
    column_of = {s: (p, j) for p in panels for j, s in enumerate(p.symbols)}
    out = {
        "grid": _text(
            [grid.tf, grid.bars_per_session, str(grid.end_exclusive), list(grid.symbols)]
        ),
        "grid timestamps": digest("timestamps", grid.timestamps),
        "grid session": digest("session", grid.session),
        "grid valid": digest("valid", grid.valid),
        "meta": _text(sorted({_text([p.tf, p.bars_per_session]) for p in panels})),
        "sectors": _text([s for p in panels for s in p.sectors]),
        # what the arrays mean (sector_pit indexes manifest["sector_codes"]): a run-specific key
        # would fail the main against main run, never pass a change
        "manifest": _text(sorted({_text(p.manifest) for p in panels})),
    }
    for field in dataclasses.fields(panels[0]):
        name = field.name
        if name in _NOT_ARRAYS or not any(isinstance(getattr(p, name), np.ndarray) for p in panels):
            continue
        if any(getattr(p, name) is None for p in panels):
            raise TypeError(f"panel field {name} is set on some chunks only")
        values = [getattr(p, name) for p in panels]
        if all(v.ndim == 2 and v.shape[1] == len(p.symbols) for v, p in zip(values, panels)):
            hasher = hashlib.sha256()
            for symbol in grid.symbols:
                panel, j = column_of[symbol]
                column = getattr(panel, name)[:, j]
                hasher.update(digest(symbol, column).encode())
                hasher.update(digest("rows", panel.timestamps).encode())
            out[name] = hasher.hexdigest()
        else:  # no symbol axis: the distinct arrays, whatever the chunk count
            out[name] = _text(sorted({digest(name, v) for v in values}))
    return out


def scope(
    blocks: Sequence[Sequence[str]],
    picked: Sequence[int],
    *,
    horizons: Sequence[int],
    min_names: int,
    oos_start: Any,
    code_commit: str,
) -> dict[str, Any]:
    return {
        "tf": "1d",
        "code_commit": code_commit,
        "horizons": [int(h) for h in horizons],
        "min_names": int(min_names),
        "oos_start": oos_start.isoformat(),
        "features": [list(b) for b in blocks],
        "n_blocks": len(blocks),
        "blocks": [int(i) for i in picked],
    }


def _cell(series: Any) -> str:
    if series is None:
        return "absent"
    days = np.asarray(series.sessions, dtype="datetime64[D]").astype("<i8")
    return digest("sessions", days) + digest("values", np.asarray(series.values, dtype="<f8"))


def _write(out: Path, report: Mapping[str, Any]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    part.write_text(json.dumps(report, indent=1))
    part.replace(out)


def side_report(
    rec: Any,
    session: Any,
    header: Mapping[str, Any],
    oos_start: Any,
    out: Path,
    announce: Callable[[str], None] = print,
) -> dict[str, Any]:
    """The report of one side, written after every block. A report already at `out` for the same
    head, comparator, scope, panel, masks and targets is resumed; any other is replaced."""
    ctx = session.ctx
    scoped = header["scope"]
    horizons = scoped["horizons"]
    targets = {h: ctx.stack(h).targets for h in horizons}
    valid = ctx.grid.valid_grid()
    report: dict[str, Any] = {
        **header,
        "panel": panel_digests(ctx.panels, ctx.grid),
        "masks": {
            "valid_grid": digest("valid_grid", valid),
            "present": digest("present", ctx.present),
        },
        "targets": {str(h): digest(f"targets {h}", targets[h]) for h in horizons},
        "blocks": {},
    }
    if out.exists():
        done = json.loads(out.read_text())
        if all(done.get(k) == v for k, v in report.items() if k != "blocks"):
            report["blocks"] = done["blocks"]
    sessions = ctx.grid.timestamps.astype("datetime64[D]")
    exists = rec.existing_rows(valid, ctx.present)
    for index in scoped["blocks"]:
        if str(index) in report["blocks"]:
            continue
        block = scoped["features"][index]
        values = session.fetch(tuple(block))
        entry: dict[str, dict[str, str]] = {
            "features": {n: digest(n, values[:, :, i]) for i, n in enumerate(block)},
            "cells": {},
        }
        for horizon in horizons:
            ic = rec.session_rank_ic(
                values, targets[horizon], exists, min_names=scoped["min_names"]
            )
            for j, name in enumerate(block):
                for direction in ("long", "short"):
                    series = rec.cell_series(
                        sessions, ic[:, j], direction=direction, oos_start=oos_start
                    )
                    entry["cells"][f"{name}|{horizon}|{direction}"] = _cell(series)
        report["blocks"][str(index)] = entry
        _write(out, report)
        announce(f"block {index} of {scoped['n_blocks']} done")
    _write(out, report)
    return report


def _flat(report: Mapping[str, Any]) -> dict[str, str]:
    out = {f"panel {k}": v for k, v in report["panel"].items()}
    out |= report["masks"]
    out |= {f"targets {h}": v for h, v in report["targets"].items()}
    for index, block in report["blocks"].items():
        out |= {f"block {index} feature {n}": v for n, v in block["features"].items()}
        out |= {f"block {index} cell {k}": v for k, v in block["cells"].items()}
    return out


def differences(base: Mapping[str, Any], head: Mapping[str, Any]) -> list[str]:
    """Why the two reports are not equal, one line a place; empty when they are."""
    lines = [f"{key} differs" for key in ("comparator_sha", "scope") if base[key] != head[key]]
    one_sided = set(base["blocks"]) ^ set(head["blocks"])
    lines += [f"block {i} is on one side only" for i in sorted(one_sided, key=int)]
    a, b = _flat(base), _flat(head)
    lines += [
        f"{key} differs"
        for key in sorted(a.keys() | b.keys())
        if a.get(key) != b.get(key)
        and not (key.startswith("block ") and key.split()[1] in one_sided)
    ]
    return lines


def judge(
    base: Mapping[str, Any], head: Mapping[str, Any], again: Mapping[str, Any] | None
) -> tuple[str, list[str]]:
    """(verdict, differing places). `again` is base run a second time, over any blocks."""
    lines = differences(base, head)
    if not lines:
        return EQUAL, []
    if again is None:
        return UNJUDGED, lines
    first, second = _flat(base), _flat(again)
    moved = sorted(key for key, value in second.items() if first.get(key) != value)
    return (DATA_MOVED, moved) if moved else (CODE_DIFFERS, lines)


def gate_problem(
    base: Mapping[str, Any] | None,
    head: Mapping[str, Any] | None,
    *,
    merge_base: str,
    head_sha: str,
    comparator: str,
    code_commit: str,
    n_blocks: int,
    n_cells: int,
) -> str | None:
    """Why the pair does not prove HEAD computes what the merge base computes, or None."""
    if not base or not head:
        return "no Arm 1 side report for base and head was given (arm1_sides.py)"
    for label, report, sha, what in (
        ("base", base, merge_base, "merge base"),
        ("head", head, head_sha, "HEAD"),
    ):
        if report.get("worktree_head") != sha:
            return f"the {label} report is for {report.get('worktree_head')}, not the {what} {sha}"
        if report.get("comparator_sha") != comparator:
            return f"the {label} report was not made by the merge base's comparator"
        scoped = report.get("scope") or {}
        if scoped.get("code_commit") != code_commit:
            return f"the {label} report's source record is {scoped.get('code_commit')}"
        every = [str(i) for i in range(n_blocks)]
        blocks = report.get("blocks") or {}
        if scoped.get("n_blocks") != n_blocks or sorted(blocks, key=int) != every:
            return f"the {label} report does not hold all {n_blocks} fetch blocks"
        cells = sum(len(b["cells"]) for b in blocks.values())
        if cells != n_cells:
            return f"the {label} report holds {cells} cells, the ruled proof needs {n_cells}"
        if problem := _scope_problem(scoped, blocks, n_cells):
            return f"the {label} report {problem}"
    lines = differences(base, head)
    if lines:
        return f"base and head differ in {len(lines)} places, first: {lines[:5]}"
    return None


def _scope_problem(
    scoped: Mapping[str, Any], blocks: Mapping[str, Any], n_cells: int
) -> str | None:
    """Each block holds exactly its scope's columns and their cells, and no column is twice."""
    horizons = scoped.get("horizons") or []
    names = [n for block in scoped.get("features") or [] for n in block]
    if len(set(names)) != len(names) or len(names) * len(horizons) * 2 != n_cells:
        return (
            f"scope is {len(set(names))} columns at {len(horizons)} horizons, not {n_cells} cells"
        )
    for index, block in blocks.items():
        columns = scoped["features"][int(index)]
        want = {f"{n}|{h}|{d}" for n in columns for h in horizons for d in ("long", "short")}
        if set(block["features"]) != set(columns) or set(block["cells"]) != want:
            return f"block {index} does not hold its scope's columns and cells"
    return None


def comparator_digest(files: Sequence[bytes]) -> str:
    return hashlib.sha256(b"\0".join(files)).hexdigest()


def _sibling() -> Any:
    """`ic_sweep_recheck` from beside this file, not from the code under test."""
    name = "arm1_session_opener"
    spec = importlib.util.spec_from_file_location(name, _HERE / "ic_sweep_recheck.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _side(args: argparse.Namespace) -> int:
    rc = _sibling()
    comparator = comparator_digest([(_HERE / f).read_bytes() for f in COMPARATOR_FILES])
    try:
        head = rc.require_clean(args.worktree)  # before the hours of panel build
        with rc.open_recorded(args.worktree, args.code_commit, "1d", args.features) as opened:
            rec, session = opened.rec, opened.session
            rc.require_modules(args.worktree)
            names = opened.names
            width = max(int(session.run.apr[rec._BLOCK_COLUMNS_KEY]), 1)
            blocks = rec.feature_blocks(names, width)
            picked = list(range(len(blocks)))
            if args.blocks:
                picked = rc.sample_blocks(len(blocks), opened.ident["run_group"], args.blocks)
            if args.only:
                picked = args.only
            header = {
                "worktree_head": head,
                "comparator_sha": comparator,
                "scope": scope(
                    blocks,
                    picked,
                    horizons=opened.ident["horizons"],
                    min_names=opened.ident["min_names"],
                    oos_start=opened.oos_start,
                    code_commit=args.code_commit,
                ),
            }
            side_report(rec, session, header, opened.oos_start, args.out)
            rc.require_modules(args.worktree)  # modules imported during the compute too
    except rc.Refusal as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    print(f"side written: {head[:9]}, {len(picked)} of {len(blocks)} blocks; {args.out}")
    return 0


def _compare(args: argparse.Namespace) -> int:
    base, head = (json.loads(p.read_text()) for p in (args.base, args.head))
    again = json.loads(args.base_again.read_text()) if args.base_again else None
    verdict, lines = judge(base, head, again)
    for line in lines[:40]:
        print(line)
    print(f"{verdict}: {len(lines)} places")
    return {EQUAL: 0, CODE_DIFFERS: 1}.get(verdict, 2)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    side = sub.add_parser("side", help="write one worktree's report")
    side.add_argument("--worktree", type=Path, required=True, help="the code under test")
    side.add_argument("--out", type=Path, required=True)
    side.add_argument(
        "--code-commit",
        default="52dfd9e4ef75279310aa5ceabcebe417aacfbe69",  # tools/gate.py ARM1_SOURCE_COMMIT
        help="the recorded sweep that fixes the horizons, floor and columns",
    )
    side.add_argument(
        "--features",
        type=lambda v: [f for f in v.split(",") if f],
        default=None,
        help="the --features list that record was made with",
    )
    side.add_argument("--blocks", type=int, default=0, help="sample this many blocks; 0 is all")
    side.add_argument(
        "--only",
        type=lambda v: [int(i) for i in v.split(",")],
        default=None,
        help="these block indices (a base run again)",
    )
    side.set_defaults(run=_side)
    compare = sub.add_parser("compare", help="judge two reports")
    compare.add_argument("base", type=Path)
    compare.add_argument("head", type=Path)
    compare.add_argument("--base-again", type=Path, default=None)
    compare.set_defaults(run=_compare)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001  an error is not a verdict: exit 1 would read as "differs"
        traceback.print_exc()
        sys.exit(3)
