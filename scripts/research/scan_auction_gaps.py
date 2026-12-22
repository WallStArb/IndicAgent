"""Auction-hold prereg step 1: condition codes and auction gaps on the Massive tapes. Read-only.

Per name-session it reads, from the trades tape, the condition codes within 60 s of the session
open and close (bounds from the market calendar, so early closes follow the calendar), every market
center official open print (condition 16) and official close print (15) in those windows, and, from
the quotes tape, the first valid quote midpoint at or after the open and the last at or before the
close. The reference print is the listing venue's own; when that venue prints several, the earliest
by SIP timestamp is the print and all of them are recorded.

Two stored prices are joined from market_data_ohlcv_tradeable: the session's first and last 15m
bars (the open the hold enters at and the close it exits at, the headline) and the 1d bar beside
them. The 15m grid is stamped at bar start and anchored on the session, so a name with no 15m bar
at the session's open has no entry and is counted as excluded_no_15m_bar. Each gap is also taken
between the official print and the quote midpoint of its leg, which is what a market-on-open or a
market-on-close order gives up against the quote.

The listing venue of a name on a session is the primary exchange in the latest Massive tickers
capture under data/massive/reference/tickers_active dated on or before the session; a session
before the first capture takes that capture. A name is not read from the tape for a session when
its code is not in the exchange table, when the capture lacks it, or when its code differs between
the capture the session takes and the next one.

It writes one CSV row per name-session read, a JSONL line per official print, a list of the names
left out of the tape read, and a summary JSON: pooled, and split by the stored 1d bar's vendor for
the 1d statistics and by the vendor of the session's first traded 5m bar for the 15m ones. The 15m
bars are derived for every bar, so their own vendor separates nothing; that 5m bar is the one the
15m open is derived from. The headline is the open gap on
the 15m first-bar open, with the 1d open beside it. Every gap is reported twice: over every used
name-session, and with the rows over 100 bp set aside, because stored bars are adjusted and the
print is as traded, so a name with a later split brings rows at thousands of bp. The X rule reads
the second, and the read is void when the rows set aside reach a tenth of the used rows. A row
enters a quantile only with a stored 1d bar, a 15m bar at the session's open, prints in both
windows and a listing-venue print at both ends; every other name-session is counted in one named
exclusion bucket, and the buckets partition names times sessions. A tape that ends any way but a
clean end of file, or that is out of ticker order, fails the run, and the summary is written only
after the last session. Nothing is written to the database or to git; results go to --out under
logs/.

--jobs N reads N sessions at once, each in a child process that writes its own rows and prints
file under the output directory's sessions folder; the parent, which alone reads the database
and builds the venue plan, concatenates them in session order and writes the summary once at
the end. A failing session fails the run and leaves no summary. The read is gzip-bound at one
core a session. Every tape stream runs under nice 19. The full run is a heavy job (scripts/ops/
heavy_jobs.txt lists it): not while another heavy job runs. Usage, from the repo root:
    .venv/bin/python -m scripts.research.scan_auction_gaps --names db|AAPL,JPM|file --days all|D1,D2 --out DIR
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import glob
import gzip
import hashlib
import json
import os
import signal
import statistics
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from datetime import time as dt_time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.apr_read import apr_int, read_apr_value_async  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402
from src.core.market_calendar import get_market_calendar  # noqa: E402

_ROOT = Path(__file__).resolve().parents[2]
TAPES = _ROOT / "data" / "massive" / "tapes"
TICKERS = _ROOT / "data" / "massive" / "reference" / "tickers_active"
CALENDAR_EXCHANGE = "NYSE"
WINDOW_NS = 60 * 10**9  # condition-code window either side of the open and the close
MIDPOINT_BAND_NS = 600 * 10**9  # midpoint search band after the open and before the close
OPEN_ID, OPEN_PRINTS = "16", ("17", "25")  # official open; opening trade and prints
CLOSE_ID, CLOSE_PRINTS = "15", ("19", "8")  # official close; closing trade and prints
# Massive stock exchange ids of the primary_exchange codes the tickers capture uses. Written out:
# exchanges/all.json reuses an id across asset classes (stock 10 is NYSE, crypto 10 is Binance).
EXCHANGE_IDS = {"XNYS": 10, "XNAS": 12, "ARCX": 11, "BATS": 19}
SCANNED, UNMAPPED_VENUE, VENUE_CHANGE_WINDOW = (
    "scanned",
    "unmapped_venue",
    "venue_change_window",
)
GAP_15M_KEYS = (
    "gap_open15m_print_bp",
    "gap_open15m_mid_bp",
    "gap_close15m_print_bp",
    "gap_close15m_mid_bp",
)
GAP_KEYS = ("gap_open_print_bp", "gap_close_print_bp", "gap_open_mid_bp", "gap_close_mid_bp")
# The official print against the quote midpoint of its leg, the bp of the midpoint over the print.
TAPE_KEYS = ("gap_open_print_mid_bp", "gap_close_print_mid_bp")
ALL_GAP_KEYS = GAP_15M_KEYS + GAP_KEYS + TAPE_KEYS
# Only a stored-versus-print gap can be a bar-adjustment error. A print far from its quote is a
# volatile open, and setting such rows aside would remove the wildest opens from the X read.
WRONG_SCALE_KEYS = (
    "gap_open15m_print_bp",
    "gap_close15m_print_bp",
    "gap_open_print_bp",
    "gap_close_print_bp",
)
HEADLINE = "gap_open15m_print_bp"  # the X rule reads this key's p90_abs, pooled
ALL_ROWS, UNDER_100BP = "all_rows", "under_100bp"
WRONG_SCALE_BP = (
    100.0  # above this a gap is a bar-adjustment problem (a later split), not an auction fact
)
VOID_SHARE = (
    0.1  # the prereg: the read is void when the rows set aside reach this share of the used rows
)
PRESENCE_KEYS = ("has_open_id16", "has_open_17_25", "has_close_id15", "has_close_19_8")
BUCKETS = (
    "excluded_unmapped_venue",
    "excluded_venue_change_window",
    "excluded_no_stored_bar",
    "excluded_no_15m_bar",
    "excluded_no_tape_in_windows",
    "excluded_no_open_print",
    "excluded_no_close_print",
    "name_sessions_used",
)
ROW_BUCKETS = BUCKETS[2:]  # the buckets of a name-session that was read from the tape
COLUMNS = [
    "day",
    "name",
    "stored_open",
    "stored_close",
    "open_15m",
    "close_15m",
    "open_print",
    "close_print",
    "mid_open",
    "mid_close",
    *GAP_15M_KEYS,
    *GAP_KEYS,
    *TAPE_KEYS,
    *PRESENCE_KEYS,
    "codes_open",
    "codes_close",
    "n_open_official",
    "n_close_official",
    "open_print_is_largest",
    "stored_vendor",
    "stored_kind",
    "stored_vendor_5m",
    "over_100bp",
    "venue",
    "open_candidates",
    "close_candidates",
]
ROWS_FILE, PRINTS_FILE, SUMMARY_FILE, EXCLUDED_FILE = (
    "step1_rows.csv",
    "step1_prints.jsonl",
    "step1_summary.json",
    "step1_excluded.txt",
)
EXIT_TAPE_FAILED = 4
EXIT_SESSION_FAILED = 5
EXIT_SESSION_TIMED_OUT = 6
POLL_SECONDS = 1
SESSIONS_DIR = "sessions"
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
BAR_15M = timedelta(minutes=15)


class TapeError(RuntimeError):
    """A tape ended any way but a clean end of file or the scan's own early stop, or is out of
    ticker order."""


def session_bounds_ns(day: str, calendar=None) -> tuple[int, int]:
    """The session's open and close in UTC nanoseconds from the market calendar (early closes
    included); raises KeyError for a day that is not a trading day."""
    calendar = calendar or get_market_calendar()
    opened, closed = calendar.session_bounds(CALENDAR_EXCHANGE, date.fromisoformat(day))
    return int(opened.value), int(closed.value)


def session_instants(
    day: str, opened_ns: int, closed_ns: int
) -> tuple[datetime, datetime, datetime, datetime]:
    """The bounds the stored reads take, as UTC instants: the day's [start, end) for the 1d bar,
    then the session's open and the start of its last 15m bar."""
    start = datetime.combine(date.fromisoformat(day), dt_time.min, tzinfo=UTC)
    opened = _EPOCH + timedelta(microseconds=opened_ns // 1000)
    closed = _EPOCH + timedelta(microseconds=closed_ns // 1000)
    return start, start + timedelta(days=1), opened, closed - BAR_15M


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


def capture_dates() -> dict[date, Path]:
    """The tickers captures on disk, {date: directory}; the directory names mix YYYYMMDD and
    YYYY-MM-DD."""
    out: dict[date, Path] = {}
    for path in sorted(TICKERS.iterdir()):
        digits = "".join(c for c in path.name if c.isdigit())
        if path.is_dir() and len(digits) == 8:
            out[date(int(digits[:4]), int(digits[4:6]), int(digits[6:]))] = path
    return out


def _named(path: Path) -> str:
    try:
        return str(path.relative_to(_ROOT))
    except ValueError:
        return str(path)


def read_capture(directory: Path) -> tuple[dict[str, str], list[dict]]:
    """{ticker: primary_exchange} of the stock tickers in one capture, and the files read with
    their sha256."""
    codes: dict[str, str] = {}
    files = []
    for path in sorted(directory.glob("*.json.gz")):
        with gzip.open(path, "rb") as handle:
            blob = handle.read()
        files.append({"path": _named(path), "sha256": hashlib.sha256(blob).hexdigest()})
        for record in json.loads(blob)["results"]:
            if record.get("market") == "stocks":
                codes[record["ticker"]] = record.get("primary_exchange") or ""
    return codes, files


def venue_plan(
    sessions: Sequence[str], names: Sequence[str]
) -> tuple[dict[str, dict[str, tuple[int | None, str]]], dict]:
    """({session: {name: (exchange id or None, reason)}}, the source record for the summary).

    A session takes the latest capture dated on or before it, or the first capture when it is
    earlier than all of them. The reason is SCANNED; UNMAPPED_VENUE when the code is not in
    EXCHANGE_IDS or the capture lacks the ticker; VENUE_CHANGE_WINDOW when the code differs between
    the capture the session takes and the next capture, so the venue of a session strictly between
    the two is not known."""
    captures = capture_dates()
    if not captures:
        raise SystemExit(f"no tickers capture under {TICKERS}")
    days = sorted(captures)
    last_session = date.fromisoformat(sessions[-1])
    read = [d for d in days if d <= last_session] or [days[0]]
    following = dict(zip(days, days[1:], strict=False))
    # A capture after the last session bounds the change window of the last bucket.
    wanted = read + [following[read[-1]]] if read[-1] in following else read
    codes: dict[date, dict[str, str]] = {}
    files = []
    for day in wanted:
        codes[day], read_files = read_capture(captures[day])
        files.append({"date": day.isoformat(), "files": read_files, "tickers": len(codes[day])})
    plan: dict[str, dict[str, tuple[int | None, str]]] = {s: {} for s in sessions}
    taken_count: Counter[date] = Counter()
    before_first = 0
    for session in sessions:
        session_day = date.fromisoformat(session)
        taken = max((d for d in read if d <= session_day), default=read[0])
        taken_count[taken] += 1
        before_first += session_day < read[0]
        next_capture = following.get(taken)
        for name in names:
            code = codes[taken].get(name)
            venue = EXCHANGE_IDS.get(code) if code else None
            if venue is None:
                reason = UNMAPPED_VENUE
            elif (
                next_capture is not None
                and session_day > taken
                and codes[next_capture].get(name) != code
            ):
                reason = VENUE_CHANGE_WINDOW
            else:
                reason = SCANNED
            plan[session][name] = (venue, reason)
    changes = []
    for taken, next_capture in zip(wanted, wanted[1:]):
        for name in names:
            if name in codes[taken] and codes[next_capture].get(name) != codes[taken][name]:
                changes.append(
                    {
                        "name": name,
                        "from": codes[taken][name],
                        "to": codes[next_capture].get(name),
                        "between": [taken.isoformat(), next_capture.isoformat()],
                    }
                )
    sources = {
        "exchange_ids": EXCHANGE_IDS,
        "captures": files,
        "sessions_per_capture": {d.isoformat(): n for d, n in sorted(taken_count.items())},
        "sessions_before_first_capture": before_first,
        "first_capture": read[0].isoformat(),
        "capture_after_last_session": (
            following[read[-1]].isoformat() if read[-1] in following else None
        ),
        "venue_changes": changes,
    }
    return plan, sources


def tape_path(family: str, day: str) -> Path:
    return TAPES / family / day[:4] / day[5:7] / f"{day}.csv.gz"


def session_days(selection: str, trades_only: bool = False) -> list[str]:
    """Days present in both tapes (the trades tape alone when `trades_only`), or the selected ones
    among them, ascending."""

    def present(family: str) -> set[str]:
        return {
            os.path.basename(p)[:10]
            for p in glob.glob(str(TAPES / family / "*" / "*" / "*.csv.gz"))
        }

    both = sorted(
        present("trades_v1") if trades_only else present("quotes_v1") & present("trades_v1")
    )
    return both if selection == "all" else sorted(d for d in selection.split(",") if d in both)


def _zcat_command(path: Path) -> list[str]:
    """The command that streams a tape to standard output."""
    return ["nice", "-n", "19", "zcat", str(path)]


def stream_rows(family: str, day: str, names: set[str]) -> Iterator[list[str]]:
    """Rows of the wanted tickers. The read relies on the file being sorted by ticker: it stops
    after the last wanted one and kills zcat, and a ticker that sorts below the one before it is a
    loud failure. Any other end of the stream must be zcat's clean exit: a truncated or corrupt
    file, or a short row, raises TapeError naming the file and the byte reached."""
    if not names:
        return
    path = tape_path(family, day)
    last = max(names)
    proc = subprocess.Popen(
        _zcat_command(path),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=1 << 20,
    )
    position = 0
    stopped = False
    finished = False  # the stream reached its end without a stop or an exception
    previous = None
    try:
        header = proc.stdout.readline()
        position += len(header)
        width = len(next(csv.reader([header.decode()]))) if header else 0
        for raw in proc.stdout:
            position += len(raw)
            row = next(csv.reader([raw.decode()]))
            if len(row) != width:
                raise TapeError(
                    f"{path}: a row of {len(row)} fields, not {width}, at byte {position}"
                )
            if previous is not None and row[0] < previous:
                raise TapeError(
                    f"{path}: ticker {row[0]} sorts below {previous} at byte {position}: "
                    "the tape is out of order"
                )
            previous = row[0]
            if row[0] in names:
                yield row
            elif row[0] > last:
                stopped = True
                break
        else:
            finished = True  # only the loop's own end: a stop leaves the reader writing
    finally:
        # At the end of the tape the reader is waited for, never killed: its exit can trail its
        # last byte on a slow host, and a kill in that window reads as a failed tape. After a stop
        # or an exception it is killed: it is blocked writing into a pipe nobody reads, and waiting
        # for it deadlocks.
        if not finished and proc.poll() is None:
            proc.kill()
        proc.wait()
    if not stopped and proc.returncode != 0:
        message = proc.stderr.read().decode(errors="replace").strip()
        raise TapeError(f"{path}: zcat exit {proc.returncode} after {position} bytes: {message}")


def scan_trades(day: str, venues: dict[str, int], opened: int, closed: int) -> dict[str, dict]:
    """Per ticker with a venue: the condition codes of both windows and every official print in
    them (exchange id, price, size, offset from the window's start, the row's codes)."""
    res: dict[str, dict] = {
        name: {"codes_open": {}, "codes_close": {}, "open_prints": [], "close_prints": []}
        for name in venues
    }
    for row in stream_rows("trades_v1", day, set(venues)):
        sip = int(row[8])
        for label, center, official in (("open", opened, OPEN_ID), ("close", closed, CLOSE_ID)):
            if not in_window(sip, center):
                continue
            found = res[row[0]]
            codes = split_codes(row[1])
            for code in codes:
                found["codes_" + label][code] = found["codes_" + label].get(code, 0) + 1
            if official in codes:
                found[label + "_prints"].append(
                    {
                        "exchange": int(row[3]),
                        "price": float(row[6]),
                        "size": float(row[9]),
                        "offset_ns": sip - (center - WINDOW_NS),
                        "codes": row[1],
                    }
                )
    return res


def official_print(prints: Sequence[dict], venue: int) -> dict | None:
    """The listing venue's print; when the venue printed several, the earliest by SIP timestamp
    (the tape order keeps a tie on the first)."""
    best = None
    for found in prints:
        if found["exchange"] == venue and (best is None or found["offset_ns"] < best["offset_ns"]):
            best = found
    return best


def is_largest(prints: Sequence[dict], chosen: dict | None) -> int:
    """1 when the chosen print has the largest size of the window's official prints (a tie counts
    as yes), else 0. Other venues print their own official open, so 0 is where a wrong venue
    would show; it is a diagnostic, never a gate."""
    if chosen is None:
        return 0
    return int(all(chosen["size"] >= found["size"] for found in prints))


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


def _price(print_: dict | None) -> float | None:
    return None if print_ is None else print_["price"]


def _candidates(prints: Sequence[dict]) -> str:
    return json.dumps([[p["exchange"], p["price"], p["size"], p["offset_ns"]] for p in prints])


def row_for(day: str, name: str, stored: tuple, trades: dict, quotes: dict, venue: int) -> dict:
    stored_open, stored_close, stored_vendor, stored_kind, open_15m, close_15m, vendor_5m = stored
    codes_open, codes_close = trades["codes_open"], trades["codes_close"]
    open_found = official_print(trades["open_prints"], venue)
    close_found = official_print(trades["close_prints"], venue)
    open_px, close_px = _price(open_found), _price(close_found)
    mid_open, mid_close = quotes["mid_open"], quotes["mid_close"]
    row = {
        "day": day,
        "name": name,
        "stored_open": stored_open,
        "stored_close": stored_close,
        "open_15m": open_15m,
        "close_15m": close_15m,
        "open_print": open_px,
        "close_print": close_px,
        "mid_open": mid_open,
        "mid_close": mid_close,
        "gap_open15m_print_bp": bp_gap(open_15m, open_px),
        "gap_open15m_mid_bp": bp_gap(open_15m, mid_open),
        "gap_close15m_print_bp": bp_gap(close_15m, close_px),
        "gap_close15m_mid_bp": bp_gap(close_15m, mid_close),
        "gap_open_print_bp": bp_gap(stored_open, open_px),
        "gap_close_print_bp": bp_gap(stored_close, close_px),
        "gap_open_mid_bp": bp_gap(stored_open, mid_open),
        "gap_close_mid_bp": bp_gap(stored_close, mid_close),
        "gap_open_print_mid_bp": bp_gap(mid_open, open_px),
        "gap_close_print_mid_bp": bp_gap(mid_close, close_px),
        "has_open_id16": int(OPEN_ID in codes_open),
        "has_open_17_25": int(any(c in codes_open for c in OPEN_PRINTS)),
        "has_close_id15": int(CLOSE_ID in codes_close),
        "has_close_19_8": int(any(c in codes_close for c in CLOSE_PRINTS)),
        "codes_open": json.dumps(codes_open, sort_keys=True),
        "codes_close": json.dumps(codes_close, sort_keys=True),
        "n_open_official": len(trades["open_prints"]),
        "n_close_official": len(trades["close_prints"]),
        "open_print_is_largest": is_largest(trades["open_prints"], open_found),
        "stored_vendor": stored_vendor,
        "stored_kind": stored_kind,
        "stored_vendor_5m": vendor_5m,
        "over_100bp": 0,
        "venue": venue,
        "open_candidates": _candidates(trades["open_prints"]),
        "close_candidates": _candidates(trades["close_prints"]),
    }
    # stored bars are adjusted and the print is as traded: a later split shows as a huge gap
    row["over_100bp"] = int(
        any(row[key] is not None and abs(row[key]) > WRONG_SCALE_BP for key in WRONG_SCALE_KEYS)
    )
    return row


def bucket_of(row: dict) -> str:
    """The one bucket of a name-session that was read from the tape."""
    if row["stored_open"] is None:
        return "excluded_no_stored_bar"
    if row["open_15m"] is None:
        return "excluded_no_15m_bar"
    if row["codes_open"] == "{}" and row["codes_close"] == "{}":
        return "excluded_no_tape_in_windows"
    if row["open_print"] is None:
        return "excluded_no_open_print"
    if row["close_print"] is None:
        return "excluded_no_close_print"
    return "name_sessions_used"


def _quantiles(absolute: Sequence[float], used: int) -> dict:
    return {
        "n": len(absolute),
        "share_of_used": len(absolute) / used if used else None,
        "median_abs": statistics.median(absolute) if absolute else None,
        "p90_abs": percentile(absolute, 0.9),
    }


def _flagged(used: Sequence[dict]) -> int:
    """The wrong-scale rows among the used ones: `over_100bp` is 1."""
    return sum(r["over_100bp"] for r in used)


def _kept(used: Sequence[dict], key: str) -> list[float]:
    """The key's absolute gaps over the used rows that are not wrong-scale."""
    return [abs(r[key]) for r in used if not r["over_100bp"] and r[key] is not None]


def _gap_block(used: Sequence[dict], key: str) -> dict:
    """One gap key over the used rows, twice: every row with a value, and with the wrong-scale
    rows (those `over_100bp` flags) set aside and counted beside it."""
    return {
        ALL_ROWS: _quantiles([abs(r[key]) for r in used if r[key] is not None], len(used)),
        UNDER_100BP: {
            **_quantiles(_kept(used, key), len(used)),
            "set_aside_over_100bp": _flagged(used),
        },
    }


def _stats(used: Sequence[dict], keys: Sequence[str]) -> dict:
    """Presence rates and the gap blocks over the name-sessions that enter the quantiles."""
    out: dict = {}
    for key in PRESENCE_KEYS:
        out["rate_" + key] = sum(r[key] for r in used) / len(used) if used else None
    # other venues print their own official open: a used row whose listing-venue print is not
    # the window's largest is where a wrong venue would show
    out["used_open_print_not_largest"] = sum(1 for r in used if not r["open_print_is_largest"])
    for key in keys:
        out[key] = _gap_block(used, key)
    return out


def _x_block(used: Sequence[dict]) -> dict:
    """What the X rule reads over these used rows: the headline's gaps with the wrong-scale rows
    set aside, the rows set aside, and whether the read is void."""
    set_aside = _flagged(used)
    share = set_aside / len(used) if used else None
    return {
        "name_sessions_used": len(used),
        **_quantiles(_kept(used, HEADLINE), len(used)),
        "set_aside_over_100bp": set_aside,
        "set_aside_share": share,
        "void": share is not None and share >= VOID_SHARE,
    }


def _vendor_block(vendor_rows: Sequence[dict], keys: Sequence[str]) -> dict:
    """One vendor's name-sessions: its sessions, its buckets among the rows read from the tape,
    and its statistics."""
    counts = Counter(bucket_of(r) for r in vendor_rows)
    used = [r for r in vendor_rows if bucket_of(r) == "name_sessions_used"]
    return {
        "sessions": len({r["day"] for r in vendor_rows}),
        "name_sessions": len(vendor_rows),
        **{key: counts[key] for key in ROW_BUCKETS},
        **_stats(used, keys),
    }


def summarise(
    rows: Sequence[dict],
    names: int,
    sessions: int,
    not_read: Counter,
    trades_only: bool = False,
) -> dict:
    """Pooled presence rates and gap blocks over the name-sessions that enter them, and the same
    per vendor: the 1d statistics by the stored 1d bar's vendor, the 15m statistics by the
    vendor of the session's first traded 5m bar. The exclusion buckets partition names times sessions: not read from the tape
    (unmapped venue, venue change window), then no stored 1d bar, no 15m bar at the session's open,
    no prints in the windows, no listing-venue open print, no listing-venue close print; what
    remains is used."""
    name_sessions = names * sessions
    counts = Counter(bucket_of(r) for r in rows)
    buckets = {
        "excluded_unmapped_venue": not_read[UNMAPPED_VENUE],
        "excluded_venue_change_window": not_read[VENUE_CHANGE_WINDOW],
        **{key: counts[key] for key in ROW_BUCKETS},
    }
    if sum(buckets.values()) != name_sessions:
        raise ValueError(
            f"the exclusion buckets sum to {sum(buckets.values())}, not names times sessions "
            f"{name_sessions}"
        )
    used = [r for r in rows if bucket_of(r) == "name_sessions_used"]
    with_1d = [r for r in rows if r["stored_open"] is not None]
    vendors = sorted({r["stored_vendor"] for r in with_1d if r["stored_vendor"]})
    vendors_5m = sorted({r["stored_vendor_5m"] for r in with_1d if r["stored_vendor_5m"]})
    out: dict = {
        "names": names,
        "sessions": sessions,
        "name_sessions": name_sessions,
        "trades_only": trades_only,
        "headline": HEADLINE,
        "headline_block": UNDER_100BP,
        **buckets,
        **_stats(used, ALL_GAP_KEYS),
    }
    out["rows_5m_vendor_differs_from_1d"] = sum(
        1
        for r in with_1d
        if r["stored_vendor"]
        and r["stored_vendor_5m"]
        and r["stored_vendor"] != r["stored_vendor_5m"]
    )
    out["x_read"] = {
        "key": HEADLINE,
        "block": UNDER_100BP,
        "void_share": VOID_SHARE,
        "pooled": _x_block(used),
        "by_vendor_5m": {
            vendor: _x_block([r for r in used if r["stored_vendor_5m"] == vendor])
            for vendor in vendors_5m
        },
    }
    out["by_vendor"] = {
        vendor: _vendor_block(
            [r for r in with_1d if r["stored_vendor"] == vendor], GAP_KEYS + TAPE_KEYS
        )
        for vendor in vendors
    }
    out["by_vendor_5m"] = {
        vendor: _vendor_block(
            [r for r in with_1d if r["stored_vendor_5m"] == vendor], GAP_15M_KEYS + TAPE_KEYS
        )
        for vendor in vendors_5m
    }
    return out


_NAMES_SQL = "SELECT symbol FROM instruments WHERE is_active AND compute_eligible ORDER BY symbol"
_STORED_SQL = """
SELECT symbol, open, close, vendor, kind FROM market_data_ohlcv_tradeable
WHERE timeframe = '1d' AND timestamp >= $1 AND timestamp < $2 AND symbol = ANY($3)
"""
_BARS_15M_SQL = """
SELECT symbol, timestamp, open, close FROM market_data_ohlcv_tradeable
WHERE timeframe = '15m' AND timestamp = ANY($1) AND symbol = ANY($2)
"""
# The session's first traded 5m bar, the one the 15m open is derived from: its vendor is the era.
_FIRST_5M_SQL = """
SELECT DISTINCT ON (symbol) symbol, timestamp, vendor FROM market_data_ohlcv_tradeable
WHERE timeframe = '5m' AND timestamp >= $1 AND timestamp < $2 AND symbol = ANY($3)
ORDER BY symbol, timestamp
"""


SESSION_DEADLINE_KEY = "infra.scan_auction_gaps.session_deadline_seconds"


async def _session_deadline(dsn: str) -> int:
    """The per-session time limit (seconds) from APR; unset is an error, not a default."""
    conn = await connect_with_codecs(dsn)
    try:
        return apr_int(await read_apr_value_async(conn, SESSION_DEADLINE_KEY))
    finally:
        await conn.close()


async def _db(dsn: str, names_arg: str | None, days: list[str], names: list[str] | None, instants):
    conn = await connect_with_codecs(dsn)
    try:
        if names_arg == "db":
            names = [r["symbol"] for r in await conn.fetch(_NAMES_SQL)]
        wanted = sorted(names)
        stored: dict[str, dict[str, list]] = {}
        for day in days:
            day_start, day_end, first_bar, last_bar = instants[day]
            rows = await conn.fetch(_STORED_SQL, day_start, day_end, wanted)
            # [1d open, 1d close, 1d vendor, 1d kind, first 15m bar's open, last 15m bar's close,
            # the vendor of the session's first traded 5m bar]
            stored[day] = {
                r["symbol"]: [
                    float(r["open"]),
                    float(r["close"]),
                    r["vendor"],
                    r["kind"],
                    None,
                    None,
                    None,
                ]
                for r in rows
            }
            bars = await conn.fetch(_BARS_15M_SQL, [first_bar, last_bar], wanted)
            for bar in bars:
                found = stored[day].get(bar["symbol"])
                if found is None:
                    continue
                if bar["timestamp"] == first_bar:
                    found[4] = float(bar["open"])
                elif bar["timestamp"] == last_bar:
                    found[5] = float(bar["close"])
            first_5m = await conn.fetch(_FIRST_5M_SQL, first_bar, first_bar + BAR_15M, wanted)
            for bar in first_5m:
                found = stored[day].get(bar["symbol"])
                if found is not None:
                    found[6] = bar["vendor"]
        return names, {
            day: {s: tuple(v) for s, v in per_day.items()} for day, per_day in stored.items()
        }
    finally:
        await conn.close()


def names_from(arg: str) -> list[str] | None:
    """None means the database's compute_eligible set; else a file of names or a comma list."""
    if arg == "db":
        return None
    if os.path.isfile(arg):
        return [x.strip() for x in open(arg) if x.strip()]
    return arg.split(",")


NO_QUOTE = {"mid_open": None, "mid_close": None, "t_open": None, "t_close": None}


def session_rows(
    day: str,
    venues: dict[str, int],
    opened: int,
    closed: int,
    stored: dict[str, tuple],
    trades_only: bool = False,
) -> tuple[list[dict], list[str]]:
    """One session through the tapes: its rows and its print lines. With `trades_only` the quotes
    tape is not read and every quote-derived field is empty (the midpoints and the gaps to them)."""
    trades = scan_trades(day, venues, opened, closed)
    quotes = (
        {name: NO_QUOTE for name in venues}
        if trades_only
        else scan_quotes(day, set(venues), opened, closed)
    )
    rows: list[dict] = []
    lines: list[str] = []
    for name in venues:
        row = row_for(
            day, name, stored.get(name, (None,) * 7), trades[name], quotes[name], venues[name]
        )
        rows.append(row)
        for label, code in (("open", OPEN_ID), ("close", CLOSE_ID)):
            for found in trades[name][label + "_prints"]:
                lines.append(
                    json.dumps(
                        {"day": day, "name": name, "which": label, "code": code, **found},
                        sort_keys=True,
                    )
                )
    return rows, lines


def _write_session(parts: Path, day: str, rows: list[dict], lines: list[str]) -> None:
    """A session's own files under the sessions directory, read back by the parent."""
    (parts / f"{day}.rows.json").write_text(json.dumps(rows))
    (parts / f"{day}.prints.jsonl").write_text("".join(line + "\n" for line in lines))
    print(day, "done", len(rows), flush=True)


def run_session(parts: Path, day: str, tapes: Path) -> int:
    """The child process's whole work: one prepared session, from its manifest to its files."""
    global TAPES
    TAPES = tapes
    session = json.loads((parts / f"{day}.manifest.json").read_text())
    stored = {name: tuple(values) for name, values in session["stored"].items()}
    try:
        rows, lines = session_rows(
            day,
            session["venues"],
            session["opened"],
            session["closed"],
            stored,
            session.get("trades_only", False),
        )
    except TapeError as error:
        print(f"tape failed in session {day}: {error}", file=sys.stderr)
        return EXIT_TAPE_FAILED
    _write_session(parts, day, rows, lines)
    return 0


def _child_command(parts: Path, day: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "scripts.research.scan_auction_gaps",
        "--session",
        str(parts),
        day,
        "--tapes",
        str(TAPES),
    ]


def _raise_on_signal(number: int, frame) -> None:
    """SIGTERM or SIGHUP ends the runner through its `finally`, which kills the children's groups
    (they left the runner's group, so a group kill of the job no longer reaches them)."""
    raise SystemExit(128 + number)


def _stop_group(proc: subprocess.Popen) -> None:
    """End a child and its zcat grandchildren: the child leads its own process group."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def _run_children(
    parts: Path, days: Sequence[str], jobs: int, limit_seconds: float
) -> tuple[str, int] | None:
    """The sessions in `jobs` child processes, started in order. None when every child exited 0;
    else the first session that failed and its exit code. A child still running `limit_seconds`
    after its own start counts as failed with EXIT_SESSION_TIMED_OUT (a child shows no progress
    before it finishes, and it writes to inherited files, so a slow parent cannot block it). After
    a failure no further child starts and the running ones are killed with their process groups,
    also when the runner itself is interrupted."""
    queue = list(days)
    running: dict[subprocess.Popen, tuple[str, float]] = {}
    failed = None
    previous = {
        number: signal.signal(number, _raise_on_signal)
        for number in (signal.SIGTERM, signal.SIGHUP)
    }
    try:
        while running or (queue and failed is None):
            while queue and failed is None and len(running) < jobs:
                day = queue.pop(0)
                command = _child_command(parts, day)
                proc = subprocess.Popen(command, cwd=_ROOT, start_new_session=True)
                running[proc] = (day, time.monotonic())
            time.sleep(POLL_SECONDS)
            for proc in [p for p in running if p.poll() is not None]:
                day, _ = running.pop(proc)
                if proc.returncode != 0 and failed is None:
                    failed = (day, proc.returncode)
            now = time.monotonic()
            for proc, (day, started) in list(running.items()):
                if now - started > limit_seconds:
                    print(
                        f"session {day} ran past {limit_seconds:g} s; killed",
                        file=sys.stderr,
                        flush=True,
                    )
                    _stop_group(proc)
                    del running[proc]
                    if failed is None:
                        failed = (day, EXIT_SESSION_TIMED_OUT)
            if failed is not None:
                for proc in running:
                    _stop_group(proc)
                running.clear()
    finally:
        for proc in running:
            _stop_group(proc)
        for number, handler in previous.items():
            signal.signal(number, handler)
    return failed


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--names", help="db, a file of names, or a comma list")
    ap.add_argument("--days", help="all or a comma list of sessions")
    ap.add_argument("--out", help="output directory")
    ap.add_argument("--dsn", default=None, help="default: Settings().database_url")
    ap.add_argument(
        "--jobs", type=int, default=1, help="sessions read at once, each in its own process"
    )
    ap.add_argument(
        "--trades-only",
        action="store_true",
        help="read only the trades tape: no quote scan, the midpoint fields stay empty",
    )
    ap.add_argument("--session", nargs=2, metavar=("PARTS_DIR", "DAY"), help=argparse.SUPPRESS)
    ap.add_argument("--tapes", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.session:
        return run_session(Path(args.session[0]), args.session[1], Path(args.tapes or TAPES))
    for required in ("names", "days", "out"):
        if getattr(args, required) is None:
            ap.error(f"--{required} is required")
    if args.jobs < 1:
        ap.error("--jobs must be at least 1")
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    days = (
        session_days(args.days, trades_only=True) if args.trades_only else session_days(args.days)
    )
    if not days:
        raise SystemExit(f"no session days found under {TAPES} for --days {args.days!r}")
    calendar = get_market_calendar()
    bounds = {day: session_bounds_ns(day, calendar) for day in days}
    instants = {day: session_instants(day, *bounds[day]) for day in days}
    names_list, stored = asyncio.run(_db(dsn, args.names, days, names_from(args.names), instants))
    names = sorted(set(names_list))
    plan, sources = venue_plan(days, names)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    # A failed run leaves no summary: an earlier one in this directory is removed first.
    (out_dir / SUMMARY_FILE).unlink(missing_ok=True)
    not_read: Counter[str] = Counter()
    left_out: Counter[tuple[str, str]] = Counter()
    parts = out_dir / SESSIONS_DIR
    parts.mkdir(parents=True, exist_ok=True)
    sessions: dict[str, dict] = {}
    for day in days:
        opened, closed = bounds[day]
        venues = {n: v for n, (v, why) in plan[day].items() if why == SCANNED}
        for name, (_, why) in plan[day].items():
            if why != SCANNED:
                not_read[why] += 1
                left_out[(name, why)] += 1
        sessions[day] = {
            "opened": opened,
            "closed": closed,
            "venues": venues,
            "stored": {n: stored[day].get(n, (None,) * 7) for n in venues},
            "trades_only": args.trades_only,
        }
        (parts / f"{day}.manifest.json").write_text(json.dumps(sessions[day]))
    try:
        if args.jobs == 1:
            for day in days:
                session = sessions[day]
                rows, lines = session_rows(
                    day,
                    session["venues"],
                    session["opened"],
                    session["closed"],
                    {n: tuple(v) for n, v in session["stored"].items()},
                    args.trades_only,
                )
                _write_session(parts, day, rows, lines)
        else:
            limit = asyncio.run(_session_deadline(dsn))
            failed = _run_children(parts, days, args.jobs, limit)
            if failed is not None:
                print(
                    f"session {failed[0]} failed with exit {failed[1]}; no summary written",
                    file=sys.stderr,
                )
                return failed[1] or EXIT_SESSION_FAILED
    except TapeError as error:
        print(f"tape failed, no summary written: {error}", file=sys.stderr)
        return EXIT_TAPE_FAILED
    rows: list[dict] = []
    with (
        open(out_dir / ROWS_FILE, "w", newline="") as rows_handle,
        open(out_dir / PRINTS_FILE, "w") as prints_handle,
    ):
        writer = csv.DictWriter(rows_handle, fieldnames=COLUMNS)
        writer.writeheader()
        for day in days:
            part_rows = json.loads((parts / f"{day}.rows.json").read_text())
            writer.writerows(part_rows)
            rows.extend(part_rows)
            prints_handle.write((parts / f"{day}.prints.jsonl").read_text())
    summary = summarise(rows, len(names), len(days), not_read, args.trades_only)
    summary["sources"] = sources
    with open(out_dir / EXCLUDED_FILE, "w") as handle:
        for (name, why), count in sorted(left_out.items()):
            handle.write(f"{name}\t{why}\t{count}\n")
    (out_dir / SUMMARY_FILE).write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
