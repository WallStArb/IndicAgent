"""Delete full-day tape files whose checked extract is kept (owner 2026-12-31, "ticks yes"; todo 830).

A full quote day is replaced by its spread extract (``massive_quote_spread_extract``), a full trade day by
the open and close windows that ``tapes_windows_46`` holds for the other sessions, and by its checked
summary (``massive_trade_summary_extract``). Four steps, each resumable:

    massive_tape_retire cut --data-root <checkout> --days 2025-09-29,...     # windows of a held trade day
    massive_tape_retire check --data-root <checkout> --days 2025-09-29,...   # cut against the full file
    massive_tape_retire list --data-root <checkout> --family quotes_v1       # what may go, what may not and why
    massive_tape_retire delete --data-root <checkout> --family quotes_v1 --expect 33    # irreversible

``cut`` uses the window tool's own filter on the local file, after its sha256 matches the download
record. ``check`` reads the full file again with another parser and compares every kept row, all
columns. Both checks write one line to ``tape_extracts/checks.jsonl`` with the two sha256 values.
``delete`` takes only files whose newest check names the sha256 on the download record and that of the
extract as it is on disk now; it deletes nothing unless
all `--expect` full-day files of the family still held pass (the count left, after a stopped run). It records
the deletion in the tape manifest first, so a stop in between leaves a file the integrity
check reports and the next run removes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_quote_spread_extract as quotes
from scripts.infrastructure.massive import massive_tape_slice as tape
from scripts.infrastructure.massive import massive_tape_windows as windows
from scripts.infrastructure.massive import massive_trade_summary_extract as summary
from src.core.service_utils import format_iso_ts
from src.intelligence.bars.sessions import nyse_sessions

WINDOWS_DIR = "tapes_windows_46"
DELETED = "deleted"
WINDOWS_SINCE = date(2025, 1, 2)  # the first session the window captures cover
_AT = "sip_timestamp"


def _append(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(record) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def newest(manifest: Path) -> dict[str, dict]:
    """{key: its newest line}."""
    return {r["key"]: r for r in windows._records(manifest)}


def _path(root: Path, key: str) -> Path:
    return root / key.removeprefix("us_stocks_sip/")


def cut(massive: Path, day: date) -> None:
    key = tape.tape_key(windows.FAMILY, day)
    vendor, source = newest(massive / "tapes/manifest.jsonl")[key], _path(massive / "tapes", key)
    root = massive / WINDOWS_DIR
    out, edges = _path(root, key), windows.windows_ns(*nyse_sessions(day, day)[day])
    held = newest(root / "manifest.jsonl").get(key)
    if held and out.is_file() and out.stat().st_size == held["bytes"]:
        if held["windows_ns"] != list(edges) or held["source_sha256"] != vendor["sha256"]:
            raise RuntimeError(f"{out} is held with other windows or from another source")
        print(f"held {day}")
        return
    if md.sha256_file(source) != vendor["sha256"]:
        raise RuntimeError(f"{source} is not the file recorded when it was downloaded")
    counts = windows.filter_day(source, out, edges)
    record = {
        "key": key, "day": str(day), "family": windows.FAMILY, "size": vendor["size"],
        "etag": vendor["etag"], "last_modified": vendor["last_modified"],
        "source_sha256": vendor["sha256"], "windows_ns": list(edges), "name_filter": "all", **counts,
        "bytes": out.stat().st_size, "sha256": md.sha256_file(out),
        "recorded_at": format_iso_ts(datetime.now(UTC)), "cut_from": "held full day",
    }  # fmt: skip
    _append(root / "manifest.jsonl", record)
    print(f"cut {day}: {counts}, {record['bytes'] / 2**30:.2f} GiB")


def row_digest(path: Path, edges: tuple[int, int, int, int] | None) -> tuple[int, int, str]:
    """(rows, names, sha256 of every column of them in file order), of the rows inside `edges` or of all."""
    digest, rows, names = hashlib.sha256(), 0, set()
    a, b, c, d = edges or (0, 0, 0, 0)
    with subprocess.Popen(["pigz", "-dc", str(path)], stdout=subprocess.PIPE) as unzip:
        header = unzip.stdout.readline().decode().strip().split(",")  # type: ignore[union-attr]
        digest.update(",".join(header).encode())
        reader = pacsv.open_csv(
            unzip.stdout,
            read_options=pacsv.ReadOptions(column_names=header, block_size=1 << 26),
            convert_options=pacsv.ConvertOptions(
                column_types={name: pa.string() for name in header}, strings_can_be_null=False
            ),
        )
        for batch in reader:
            if edges:
                at = pc.cast(batch[_AT], pa.int64())
                inside = [
                    pc.and_(pc.greater_equal(at, lo), pc.less(at, hi))
                    for lo, hi in ((a, b), (c, d))
                ]
                batch = batch.filter(pc.or_(*inside))
            if batch.num_rows:
                lines = pc.binary_join_element_wise(*batch.columns, "\x1f")
                digest.update("\n".join(lines.to_pylist()).encode() + b"\n")
                rows += batch.num_rows
                names.update(pc.unique(batch["ticker"]).to_pylist())
        if unzip.wait():
            raise RuntimeError(f"{path}: pigz exited {unzip.returncode}")
    return rows, len(names), digest.hexdigest()


def check(massive: Path, day: date) -> None:
    key = tape.tape_key(windows.FAMILY, day)
    vendor = newest(massive / "tapes/manifest.jsonl")[key]
    held = newest(massive / WINDOWS_DIR / "manifest.jsonl")[key]
    out = _path(massive / WINDOWS_DIR, key)
    # the session's own edges, not the recorded ones
    edges = windows.windows_ns(*nyse_sessions(day, day)[day])
    want, got = row_digest(_path(massive / "tapes", key), edges), row_digest(out, None)
    if want != got or want[0] == 0:
        raise RuntimeError(f"{day}: the windows of the full file {want} are not the extract {got}")
    if held["source_sha256"] != vendor["sha256"] or md.sha256_file(out) != held["sha256"]:
        raise RuntimeError(f"{day}: a sha256 differs from its manifest")
    _append(
        massive / quotes.CHECKS,
        quotes.check_record(key, vendor["sha256"], held["sha256"], want[0], want[1]),
    )
    print(f"checked {day}: {want[0]} rows equal")


def _quotes_kept(
    data_root: Path, key: str, record: dict, checks: dict[str, dict], held: dict
) -> str | None:
    """Why a full quote day may not go yet, or None. Its day's trades are signed against it first."""
    day = key.rsplit("/", 1)[1].split(".")[0]
    out, passed = data_root / quotes.OUT, checks.get(key)
    extract, names = out / f"q_{day}.npz", quotes.records(out).get(day, {}).get("names")
    if passed is None or passed["source_sha256"] != record["sha256"]:
        return "no passed check of this file"
    if not names or passed["names"] != names:
        return "the check did not cover every name"
    if not extract.is_file() or md.sha256_file(extract) != passed["extract_sha256"]:
        return "the extract is not the one checked"
    trades = key.replace(windows.QUOTES, windows.FAMILY)
    if (
        trades not in held
        or summary.unchecked(data_root, trades, held[trades]["sha256"], checks)
        or checks[f"{trades}#summary"]["quotes_sha256"] != record["sha256"]
    ):
        return "the trades of its day are not summarised against it"
    return None


def _trades_kept(
    massive: Path, key: str, record: dict, checks: dict[str, dict], held: dict
) -> str | None:
    """Why a full trade day may not go yet, or None: its summary, made with the day's quotes when there are any, and from
    the first session of the window captures on, its windows."""
    if why := summary.unchecked(massive.parent.parent, key, record["sha256"], checks):
        return why
    quote = held.get(key.replace(windows.FAMILY, windows.QUOTES))
    if (quote["sha256"] if quote else None) != checks[f"{key}#summary"]["quotes_sha256"]:
        return "its summary was not made with the day's quotes"
    day = date.fromisoformat(key.rsplit("/", 1)[1].split(".")[0])
    if day < WINDOWS_SINCE:
        return None
    out, kept = _path(massive / WINDOWS_DIR, key), newest(
        massive / WINDOWS_DIR / "manifest.jsonl"
    ).get(key)
    if kept is None or not out.is_file() or md.sha256_file(out) != kept["sha256"]:
        return "its open and close windows are not held"
    if "cut_from" not in kept:
        return None  # the vendor's own day, captured and verified by the window tool
    passed = checks.get(key)
    if passed is None or passed["source_sha256"] != record["sha256"]:
        return "no passed check of this file"
    if passed["names"] != kept["names"]:
        return "the check did not cover every name"
    return (
        None if passed["extract_sha256"] == kept["sha256"] else "the extract is not the one checked"
    )


def standing(
    massive: Path, family: str, days: set[str] | None = None
) -> tuple[list[dict], dict[str, str]]:
    """(the recorded full days of `family` that may go, {key: why not} of the others still held);
    of `days` only when given."""
    checks, ready, held_back = newest(massive / quotes.CHECKS), [], {}
    held = newest(massive / "tapes/manifest.jsonl")
    for key, record in sorted(held.items()):
        source = _path(massive / "tapes", key)
        if f"/{family}/" not in key or (days is not None and source.name.split(".")[0] not in days):
            continue
        if record.get("status") == DELETED and not source.exists():
            continue
        if not source.is_file() or source.stat().st_size != record["size"]:
            held_back[key] = "the full file is missing or not its recorded size"
            continue
        why = (
            _quotes_kept(massive.parent.parent, key, record, checks, held)
            if family == windows.QUOTES
            else _trades_kept(massive, key, record, checks, held)
        )
        if why:
            held_back[key] = why
        else:
            ready.append(record)
    return ready, held_back


def delete(massive: Path, family: str, expect: int, days: set[str] | None = None) -> int:
    ready, held_back = standing(massive, family, days)
    if held_back or len(ready) != expect:
        print(f"nothing deleted: {len(ready)} may go, {expect} expected, {len(held_back)} may not")
        return 1
    freed = 0
    for record in ready:
        source = _path(massive / "tapes", record["key"])
        if record.get("status") != DELETED:
            _append(
                massive / "tapes/manifest.jsonl",
                record | {"status": DELETED, "recorded_at": format_iso_ts(datetime.now(UTC)),
                          "reason": "checked extract kept (todo 830)"},
            )  # fmt: skip
        freed += source.stat().st_size
        source.unlink()
    print(f"deleted {len(ready)} files, {freed / 2**30:.1f} GiB")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=("cut", "check", "list", "delete"))
    parser.add_argument("--data-root", type=Path, required=True, help="the checkout holding data/")
    parser.add_argument(
        "--days", help="comma-separated YYYY-MM-DD; with list and delete, only these"
    )
    parser.add_argument("--family", choices=tape.FAMILIES, help="with list and delete")
    parser.add_argument("--expect", type=int, help="how many files must be ready to delete")
    args = parser.parse_args(argv)
    massive = args.data_root / "data/massive"
    if args.mode in ("cut", "check"):
        if not args.days:
            parser.error(f"{args.mode} needs --days")
        for text in args.days.split(","):
            (cut if args.mode == "cut" else check)(massive, date.fromisoformat(text))
        return 0
    if not args.family:
        parser.error(f"{args.mode} needs --family")
    days = None if args.days is None else set(args.days.split(","))
    if args.mode == "delete":
        if not args.expect:
            parser.error("delete needs --expect")
        return delete(massive, args.family, args.expect, days)
    ready, held_back = standing(massive, args.family, days)
    print(f"{len(ready)} may go, {sum(r['size'] for r in ready) / 2**30:.1f} GiB")
    for key, why in held_back.items():
        print(f"KEEP {key}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
