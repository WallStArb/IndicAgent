"""The panel build's share of an IC run's wall time, read from its structlog lines (todo 709).

Read-only and offline: it parses JSON log lines and writes nothing. Each process run is a segment
that starts at `config_service_loaded`. A segment is a recorder run when it logs
`ic_sweep_recorder.block_measured` or `ic_sweep_recorder.measured`, and an IC measure run when it
logs `ic_measure.tf_complete`. Per segment it reports:

- panels: `measure.panel_built` lines (one per symbol chunk, never per row), with seconds as
  median, p90 and sum, and the peak RSS;
- build: the `ic_measure.open_tf_phase` seconds by phase (target_panels holds the panel build and,
  on an intraday clock, `snapshot.intraday_axis_built`) and their sum;
- measure: the sum of the recorder's `block_measured` seconds, or for an IC measure the
  `tf_complete` seconds less the build (its clock starts before open_tf);
- share: build / (build + measure), only once both are complete. An unfinished segment reports
  what it has and says so; nothing is extrapolated here.

    .venv/bin/python tools/ic_build_share.py [--since 2026-12-03T17:00:00Z] [log ...]

Default logs: logs/ic_sweep_recorder.log* and logs/ic_measure.log*. Use --since to keep one
run's lines apart from an earlier run in the same file.
"""

from __future__ import annotations

import argparse
import glob
import json
import statistics
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

START_EVENT = "config_service_loaded"
DEFAULT_GLOBS = ("logs/ic_sweep_recorder.log*", "logs/ic_measure.log*")


@dataclass
class Segment:
    path: str
    started: str
    tf: str | None = None
    panels: list[float] = field(default_factory=list)
    panels_of: int | None = None
    peak_rss_mb: int = 0
    phases: dict[str, float] = field(default_factory=dict)
    axis_seconds: float | None = None
    blocks: list[dict] = field(default_factory=list)
    blocks_of: int | None = None
    measured_seconds: float | None = None  # the recorder's ic_sweep_recorder.measured
    tf_complete_seconds: float | None = None  # the IC measure's ic_measure.tf_complete
    fatal: str | None = None

    @property
    def kind(self) -> str:
        if self.blocks or self.measured_seconds is not None:
            return "recorder"
        if self.tf_complete_seconds is not None:
            return "ic_measure"
        return "unknown"

    def summary(self) -> dict:
        build = round(sum(self.phases.values()), 1) if self.phases else None
        build_done = "tf_context" in self.phases
        if self.kind == "recorder":
            measure = round(sum(b["seconds"] for b in self.blocks), 1) if self.blocks else None
            measure_done = self.measured_seconds is not None or (
                self.blocks_of is not None and len(self.blocks) == self.blocks_of
            )
        elif self.kind == "ic_measure" and build is not None:
            measure = round(self.tf_complete_seconds - build, 1)
            measure_done = True
        else:
            measure, measure_done = None, False
        complete = build_done and measure_done
        out = {
            "log": self.path,
            "started": self.started,
            "kind": self.kind,
            "tf": self.tf,
            "panels": len(self.panels),
            "panels_of": self.panels_of,
            "panel_seconds_median": _round(statistics.median(self.panels)) if self.panels else None,
            "panel_seconds_p90": _round(_p90(self.panels)) if self.panels else None,
            "panel_seconds_sum": _round(sum(self.panels)) if self.panels else None,
            "peak_rss_mb": self.peak_rss_mb or None,
            "build_phases": self.phases,
            "intraday_axis_seconds": self.axis_seconds,
            "build_seconds": build,
            "blocks": len(self.blocks),
            "blocks_of": self.blocks_of,
            "measure_seconds": measure,
            "build_share": (
                round(build / (build + measure), 3) if complete and build + measure else None
            ),
            "complete": complete,
            "fatal": self.fatal,
        }
        if self.blocks:
            out["block_fetch_seconds_sum"] = _round(
                sum(b.get("fetch_seconds", 0) for b in self.blocks)
            )
        return out


def _round(x: float) -> float:
    return round(x, 1)


def _p90(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))]


def _parse_ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def segments(paths: list[str], since: datetime | None = None) -> list[Segment]:
    """Every process run in `paths` that starts at or after `since`, in file then time order."""
    out: list[Segment] = []
    for path in paths:
        current: Segment | None = None
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.startswith("{"):
                    continue  # a traceback or other plain text
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ts = rec.get("timestamp")
                if since is not None and (ts is None or _parse_ts(ts) < since):
                    continue
                event = rec.get("event")
                if event == START_EVENT:
                    current = Segment(path=path, started=ts)
                    out.append(current)
                    continue
                if current is None:
                    current = Segment(path=path, started=ts)  # --since cut the start line
                    out.append(current)
                _apply(current, event, rec)
    return out


def _apply(seg: Segment, event: str | None, rec: dict) -> None:
    if event == "measure.panel_built":
        seg.tf = seg.tf or rec.get("tf")
        seg.panels.append(float(rec["seconds"]))
        seg.panels_of = rec.get("of")
        seg.peak_rss_mb = max(seg.peak_rss_mb, int(rec.get("peak_rss_mb") or 0))
    elif event == "ic_measure.open_tf_phase":
        seg.tf = seg.tf or rec.get("tf")
        seg.phases[rec["phase"]] = seg.phases.get(rec["phase"], 0.0) + float(rec["seconds"])
    elif event == "snapshot.intraday_axis_built":
        seg.axis_seconds = (seg.axis_seconds or 0.0) + float(rec["seconds"])
    elif event == "ic_sweep_recorder.block_measured":
        seg.blocks.append(rec)
        seg.blocks_of = rec.get("of")
    elif event == "ic_sweep_recorder.measured":
        seg.tf = seg.tf or rec.get("tf")
        seg.measured_seconds = float(rec["seconds"])
    elif event == "ic_measure.tf_complete":
        seg.tf = seg.tf or rec.get("tf")
        seg.tf_complete_seconds = float(rec["seconds"])
    elif event and event.endswith("fatal_error"):
        seg.fatal = str(rec.get("error"))


def _default_paths() -> list[str]:
    return sorted(p for g in DEFAULT_GLOBS for p in glob.glob(g) if Path(p).stat().st_size)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "logs", nargs="*", help="log files (default: the recorder and IC measure logs)"
    )
    parser.add_argument("--since", help="ISO 8601 UTC time; earlier lines are ignored")
    parser.add_argument("--all", action="store_true", help="also print segments with no build line")
    args = parser.parse_args(argv)
    since = _parse_ts(args.since) if args.since else None
    found = segments(args.logs or _default_paths(), since)
    shown = [s.summary() for s in found if args.all or s.phases or s.panels or s.blocks]
    for row in shown:
        print(json.dumps(row, sort_keys=False))
    if not shown:
        print("no segment with a panel, phase or block line", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
