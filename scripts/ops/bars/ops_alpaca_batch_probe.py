#!/usr/bin/env python3
"""G0 probe: how Alpaca's /v2/stocks/bars answers a multi-symbol ask (todo 650, P2-2).

Design and rationale: docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md. This tool
measures six things and derives nothing by itself: the largest symbol list one request takes (Q1),
whether the 10,000-bar limit counts across symbols (Q2), whether a page boundary splits a symbol
(Q3), page latency (Q4), the shape of a symbol with no bars (Q5), and whether a batched answer
equals the single-symbol answer (Q6).

    .venv/bin/python scripts/ops/bars/ops_alpaca_batch_probe.py --plan \
        --candidates-1d c1d.json --candidates-5m c5m.json
    .venv/bin/python scripts/ops/bars/ops_alpaca_batch_probe.py --run \
        --candidates-1d c1d.json --candidates-5m c5m.json --approved-by "<owner ruling>"

`--plan` prints the planned steps and the request budget and sends nothing. `--run` sends GETs to
data.alpaca.markets/v2/stocks/bars only and needs `--approved-by` (recorded in the record): the
owner rules once on the Alpaca requests before the probe runs. Never run it from a test, a timer
or a unit.

Footprint: GET requests, no POST, no account endpoint. It opens no database connection and
imports no database driver, so nothing reaches ohlcv_raw or any table (capture law 528 would store
a batched answer in raw with per-symbol request rows, which P2-2's ledger does not yet provide;
the answers go to gzip files under data/capture_probe/g0-<run id>/ with their sha256 in the
record). The candidate lists are files of {symbol, ticker, inactive, ticker_differs} rows that the
lead cuts from the capture_universe module (todo 650 P2-1) in one read-only SELECT; the probe
orders and cuts them by sha256(symbol + SALT), so a name is never chosen on returns or on a
previous answer. The HTTP shape (host, path, params, key headers) is restated here on purpose: a
probe must not depend on the leaf code P2-2 is about to change.

Stop rules (pre-registered constants of the design, so APR-exempt): HTTP 401 or 403, an HTTP 429
(recorded with Retry-After and not retried), two consecutive 5xx or timeouts, 120 requests, 15
minutes of wall time, an answer keyed by a symbol that was not asked. The pace is 60 requests a
minute, a third of infra.alpaca.rate_limit_max_requests. A stop ends the probe with the record
written and exit code 3: the stop is the measurement.

A stop on an auth refusal, a 429 or an unasked symbol keeps the log entry and not the answer body.
A failed or refused page leaves its ask marked incomplete: no Q2, Q3 or Q6 reading is made from it.
The refused window is checked before every request, not only at the start.

Exit codes: 0 every step finished, 3 a stop rule ended the probe, 1 bad input or a refused window,
2 bad usage.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

# Pre-registered constants (design table, 2026-12-02); a change is a dated amendment to the doc.
BASE_URL = "https://data.alpaca.markets"
BARS_PATH = "/v2/stocks/bars"  # no trailing slash: Alpaca 404s the slash form
PAGE_LIMIT = 10_000  # the vendor maximum, a documented shape
MAX_REQUESTS = 120
MAX_WALL_SECONDS = 15 * 60
PACE_PER_MINUTE = 60
MAX_CONSECUTIVE_FAILURES = 2
CAP_LADDER = (10, 50, 100, 200, 400, 800, 1_000)
N_NAMES_1D = 1_000
N_NAMES_5M = 100
N_CONTROLS = 5
LATENCY_REPEATS = 20
LATENCY_NAMES = 10
MIN_INACTIVE_1D = 100
MIN_TICKER_DIFFERS_1D = 20
SALT = "g0-2026-12"
WINDOW_1D_DAYS = 3  # one session or so, calendar days
WINDOW_1D_LONG_DAYS = 45  # about 30 sessions
WINDOW_5M_DAYS = 7  # about 5 sessions
# The span the guarded launchers keep clear (UTC hours, start inclusive, end exclusive).
REFUSED_HOURS = (1, 5)
TF = {"1d": "1Day", "5m": "5Min"}
OUT_ROOT = Path(__file__).resolve().parent.parent.parent.parent / "data" / "capture_probe"
_RUN_ID = re.compile(r"[A-Za-z0-9._-]+")


class Stop(Exception):
    """A pre-registered stop rule fired; `reason` goes into the record."""

    def __init__(self, reason: str, **detail: Any):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class Reply:
    """One HTTP answer: what the probe needs, nothing of the transport."""

    status: int
    headers: Mapping[str, str]
    body: bytes
    latency_s: float


class TransportTimeout(Exception):
    """The request timed out (counts as a failure for the consecutive-failure rule)."""


class Transport(Protocol):
    def get(self, params: Mapping[str, str]) -> Reply: ...


class HttpxTransport:
    """The real transport: a sync httpx client with the key headers. Built only by `main`."""

    def __init__(self, client: Any):
        self._client = client

    @classmethod
    def from_settings(cls, settings: Any) -> HttpxTransport:
        import httpx

        if not settings.alpaca_key_id or not settings.alpaca_secret_key:
            raise RuntimeError("ALPACA_KEY_ID / ALPACA_SECRET_KEY missing from settings")
        return cls(
            httpx.Client(
                base_url=BASE_URL,
                headers={
                    "APCA-API-KEY-ID": settings.alpaca_key_id,
                    "APCA-API-SECRET-KEY": settings.alpaca_secret_key,
                },
                timeout=30.0,
            )
        )

    def get(self, params: Mapping[str, str]) -> Reply:
        import httpx

        started = time.monotonic()
        try:
            response = self._client.get(BARS_PATH, params=dict(params))
        except httpx.TimeoutException as error:
            raise TransportTimeout(str(error)) from error
        return Reply(
            status=response.status_code,
            headers={k.lower(): v for k, v in response.headers.items()},
            body=response.content,
            latency_s=time.monotonic() - started,
        )


# ---------------------------------------------------------------- names


def _rank(symbol: str) -> str:
    return hashlib.sha256(f"{symbol}{SALT}".encode()).hexdigest()


def select_names(
    candidates: Sequence[Mapping[str, Any]], n: int, *, min_inactive: int = 0, min_differs: int = 0
) -> list[dict[str, Any]]:
    """The first `n` candidates in sha256(symbol + SALT) order, after the stratum quotas: the
    first `min_inactive` inactive names and the first `min_differs` names whose ticker differs
    from the security id come first (a name in both counts for both). Raises when the list is
    too short for `n` or a quota."""
    ordered = sorted(candidates, key=lambda c: _rank(c["symbol"]))
    seen: set[str] = set()
    chosen: list[dict[str, Any]] = []

    def take(rows: Sequence[Mapping[str, Any]], count: int) -> None:
        for row in rows:
            if count <= 0:
                break
            if row["symbol"] not in seen:
                seen.add(row["symbol"])
                chosen.append(dict(row))
                count -= 1

    inactive = [c for c in ordered if c.get("inactive")]
    differs = [c for c in ordered if c.get("ticker_differs")]
    if len(inactive) < min_inactive or len(differs) < min_differs:
        raise ValueError(
            f"candidates hold {len(inactive)} inactive and {len(differs)} ticker-differs names; "
            f"the quotas are {min_inactive} and {min_differs}"
        )
    take(inactive, min_inactive)
    take(differs, min_differs)
    take(ordered, n - len(chosen))
    if len(chosen) < n:
        raise ValueError(f"candidates hold {len(chosen)} usable names; {n} are needed")
    chosen.sort(key=lambda c: _rank(c["symbol"]))
    return chosen


# ---------------------------------------------------------------- bars


def canonical_digest(rows: Sequence[Mapping[str, Any]]) -> str:
    """sha256 of the bar rows as the vendor sent them, in time order (Q6 compares these)."""
    ordered = sorted(rows, key=lambda r: r["t"])
    return hashlib.sha256(
        json.dumps(ordered, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def parse_page(body: bytes) -> tuple[dict[str, list[dict[str, Any]]], str | None]:
    """(bars by symbol, next page token). The v2 endpoint keys bars by symbol; a symbol with no
    bars is absent or an empty list (Q5 records which)."""
    payload = json.loads(body or b"{}") or {}
    bars = payload.get("bars") or {}
    if not isinstance(bars, dict):
        raise ValueError("the bars answer is not keyed by symbol")
    return {s: list(rows or []) for s, rows in bars.items()}, payload.get("next_page_token")


def row_findings(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Non-finite prices or a stamp without a UTC offset: findings, never a stop."""
    found = []
    for row in rows:
        try:
            if not all(math.isfinite(float(row[k])) for k in ("o", "h", "l", "c")):
                found.append("non_finite_price")
            stamp = datetime.fromisoformat(str(row["t"]).replace("Z", "+00:00"))
            if stamp.utcoffset() != timedelta(0):
                found.append("non_utc_stamp")
        except (KeyError, ValueError, TypeError):
            found.append("undecodable_row")
    return found


def limit_scope(pages: Sequence[Mapping[str, Any]]) -> str:
    """Q2 from one paged ask: `across_symbols` when a non-terminal page holds exactly PAGE_LIMIT
    bars over more than one symbol, `per_symbol` when a page holds more than PAGE_LIMIT bars,
    otherwise `undetermined`."""
    for page in pages:
        if page["bars"] > PAGE_LIMIT:
            return "per_symbol"
    for page in pages:
        if page["has_next"] and page["bars"] == PAGE_LIMIT and page["symbols_answered"] > 1:
            return "across_symbols"
    return "undetermined"


def split_symbols(pages: Sequence[Mapping[str, Any]]) -> list[str]:
    """Q3: symbols that appear on more than one page of one ask."""
    count: Counter[str] = Counter()
    for page in pages:
        count.update(page["symbol_list"])
    return sorted(s for s, c in count.items() if c > 1)


# ---------------------------------------------------------------- the run


@dataclass
class Probe:
    transport: Transport
    out_dir: Path
    feed: str
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    sip_lag_minutes: int = 20
    requests: int = 0
    failures: int = 0
    findings: Counter[str] = field(default_factory=Counter)
    log: list[dict[str, Any]] = field(default_factory=list)
    _started: float | None = None
    _last: float | None = None
    _windows: dict[tuple[int, str], tuple[datetime, datetime]] = field(default_factory=dict)

    def _begin(self) -> None:
        if self._started is None:
            self._started = self.clock()

    def _pace(self) -> None:
        if self._last is not None:
            wait = self._last + 60.0 / PACE_PER_MINUTE - self.clock()
            if wait > 0:
                self.sleep(wait)
        self._last = self.clock()

    def ask(
        self,
        step: str,
        symbols: Sequence[str],
        tf: str,
        start: datetime,
        end: datetime,
        token: str | None,
    ) -> tuple[dict[str, list[dict[str, Any]]], str | None, dict[str, Any]]:
        """One GET, after every stop rule that can be judged before it. Returns the page's bars
        by symbol, the next token and the request's log entry."""
        self._begin()
        assert self._started is not None
        if self.requests >= MAX_REQUESTS:
            raise Stop("request_cap", requests=self.requests)
        if self.clock() - self._started >= MAX_WALL_SECONDS:
            raise Stop("wall_time_cap", seconds=round(self.clock() - self._started, 1))
        why = refused_window(self.now())
        if why:
            raise Stop("refused_window", why=why)
        self._pace()
        params = {
            "symbols": ",".join(symbols),
            "timeframe": TF[tf],
            "start": start.isoformat(),
            "end": end.isoformat(),
            "adjustment": "split",
            "feed": self.feed,
            "limit": str(PAGE_LIMIT),
        }
        if token is not None:
            params["page_token"] = token
        self.requests += 1
        entry: dict[str, Any] = {"step": step, "symbols_asked": len(symbols), "timeframe": tf}
        try:
            reply = self.transport.get(params)
        except TransportTimeout as error:
            return self._failed(entry, "timeout", str(error))
        entry.update(
            status=reply.status, bytes=len(reply.body), latency_s=round(reply.latency_s, 3)
        )
        if reply.status in (401, 403):
            self.log.append(entry)
            raise Stop("auth_refused", status=reply.status)
        if reply.status == 429:
            entry["retry_after"] = reply.headers.get("retry-after")
            self.log.append(entry)
            raise Stop("rate_limited", retry_after=reply.headers.get("retry-after"))
        if reply.status >= 500:
            return self._failed(entry, "server_error", str(reply.status))
        if reply.status != 200:
            entry["refused"] = True  # a 4xx the ladder reads as the cap (Q1), not a stop
            self.failures = 0
            self.log.append(entry)
            return {}, None, entry
        self.failures = 0
        try:
            bars, next_token = parse_page(reply.body)
        except ValueError as error:
            self.log.append(entry)
            raise Stop("undecodable_answer", error=str(error)) from error
        unasked = sorted(set(bars) - set(symbols))
        if unasked:
            self.log.append(entry)
            raise Stop("unasked_symbol", symbols=unasked[:10])
        rows = [row for symbol_rows in bars.values() for row in symbol_rows]
        for finding in row_findings(rows):
            self.findings[finding] += 1
        digest = hashlib.sha256(reply.body).hexdigest()
        name = f"{len(self.log):04d}-{step}.json.gz"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        with gzip.open(self.out_dir / name, "wb") as handle:
            handle.write(reply.body)
        answered = [s for s, r in bars.items() if r]
        entry.update(
            bars=len(rows),
            symbols_answered=len(answered),
            symbol_list=sorted(answered),
            absent=sorted(set(symbols) - set(bars)),
            empty=sorted(s for s, r in bars.items() if not r),
            has_next=next_token is not None,
            sha256=digest,
            file=name,
        )
        self.log.append(entry)
        return bars, next_token, entry

    def _failed(
        self, entry: dict[str, Any], kind: str, text: str
    ) -> tuple[dict[str, list[dict[str, Any]]], str | None, dict[str, Any]]:
        self.failures += 1
        entry.update(failed=kind, error=text[:200])
        self.log.append(entry)
        if self.failures >= MAX_CONSECUTIVE_FAILURES:
            raise Stop("consecutive_failures", kind=kind, count=self.failures)
        return {}, None, entry

    def paged(
        self, step: str, symbols: Sequence[str], tf: str, start: datetime, end: datetime
    ) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
        """Page one ask to its terminal page: all bars by symbol and the per-page entries."""
        merged: dict[str, list[dict[str, Any]]] = {}
        pages: list[dict[str, Any]] = []
        token = None
        while True:
            bars, token, entry = self.ask(step, symbols, tf, start, end, token)
            pages.append(entry)
            for symbol, rows in bars.items():
                merged.setdefault(symbol, []).extend(rows)
            if entry.get("failed") or entry.get("refused"):
                return merged, pages  # an incomplete ask: _complete(pages) is False
            if token is None:
                return merged, pages

    @staticmethod
    def _complete(pages: Sequence[Mapping[str, Any]]) -> bool:
        """The ask reached its terminal page: no page failed or was refused."""
        return not any(p.get("failed") or p.get("refused") for p in pages)

    def window(self, days: int, tf: str) -> tuple[datetime, datetime]:
        """The (start, end) of a step, computed once per (days, timeframe) and reused by every
        ask of that step and its controls, so a batched ask and its control see the same
        window (Q6). A 1d window ends at the last UTC midnight, so today's partial daily bar is
        never asked; an intraday window ends `sip_lag_minutes` before the first ask."""
        key = (days, tf)
        if key not in self._windows:
            now = self.now().astimezone(UTC).replace(microsecond=0)
            end = (
                now.replace(hour=0, minute=0, second=0)
                if tf == "1d"
                else now - timedelta(minutes=self.sip_lag_minutes)
            )
            self._windows[key] = (end - timedelta(days=days), end)
        return self._windows[key]

    def run(self, names_1d: Sequence[str], names_5m: Sequence[str]) -> dict[str, Any]:
        """Steps 1 to 5 of the design, in order. Returns the record; a stop ends the run early
        with `stopped` set."""
        record: dict[str, Any] = {"cap_ladder": [], "stopped": None}
        try:
            self._ladder(names_1d, record)
            self._limit_5m(names_5m, record)
            self._limit_1d(names_1d, record)
            self._controls(names_1d, names_5m, record)
            self._latency(names_1d, record)
        except Stop as stop:
            record["stopped"] = {"reason": stop.reason, **stop.detail}
        record.update(requests=self.requests, findings=dict(self.findings), requests_log=self.log)
        return record

    def _ladder(self, names: Sequence[str], record: dict[str, Any]) -> None:
        start, end = self.window(WINDOW_1D_DAYS, "1d")
        cap = 0
        for size in CAP_LADDER:
            if size > len(names):
                break
            bars, _, entry = self.ask("ladder", names[:size], "1d", start, end, None)
            if entry.get("failed"):  # a transient failure is not a refusal: ask the rung once more
                bars, _, entry = self.ask("ladder", names[:size], "1d", start, end, None)
            full = not entry.get("refused") and not entry.get("failed")
            missing = len(entry.get("absent", []))
            record["cap_ladder"].append(
                {
                    "symbols": size,
                    "status": entry.get("status"),
                    "answered": entry.get("symbols_answered"),
                    "absent": missing,
                    "latency_s": entry.get("latency_s"),
                }
            )
            if not full:
                break
            cap = size
        record["cap_largest_answered"] = cap

    def _limit_5m(self, names: Sequence[str], record: dict[str, Any]) -> None:
        start, end = self.window(WINDOW_5M_DAYS, "5m")
        merged, pages = self.paged("limit_5m", names, "5m", start, end)
        record["limit_5m"] = self._limit_summary(merged, pages)

    def _limit_1d(self, names: Sequence[str], record: dict[str, Any]) -> None:
        cap = record.get("cap_largest_answered") or 0
        if not cap:
            record["limit_1d"] = {"skipped": "no ladder step answered"}
            return
        start, end = self.window(WINDOW_1D_LONG_DAYS, "1d")
        merged, pages = self.paged("limit_1d", names[:cap], "1d", start, end)
        record["limit_1d"] = self._limit_summary(merged, pages)

    @staticmethod
    def _limit_summary(
        merged: Mapping[str, list], pages: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]:
        ok = [p for p in pages if "bars" in p]
        if not Probe._complete(pages):
            # a failed or refused page: the ask is truncated, so no Q2, Q3 or Q6 reading is made
            return {
                "incomplete": True,
                "pages": len(pages),
                "bars_by_page": [p["bars"] for p in ok],
            }
        return {
            "pages": len(pages),
            "bars": sum(p["bars"] for p in ok),
            "bars_by_page": [p["bars"] for p in ok],
            "latency_by_page_s": [p.get("latency_s") for p in pages],
            "limit_scope": limit_scope(ok),
            "split_symbols": split_symbols(ok),
            "symbols_with_bars": sum(1 for rows in merged.values() if rows),
            "digests": {s: canonical_digest(rows) for s, rows in merged.items() if rows},
        }

    def _controls(
        self, names_1d: Sequence[str], names_5m: Sequence[str], record: dict[str, Any]
    ) -> None:
        record["controls"] = []
        plan = [
            ("1d", names_1d, "limit_1d", WINDOW_1D_LONG_DAYS),
            ("5m", names_5m, "limit_5m", WINDOW_5M_DAYS),
        ]
        for tf, names, key, days in plan:
            batched = (record.get(key) or {}).get("digests")
            if not batched:
                continue
            start, end = self.window(days, tf)
            for symbol in [s for s in names if s in batched][:N_CONTROLS]:
                merged, pages = self.paged(f"control_{tf}", [symbol], tf, start, end)
                if not self._complete(pages):
                    record["controls"].append(
                        {"timeframe": tf, "symbol": symbol, "equal": None, "incomplete": True}
                    )
                    continue
                single = canonical_digest(merged.get(symbol, []))
                record["controls"].append(
                    {"timeframe": tf, "symbol": symbol, "equal": single == batched[symbol]}
                )

    def _latency(self, names: Sequence[str], record: dict[str, Any]) -> None:
        start, end = self.window(WINDOW_1D_DAYS, "1d")
        sample = []
        for _ in range(LATENCY_REPEATS):
            _, _, entry = self.ask("latency", names[:LATENCY_NAMES], "1d", start, end, None)
            sample.append(entry.get("latency_s"))
        record["latency_short_s"] = sample


# ---------------------------------------------------------------- plan, window, cli


def plan(n_1d: int = N_NAMES_1D, n_5m: int = N_NAMES_5M) -> dict[str, Any]:
    """The planned steps and the request budget; no request is sent."""
    return {
        "steps": [
            f"cap ladder 1d: {[s for s in CAP_LADDER if s <= n_1d]} symbols, 1 request each",
            f"limit counting 5m: {n_5m} names, {WINDOW_5M_DAYS} calendar days, paged",
            f"limit counting 1d: the largest answered ladder size, {WINDOW_1D_LONG_DAYS} days, paged",
            f"control asks: {N_CONTROLS} names per timeframe, one symbol each, same windows",
            f"short-page latency: {LATENCY_REPEATS} repeats of a {LATENCY_NAMES}-name 1d ask",
        ],
        "request_cap": MAX_REQUESTS,
        "wall_cap_minutes": MAX_WALL_SECONDS // 60,
        "pace_per_minute": PACE_PER_MINUTE,
        "salt": SALT,
    }


def refused_window(now: datetime) -> str | None:
    """A reason when `now` (UTC) is in the span the guarded launchers keep clear, or inside the
    nightly's 04:40Z start; None otherwise."""
    start, end = REFUSED_HOURS
    if start <= now.astimezone(UTC).hour < end:
        return f"{now.astimezone(UTC):%H:%M}Z is inside {start:02d}:00 to {end:02d}:00Z"
    return None


def _load(path: Path) -> list[dict[str, Any]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not all("symbol" in r and "ticker" in r for r in rows):
        raise ValueError(f"{path}: expected a list of {{symbol, ticker, ...}} rows")
    return rows


def _names(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    return [r["ticker"] for r in rows]


def main(argv: Sequence[str] | None = None, *, transport: Transport | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="G0 probe for Alpaca's batched bars ask (todo 650)"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--plan", action="store_true", help="print the plan and the budget; send nothing"
    )
    mode.add_argument("--run", action="store_true", help="send the requests (owner-approved only)")
    parser.add_argument("--candidates-1d", type=Path, required=True)
    parser.add_argument("--candidates-5m", type=Path, required=True)
    parser.add_argument(
        "--approved-by", help="the owner ruling this run rests on (required by --run)"
    )
    parser.add_argument("--feed", default="sip")
    parser.add_argument("--sip-lag-minutes", type=int, default=20)
    parser.add_argument("--out-root", type=Path, default=OUT_ROOT)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args(argv)
    try:
        rows_1d = select_names(
            _load(args.candidates_1d),
            N_NAMES_1D,
            min_inactive=MIN_INACTIVE_1D,
            min_differs=MIN_TICKER_DIFFERS_1D,
        )
        rows_5m = select_names(_load(args.candidates_5m), N_NAMES_5M)
    except (OSError, ValueError, KeyError) as error:
        print(f"ERROR candidates: {error}")
        return 1
    if args.plan:
        print(json.dumps({**plan(), "names_1d": len(rows_1d), "names_5m": len(rows_5m)}, indent=2))
        return 0
    if not args.approved_by:
        print("ERROR --run needs --approved-by (the owner's ruling on the Alpaca requests)")
        return 1
    now = datetime.now(UTC)
    why = refused_window(now)
    if why:
        print(f"ERROR refused window: {why}")
        return 1
    run_id = args.run_id or f"{now:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
    if not _RUN_ID.fullmatch(run_id) or run_id in (".", ".."):
        print(f"ERROR --run-id {run_id!r}: letters, digits, dot, dash and underscore only")
        return 1
    out_dir = args.out_root / f"g0-{run_id}"
    if transport is None:
        from src.config.settings import get_settings

        transport = HttpxTransport.from_settings(get_settings())
    probe = Probe(
        transport=transport, out_dir=out_dir, feed=args.feed, sip_lag_minutes=args.sip_lag_minutes
    )
    record = probe.run(_names(rows_1d), _names(rows_5m))
    record.update(
        run_id=run_id,
        approved_by=args.approved_by,
        started_at=now.isoformat(),
        feed=args.feed,
        names_1d=[r["symbol"] for r in rows_1d],
        names_5m=[r["symbol"] for r in rows_5m],
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "record.json").write_text(
        json.dumps(record, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(
        f"record {out_dir / 'record.json'}: {record['requests']} requests, stopped={record['stopped']}"
    )
    return 3 if record["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
