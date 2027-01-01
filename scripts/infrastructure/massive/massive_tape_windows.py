"""Capture only the open and close windows of Massive trades_v1 or quotes_v1 day files, for every name.

A day file is downloaded whole (a gzip object cannot be read by range), filtered to the two windows
around the NYSE session's open and close, verified, and the whole file removed. Output lands in
``data/massive/tapes_windows/trades_v1/<yyyy>/<mm>/<day>.csv.gz`` with its own manifest, so a
filtered file is never read as a full day. A day already held in full under ``data/massive/tapes``
is skipped and not touched. A held capture is skipped whatever its windows were: each manifest line
records its own ``windows_ns``, and a run logs how many held captures differ from the current ones.

Reading the files: sizes and prices keep the vendor's number format, which changes across the span
(``5711`` in 2025-12, ``1.000000`` in 2026-03, truly fractional sizes included), so parse as float. The 15 minutes after the close also hold the official
close rows (condition 15) republished about 10 minutes later, at the same price and size: take the
first, never sum or count them.

``--family quotes_v1`` keeps the raw quotes of the same windows under
``data/massive/tapes_windows_quotes``, plus, so the quote in force at a window start is known, each
name's last quote before the open window and its last one between the two windows. Those carry rows
have timestamps outside the windows (manifest ``carry_rows``). The source must be ordered by name,
then time, or the day fails.

``--data-root`` is the checkout whose ``data/massive`` holds the tapes, never a throwaway worktree
(its ignored files go with it).

    massive_tape_windows --data-root <checkout> --days 2025-12-24,2025-12-26           # list only
    massive_tape_windows --data-root <checkout> --days 2025-12-24,2025-12-26 --apply   # capture
    massive_tape_windows --data-root <checkout> --family quotes_v1 --days 2025-06-02 --apply
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_tape_slice as tape
from src.core.service_utils import format_iso_ts
from src.intelligence.bars.sessions import nyse_sessions

# A transfer that stalls is cut and retried (curl has no such limit by default).
_CURL_LIMITS = ("--connect-timeout", "30", "--speed-limit", "1000", "--speed-time", "120")
FAMILY = "trades_v1"
QUOTES = "quotes_v1"
OUT_NAMES = {FAMILY: "tapes_windows", QUOTES: "tapes_windows_quotes"}
# Around the session open: 45 minutes of trading after it, so intraday entries and exits up to
# 10:15 on a full day are covered (lead 2026-12-23).
OPEN_WINDOW = (timedelta(minutes=-1), timedelta(minutes=46))
# Around the session close: the last 46 minutes of trading (15:14 on a full day, relative to the
# close so early closes work), then 15 minutes after it. Closing auction prints were measured up to
# 4.48 minutes after the close. Captures made with other windows record them in windows_ns.
CLOSE_WINDOW = (timedelta(minutes=-46), timedelta(minutes=15))
_TAIL = "sip_timestamp,size,tape,trf_id,trf_timestamp"
_QUOTE_TAIL = "sip_timestamp,tape,trf_timestamp"

# sip_timestamp is the fifth field from the end; the quoted conditions field holds commas, so
# fields are only counted from the right. Times are compared as text of equal length: awk's numbers are
# doubles, which round 19 digits to 256 ns. Captures recorded before 2027-01-01 and the quote filter below
# have that rounding at their edges.
_FILTER = f"""
NR == 1 {{ if ($0 !~ /,{_TAIL}\\r?$/) {{ bad = 1; exit 3 }} print; next }}
{{ t = $(NF-4) ""
   if (length(t) != 19) {{ bad = 1; exit 3 }}
   if (t >= a "" && t < b "") {{ print; n[$1]++; o++ }} else if (t >= c "" && t < d "") {{ print; n[$1]++; k++ }} }}
END {{ if (bad) exit 3
      print "open", o + 0 > counts; print "close", k + 0 > counts
      for (s in n) print "name", s, n[s] > counts }}
"""
# A name's pending row before the open window (pre) or between the windows (mid) is printed when the
# name reaches the next window or ends, so the output keeps the source order and has no duplicates.
_QUOTE_FILTER = f"""
function keep(row) {{ print row; n[name]++ }}
function carry(row) {{ keep(row); r++ }}
function flush() {{ if (pre != "") carry(pre); if (mid != "") carry(mid); pre = mid = "" }}
NR == 1 {{ if ($0 !~ /,{_QUOTE_TAIL}\\r?$/) {{ bad = 1; exit 3 }} print; next }}
{{ t = $(NF-2) + 0
   if ($1 != name) {{ flush(); name = $1; if (name in seen) {{ bad = 1; exit 3 }} seen[name] }}
   else if (t < last) {{ bad = 1; exit 3 }}
   last = t
   if (t < a) pre = $0
   else if (t < b) {{ flush(); keep($0); o++ }}
   else if (t < c) {{ if (pre != "") {{ carry(pre); pre = "" }} mid = $0 }}
   else {{ flush(); if (t < d) {{ keep($0); k++ }} }} }}
END {{ if (bad) exit 3
      flush()
      print "open", o + 0 > counts; print "close", k + 0 > counts; print "carry", r + 0 > counts
      for (s in n) print "name", s, n[s] > counts }}
"""
_RECOUNT = 'NR > 1 { n[$1]++ } END { for (s in n) print "name", s, n[s] }'


def windows_ns(open_at: datetime, close_at: datetime) -> tuple[int, int, int, int]:
    """[open from, open to, close from, close to) in epoch nanoseconds."""
    edges = [open_at + d for d in OPEN_WINDOW] + [close_at + d for d in CLOSE_WINDOW]
    a, b, c, d = (int(e.timestamp()) * 10**9 for e in edges)
    return a, b, c, d


def _pipe(script: str) -> str:
    """Run a bash pipeline that fails when any stage fails (a truncated gzip included)."""
    return subprocess.run(
        ["bash", "-c", "set -o pipefail; " + script], check=True, capture_output=True, text=True
    ).stdout


def _sync(path: Path) -> None:
    """fsync a file or directory: the source is removed only after its capture is on disk."""
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def filter_day(
    source: Path, out: Path, edges: tuple[int, int, int, int], family: str = FAMILY
) -> dict:
    """Write the windows of `source` to `out`, verify `out` by re-reading it, and return the
    counts. Raises, leaving no `out`, when the source is not read whole, a window is empty or the
    re-read per-name counts differ from the filter's."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(out.suffix + ".part")
    counts = out.with_suffix(out.suffix + ".counts")
    a, b, c, d = edges
    program = out.with_suffix(out.suffix + ".awk")
    program.write_text(_QUOTE_FILTER if family == QUOTES else _FILTER)
    try:
        _pipe(
            f"zcat '{source}' | awk -F, -v a={a} -v b={b} -v c={c} -v d={d} "
            f"-v counts='{counts}' -f '{program}' | gzip -6 > '{part}'"
        )
        found = [line.split(" ") for line in counts.read_text().splitlines()]
        rows = {f[0]: int(f[1]) for f in found if f[0] != "name"}
        names = {f[1]: int(f[2]) for f in found if f[0] == "name"}
        if not rows.get("open") or not rows.get("close"):
            raise RuntimeError(f"{source.name}: an empty window {rows}")
        again = _pipe(f"zcat '{part}' | awk -F, '{_RECOUNT}'")
        reread = {f[1]: int(f[2]) for f in (line.split(" ") for line in again.splitlines())}
        if reread != names or sum(names.values()) != sum(rows.values()):
            raise RuntimeError(f"{source.name}: the filtered file does not hold the counted rows")
        _sync(part)
        part.rename(out)
        _sync(out.parent)
    finally:
        for path in (part, counts, program):
            path.unlink(missing_ok=True)
    return {**{f"{kind}_rows": count for kind, count in rows.items()}, "names": len(names)}


def capture_day(
    cfg: md.S3Config,
    item: tape.TapeFile,
    edges: tuple[int, int, int, int],
    min_free: int,
    out_root: Path,
) -> bool:
    """Download one day under `out_root`/staging, filter and verify it, then remove the whole file."""
    name = f"{item.day}.csv.gz"
    # The ETag in the name ties a resumed part file to the one vendor version it began with.
    source = out_root / "staging" / f"{item.day}.{item.etag}.csv.gz"
    out = out_root / item.family / f"{item.day.year}/{item.day.month:02d}" / name
    source.parent.mkdir(parents=True, exist_ok=True)
    if not (source.exists() and source.stat().st_size == item.size):
        part = source.with_name(source.name + ".part")
        for attempt in range(tape.MAX_ATTEMPTS):
            if shutil.disk_usage(out_root).free < min_free + item.size:
                tape.log(f"disk low before {item.key}")
                return False
            proc = tape._s3(
                cfg,
                "/" + tape.quote(item.key),
                ("-C", "-", "-o", str(part), "-w", "%{http_code}", *_CURL_LIMITS),
                fail=True,
            )
            code = proc.stdout.decode().strip()[-3:]
            have = part.stat().st_size if part.exists() else 0
            if code in ("200", "206", "416") and have == item.size:
                part.rename(source)
                break
            tape.log(f"{item.key} attempt {attempt} http {code} size {have}/{item.size}")
            if code not in ("200", "206"):
                if code not in tape.RETRY_CODES:
                    part.unlink(missing_ok=True)
                time.sleep(min(600, 30 * 2**attempt))
        else:
            return False
    try:
        counts = filter_day(source, out, edges, item.family)
    except (RuntimeError, subprocess.CalledProcessError):
        # A damaged staged file would fail every rerun: remove it so the next run downloads again.
        if subprocess.run(["gzip", "-t", str(source)], capture_output=True).returncode:
            source.unlink(missing_ok=True)
        raise
    record = {
        **asdict(item),
        "day": str(item.day),
        "source_sha256": md.sha256_file(source),
        "windows_ns": list(edges),
        "name_filter": "all",
        **counts,
        "bytes": out.stat().st_size,
        "sha256": md.sha256_file(out),
        "recorded_at": format_iso_ts(datetime.now(UTC)),
    }
    with tape._lock:
        with (out_root / "manifest.jsonl").open("a") as manifest:
            manifest.write(json.dumps(record) + "\n")
            manifest.flush()
            os.fsync(manifest.fileno())
        _sync(out_root)
    source.unlink()
    tape.log(f"done {item.day} {item.size / 1e9:.2f} GB kept {record['bytes'] / 1e9:.3f} GB")
    return True


def _records(manifest: Path) -> list[dict]:
    if not manifest.exists():
        return []
    return [json.loads(line) for line in manifest.read_text().splitlines()]


def held_keys(tapes: Path, out_root: Path) -> set[str]:
    """Days held in full or as a capture, the file on disk at the recorded size."""
    held = set()
    for root, size_field in ((tapes, "size"), (out_root, "bytes")):
        for r in _records(root / "manifest.jsonl"):
            path = root / r["key"].removeprefix("us_stocks_sip/")
            if path.exists() and path.stat().st_size == r[size_field]:
                held.add(r["key"])
    return held


def other_windows(out_root: Path, sessions: dict[date, tuple[datetime, datetime]]) -> list[str]:
    """Days among `sessions` whose recorded capture used other windows than the current ones."""
    return sorted(
        r["day"]
        for r in _records(out_root / "manifest.jsonl")
        if (day := date.fromisoformat(r["day"])) in sessions
        and r["windows_ns"] != list(windows_ns(*sessions[day]))
    )


@contextlib.contextmanager
def _one_run(out_root: Path):
    """Exclusive for the whole run: two runs would share the staging and part paths."""
    out_root.mkdir(parents=True, exist_ok=True)
    with (out_root / "run.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--days", required=True, help="comma-separated YYYY-MM-DD sessions")
    parser.add_argument("--data-root", type=Path, required=True, help="the checkout holding data/")
    parser.add_argument("--family", choices=tuple(OUT_NAMES), default=FAMILY)
    parser.add_argument(
        "--out-name",
        help="directory under data/massive for the captures (default by family); a second name "
        "re-captures days the first already holds, leaving the first untouched",
    )
    parser.add_argument("--apply", action="store_true", help="without it, list and size only")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--min-free-gb", type=int, default=400)
    parser.add_argument("--env-file", type=Path, default=tape.REPO_ROOT / ".env")
    args = parser.parse_args(argv)
    tapes = args.data_root / "data/massive/tapes"
    args.out_name = args.out_name or OUT_NAMES[args.family]
    if (
        args.out_name == "tapes"
        or args.out_name == ".."
        or Path(args.out_name).name != args.out_name
    ):
        parser.error("--out-name is one directory name, never the full-day tapes")
    out_root = args.data_root / "data/massive" / args.out_name
    if not (tapes / "manifest.jsonl").exists():
        parser.error(f"no tape manifest under {tapes}: wrong --data-root")

    if any(r["family"] != args.family for r in _records(out_root / "manifest.jsonl")):
        parser.error(f"{out_root.name} holds captures of another family than {args.family}")

    wanted = sorted({date.fromisoformat(text) for text in args.days.split(",")})
    sessions = nyse_sessions(min(wanted), max(wanted))
    if unknown := [str(d) for d in wanted if d not in sessions]:
        parser.error(f"not NYSE sessions: {unknown}")
    cfg = md.S3Config(_env_file=args.env_file)  # type: ignore[call-arg]
    held = held_keys(tapes, out_root)
    todo = [d for d in wanted if tape.tape_key(args.family, d) not in held]
    if differ := other_windows(out_root, {d: sessions[d] for d in wanted}):
        tape.log(f"{len(differ)} held captures used other windows: {differ}")
    listed = tape.list_days(cfg, todo, (args.family,))
    if unlisted := [str(d) for d in todo if d not in listed]:
        tape.log(f"not listed: {unlisted}")
        return 2
    total = sum(files[0].size for files in listed.values())
    tape.log(
        f"{len(wanted)} sessions, {len(wanted) - len(todo)} held, {total / 1e9:.1f} GB to read"
    )
    if not args.apply:
        return 0

    def one(day: date) -> str | None:
        try:
            edges = windows_ns(*sessions[day])
            if capture_day(cfg, listed[day][0], edges, args.min_free_gb * 10**9, out_root):
                return None
        except Exception as error:  # one bad day is reported and does not stop the others
            tape.log(f"FAILED {day}: {error}")
        return str(day)

    with _one_run(out_root), ThreadPoolExecutor(args.workers) as pool:
        failed = [d for d in pool.map(one, todo) if d]
    tape.log(f"windows finished; {len(failed)} failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
