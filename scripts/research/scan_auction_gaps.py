"""Auction-hold prereg step 1: condition codes and auction gaps on the Massive tapes. Read-only.

Per name-session it reads, from the trades tape, the condition codes within 60 s of the session
open and close (bounds from the market calendar, so early closes follow the calendar), the official
open print (condition 16) and official close print (15), and, from the quotes tape, the first valid
quote midpoint at or after the open and the last at or before the close. It joins the stored 1d
open and close (market_data_ohlcv_tradeable, read-only) and writes one CSV row per name-session
plus a summary JSON. Nothing is written to the database or to git; results go to --out under logs/.

One tape stream at a time, each under nice 19. The full run is a heavy job: not while another heavy
job runs. Usage, from the repo root:
    .venv/bin/python -m scripts.research.scan_auction_gaps --names db|AAPL,JPM|file --days all|D1,D2 --out DIR
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import glob
import json
import os
import statistics
import subprocess
import sys
from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402
from src.core.market_calendar import get_market_calendar  # noqa: E402

TAPES = Path(__file__).resolve().parents[2] / "data" / "massive" / "tapes"
EXCHANGE = "NYSE"
WINDOW_NS = 60 * 10**9  # condition-code window either side of the open and the close
MIDPOINT_BAND_NS = 600 * 10**9  # midpoint search band after the open and before the close
OPEN_ID, OPEN_PRINTS = "16", ("17", "25")  # official open; opening trade and prints
CLOSE_ID, CLOSE_PRINTS = "15", ("19", "8")  # official close; closing trade and prints
GAP_KEYS = ("gap_open_print_bp", "gap_close_print_bp", "gap_open_mid_bp", "gap_close_mid_bp")
PRESENCE_KEYS = ("has_open_id16", "has_open_17_25", "has_close_id15", "has_close_19_8")
COLUMNS = [
    "day", "name", "stored_open", "stored_close", "open_print", "close_print", "mid_open",
    "mid_close", *GAP_KEYS, *PRESENCE_KEYS, "codes_open", "codes_close", "n_open_official", "n_close_official", "stored_vendor", "stored_kind",
]  # fmt: skip


def session_bounds_ns(day: str, calendar=None) -> tuple[int, int]:
    """The session's open and close in UTC nanoseconds from the market calendar (early closes
    included); raises KeyError for a day that is not a trading day."""
    calendar = calendar or get_market_calendar()
    opened, closed = calendar.session_bounds(EXCHANGE, date.fromisoformat(day))
    return int(opened.value), int(closed.value)


def split_codes(field: str) -> list[str]:
    """The condition codes of a tape row ("12,37" gives two); an empty field is "none"."""
    return field.split(",") if field else ["none"]


def in_window(sip_ns: int, center_ns: int, width_ns: int = WINDOW_NS) -> bool:
    return center_ns - width_ns <= sip_ns <= center_ns + width_ns


def bp_gap(value: float | None, reference: float | None) -> float | None:
    """Signed gap of value over reference in basis points; None when either is missing or the
    reference is zero."""
    if value is None or reference is None or reference == 0:
        return None
    return 1e4 * (value - reference) / reference


def percentile(values: Sequence[float], q: float) -> float | None:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))] if ordered else None


def _has_tape(row: dict) -> bool:
    return row["codes_open"] != "{}" or row["codes_close"] != "{}"


def summarise(rows: Sequence[dict], names: int, sessions: int) -> dict:
    """Presence rates of the code groups and the median and 90th percentile of the absolute gaps."""
    # a name-session needs a stored bar and tape prints in a window to say anything about a code
    no_stored = [r for r in rows if r["stored_open"] is None]
    no_tape = [r for r in rows if r["stored_open"] is not None and not _has_tape(r)]
    used = [r for r in rows if r["stored_open"] is not None and _has_tape(r)]
    out: dict = {"names": names, "sessions": sessions, "name_sessions": len(rows)}
    out["excluded_no_stored_bar"] = len(no_stored)
    out["excluded_no_tape_in_windows"] = len(no_tape)
    out["name_sessions_used"] = len(used)
    for key in PRESENCE_KEYS:
        out["rate_" + key] = sum(r[key] for r in used) / len(used) if used else None
    for key in GAP_KEYS:
        absolute = [abs(r[key]) for r in used if r[key] is not None]
        out[key] = {
            "n": len(absolute),
            "median_abs": statistics.median(absolute) if absolute else None,
            "p90_abs": percentile(absolute, 0.9),
            # split-shaped or wrong-scale rows (a stored bar adjusted for a later split, a bad print)
            "n_over_100bp": sum(1 for v in absolute if v > 100),
        }
    return out


def tape_path(family: str, day: str) -> Path:
    return TAPES / family / day[:4] / day[5:7] / f"{day}.csv.gz"


def session_days(selection: str) -> list[str]:
    """Days present in both tapes, or the selected ones among them."""

    def present(family: str) -> set[str]:
        return {
            os.path.basename(p)[:10]
            for p in glob.glob(str(TAPES / family / "*" / "*" / "*.csv.gz"))
        }

    both = sorted(present("quotes_v1") & present("trades_v1"))
    return both if selection == "all" else [d for d in selection.split(",") if d in both]


def stream_rows(family: str, day: str, names: set[str]) -> Iterator[list[str]]:
    """Rows of the wanted tickers; the files are sorted by ticker, so stop after the last one."""
    last = max(names)
    proc = subprocess.Popen(
        ["nice", "-n", "19", "zcat", str(tape_path(family, day))],
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1 << 20,
    )
    try:
        reader = csv.reader(proc.stdout)
        next(reader)
        for row in reader:
            if row[0] in names:
                yield row
            elif row[0] > last:
                break
    finally:
        proc.kill()
        proc.wait()


def scan_trades(day: str, names: set[str], opened: int, closed: int) -> dict[str, dict]:
    res = {
        n: {"codes_open": {}, "codes_close": {}, "open_px": None, "close_px": None, "size_open": None, "size_close": None, "n_open_official": 0, "n_close_official": 0}
        for n in names
    }  # fmt: skip
    for row in stream_rows("trades_v1", day, names):
        sip = int(row[8])
        for label, center, official in (("open", opened, OPEN_ID), ("close", closed, CLOSE_ID)):
            if not in_window(sip, center):
                continue
            x = res[row[0]]
            codes = split_codes(row[1])
            for code in codes:
                x["codes_" + label][code] = x["codes_" + label].get(code, 0) + 1
            if official in codes:
                x["n_" + label + "_official"] += 1
                size = float(row[9])
                # several venues print their own official open and close; the consolidated
                # primary-listing print is the largest, the earliest on a tie
                if x["size_" + label] is None or size > x["size_" + label]:
                    x["size_" + label], x[label + "_px"] = size, float(row[6])
    return res


def scan_quotes(day: str, names: set[str], opened: int, closed: int) -> dict[str, dict]:
    res = {n: {"mid_open": None, "mid_close": None, "t_open": None, "t_close": None} for n in names}
    for row in stream_rows("quotes_v1", day, names):
        bid, ask = float(row[5]), float(row[2])
        if bid <= 0 or ask <= 0 or ask < bid:
            continue
        sip, x = int(row[11]), res[row[0]]
        if opened <= sip <= opened + MIDPOINT_BAND_NS and (
            x["t_open"] is None or sip < x["t_open"]
        ):
            x["t_open"], x["mid_open"] = sip, (bid + ask) / 2
        if closed - MIDPOINT_BAND_NS <= sip <= closed and (
            x["t_close"] is None or sip > x["t_close"]
        ):
            x["t_close"], x["mid_close"] = sip, (bid + ask) / 2
    return res


def row_for(day: str, name: str, stored: tuple, trades: dict, quotes: dict) -> dict:
    stored_open, stored_close, stored_vendor, stored_kind = stored
    codes_open, codes_close = trades["codes_open"], trades["codes_close"]
    return {
        "day": day, "name": name, "stored_open": stored_open, "stored_close": stored_close,
        "open_print": trades["open_px"], "close_print": trades["close_px"],
        "mid_open": quotes["mid_open"], "mid_close": quotes["mid_close"],
        "gap_open_print_bp": bp_gap(stored_open, trades["open_px"]),
        "gap_close_print_bp": bp_gap(stored_close, trades["close_px"]),
        "gap_open_mid_bp": bp_gap(stored_open, quotes["mid_open"]),
        "gap_close_mid_bp": bp_gap(stored_close, quotes["mid_close"]),
        "has_open_id16": int(OPEN_ID in codes_open),
        "has_open_17_25": int(any(c in codes_open for c in OPEN_PRINTS)),
        "has_close_id15": int(CLOSE_ID in codes_close),
        "has_close_19_8": int(any(c in codes_close for c in CLOSE_PRINTS)),
        "codes_open": json.dumps(codes_open, sort_keys=True),
        "codes_close": json.dumps(codes_close, sort_keys=True),
        "n_open_official": trades["n_open_official"], "n_close_official": trades["n_close_official"],
        "stored_vendor": stored_vendor, "stored_kind": stored_kind,
    }  # fmt: skip


_NAMES_SQL = "SELECT symbol FROM instruments WHERE is_active AND compute_eligible ORDER BY symbol"
_STORED_SQL = """
SELECT symbol, open, close, vendor, kind FROM market_data_ohlcv_tradeable
WHERE timeframe = '1d' AND timestamp >= $1::date AND timestamp < $1::date + 1 AND symbol = ANY($2)
"""


async def _db(dsn: str, names_arg: str | None, days: list[str], names: list[str] | None):
    conn = await connect_with_codecs(dsn)
    try:
        if names_arg == "db":
            names = [r["symbol"] for r in await conn.fetch(_NAMES_SQL)]
        stored = {}
        for day in days:
            rows = await conn.fetch(_STORED_SQL, date.fromisoformat(day), sorted(names))
            stored[day] = {
                r["symbol"]: (float(r["open"]), float(r["close"]), r["vendor"], r["kind"])
                for r in rows
            }
        return names, stored
    finally:
        await conn.close()


def names_from(arg: str) -> list[str] | None:
    """None means the database's compute_eligible set; else a file of names or a comma list."""
    if arg == "db":
        return None
    if os.path.isfile(arg):
        return [x.strip() for x in open(arg) if x.strip()]
    return arg.split(",")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--names", required=True)
    ap.add_argument("--days", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dsn", default=None, help="default: Settings().database_url")
    args = ap.parse_args(argv)
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    days = session_days(args.days)
    if not days:
        raise SystemExit(f"no session days found under {TAPES} for --days {args.days!r}")
    names_list, stored = asyncio.run(_db(dsn, args.names, days, names_from(args.names)))
    names = set(names_list)
    calendar = get_market_calendar()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    with open(out_dir / "step1_rows.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for day in days:
            opened, closed = session_bounds_ns(day, calendar)
            trades = scan_trades(day, names, opened, closed)
            quotes = scan_quotes(day, names, opened, closed)
            for name in sorted(names):
                row = row_for(
                    day,
                    name,
                    stored[day].get(name, (None, None, None, None)),
                    trades[name],
                    quotes[name],
                )
                writer.writerow(row)
                rows.append(row)
            handle.flush()
            print(day, "done", len(names), flush=True)
    summary = summarise(rows, len(names), len(days))
    (out_dir / "step1_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
