"""Whether the StepM battery a launcher is about to run already exists as a record (todo 772).

`ic_sweep_launch.sh battery` runs this first, with the battery worktree as the working directory: the
judges are imported from there, so the record is held to the StepM code `select_books` will run, never
to the launcher's own checkout. It reads APR and writes nothing; the launcher moves a refused record
aside. Exit codes:

    0   reuse: `select_books.battery_refusals` accepts the record and it is the run that was asked for
    10  run the battery: no record, or a record that does not attest this request (reasons printed)
    11  do not run: the record FAILED on this StepM code and APR (a failure is recorded, not re-run
        under other seeds or counts, ledger 2026-11-28b)

The verdict lines start with `judge: ` (the record path, then each reason), apart from the log
lines APR loading writes; the launcher reads only them.

    python battery_reuse.py <out.json> [the battery's own job arguments]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

REUSE, RUN, FAILED = 0, 10, 11
PREFIX = "judge: "
# The defaults of stepm_null_battery.py's parser, which builds it inside main(): a test holds them equal.
DRIVER_DEFAULTS = {"sims": 1000, "reps": 500, "fwer": 0.05, "seed_base": 0, "studentize": "draw"}


def requested(job_args: list[str]) -> argparse.Namespace:
    """The battery run the job arguments ask for, parsed as the driver parses them."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("out")
    parser.add_argument("--sims", type=int)
    parser.add_argument("--reps", type=int)
    parser.add_argument("--fwer", type=float)
    parser.add_argument("--seed-base", type=int)
    parser.add_argument("--sessions", type=int)
    parser.add_argument("--block-mean", type=float)
    parser.add_argument("--studentize")
    parser.add_argument("--battery")
    parser.add_argument("--cells")
    parser.set_defaults(**DRIVER_DEFAULTS)
    return parser.parse_known_args(job_args)[0]


def request_mismatches(record: dict, asked: argparse.Namespace) -> list[str]:
    """What `battery_refusals` does not look at but this request states: a record of another run
    (fewer simulations, other seeds) is not the battery that was asked for."""
    from scripts.research.stepm_null_battery import DEFAULT_BATTERY, REAL_SESSIONS  # noqa: PLC0415

    out = []
    if asked.cells is not None:
        out.append(f"the request is a partial run (--cells {asked.cells})")
    wanted = {
        "battery": asked.battery or DEFAULT_BATTERY,
        "sessions": REAL_SESSIONS if asked.sessions is None else asked.sessions,
        "sims_per_cell": asked.sims,
        "reps": asked.reps,
        "fwer": asked.fwer,
        "seed_base": asked.seed_base,
        "studentize": asked.studentize,
    }
    if asked.block_mean is not None:
        wanted["block_mean"] = asked.block_mean
    out += [
        f"record {field} {record.get(field)!r} is not the requested {value!r}"
        for field, value in wanted.items()
        if record.get(field) != value
    ]
    return out


def judge(job_args: list[str], read_apr: Callable[[str], object]) -> tuple[int, list[str]]:
    """(exit code, [record path, reason, ...]). `read_apr(key)` returns the APR value now."""
    asked = requested(job_args)
    path = Path(asked.out).resolve()
    if not path.exists():
        return RUN, [str(path), "no record at this path"]
    try:
        record = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        return RUN, [str(path), f"the record cannot be read: {error}"]
    if not isinstance(record, dict):
        return RUN, [str(path), "the record is not a JSON object"]

    from scripts.research import select_books  # noqa: PLC0415
    from services.ic_measure import HORIZONS_KEY, horizons_for  # noqa: PLC0415

    # a persistent request names the record's studentize; select_books reads the same universe in the
    # mode that maps to it (draw, or draw_overlap_kappa)
    read_mode = {v: k for k, v in select_books.PERSISTENT_RECORD_STUDENTIZE.items()}
    persistent = asked.studentize in read_mode
    apr = {
        key: read_apr(key)
        for key in (
            "alpha.selection.stepm.fwer",
            "alpha.selection.stepm.block_mean_sessions",
        )
    }
    mode = read_mode[asked.studentize] if persistent else asked.studentize
    stepm_sha256 = select_books.stepm_source_sha256(persistent, mode)
    horizons = horizons_for({HORIZONS_KEY: read_apr(HORIZONS_KEY)}, "1d")

    def attestation(candidate: dict) -> list[str]:
        return select_books.battery_refusals(candidate, apr, stepm_sha256, persistent, mode)

    reasons = (
        attestation(record)
        + select_books.attested_horizon_refusals(record, list(horizons))
        + request_mismatches(record, asked)
    )
    if not reasons:
        return REUSE, [str(path), "select_books accepts it and it is the requested run"]
    # The request's seeds and counts play no part here: changing them must not re-roll a failure.
    if record.get("failures") and not attestation({**record, "failures": []}):
        return FAILED, [str(path), *reasons]
    return RUN, [str(path), *reasons]


def main(argv: list[str] | None = None) -> int:
    tree = Path.cwd().resolve()
    sys.path.insert(0, str(tree))

    def read_apr(key: str) -> object:
        from scripts.research.stepm_null_battery import _apr_value  # noqa: PLC0415

        return _apr_value(None, key)

    code, lines = judge(sys.argv[1:] if argv is None else argv, read_apr)
    select_books = sys.modules.get("scripts.research.select_books")
    if select_books is not None and tree not in Path(select_books.__file__).resolve().parents:
        raise SystemExit(f"select_books was imported from {select_books.__file__}, not from {tree}")
    print("\n".join(PREFIX + line for line in lines))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
