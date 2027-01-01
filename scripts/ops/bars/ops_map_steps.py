"""The nightly's identity map steps (todo 857), run before the loads: brake, load the night's lists into
reference_raw, end the spans of delisted names, open the spans of new securities. Renames are only
proposed (``renames.csv``), for a person to apply.

Each writer is its own process, judged by its exit code, so its metrics shutdown cannot take the
nightly's. A step that refuses or fails stops the later map steps, never the loads. A refused list
is loaded by a later night's writer run: it adds records and removes none.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from scripts.infrastructure.massive import massive_reference_capture as rc
from src.intelligence.bars.map_brake import LISTS, ListState, count_refusal, list_refusals

STATE_FILE = "map_state.json"  # {endpoint: rows of the last accepted list}


@dataclass(frozen=True)
class Limits:
    max_age_days: int
    max_drop_share: float
    max_ends: int
    max_new: int


@dataclass
class MapResult:
    refused: str = ""  # why the map is stale, empty when every step ran
    ends: int = 0
    opened: int = 0
    renames: int = 0  # proposed, waiting for a person
    review: int = 0  # open spans the ends planner left for a person
    held: dict[str, int] = field(default_factory=dict)  # refused tickers by rule
    held_stocks: int = 0  # held common stocks and ADRs trading for over five sessions


Run = Callable[[Sequence[str]], "tuple[int, str]"]


def run_module(argv: Sequence[str]) -> tuple[int, str]:
    """``python -m argv``; its output goes to the journal and comes back for the caller."""
    done = subprocess.run(
        [sys.executable, "-m", *argv], capture_output=True, text=True, check=False
    )
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    return done.returncode, done.stdout


def read_lists(reference_root: Path) -> dict[str, ListState]:
    """The newest whole capture of each list; one that is not whole is absent."""
    found = {}
    for endpoint in LISTS:
        try:
            capture = rc.newest_list_capture(reference_root, endpoint)
        except rc.CaptureError:
            continue
        rows = sum(
            len(json.loads(rc.read_page(page)).get("results") or []) for page in capture.pages
        )
        found[endpoint] = ListState(capture.name, capture.fetched, rows)
    return found


def _read_baseline(path: Path) -> dict[str, int]:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def _write_baseline(path: Path, lists: dict[str, ListState]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps({k: v.rows for k, v in lists.items()}, indent=2) + "\n")
    os.replace(temporary, path)


def _report(output: str) -> dict[str, Any]:
    """The JSON document a writer prints after its log lines."""
    lines = output.splitlines()
    return json.loads("\n".join(lines[lines.index("{") :]))


def _csv_rows(path: Path) -> int:
    with path.open() as handle:
        return sum(1 for _ in csv.DictReader(handle))


class _Refused(Exception):
    pass


def update_map(
    *,
    data_root: Path,
    map_root: Path,
    state_path: Path,
    out: Path,
    limits: Limits,
    today: date,
    apply: bool = True,
    run: Run = run_module,
) -> MapResult:
    """The night's map steps. ``out`` is a new folder for this run's plan and map files. Without
    ``apply`` every writer rehearses and rolls back, and the accepted lists are not recorded."""
    result = MapResult()

    def step(name: str, argv: Sequence[str]) -> str:
        code, output = run(argv if apply else [a for a in argv if a != "--apply"])
        if code != 0:
            raise _Refused(f"{name} exited {code}")
        return output

    try:
        reference = data_root / "reference"
        lists = read_lists(reference)
        if why := list_refusals(
            lists,
            _read_baseline(state_path),
            today,
            max_age_days=limits.max_age_days,
            max_drop_share=limits.max_drop_share,
        ):
            raise _Refused("; ".join(why))
        step(
            "reference load",
            [
                "services.reference_raw_writer",
                "--reference-root",
                str(reference),
                *(a for e in (*LISTS, "splits") for a in ("--endpoint", e)),
                "--apply",
            ],
        )
        if apply:
            _write_baseline(state_path, lists)
        _end_spans(data_root, out, limits, result, step)
        _open_spans(data_root, map_root, out, limits, today, result, step)
    except (_Refused, OSError, ValueError, KeyError) as error:
        result.refused = str(error)
    return result


def _end_spans(data_root, out, limits, result, step) -> None:
    plan = out / "ends"
    output = step(
        "ends plan",
        [
            "scripts.ops.bars.ops_span_end_plan",
            "--data-root",
            str(data_root),
            "--out",
            str(plan),
            "--propose-renames",
        ],
    )
    result.renames = _csv_rows(plan / "renames.csv")
    result.review = _csv_rows(plan / "review.csv")
    ends = _csv_rows(plan / "ends.csv")
    if not ends:
        return
    if why := count_refusal("span ends", ends, limits.max_ends):
        raise _Refused(why)
    sha = next(
        line.rsplit(" ", 1)[1] for line in output.splitlines() if "spans to end, sha256 " in line
    )
    step(
        "ends",
        [
            "services.ticker_entity_map_writer",
            "--end-spans",
            str(plan / "ends.csv"),
            "--end-spans-sha256",
            sha,
            "--apply",
        ],
    )
    result.ends = ends


def _open_spans(data_root, map_root, out, limits, today, result, step) -> None:
    """Build from the spans as the ends left them, then install."""
    newest = sorted(map_root.glob("*/gap_list.csv"))[-1].parent
    version = f"{today:%Y%m%d}"
    if newest.name.startswith(f"{version}_"):
        raise _Refused(f"{newest.name} was installed today: the increment waits for tomorrow")
    built = _report(
        step(
            "increment build",
            [
                "services.ticker_entity_map_writer",
                "--pit-increment",
                "--data-root",
                str(data_root),
                "--map-dir",
                str(newest),
                "--pinned-map-digest",
                newest.name.split("_")[1],
                "--out",
                str(out / "map"),
                "--version-date",
                version,
            ],
        )
    )
    _count_refused(Path(built["out"]) / "span_accounting.csv", result)
    new = built["diff"]["new_securities"]
    if not new:
        return
    if why := count_refusal("new securities", new, limits.max_new):
        raise _Refused(why)
    step(
        "increment install",
        [
            "services.ticker_entity_map_writer",
            "--pit-install",
            built["out"],
            "--install-digest",
            built["map"].split("_")[1],
            "--install-spans-sha256",
            built["install_spans_sha256"],
            "--apply",
        ],
    )
    result.opened = new


def _count_refused(accounting: Path, result: MapResult) -> None:
    with accounting.open() as handle:
        found = Counter(
            r["disposition"] for r in csv.DictReader(handle) if r["kind"] == "increment"
        )
    result.renames += found.pop("rename_proposed", 0)
    result.held_stocks = found.pop("held_stock", 0)
    result.held = dict(sorted(found.items()))


def add_limit_arguments(parser: argparse.ArgumentParser) -> None:
    """Brakes of the map steps: over the worst capture-to-capture change seen
    2026-11-26..2027-01-01 (active list -0.14%, 111 new tickers, 86 gone)."""
    parser.add_argument("--max-list-age-days", type=int, default=1)
    parser.add_argument("--max-list-drop-share", type=float, default=0.005)
    parser.add_argument("--max-span-ends", type=int, default=150)
    parser.add_argument("--max-new-securities", type=int, default=150)


def limits_from(args: argparse.Namespace) -> Limits:
    return Limits(
        args.max_list_age_days,
        args.max_list_drop_share,
        args.max_span_ends,
        args.max_new_securities,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write; default rehearses")
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--map-root", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True, help="the accepted list sizes")
    parser.add_argument("--out", type=Path, required=True, help="a new directory")
    add_limit_arguments(parser)
    args = parser.parse_args(argv)
    result = update_map(
        data_root=args.data_root,
        map_root=args.map_root,
        state_path=args.state,
        out=args.out,
        limits=limits_from(args),
        today=datetime.now(UTC).date(),
        apply=args.apply,
    )
    print(json.dumps(vars(result), indent=2))
    return 1 if result.refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
