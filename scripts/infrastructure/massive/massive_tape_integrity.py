"""Check the Massive tape outputs under ``data/massive/tapes*`` and list what to pull again.

Every manifest record is checked against its file (present, recorded size; with ``--hash`` the
recorded sha256, and that a full-day file decompresses, since its sha256 was taken from whatever
landed), every ``.csv.gz`` is checked for a record, and every NYSE session of the span is
checked for trades coverage: a full day, or a window capture made with the current windows. Holidays
are not sessions. Part files and ``staging/`` count as absent. Quote tapes are a chosen slice, so
they are verified but have no expected session list; a defective quote capture is listed to
capture again. A full day recorded as deleted (``massive_tape_retire``) is not expected;
the spread extract of a deleted quote day, and the summary of a deleted trade day, are checked and hashed in its place.

Read only. It never takes ``run.lock`` (a pull holds it without waiting) and never moves or deletes
a file. ``--hash`` reads every file, so run it when nothing heavy is running; it writes the
recorded digests to ``data/massive/tape_sha256.txt`` (``cd data/massive && sha256sum -c
tape_sha256.txt``, on this host or a copy).

    massive_tape_integrity --data-root <checkout> --through 2026-12-22
    massive_tape_integrity --data-root <checkout> --through 2026-12-22 --hash

Exit 0 only with no gap, no narrow-only day and no defect.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_quote_spread_extract as quotes
from scripts.infrastructure.massive import massive_tape_slice as tape
from scripts.infrastructure.massive import massive_tape_windows as windows
from scripts.infrastructure.massive import massive_trade_summary_extract as summary
from src.intelligence.bars.sessions import nyse_sessions

SINCE = date(2025, 1, 2)  # first session of the tape span
FULL_DIR = "tapes"
HASH_FILE = "tape_sha256.txt"


@dataclass(frozen=True)
class Held:
    """One recorded file and what is wrong with it."""

    path: Path
    key: str
    full: bool
    windows_ns: tuple[int, ...] | None
    sha256: str
    defect: str | None


def _extract_of(massive: Path, key: str, deep: bool) -> Held:
    """The spread extract that stands for a deleted quote day. A deleted trade day needs no such
    record: its session must be covered by a window capture."""
    day = key.rsplit("/", 1)[1].split(".")[0]
    out = massive.parent.parent / quotes.OUT
    path, record = out / f"q_{day}.npz", quotes.records(out).get(day)
    defect = None
    if record is None or not path.is_file():
        defect = "missing"
    elif path.stat().st_size != record["bytes"]:
        defect = "size"
    elif deep and md.sha256_file(path) != record["sha256"]:
        defect = "sha256"
    return Held(path, key, False, None, record["sha256"] if record else "0" * 64, defect)


def _summary_of(massive: Path, key: str, deep: bool) -> list[Held]:
    """The summary and the auction prints of a deleted trade day."""
    data_root, day = massive.parent.parent, key.rsplit("/", 1)[1].split(".")[0]
    record = quotes.records(data_root / summary.OUT).get(day)
    held = []
    for kind, path in summary.files(data_root, day).items():
        defect = None
        if record is None or not path.is_file():
            defect = "missing"
        elif path.stat().st_size != record[f"{kind}_bytes"]:
            defect = "size"
        elif deep and md.sha256_file(path) != record[f"{kind}_sha256"]:
            defect = "sha256"
        sha256 = record[f"{kind}_sha256"] if record else "0" * 64
        held.append(Held(path, key, False, None, sha256, defect))
    return held


def check_dir(root: Path, deep: bool) -> tuple[list[Held], list[Path]]:
    """(recorded files, unrecorded .csv.gz files) of one tape directory. The last manifest line of
    a key is the one that describes its file."""
    full = root.name == FULL_DIR
    records = {r["key"]: r for r in windows._records(root / "manifest.jsonl")}
    held = []
    for key, r in records.items():
        if r.get("status") == "deleted":  # massive_tape_retire: a file still there is unrecorded
            if f"/{windows.QUOTES}/" in key:
                held.append(_extract_of(root.parent, key, deep))
            else:
                held += _summary_of(root.parent, key, deep)
            continue
        path = root / key.removeprefix("us_stocks_sip/")
        size = r["size"] if full else r["bytes"]  # a capture's "size" is the vendor's source
        defect = None
        if not path.is_file():
            defect = "missing"
        elif path.stat().st_size != size:
            defect = "size"
        elif deep and md.sha256_file(path) != r["sha256"]:
            defect = "sha256"
        elif deep and full and subprocess.run(["gzip", "-tq", str(path)]).returncode:
            defect = "gzip"
        span = None if full else tuple(r["windows_ns"])
        held.append(Held(path, key, full, span, r["sha256"], defect))
    known = {h.path for h in held}
    unrecorded = sorted(
        path
        for family in tape.FAMILIES
        for path in (root / family).rglob("*.csv.gz")
        if path not in known
    )
    return held, unrecorded


@dataclass(frozen=True)
class Report:
    missing: list[date]  # no usable copy and no full-day record: windows pull
    narrow: list[date]  # only a capture made with other windows: pull into a second directory
    restore: list[tuple[str, date]]  # (family, day) of a defective full-day file
    quotes: list[tuple[str, date]]  # (directory, day) of a defective quote capture
    defects: list[Held]
    unrecorded: list[Path]

    @property
    def clean(self) -> bool:
        return not (self.missing or self.narrow or self.defects or self.unrecorded)


def assess(
    held: list[Held],
    unrecorded: list[Path],
    sessions: dict[date, tuple[datetime, datetime]],
) -> Report:
    by_key: dict[str, list[Held]] = {}
    for h in held:
        by_key.setdefault(h.key, []).append(h)
    missing, narrow = [], []
    for day, hours in sorted(sessions.items()):
        copies = by_key.get(tape.tape_key(windows.FAMILY, day), [])
        good = [h for h in copies if h.defect is None]
        current = windows.windows_ns(*hours)
        if any(h.full or h.windows_ns == current for h in good):
            continue
        if any(h.full for h in copies):
            continue  # restored as a full day, listed under restore
        (narrow if good else missing).append(day)
    defects = [h for h in held if h.defect]
    restore = sorted(
        (h.path.parts[-4], date.fromisoformat(h.path.name.split(".")[0])) for h in defects if h.full
    )
    quotes = sorted(
        (h.path.parts[-5], date.fromisoformat(h.path.name.split(".")[0]))
        for h in defects
        if not h.full and h.path.parts[-4] == windows.QUOTES
    )
    return Report(missing, narrow, restore, quotes, defects, unrecorded)


def render(report: Report, data_root: Path) -> list[str]:
    days = lambda found: ",".join(map(str, found))  # noqa: E731
    lines = [f"DEFECT {h.defect} {h.path}" for h in report.defects]
    lines += [f"UNRECORDED {path}" for path in report.unrecorded]
    # A pull skips a file of the recorded size, so a wrong-content file has to go first.
    lines += [
        f"MOVE ASIDE BEFORE PULLING {h.path}"
        for h in report.defects
        if h.defect in ("sha256", "gzip")
        and h.path.suffix not in (".npz", ".parquet")  # an extract has no second source
    ]
    pull = f"massive_tape_windows --data-root {data_root} --apply"
    if report.missing:
        lines.append(f"MISSING {len(report.missing)} ({pull} --days): {days(report.missing)}")
    if report.narrow:
        lines.append(
            f"NARROW {len(report.narrow)} ({pull} --out-name tapes_windows_46 --days): "
            f"{days(report.narrow)}"
        )
    for directory in sorted({name for name, _ in report.quotes}):
        found = [day for name, day in report.quotes if name == directory]
        lines.append(
            f"RECAPTURE {len(found)} ({pull} --family quotes_v1 --out-name {directory} --days): "
            f"{days(found)}"
        )
    for family in tape.FAMILIES:
        if found := [day for name, day in report.restore if name == family]:
            lines.append(
                f"RESTORE {len(found)} (massive_tape_slice --data-root {data_root} "
                f"--families {family} --apply --days): {days(found)}"
            )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--data-root", type=Path, required=True, help="the checkout holding data/")
    parser.add_argument(
        "--through", type=date.fromisoformat, required=True, help="last session expected"
    )
    parser.add_argument("--since", type=date.fromisoformat, default=SINCE)
    parser.add_argument("--hash", action="store_true", help="recompute every sha256 and write them")
    args = parser.parse_args(argv)
    massive = args.data_root / "data/massive"
    if not (massive / FULL_DIR / "manifest.jsonl").exists():
        parser.error(f"no tape manifest under {massive / FULL_DIR}: wrong --data-root")

    held: list[Held] = []
    unrecorded: list[Path] = []
    for root in sorted(p for p in massive.glob("tapes*") if p.is_dir()):
        found, stray = check_dir(root, args.hash)
        tape.log(f"{root.name}: {len(found)} recorded, {len(stray)} unrecorded")
        held += found
        unrecorded += stray
    sessions = nyse_sessions(args.since, args.through)
    report = assess(held, unrecorded, sessions)
    for line in render(report, args.data_root):
        print(line)

    if args.hash:
        # The recorded digests, not today's: a damaged or lost file must fail `sha256sum -c`.
        out = massive / HASH_FILE
        part = out.with_suffix(".part")
        part.write_text(
            "".join(
                f"{h.sha256}  {h.path.relative_to(massive)}\n"
                for h in sorted(held, key=lambda h: h.path)
            )
        )
        part.replace(out)
        tape.log(f"{len(held)} recorded digests written to {out}")
    tape.log(
        f"{len(sessions)} sessions: {len(report.missing)} missing, {len(report.narrow)} narrow, "
        f"{len(report.defects)} defective files, {len(report.unrecorded)} unrecorded"
    )
    return 0 if report.clean else 1


if __name__ == "__main__":
    sys.exit(main())
