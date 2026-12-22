"""Kill test of the entry and exit timing study (todo 801 family 1 follow-on); no return read.

The question: does restating the opening slot's entry from the stored 15m open to the official
opening print cost the book more than the kill line, a session at a time? Per session s the
statistic is the weighted signed open gap

    D_s = sum_i w_i * g_i / sum_i |w_i|        (basis points per unit traded)

over the names with a weight and a gap. w_i is the opening-slot weight of name i at keep 0.1
(positive long, negative short); g_i is `gap_open15m_print_bp` of the auction scan, the stored
15m open over the official opening print, signed. A long that enters at the print instead of the
stored open pays g_i less and a short receives g_i less, so D_s is the change in entry P&L per
unit traded from the restatement (positive: the print is the better entry), and the loss is
-D_s. The test reads two tables and no return: the scan's rows (stored bar and tape print)
and the weights.

The weights are a function of earlier sessions' returns, as the family defines them (the mean of
the same slot's returns on the five or twenty prior sessions); no return of the session scored,
and no profit and loss, is read.

A member passes when its mean loss, -D_s averaged over the sessions, is at most the kill line; it
fails above it.
The study is filed only when both members pass. A session whose set-aside or missing share of
|w| is at least `VOID_SHARE` voids the member.

    .venv/bin/python -m scripts.research.timing_kill_test --rows step1_rows.csv \
        --weights same_slot_mean5=w5.csv same_slot_mean20=w20.csv --kill-line BP --span-sessions 60
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path

GAP_COLUMN = "gap_open15m_print_bp"
VOID_SHARE = 0.1

Key = tuple[str, str]  # (session day, name)


def load_gaps(path: Path) -> tuple[dict[Key, float], set[Key]]:
    """Signed gaps by name-session, and the set-aside keys (wrong-scale rows, `over_100bp`)."""
    gaps: dict[Key, float] = {}
    aside: set[Key] = set()
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["day"], row["name"])
            if row.get("over_100bp") == "1":
                aside.add(key)
            elif row[GAP_COLUMN] not in ("", "None"):
                gaps[key] = float(row[GAP_COLUMN])
    return gaps, aside


def load_weights(path: Path) -> dict[Key, float]:
    with path.open(newline="") as handle:
        return {(r["day"], r["name"]): float(r["weight"]) for r in csv.DictReader(handle)}


def session_values(
    weights: Mapping[Key, float], gaps: Mapping[Key, float], aside: set[Key]
) -> tuple[dict[str, float], dict[str, float]]:
    """D_s and the unusable share of |w| per session (a weight with no gap or a set-aside gap)."""
    num: dict[str, float] = defaultdict(float)
    used: dict[str, float] = defaultdict(float)
    total: dict[str, float] = defaultdict(float)
    for key, weight in weights.items():
        total[key[0]] += abs(weight)
        if key in gaps and key not in aside:
            num[key[0]] += weight * gaps[key]
            used[key[0]] += abs(weight)
    values = {day: num[day] / used[day] for day in total if used[day] > 0}
    unusable = {day: 1.0 - used[day] / total[day] for day in total if total[day] > 0}
    return values, unusable


def verdict(
    values: Mapping[str, float],
    unusable: Mapping[str, float],
    kill_line: float,
    span_sessions: int | None = None,
) -> dict:
    """span_sessions: the sessions of the declared span; a session without weights counts as an
    unusable share of 1.0 (default: only the sessions with weights, as before)."""
    days = sorted(values)
    span = span_sessions or len(unusable)
    mean_unusable = (sum(unusable.values()) + max(span - len(unusable), 0)) / span if span else 1.0
    if len(days) < 2 or mean_unusable >= VOID_SHARE:
        return {"verdict": "void", "sessions": len(days), "unusable_share": round(mean_unusable, 4)}
    series = [-values[day] for day in days]  # the loss: the restatement's cost per unit traded
    mean = sum(series) / len(series)
    sd = math.sqrt(sum((x - mean) ** 2 for x in series) / (len(series) - 1))
    return {
        "verdict": "fail" if mean > kill_line else "pass",
        "sessions": len(series),
        "mean_loss_bp": round(mean, 4),
        "sd_loss_bp": round(sd, 4),
        "se_loss_bp": round(sd / math.sqrt(len(series)), 4),
        "kill_line_bp": kill_line,
        "unusable_share": round(mean_unusable, 4),
    }


def study_verdict(members: Mapping[str, dict]) -> str:
    """File the grid only when every member passes; a void or a fail parks the study."""
    return "file_grid" if all(m["verdict"] == "pass" for m in members.values()) else "park"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--weights", nargs="+", required=True, help="member=path pairs")
    parser.add_argument("--kill-line", type=float, required=True, help="bp a session")
    parser.add_argument(
        "--span-sessions", type=int, required=True, help="sessions of the span (60)"
    )
    args = parser.parse_args(argv)
    gaps, aside = load_gaps(args.rows)
    members: dict[str, dict] = {}
    for pair in args.weights:
        name, _, path = pair.partition("=")
        if not path:
            print(f"bad --weights item {pair!r}, expected member=path", file=sys.stderr)
            return 2
        values, unusable = session_values(load_weights(Path(path)), gaps, aside)
        members[name] = verdict(values, unusable, args.kill_line, args.span_sessions)
    print(json.dumps({"members": members, "study": study_verdict(members)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
