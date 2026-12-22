"""Load Massive 1m bars of the compute-eligible names into minute_bar_cache.

Dry run by default: reads the day files, prints counts and the row balance (traded minutes in,
bars out, unmapped tickers, per-name first and last bar), writes nothing. ``--apply`` writes
through one serial connection in main; file reading may use a small process pool whose workers
return arrays only (filtered to the wanted tickers, at most 2 x workers files in flight).
``--rebuild`` deletes, in each day's own transaction, that New York session day's rows of the names
and then copies the day, committing once; a killed run leaves whole days only and the same command
resumes it. Never touches ohlcv_raw or market_data_ohlcv. The default ``--root`` is the repo's
data directory; from a worktree pass ``--root /home/bg/dev/indicagent/data/massive/files/minute_aggs_v1``.
Exit 0 only when no name is unmapped and no ticker fell back to its symbol.

Adjustment: src/intelligence/bars/minute_adjust.py (splits still in force, effective_date on or
after the bar's date). A name ends at its listing_end.last_session when it has one, else at the
last file date.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict, deque
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import psycopg

from src.config.settings import get_settings
from src.intelligence.bars.massive_flat import (
    MinuteRows,
    extended_bounds_ns,
    file_trading_date,
    read_minute_rows,
)
from src.intelligence.bars.minute_adjust import (
    ActionRow,
    AdjustedMinutes,
    adjust_symbol_day,
    cumulative_factor,
    effective_actions,
)
from src.intelligence.bars.vendor_ingress import MASSIVE_FILES_ROOT

_ROOT = Path(__file__).resolve().parents[3] / MASSIVE_FILES_ROOT / "minute_aggs_v1"
# first session of the span the readiness work covers (an argument default, not a threshold)
_DEFAULT_START = date(2025, 9, 29)
_COLUMNS = "symbol, ts, open, high, low, close, volume, is_regular, adjustment_factor"


@dataclass
class Balance:
    """Row balance: minutes in against bars out, per run."""

    files: int = 0
    rows_in: int = 0
    untraded: int = 0
    bars_out: int = 0
    unmapped: set[str] = field(default_factory=set)
    fallback: set[str] = field(default_factory=set)
    first: dict[str, datetime] = field(default_factory=dict)
    last: dict[str, datetime] = field(default_factory=dict)


def day_files(root: Path, start: date, end: date | None) -> list[tuple[date, Path]]:
    found = sorted(root.glob("*/*/*.csv.gz"))
    out = [(file_trading_date(p), p) for p in found]
    return [(d, p) for d, p in out if d >= start and (end is None or d <= end)]


def filter_tickers(rows: MinuteRows, wanted: frozenset[str]) -> MinuteRows:
    """Rows of the wanted tickers only (about 100x smaller); counts keep the whole file's."""
    keep_codes = np.flatnonzero([str(t) in wanted for t in rows.tickers])
    mask = np.isin(rows.ticker_index, keep_codes)
    remap = np.full(len(rows.tickers), -1, dtype=np.int64)
    remap[keep_codes] = np.arange(len(keep_codes))
    return MinuteRows(
        tickers=rows.tickers[keep_codes],
        ticker_index=remap[rows.ticker_index[mask]],
        t_ns=rows.t_ns[mask],
        open=rows.open[mask],
        high=rows.high[mask],
        low=rows.low[mask],
        close=rows.close[mask],
        volume_micro=rows.volume_micro[mask],
        regular=rows.regular[mask],
        n_untraded_rows=rows.n_untraded_rows,
        n_rows=rows.n_rows,
    )


def _read_day(args: tuple[date, Path, frozenset[str]]) -> tuple[date, MinuteRows]:
    day, path, wanted = args
    return day, filter_tickers(read_minute_rows(path, day), wanted)


def bounded_map(pool: Any, fn: Any, items: list[Any], in_flight: int) -> Any:
    """Yield ``fn(item)`` results in order with at most ``in_flight`` submitted and unconsumed."""
    pending: deque[Future[Any]] = deque()
    for item in items:
        pending.append(pool.submit(fn, item))
        if len(pending) >= in_flight:
            yield pending.popleft().result()
    while pending:
        yield pending.popleft().result()


def delete_session_day(cur: Any, symbols: list[str], day: date) -> None:
    """Delete the names' rows of one New York session day (00:00 to 23:59 ET, as the reader)."""
    first_ns, last_ns = extended_bounds_ns(day)
    cur.execute(
        "DELETE FROM minute_bar_cache WHERE symbol = ANY(%s) AND ts >= %s AND ts <= %s",
        (symbols, _stamp(first_ns), _stamp(last_ns)),
    )


def read_eligible(cur: Any) -> list[str]:
    # same filter as get_active_contracts(dimension='compute'); that call also returns front-month
    # futures (no equity minute file) and opens its own connection, so the SQL stays here
    cur.execute("SELECT symbol FROM instruments WHERE is_active AND compute_eligible ORDER BY 1")
    return [r[0] for r in cur.fetchall()]


def read_actions(cur: Any, symbols: list[str]) -> dict[str, list[ActionRow]]:
    cur.execute(
        "SELECT symbol, action_id::text, action_type, effective_date, factor, supersedes::text "
        "FROM corporate_action WHERE symbol = ANY(%s)",
        (symbols,),
    )
    rows: dict[str, list[ActionRow]] = defaultdict(list)
    for sym, aid, kind, eff, factor, sup in cur.fetchall():
        rows[sym].append(ActionRow(aid, kind, eff, float(factor), sup))
    return {s: effective_actions(r) for s, r in rows.items()}


def read_ticker_map(cur: Any, symbols: list[str]) -> dict[str, list[tuple[str, date, date | None]]]:
    """symbol -> [(ticker, valid_from, valid_to)] from the massive ticker_event spans."""
    cur.execute(
        "SELECT symbol, ticker, valid_from, valid_to FROM ticker_event "
        "WHERE vendor = 'massive' AND retired_at IS NULL AND symbol = ANY(%s)",
        (symbols,),
    )
    out: dict[str, list[tuple[str, date, date | None]]] = defaultdict(list)
    for sym, ticker, lo, hi in cur.fetchall():
        out[sym].append((ticker, lo, hi))
    return out


def ticker_on(spans: list[tuple[str, date, date | None]], day: date) -> str | None:
    for ticker, lo, hi in spans:
        if lo <= day and (hi is None or day <= hi):
            return str(ticker)
    return None


def read_listing_end(cur: Any, symbols: list[str]) -> dict[str, date]:
    cur.execute(
        "SELECT symbol, last_session FROM listing_end le WHERE symbol = ANY(%s) AND NOT EXISTS "
        "(SELECT 1 FROM listing_end n WHERE n.supersedes = le.listing_end_id)",
        (symbols,),
    )
    return {s: d for s, d in cur.fetchall()}


def day_blocks(
    day: date,
    rows: Any,
    symbols: list[str],
    spans: dict[str, list[tuple[str, date, date | None]]],
    actions: dict[str, list[ActionRow]],
    ends: dict[str, date],
    balance: Balance,
) -> dict[str, AdjustedMinutes]:
    """Adjusted bars per symbol for one day; counts the day into ``balance``."""
    balance.files += 1
    balance.rows_in += rows.n_rows
    balance.untraded += rows.n_untraded_rows
    index = {str(t): i for i, t in enumerate(rows.tickers)}
    out: dict[str, AdjustedMinutes] = {}
    for sym in symbols:
        if sym in ends and day > ends[sym]:
            continue
        ticker = ticker_on(spans.get(sym, []), day)
        if ticker is None:
            balance.fallback.add(sym)
            ticker = sym
        code = index.get(ticker)
        if code is None:
            balance.unmapped.add(sym)
            continue
        block = adjust_symbol_day(rows, code, cumulative_factor(actions.get(sym, []), day))
        if block is None:
            continue
        out[sym] = block
        balance.bars_out += len(block.t_ns)
        first = _stamp(block.t_ns[0])
        last = _stamp(block.t_ns[-1])
        balance.first[sym] = min(balance.first.get(sym, first), first)
        balance.last[sym] = max(balance.last.get(sym, last), last)
    return out


def _stamp(t_ns: Any) -> datetime:
    return datetime.fromtimestamp(int(t_ns) // 10**9, tz=UTC)


def copy_block(cur: Any, sym: str, block: AdjustedMinutes) -> None:
    ts = block.t_ns // 10**9
    with cur.copy(f"COPY minute_bar_cache ({_COLUMNS}) FROM STDIN") as copy:
        for i in range(len(ts)):
            stamp = datetime.fromtimestamp(int(ts[i]), tz=UTC).isoformat()
            copy.write_row(
                (
                    sym,
                    stamp,
                    float(block.open[i]),
                    float(block.high[i]),
                    float(block.low[i]),
                    float(block.close[i]),
                    int(block.volume[i]),
                    bool(block.regular[i]),
                    block.factor,
                )
            )


def run(args: argparse.Namespace) -> int:
    conn = psycopg.connect(get_settings().database_url, autocommit=False)
    try:
        with conn.cursor() as cur:
            symbols = sorted(args.symbols) if args.symbols else read_eligible(cur)
            actions = read_actions(cur, symbols)
            spans = read_ticker_map(cur, symbols)
            ends = read_listing_end(cur, symbols)
        conn.rollback()
        return _load(conn, args, symbols, actions, spans, ends)
    finally:
        conn.close()


def _load(
    conn: Any,
    args: argparse.Namespace,
    symbols: list[str],
    actions: dict[str, list[ActionRow]],
    spans: dict[str, list[tuple[str, date, date | None]]],
    ends: dict[str, date],
) -> int:
    files = day_files(args.root, args.start, args.end)
    if not files:
        print("FAIL: no minute files in the span")
        return 2
    balance = Balance()
    span = (files[0][0], files[-1][0])
    print(f"span {span[0]} .. {span[1]}, {len(files)} files, {len(symbols)} symbols")
    wanted = frozenset(symbols) | frozenset(t for sp in spans.values() for t, _, _ in sp)
    jobs = [(d, p, wanted) for d, p in files]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for day, rows in bounded_map(pool, _read_day, jobs, 2 * args.workers):
            blocks = day_blocks(day, rows, symbols, spans, actions, ends, balance)
            if args.apply:
                write_day(conn, day, blocks, symbols if args.rebuild else None)
    print(
        f"files {balance.files} rows_in {balance.rows_in} untraded {balance.untraded} "
        f"bars_out {balance.bars_out} unmapped_names {len(balance.unmapped)} "
        f"mode {'APPLY' if args.apply else 'dry run'}"
    )
    if balance.unmapped:
        print("unmapped:", sorted(balance.unmapped)[:20])
    if balance.fallback:
        print("ticker fell back to symbol:", sorted(balance.fallback)[:20])
    for sym in sorted(balance.first):
        print(f"{sym} first {balance.first[sym]} last {balance.last[sym]}")
    return 1 if balance.unmapped or balance.fallback else 0


def write_day(
    conn: Any, day: date, blocks: dict[str, AdjustedMinutes], rebuild_symbols: list[str] | None
) -> None:
    """One transaction per session day: optional delete of the day, the COPY, one commit."""
    try:
        with conn.cursor() as cur:
            if rebuild_symbols is not None:
                delete_session_day(cur, rebuild_symbols, day)
            for sym, block in blocks.items():
                copy_block(cur, sym, block)
    except BaseException:
        conn.rollback()
        raise
    conn.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat, default=_DEFAULT_START)
    parser.add_argument("--end", type=date.fromisoformat, default=None)
    parser.add_argument("--symbols", nargs="*", default=None, help="default: eligible names")
    parser.add_argument("--root", type=Path, default=_ROOT, help="minute_aggs_v1 directory")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--apply", action="store_true", help="write; default is a dry run")
    parser.add_argument(
        "--rebuild", action="store_true", help="with --apply, delete the span first"
    )
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
