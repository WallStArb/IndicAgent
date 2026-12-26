"""Names whose open Massive span may now hold another security: held from compute.

Spans stop moving after the archive end, so a ticker reassigned later would load another company's
bars under our symbol without an error. Two read-only checks over every open span:

- the newest active-ticker reference capture names a different share class, composite FIGI or (when
  neither is comparable) CIK than ``security_identifier`` holds for the symbol;
- the day files show the ticker gone for ``GAP_SESSIONS`` or more sessions and back at a price
  ``PRICE_JUMP`` times away.

A flag is a doubt, not a finding: a reorganisation flags too. A reviewed reorganisation is cleared
in ``config/bars/identity_cleared.csv``, for the exact listing identifiers reviewed. The same row
clears the second check only through ``gap_through``, the reviewed return date: a later return
flags again. A doubt that is confirmed (another security) is not cleared: close the span, keep
its stored raw rows out of derivation by a source-policy row, then release the holds
(``ops_split_detect --release-hold``). An open span whose ticker the active listing does not hold is ``unlisted``: it may be
renamed or gone, so it is loaded (its earlier days are real) and an absent day is not "did not trade".

Both lists the load depends on (``tickers_active`` and ``splits``) must have a whole capture no older
than ``infra.massive_reference.max_capture_age_days``, else nothing is written and no load can start:
a stale listing hides a reassigned ticker, and a stale split list hides a false step in the bars.

Writes, in the manifest dir, ``identity_check.json`` (both lists and the time), the loader's
``--identity-file``, and ``identity_excluded.txt`` (``SYMBOL  # reason``) for a load by hand that
should leave the names out of raw (``--exclude-file``; the nightly loads them and holds them).

    python -m scripts.ops.bars.ops_massive_identity_check --data-root data/massive
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import psycopg

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_reference_capture as rc
from services.batch_support.config import cfg as _cfg
from src.config.config_service import ConfigService
from src.config.settings import get_settings
from src.core.service_utils import format_iso_ts, parse_iso_ts
from src.intelligence.bars.archive_end import resolve_archive_end

EXCLUDE_NAME = "identity_excluded.txt"
CHECK_NAME = "identity_check.json"
CLEARED_PATH = md.REPO_ROOT / "config" / "bars" / "identity_cleared.csv"
DATA_ROOT = md.REPO_ROOT / "data" / "massive"
MAX_CAPTURE_AGE_KEY = "infra.massive_reference.max_capture_age_days"
MAX_CAPTURE_AGE_DEFAULT = 1
GAP_SESSIONS = 5
PRICE_JUMP = 1.5
MAX_EXCLUDED = 200  # 58 on 2026-12-23; far more means a bad listing, not that many reused tickers
_LOOKBACK = timedelta(days=30)  # before the archive end, so a gap spanning the seam is seen
# security_identifier scheme and the reference listing field, most specific first: a CIK covers
# every class of one issuer.
_ID_FIELDS = (
    ("share_class_figi", "share_class_figi"),
    ("composite_figi", "composite_figi"),
    ("cik_ticker", "cik"),
)


@dataclass(frozen=True)
class IdentityCheck:
    """One run's answer: {symbol: reason} for the doubted names and for the unresolved ones the
    listing cannot vouch for (``unlisted``). ``newest_day`` is the newest day file there was when
    the run began: it says nothing about a later one."""

    checked_at: datetime
    flagged: dict[str, str]
    unlisted: dict[str, str]
    newest_day: date

    @property
    def unresolved(self) -> dict[str, str]:
        return self.unlisted | self.flagged


def write_check(path: Path, check: IdentityCheck) -> None:
    body = {
        "checked_at": format_iso_ts(check.checked_at),
        "flagged": check.flagged,
        "unlisted": check.unlisted,
        "newest_day": check.newest_day.isoformat(),
    }
    path.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n")


def read_check(path: Path, now: datetime) -> IdentityCheck:
    """The result of a check run today (UTC); identity is resolved as of the night a name loads."""
    body = json.loads(path.read_text())
    if "newest_day" not in body:
        raise ValueError(f"{path} names no newest day file: run the identity check again")
    check = IdentityCheck(
        parse_iso_ts(body["checked_at"]),
        body["flagged"],
        body["unlisted"],
        date.fromisoformat(body["newest_day"]),
    )
    if check.checked_at.date() != now.date():
        raise ValueError(f"{path} is of {check.checked_at.date()}: run the identity check again")
    return check


def _norm(scheme: str, value: str) -> str:
    """A cik_ticker value is stored as ``cik:ticker``; the listing gives the CIK alone."""
    return value.split(":")[0].lstrip("0") if scheme == "cik_ticker" else value


def comparable(ids: Mapping[str, set[str]], listed: Mapping[str, str]) -> bool:
    """Whether any identifier scheme is on both sides, so the listing says something."""
    return any(ids.get(scheme) and listed.get(field) for scheme, field in _ID_FIELDS)


def listing_mismatch(ids: Mapping[str, set[str]], listed: Mapping[str, str]) -> str | None:
    """The first comparable identifier's verdict: its scheme when the listing differs, else None
    (also None when nothing is comparable)."""
    for scheme, field in _ID_FIELDS:
        have, got = ids.get(scheme), listed.get(field)
        if have and got:
            return None if _norm(scheme, got) in {_norm(scheme, v) for v in have} else scheme
    return None


class Cleared(NamedTuple):
    ids: tuple[str, ...]  # listing identifiers reviewed as still that security
    gap_through: date | None  # the newest return after a gap that was reviewed


def read_cleared(path: Path) -> dict[str, Cleared]:
    """{symbol: what was reviewed}, one row a name."""
    fields = [field for _, field in _ID_FIELDS]
    cleared: dict[str, Cleared] = {}
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            symbol = row["symbol"]
            if symbol in cleared or not row["evidence"] or not any(row[f] for f in fields):
                raise ValueError(f"{path}: {symbol!r} repeated, without evidence or identifiers")
            gap = row.get("gap_through")
            cleared[symbol] = Cleared(
                tuple(row[f] for f in fields), date.fromisoformat(gap) if gap else None
            )
    return cleared


def reappeared(closes: Sequence[float | None]) -> int | None:
    """The index of the newest return after GAP_SESSIONS or more absent sessions at a jumped price,
    or None; ``closes`` holds one entry a session, None where the ticker was not served."""
    last, absent, found = None, 0, None
    for index, close in enumerate(closes):
        if close is None:
            absent += 1
            continue
        if last and absent >= GAP_SESSIONS and not 1 / PRICE_JUMP < close / last < PRICE_JUMP:
            found = index
        last, absent = close, 0
    return found


def _reviewed(review: Cleared | None, listed: Mapping[str, str] | None) -> bool:
    """A review holds only while the listing still gives the identifiers it cleared."""
    return bool(review) and review.ids == tuple((listed or {}).get(f, "") for _, f in _ID_FIELDS)


def review_stands(
    symbol: str,
    spans: Iterable[tuple[str, str]],
    listing: Mapping[str, Mapping[str, str]],
    cleared: Mapping[str, Cleared],
) -> bool:
    """Whether the name's cleared row still matches the listing for every open span it has."""
    tickers = [ticker for name, ticker in spans if name == symbol]
    return bool(tickers) and all(
        _reviewed(cleared.get(symbol), listing.get(ticker)) for ticker in tickers
    )


def doubtful(
    spans: Iterable[tuple[str, str]],
    ids: Mapping[str, Mapping[str, set[str]]],
    listing: Mapping[str, Mapping[str, str]],
    days: Mapping[date, Mapping[str, float]],
    cleared: Mapping[str, Cleared],
) -> dict[str, str]:
    """{symbol: reason} over the open (symbol, ticker) spans; ``days`` is {session: {ticker:
    close}}."""
    sessions = sorted(days)
    found: dict[str, str] = {}
    for symbol, ticker in spans:
        listed = listing.get(ticker)
        scheme = listed and listing_mismatch(ids.get(symbol, {}), listed)
        review = cleared.get(symbol)
        if not _reviewed(review, listed):
            review = None
        if scheme and not review:
            found[symbol] = f"{ticker}: listing differs on {scheme}"
            continue
        back = reappeared([days[session].get(ticker) for session in sessions])
        if back is None:
            continue
        if not (review and review.gap_through and sessions[back] <= review.gap_through):
            found[symbol] = f"{ticker}: back after a gap at another price on {sessions[back]}"
    return found


def unlisted(
    spans: Iterable[tuple[str, str]],
    listing: Mapping[str, Mapping[str, str]],
    ids: Mapping[str, Mapping[str, set[str]]],
    cleared: Mapping[str, Cleared],
) -> dict[str, str]:
    """{symbol: reason} over the open (symbol, ticker) spans the listing cannot vouch for: the
    ticker is not listed as active, or no identifier is on both sides to compare (R2, todo 650)
    and no review cleared the listing's. Loaded, but unresolved."""
    found: dict[str, str] = {}
    for symbol, ticker in spans:
        listed = listing.get(ticker)
        if listed is None:
            found[symbol] = f"{ticker}: not in the active listing"
        elif not comparable(ids.get(symbol, {}), listed) and not _reviewed(
            cleared.get(symbol), listed
        ):
            found[symbol] = f"{ticker}: no identifier to compare with the listing"
    return found


def read_listing(reference_root: Path) -> dict[str, dict]:
    listing: dict[str, dict] = {}
    for page in rc.newest_list_capture(reference_root, "tickers_active").pages:
        listing.update({row["ticker"]: row for row in json.loads(rc.read_page(page))["results"]})
    return listing


def _day_files(files_root: Path) -> list[tuple[date, Path]]:
    paths = (files_root / "day_aggs_v1").rglob("*.csv.gz")
    return sorted((date.fromisoformat(path.name.split(".")[0]), path) for path in paths)


def read_day_closes(files_root: Path, since: date) -> dict[date, dict[str, float]]:
    days = {}
    for session, path in _day_files(files_root):
        if session >= since:
            with gzip.open(path, "rt", newline="") as handle:
                days[session] = {r["ticker"]: float(r["close"]) for r in csv.DictReader(handle)}
    if not days:
        raise FileNotFoundError(f"no day file since {since} under {files_root}")
    return days


def max_capture_age_days(apr: dict) -> int:
    """The capture age limit from a loaded APR dict."""
    return int(_cfg(apr, MAX_CAPTURE_AGE_KEY, MAX_CAPTURE_AGE_DEFAULT))


async def _read_max_capture_age() -> int:
    config = ConfigService(get_settings().database_url)
    await config.initialize()
    try:
        return int(await config.get(MAX_CAPTURE_AGE_KEY, default=MAX_CAPTURE_AGE_DEFAULT))
    finally:
        await config.close()


def require_fresh_captures(data_root: Path) -> None:
    """Raise rc.CaptureError when a list the load depends on is stale, incomplete or older than
    the newest day file."""
    limit = asyncio.run(_read_max_capture_age())
    files = _day_files(data_root / "files")
    rc.require_fresh_captures(
        data_root / "reference", datetime.now(UTC), limit, after=files[-1][0] if files else None
    )


def current_doubts(data_root: Path) -> tuple:
    """(open spans, identifiers, listing, cleared rows, {symbol: doubt}) as the captures and day
    files stand. Refuses stale captures; writes nothing."""
    require_fresh_captures(data_root)
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        spans = conn.execute(
            "SELECT symbol, ticker FROM ticker_event "
            "WHERE vendor = 'massive' AND retired_at IS NULL AND valid_to IS NULL"
        ).fetchall()
        ids: dict[str, dict[str, set[str]]] = {}
        for symbol, scheme, value in conn.execute(
            "SELECT symbol, scheme, value FROM security_identifier "
            "WHERE retired_at IS NULL AND valid_to IS NULL"
        ):
            ids.setdefault(symbol, {}).setdefault(scheme, set()).add(value)
    listing = read_listing(data_root / "reference")
    cleared = read_cleared(CLEARED_PATH)
    found = doubtful(
        spans,
        ids,
        listing,
        read_day_closes(data_root / "files", resolve_archive_end() - _LOOKBACK),
        cleared,
    )
    return spans, ids, listing, cleared, found


def write_exclusions(data_root: Path, manifest_dir: Path) -> tuple[Path, Path, IdentityCheck]:
    """Run the checks and write both files; returns the exclude file, the check file, the result."""
    newest = _day_files(data_root / "files")  # before the reads, so a later file is not claimed
    spans, ids, listing, cleared, found = current_doubts(data_root)
    if len(found) > MAX_EXCLUDED:
        raise RuntimeError(
            f"{len(found)} open spans flagged, over {MAX_EXCLUDED}: check the listing capture"
        )
    path = manifest_dir / EXCLUDE_NAME
    lines = [f"{symbol}  # {reason}" for symbol, reason in sorted(found.items())]
    header = f"# {len(found)} of {len(spans)} open spans excluded (identity doubt)"
    path.write_text("\n".join([header, *lines]) + "\n")
    check = IdentityCheck(
        datetime.now(UTC), found, unlisted(spans, listing, ids, cleared), newest[-1][0]
    )
    write_check(manifest_dir / CHECK_NAME, check)
    return path, manifest_dir / CHECK_NAME, check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=md.REPO_ROOT / "data" / "massive")
    parser.add_argument("--out-dir", type=Path, default=None, help="default: <data root>/manifest")
    args = parser.parse_args(argv)
    manifest_dir = args.out_dir or args.data_root / "manifest"
    try:
        path, check_path, check = write_exclusions(args.data_root, manifest_dir)
    except rc.CaptureError as error:
        print(f"REFUSING: {error}", file=sys.stderr)
        return 2
    kinds = Counter(reason.split(": ", 1)[1].split(" on 2")[0] for reason in check.flagged.values())
    print(f"{len(check.flagged)} excluded {dict(kinds)}; {path}")
    print(
        f"{len(check.unlisted)} loaded but unresolved (not listed, or nothing to compare); {check_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
