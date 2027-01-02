"""Final raw capture of the Massive REST families the paid plan entitles beyond the reference
capture (owner order 2026-11-26, before the plan lapses about 2026-12-10).

Reuses the reference tool's machinery (``massive_reference_capture``: Endpoint and Unit, bounded
retry with a shared 429 throttle, ``next_url`` pagination, temp-then-rename gzip pages, resume by
manifest, ``verify_capture``). A family is a list of units; every response body is stored byte for
byte under ``data/massive/reference/<endpoint>/<captured_at>/<key>__pNNNN.json.gz`` and described by
one line in ``data/massive/reference/final_manifest/<captured_at>.jsonl``. That directory is not the
reference loader's ``manifest/`` glob: these files are raw only and nothing loads them into the
database. Nothing is parsed or filtered; a re-capture uses a new ``--captured-at`` and never
overwrites.

Families (``--only`` picks some and is required to fetch; ``--list`` prints the plan):
  economy             four /fed/v1 series, full history, one request each
  news                /v2/reference/news sliced by publication month (follows next_url)
  related_companies   /v1/related-companies/{ticker} for every active ticker of the saved list
  statements_all      income, balance sheet and cash flow as whole tables, no filter
  fx_crypto_lists,    fx and crypto ticker lists, then daily aggregates per pair (the plan serves
  fx_crypto_aggs      about two years; a request from 2000 is clamped by the vendor). The vendor
                      answers 429 after about 5 aggregate requests per minute, so this family is
                      paced at one request per 13 s (hours for about 1,900 pairs).
  sec_index           SEC filing index, every form type, by filing month
  insider_forms       Forms 3 and 4 by filing month
  insider_summaries   insider activity and insider holdings as whole tables
  disclosures_8k      8-K disclosures by category, by filing month
  categories          disclosure and risk-factor category lists
  funding_conditions  /fed/v1/funding-conditions
  holdings_13f        13-F holdings by filing day, newest first
  options_contracts   /v3/reference/options/contracts incl. expired, sliced by expiration date
  filings             10-K sections, risk factors and 8-K text, sliced by filing month

The date-sliced SEC families have an open slice before the first month and leave the last month
open-ended, so no filing falls outside the plan.

Guards, checked after every page: ``--budget-gb`` caps the bytes of the whole capture and each
newer family has its own cap on its own directories; the disk floor is ``--min-free-gb`` or the
family's (300 GB for the newer families, 400 GB otherwise). A stopped run writes
``final_manifest/<captured_at>.<family>.incomplete.json`` naming the units not fetched.
Concurrency defaults to 2, one capture per ``--captured-at`` (an exclusive lock), and a capture
idle for more than 3 days is not resumed (a new capture takes a new date). 401 stops the run
(exit 3); a 403 denies one endpoint and the rest continue (exit 1 at the end); a unit that fails
after the retry passes is reported, never recorded as complete.

``--probe`` fetches page 1 of one unit per endpoint, prints what came back and writes nothing.
``--key-prefix`` limits units by key (for example ``2026-11`` to size one month).
``--verify`` re-hashes every page and walks every unit's page chain; with ``--only`` it also
requires every planned unit and lists the absent ones in ``final_manifest/<captured_at>.<only>[.<prefix>].absent.json``.
A missing or empty manifest fails. A stopped run's ``.incomplete.json`` is rewritten only by a run of the same scope: a
later ``--key-prefix`` run leaves the wider list as it was, so ``--verify`` is the record of what is still missing.

Mirror: ``--mirror-verify`` compares this capture's files on ubuntu1 with the ubuntu2 mirror by
size over ssh (read only); ``--mirror-push`` runs a plain additive rsync of just those files.

Credentials: ``MASSIVE_API_KEY`` through the reference tool's settings (environment or ``.env``);
it travels only in an Authorization header.

Usage:
    .venv/bin/python -m scripts.infrastructure.massive.massive_final_capture --captured-at 20261226 \
        --only statements_all --min-free-gb 300 --budget-gb 250 [--probe] [--key-prefix 2026-11]
    ... --captured-at 20261226 --only statements_all --verify
    ... --captured-at 20261226 --mirror-verify --mirror-host <ubuntu2>
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import subprocess
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

import structlog
from pydantic import ValidationError

from scripts.infrastructure.massive.massive_reference_capture import (
    REPO_ROOT,
    AuthError,
    Context,
    Endpoint,
    Manifest,
    Response,
    RestConfig,
    StopCapture,
    Unit,
    chain_defect,
    check_free_space,
    fetch_with_retry,
    http_fetch,
    read_page,
    run_with_retries,
    served_answer,
    strip_key,
    ticker_rows,
    unit_records,
    verify_capture,
)
from src.core.service_utils import setup_service_logging
from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics

JOB = "massive-final-capture"
DEFAULT_CONCURRENCY = 2
DEFAULT_MIN_FREE_GB = 400
DEFAULT_BUDGET_GB = 250
NEW_FAMILY_MIN_FREE_GB = 300
MAX_RESUME_IDLE = timedelta(days=3)
DEFAULT_MIRROR_ROOT = "/home/bg/mirror/dev/indicagent/data/massive/reference"
MIRROR_MIN_SPARE_GB = 40
MANIFEST_DIR = "final_manifest"
NEWS_FIRST_MONTH = date(2016, 6, 1)
FILINGS_FIRST_MONTH = date(2000, 1, 1)
EDGAR_FIRST_MONTH = date(1993, 1, 1)
HOLDINGS_FIRST_DAY = date(2000, 1, 1)
# cursor pages one unit may take where a single unit is a whole table or a 13-F deadline day
BIG_UNIT_MAX_PAGES = 20_000
AGGS_FROM = "2000-01-01"
# the vendor answered 429 after bursts of 5 aggregate requests, about 5 per minute (2026-11-26)
AGGS_MIN_INTERVAL_S = 13.0
OPTIONS_FIRST_DAY = date(2010, 1, 1)
OPTIONS_FORWARD_DAYS = 1200

log = structlog.get_logger("massive_final_capture")

ECONOMY: tuple[tuple[str, str], ...] = (
    ("economy_treasury_yields", "/fed/v1/treasury-yields"),
    ("economy_inflation", "/fed/v1/inflation"),
    ("economy_inflation_expectations", "/fed/v1/inflation-expectations"),
    ("economy_labor_market", "/fed/v1/labor-market"),
)
# (endpoint name, path, page size, sort field); the vendor accepts only its own sort field per path
FILINGS: tuple[tuple[str, str, int, str], ...] = (
    ("filings_10k_sections", "/stocks/filings/10-K/vX/sections", 100, "period_end"),
    ("filings_risk_factors", "/stocks/filings/vX/risk-factors", 1000, "filing_date"),
    ("filings_8k_text", "/stocks/filings/8-K/vX/text", 100, "filing_date"),
)
FX_CRYPTO_MARKETS = ("fx", "crypto")
FX_CRYPTO_STATES = ("active", "inactive")

# (endpoint name, path); the vendor's documented maximum page is 50,000
STATEMENTS_ALL: tuple[tuple[str, str], ...] = (
    ("income_statements_all", "/stocks/financials/v1/income-statements"),
    ("balance_sheets_all", "/stocks/financials/v1/balance-sheets"),
    ("cash_flow_statements_all", "/stocks/financials/v1/cash-flow-statements"),
)
# (endpoint name, path, page size, date field sliced on)
SEC_INDEX = (("sec_index", "/stocks/filings/vX/index", 10000, "filing_date"),)
INSIDER_FORMS = (
    ("sec_form3", "/stocks/filings/vX/form-3", 10000, "filing_date"),
    ("sec_form4", "/stocks/filings/vX/form-4", 10000, "filing_date"),
)
DISCLOSURES_8K = (
    ("filings_8k_disclosures", "/stocks/filings/8-K/vX/disclosures", 1000, "filing_date"),
)
# (endpoint name, path, query) of whole tables
INSIDER_SUMMARIES = (
    (
        "insider_activity",
        "/stocks/insiders/vX/activity",
        "limit=10000&sort=transaction_date.asc",
    ),
    (
        "insider_holdings",
        "/stocks/insiders/vX/holdings",
        "limit=10000&sort=last_filing_date.asc",
    ),
)
CATEGORIES = (
    ("disclosure_categories", "/stocks/taxonomies/vX/disclosures", "limit=1000"),
    ("risk_categories", "/stocks/taxonomies/vX/risk-factors", "limit=1000"),
)
FUNDING = (
    ("economy_funding_conditions", "/fed/v1/funding-conditions", "limit=50000&sort=date.asc"),
)


@dataclass(frozen=True)
class Plan:
    """What a family needs to name its units: the data root and the capture's dates."""

    root: Path
    captured_at: str
    captured_on: date
    ref_captured_at: str


def month_start(day: date) -> date:
    return day.replace(day=1)


def next_month(day: date) -> date:
    return (month_start(day) + timedelta(days=32)).replace(day=1)


def month_slices(first: date, last_exclusive: date) -> list[tuple[str, date, date]]:
    """(key, start, end_exclusive) per calendar month from ``first`` to ``last_exclusive``; the
    final slice is cut at ``last_exclusive`` so a capture never asks beyond its own date."""
    slices = []
    start = month_start(first)
    while start < last_exclusive:
        end = min(next_month(start), last_exclusive)
        slices.append((start.strftime("%Y-%m"), start, end))
        start = next_month(start)
    return slices


def literal_unit(name: str, path: str, query: str, key: str, **endpoint: object) -> Unit:
    """A unit whose URL is fully formed (the endpoint carries no ``{ticker}`` placeholder). Only a
    200 with a ``results`` list counts unless the caller says otherwise."""
    endpoint.setdefault("require_results", True)
    return Unit(Endpoint(name, path, query, **endpoint), key)


def table_units(tables: tuple[tuple[str, str, str], ...]) -> list[Unit]:
    """One unfiltered unit per table that cannot be empty."""
    return [
        literal_unit(name, path, query, "all", require_rows=True, max_pages=BIG_UNIT_MAX_PAGES)
        for name, path, query in tables
    ]


def open_month_units(families: tuple[tuple[str, str, int, str], ...], plan: Plan) -> list[Unit]:
    """Monthly slices on the date field, with everything before EDGAR's first month in ``head`` and
    the capture's own month left open-ended."""
    units = []
    months = month_slices(EDGAR_FIRST_MONTH, plan.captured_on + timedelta(days=1))
    for name, path, limit, field in families:
        base = f"limit={limit}&sort={field}.asc"
        units.append(literal_unit(name, path, f"{base}&{field}.lt={EDGAR_FIRST_MONTH}", "head"))
        for key, start, end in months:
            bound = "" if key == months[-1][0] else f"&{field}.lt={end}"
            units.append(literal_unit(name, path, f"{base}&{field}.gte={start}{bound}", key))
    return units


def holdings_13f_units(plan: Plan) -> list[Unit]:
    """One unit per filing day, newest first (a budget stop keeps the newest years), the newest day
    open-ended, then everything before the first day."""
    name, path = "holdings_13f", "/stocks/filings/vX/13-F"
    base = "limit=1000&sort=filing_date.asc"
    days = [
        plan.captured_on - timedelta(days=n)
        for n in range((plan.captured_on - HOLDINGS_FIRST_DAY).days + 1)
    ]
    queries = [
        (
            day.isoformat(),
            (
                f"{base}&filing_date.gte={day}"
                if day == plan.captured_on
                else f"{base}&filing_date={day}"
            ),
        )
        for day in days
    ]
    queries.append(("head", f"{base}&filing_date.lt={HOLDINGS_FIRST_DAY}"))
    return [
        literal_unit(name, path, query, key, max_pages=BIG_UNIT_MAX_PAGES) for key, query in queries
    ]


def statements_all_units(plan: Plan) -> list[Unit]:
    return table_units(
        tuple((name, path, "limit=50000&sort=period_end.asc") for name, path in STATEMENTS_ALL)
    )


def economy_units(plan: Plan) -> list[Unit]:
    return [literal_unit(name, path, "limit=50000&sort=date.asc", "all") for name, path in ECONOMY]


def news_units(plan: Plan) -> list[Unit]:
    end = plan.captured_on + timedelta(days=1)
    return [
        literal_unit(
            "news",
            "/v2/reference/news",
            f"limit=1000&sort=published_utc&order=asc&published_utc.gte={a}&published_utc.lt={b}",
            key,
        )
        for key, a, b in month_slices(NEWS_FIRST_MONTH, end)
    ]


def related_units(plan: Plan) -> list[Unit]:
    rows = [r for r in ticker_rows(plan.root, plan.ref_captured_at) if r.delisted is None]
    if not rows:
        raise RuntimeError(f"no active tickers saved under capture {plan.ref_captured_at}")
    return [
        literal_unit(
            "related_companies",
            f"/v1/related-companies/{quote(r.ticker, safe='')}",
            "",
            r.key,
            require_results=False,
            absent_4xx=frozenset({404}),
        )
        for r in rows
    ]


def fx_crypto_list_units(plan: Plan) -> list[Unit]:
    return [
        literal_unit(
            f"{market}_tickers",
            "/v3/reference/tickers",
            f"market={market}&active={str(state == 'active').lower()}&limit=1000",
            state,
        )
        for market in FX_CRYPTO_MARKETS
        for state in FX_CRYPTO_STATES
    ]


def pair_tickers(plan: Plan, market: str) -> list[str]:
    """Distinct tickers over the saved ticker-list pages of one market, sorted."""
    found: set[str] = set()
    for path in sorted((plan.root / f"{market}_tickers" / plan.captured_at).glob("*.json.gz")):
        document = json.loads(read_page(path))
        for row in document.get("results", []) if isinstance(document, dict) else []:
            if isinstance(row, dict) and row.get("ticker"):
                found.add(row["ticker"])
    return sorted(found)


def fx_crypto_aggs_units(plan: Plan) -> list[Unit]:
    end = plan.captured_on.isoformat()
    units = []
    for market in FX_CRYPTO_MARKETS:
        for ticker in pair_tickers(plan, market):
            path = f"/v2/aggs/ticker/{quote(ticker, safe=':')}/range/1/day/{AGGS_FROM}/{end}"
            units.append(
                literal_unit(
                    f"{market}_aggs",
                    path,
                    "limit=50000&sort=asc",
                    ticker,
                    require_results=False,  # a pair with no bars answers without a results list
                    absent_4xx=frozenset({404}),
                )
            )
    if not units:
        raise RuntimeError("no fx or crypto tickers saved; the list phase did not complete")
    return units


def options_contract_units(plan: Plan) -> list[Unit]:
    """Contracts by expiration date (weekdays): ``@expired`` before the capture date, ``@active``
    after it, both on it (the vendor lists the two states apart). A day is one unit because a
    single expiry day runs to about 320 pages."""
    units = []
    for offset in range((plan.captured_on - OPTIONS_FIRST_DAY).days + OPTIONS_FORWARD_DAYS + 1):
        day = OPTIONS_FIRST_DAY + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        for state in ("expired", "active"):
            if (state == "expired" and day > plan.captured_on) or (
                state == "active" and day < plan.captured_on
            ):
                continue
            units.append(
                literal_unit(
                    "options_contracts",
                    "/v3/reference/options/contracts",
                    f"limit=1000&expired={str(state == 'expired').lower()}"
                    f"&expiration_date={day.isoformat()}",
                    f"{day.isoformat()}@{state}",
                )
            )
    return units


def filings_units(plan: Plan) -> list[Unit]:
    end = plan.captured_on + timedelta(days=1)
    return [
        literal_unit(
            name,
            path,
            f"limit={limit}&sort={sort}&order=asc&filing_date.gte={a}&filing_date.lt={b}",
            key,
        )
        for name, path, limit, sort in FILINGS
        for key, a, b in month_slices(FILINGS_FIRST_MONTH, end)
    ]


@dataclass(frozen=True)
class Family:
    name: str
    build: Callable[[Plan], list[Unit]]
    min_interval_s: float = 0.0  # spacing between requests for a family the vendor rate-limits
    budget_gb: int | None = None  # cap on this family's own directories
    min_free_gb: int = DEFAULT_MIN_FREE_GB


def new_family(
    name: str, build: Callable[[Plan], list[Unit]], budget_gb: int, min_interval_s: float = 0.0
) -> Family:
    return Family(name, build, min_interval_s, budget_gb, NEW_FAMILY_MIN_FREE_GB)


# Order of a run that names several families: todo 843 "Steps" for the newer ones
FAMILIES: tuple[Family, ...] = (
    Family("economy", economy_units),
    Family("news", news_units),
    Family("related_companies", related_units),
    new_family("statements_all", statements_all_units, 5),
    new_family("fx_crypto_lists", fx_crypto_list_units, 1),
    new_family("fx_crypto_aggs", fx_crypto_aggs_units, 1, AGGS_MIN_INTERVAL_S),
    new_family("sec_index", partial(open_month_units, SEC_INDEX), 10),
    new_family("insider_forms", partial(open_month_units, INSIDER_FORMS), 10),
    new_family("insider_summaries", lambda plan: table_units(INSIDER_SUMMARIES), 5),
    new_family("disclosures_8k", partial(open_month_units, DISCLOSURES_8K), 5),
    new_family("categories", lambda plan: table_units(CATEGORIES), 1),
    new_family("funding_conditions", lambda plan: table_units(FUNDING), 1),
    new_family("holdings_13f", holdings_13f_units, 40),
    Family("options_contracts", options_contract_units),
    Family("filings", filings_units),
)
FAMILY_NAMES = tuple(f.name for f in FAMILIES)


def selected_families(only: str | None) -> list[Family]:
    if not only:
        return list(FAMILIES)
    wanted = [n for n in only.split(",") if n]
    unknown = [n for n in wanted if n not in FAMILY_NAMES]
    if unknown:
        raise ValueError(f"unknown family: {unknown}; choose from {list(FAMILY_NAMES)}")
    return [f for f in FAMILIES if f.name in wanted]


def planned_units(family: Family, plan: Plan, key_prefix: str | None) -> list[Unit]:
    units = family.build(plan)
    if key_prefix:
        # a whole table ("all") has no slice to pick and is never filtered out
        units = [u for u in units if u.key == "all" or u.key.startswith(key_prefix)]
    if not units:
        raise RuntimeError(f"{family.name}: no unit matches key prefix {key_prefix!r}")
    return units


def capture_dirs(root: Path, captured_at: str) -> list[Path]:
    """Every endpoint directory of this capture under the reference root, from the manifest."""
    manifest = Manifest(root / MANIFEST_DIR / f"{captured_at}.jsonl")
    return sorted({root / r["path"].split("/")[0] / captured_at for r in manifest.records.values()})


def bytes_on_disk(root: Path, captured_at: str) -> int:
    return sum(
        f.stat().st_size for d in capture_dirs(root, captured_at) for f in d.glob("*.json.gz")
    )


class BudgetExceededError(StopCapture):
    """A byte budget was passed."""


class Guard:
    """Disk floor and byte budgets, checked after every page written (shared by the threads)."""

    def __init__(
        self,
        root: Path,
        min_free_gb: int,
        budgets: list[tuple[str, int, int]],  # (label, bytes already used, budget in GB)
    ) -> None:
        self.root, self.min_free_gb = root, min_free_gb
        self._budgets = [[label, used, gb] for label, used, gb in budgets]
        self._lock = threading.Lock()

    def check(self) -> None:
        check_free_space(self.root, self.min_free_gb)
        for label, used, gb in self._budgets:
            if used > gb * (1 << 30):
                raise BudgetExceededError(
                    f"{label}: {used / (1 << 30):.1f} GB written, budget {gb}"
                )

    def __call__(self, added: int) -> None:
        with self._lock:
            for budget in self._budgets:
                budget[1] += added
        self.check()


class Pacer:
    """Serializes requests at a fixed spacing across all worker threads."""

    def __init__(
        self, fetch_fn: Callable[[str], Response], interval_s: float, sleep, clock
    ) -> None:
        self._fetch, self._interval, self._sleep, self._clock = fetch_fn, interval_s, sleep, clock
        self._next_at = 0.0
        self._lock = threading.Lock()

    def __call__(self, url: str) -> Response:
        with self._lock:
            wait = self._next_at - self._clock()
            if wait > 0:
                self._sleep(wait)
            self._next_at = max(self._next_at, self._clock()) + self._interval
        return self._fetch(url)


def incomplete_units(ctx: Context, units: list[Unit]) -> list[str]:
    """``endpoint/key`` of every unit whose recorded pages are not a whole answer."""
    recorded = unit_records(ctx.manifest)
    return [
        f"{u.endpoint.name}/{u.key}"
        for u in units
        if chain_defect(ctx.root, recorded.get((u.endpoint.name, u.key), {}))
    ]


def rowless_endpoints(ctx: Context, units: list[Unit]) -> list[str]:
    """Endpoints of ``units`` whose every recorded page holds no row: an ignored or wrong filter
    must not pass for an empty history."""
    names = {u.endpoint.name for u in units if u.endpoint.require_results}
    for (endpoint, _, _), record in ctx.manifest.records.items():
        if endpoint in names and json.loads(read_page(ctx.root / record["path"])).get("results"):
            names.discard(endpoint)
    return sorted(names)


def run_family(
    family: Family, plan: Plan, ctx: Context, args: argparse.Namespace
) -> tuple[int, list[Unit]]:
    units = planned_units(family, plan, args.key_prefix)
    names = sorted({u.endpoint.name for u in units})
    budgets = [
        ("capture", bytes_on_disk(plan.root, plan.captured_at), args.budget_gb),
    ]
    if family.budget_gb is not None:
        used = sum(
            f.stat().st_size
            for name in names
            for f in (plan.root / name / plan.captured_at).glob("*.json.gz")
        )
        budgets.append((family.name, used, family.budget_gb))
    floor = family.min_free_gb if args.min_free_gb is None else args.min_free_gb
    guard = Guard(plan.root, floor, budgets)
    fetch_fn = ctx.fetch_fn
    if family.min_interval_s:
        fetch_fn = Pacer(fetch_fn, family.min_interval_s, ctx.sleep, time.monotonic)
    family_ctx = replace(ctx, fetch_fn=fetch_fn, guard=guard)
    scope = f"{family.name}.{args.key_prefix}" if args.key_prefix else family.name
    gaps = plan.root / MANIFEST_DIR / f"{plan.captured_at}.{scope}.incomplete.json"
    finished = False
    try:
        guard.check()
        total, failed = run_with_retries(units, family_ctx, args.concurrency, floor)
        finished = not failed and not (set(names) & ctx.denied)
    finally:
        if not finished:  # a guard, a denial, a failed unit or a kill: name what is not there
            missing = incomplete_units(family_ctx, units)
            gaps.write_text(json.dumps(missing, indent=1) + "\n")
            log.error(
                "family.stopped", family=family.name, not_fetched=len(missing), list=str(gaps)
            )
    if finished:
        gaps.unlink(missing_ok=True)
    if finished and not args.key_prefix:
        if empty := rowless_endpoints(family_ctx, units):
            raise RuntimeError(f"{family.name}: no row in any page of {empty}")
    log.info("family.done", family=family.name, units=len(units), responses=total)
    return total, failed


def probe(families: list[Family], plan: Plan, ctx: Context, key_prefix: str | None) -> int:
    """Page 1 of one unit per endpoint, by default from last month; nothing is written. Anything but
    a 200 with rows is a failure."""
    wanted = key_prefix or (month_start(plan.captured_on) - timedelta(days=1)).strftime("%Y-%m")
    code = 0
    for family in families:
        try:
            units = family.build(plan)
        except RuntimeError as error:
            print(f"probe {family.name}: FAILED {error}")
            code = 1
            continue
        chosen: dict[str, Unit] = {}
        for unit in [u for u in units if u.key.startswith(wanted)] + units:
            chosen.setdefault(unit.endpoint.name, unit)
        for name, unit in chosen.items():
            url = unit.first_url(ctx.cfg.base_url)
            try:
                response = fetch_with_retry(ctx, url)
                served_answer(response, 1, strip_key(url), unit.endpoint)
            except AuthError:
                raise
            except RuntimeError as error:
                print(f"probe {name} {unit.key}: FAILED {error}")
                code = 1
                continue
            document = json.loads(response.body) if response.status == 200 else {}
            rows = document.get("results") or []
            if not rows:
                code = 1
            query = parse_qs(urlsplit(url).query)
            field = query.get("sort", [""])[0].split(".")[0]
            span = f" {field} {rows[0].get(field)}..{rows[-1].get(field)}" if rows and field else ""
            print(
                f"probe {name} {unit.key}: HTTP {response.status}, {len(rows)} rows of "
                f"limit {query.get('limit', ['-'])[0]}, "
                f"next_url {'yes' if document.get('next_url') else 'no'}, "
                f"{len(response.body)} bytes{span}{'' if rows else ' FAILED (no rows)'}; "
                f"{strip_key(url)}"
            )
    return code


def summarize(root: Path, captured_at: str) -> dict:
    """Counts, bytes and the manifest's own sha256, per endpoint; written beside the manifest."""
    manifest_path = root / MANIFEST_DIR / f"{captured_at}.jsonl"
    per: dict[str, dict] = defaultdict(lambda: {"pages": 0, "keys": set(), "bytes": 0, "gz": 0})
    for record in Manifest(manifest_path).records.values():
        entry = per[record["endpoint"]]
        entry["pages"] += 1
        entry["keys"].add(record["key"])
        entry["bytes"] += record["bytes"]
        path = root / record["path"]
        entry["gz"] += path.stat().st_size if path.is_file() else 0
    summary = {
        "captured_at": captured_at,
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "endpoints": {
            name: {**entry, "keys": len(entry["keys"])} for name, entry in sorted(per.items())
        },
    }
    out = root / MANIFEST_DIR / f"{captured_at}.summary.json"
    out.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary


def local_inventory(root: Path, captured_at: str) -> dict[str, int]:
    """Relative path to size for this capture's pages and its manifest files."""
    files: dict[str, int] = {}
    for d in capture_dirs(root, captured_at):
        for f in d.glob("*.json.gz"):
            files[str(f.relative_to(root))] = f.stat().st_size
    for f in (root / MANIFEST_DIR).glob(f"{captured_at}.*"):
        if f.suffix != ".lock":
            files[str(f.relative_to(root))] = f.stat().st_size
    return files


def remote_inventory(
    host: str, remote_root: str, captured_at: str, dirs: list[str]
) -> dict[str, int]:
    """The same listing on the mirror, one read-only ``find`` over ssh."""
    targets = " ".join([quote(f"{d}/{captured_at}") for d in dirs] + [quote(f"{MANIFEST_DIR}")])
    command = f"cd {quote(remote_root)} && find {targets} -type f -printf '%p\\t%s\\n' 2>/dev/null"
    out = subprocess.run(  # noqa: S603 -- fixed argv, host from our own flag
        ["ssh", "-o", "BatchMode=yes", host, command],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    ).stdout
    files = {}
    for line in out.splitlines():
        name, _, size = line.rpartition("\t")
        if size.isdigit():
            files[name] = int(size)
    return files


def mirror_free_gb(host: str, remote_root: str) -> float:
    out = subprocess.run(  # noqa: S603
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            host,
            f"df -B1 --output=avail {quote(remote_root)} | tail -1",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    ).stdout.strip()
    return int(out) / (1 << 30) if out.isdigit() else -1.0


def mirror_compare(args: argparse.Namespace) -> int:
    root = args.data_root / "reference"
    local = local_inventory(root, args.captured_at)
    if not capture_dirs(root, args.captured_at):
        print(f"mirror: FAILED, no records for {args.captured_at} under {root}")
        return 1
    dirs = sorted({p.split("/")[0] for p in local if not p.startswith(MANIFEST_DIR)})
    remote = remote_inventory(args.mirror_host, args.mirror_root, args.captured_at, dirs)
    missing = sorted(set(local) - set(remote))
    differ = sorted(p for p in local if p in remote and local[p] != remote[p])
    local_bytes = sum(local.values())
    remote_bytes = sum(remote[p] for p in local if p in remote)
    print(
        f"mirror {args.mirror_host}: local {len(local)} files {local_bytes} bytes; "
        f"mirror has {len(local) - len(missing)} files {remote_bytes} bytes; "
        f"missing {len(missing)}, size differs {len(differ)}"
    )
    for p in (missing + differ)[:10]:
        print(f"  {p}")
    return 1 if missing or differ else 0


def mirror_push(args: argparse.Namespace) -> int:
    """Additive rsync of this capture's files (no --delete); refuses under the spare floor."""
    free = mirror_free_gb(args.mirror_host, args.mirror_root)
    need = sum(local_inventory(args.data_root / "reference", args.captured_at).values()) / (1 << 30)
    if free < need + MIRROR_MIN_SPARE_GB:
        print(f"REFUSING: mirror free {free:.1f} GB, need {need:.1f} + {MIRROR_MIN_SPARE_GB}")
        return 2
    root = args.data_root / "reference"
    listing = "\n".join(sorted(local_inventory(root, args.captured_at))) + "\n"
    result = subprocess.run(  # noqa: S603
        [
            "rsync",
            "-a",
            "--stats",
            "--files-from=-",
            "-e",
            "ssh -o BatchMode=yes",
            f"{root}/",
            f"{args.mirror_host}:{args.mirror_root}/",
        ],
        input=listing,
        capture_output=True,
        text=True,
        check=False,
    )
    print(result.stdout[-600:])
    return result.returncode


def capture_plan(root: Path, args: argparse.Namespace) -> Plan:
    captured_on = datetime.strptime(args.captured_at, "%Y%m%d").replace(tzinfo=UTC).date()
    return Plan(root, args.captured_at, captured_on, args.reference_captured_at or args.captured_at)


def resume_idle(manifest: Manifest) -> timedelta | None:
    """The gap since the capture's last page when it is too long to resume, else None."""
    if not manifest.records:
        return None
    last = max(datetime.fromisoformat(r["fetched_at"]) for r in manifest.records.values())
    idle = datetime.now(UTC) - last
    return idle if idle > MAX_RESUME_IDLE else None


def write_summary_line(summary: dict) -> None:
    for name, entry in summary["endpoints"].items():
        print(
            f"  {name}: {entry['keys']} keys, {entry['pages']} pages, {entry['gz']} bytes on disk"
        )


def run(
    args: argparse.Namespace,
    cfg: RestConfig | None = None,
    fetch_fn: Callable[[str], Response] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    if args.list:
        for family in FAMILIES:
            print(
                f"{family.name}: floor {family.min_free_gb} GB, "
                f"family budget {family.budget_gb or 'none'} GB"
            )
        return 0
    setup_service_logging(str(REPO_ROOT / "logs" / "massive_final_capture.log"))
    root = args.data_root / "reference"
    manifest_path = root / MANIFEST_DIR / f"{args.captured_at}.jsonl"
    if args.verify:
        planned: list[Unit] = []
        absent_to = None
        if args.only:
            scope = f"{args.only}.{args.key_prefix}" if args.key_prefix else args.only
            absent_to = manifest_path.with_name(f"{args.captured_at}.{scope}.absent.json")
            plan = capture_plan(root, args)
            planned = [
                unit
                for family in selected_families(args.only)
                for unit in planned_units(family, plan, args.key_prefix)
            ]
        return 1 if verify_capture(root, manifest_path, planned, absent_to) else 0
    if (args.mirror_verify or args.mirror_push) and not args.mirror_host:
        raise SystemExit("--mirror-verify and --mirror-push need --mirror-host")
    if args.mirror_verify:
        return mirror_compare(args)
    if args.mirror_push:
        return mirror_push(args)
    try:
        families = selected_families(args.only)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    if not args.only:
        print("--only is required to fetch (--list prints the families)", file=sys.stderr)
        return 2
    if cfg is None:
        try:
            cfg = RestConfig(_env_file=args.env_file)
        except ValidationError as error:
            raise SystemExit(
                f"missing MASSIVE_API_KEY in environment or {args.env_file}"
            ) from error
    if fetch_fn is None:

        def fetch_fn(url: str) -> Response:
            return http_fetch(cfg, url)

    plan = capture_plan(root, args)
    if args.probe:
        ctx = Context(cfg, root, args.captured_at, Manifest(manifest_path), fetch_fn, sleep)
        try:
            return probe(families, plan, ctx, args.key_prefix)
        except (AuthError, RuntimeError) as error:
            print(f"PROBE STOPPED: {error}", file=sys.stderr)
            return 3 if isinstance(error, AuthError) else 2
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lock = (manifest_path.parent / f"{args.captured_at}.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(f"another capture holds the lock for {args.captured_at}", file=sys.stderr)
        return 2
    manifest = Manifest(manifest_path)
    if idle := resume_idle(manifest):
        print(
            f"REFUSING: capture {args.captured_at} has been idle for {idle.days} days; "
            "a new capture takes a new --captured-at",
            file=sys.stderr,
        )
        return 2
    ctx = Context(cfg, root, args.captured_at, manifest, fetch_fn, sleep)
    failed: list[Unit] = []
    total = 0
    code = 0
    try:
        for family in families:
            fetched, bad = run_family(family, plan, ctx, args)
            total += fetched
            failed += bad
    except AuthError as error:
        print(f"AUTH FAILED: {error}", file=sys.stderr)
        code = 3
    except RuntimeError as error:
        print(f"STOPPED: {error}", file=sys.stderr)
        code = 2
    finally:
        if root.joinpath(MANIFEST_DIR).is_dir() and manifest_path.is_file():
            write_summary_line(summarize(root, args.captured_at))
        ok = code == 0 and not failed and not ctx.denied
        JOB_COMPLETED_TOTAL.add(1, {"job": JOB, "status": "success" if ok else "failure"})
        flush_and_shutdown_metrics()
        lock.close()
    print(
        f"done: {total} responses fetched, {len(failed)} units failed "
        f"{sorted({u.endpoint.name for u in failed})}, denied {sorted(ctx.denied)}"
    )
    return code or (1 if failed or ctx.denied else 0)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=REPO_ROOT / "data" / "massive")
    parser.add_argument("--captured-at", default=datetime.now(UTC).strftime("%Y%m%d"))
    parser.add_argument(
        "--reference-captured-at",
        default=None,
        help="the reference capture whose ticker list names related_companies (default: same date)",
    )
    parser.add_argument("--only", default=None, help=f"comma-separated of {list(FAMILY_NAMES)}")
    parser.add_argument("--key-prefix", default=None, help="only units whose key starts so")
    parser.add_argument("--probe", action="store_true", help="page 1 per endpoint, no write")
    parser.add_argument("--list", action="store_true", help="print the families and their guards")
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--min-free-gb", type=int, default=None, help="default: the family's")
    parser.add_argument("--budget-gb", type=int, default=DEFAULT_BUDGET_GB)
    parser.add_argument("--verify", action="store_true", help="re-hash every recorded page")
    parser.add_argument("--mirror-verify", action="store_true", help="compare with the mirror")
    parser.add_argument("--mirror-push", action="store_true", help="additive rsync to the mirror")
    parser.add_argument("--mirror-host", help="ubuntu2 address, required by the mirror flags")
    parser.add_argument("--mirror-root", default=DEFAULT_MIRROR_ROOT)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    return run(parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
