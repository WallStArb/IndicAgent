"""Statement pages from Massive's income, balance sheet and cash flow endpoints (fundamentals lane).

Pure parsing: a page's results become keyed records with their numeric lines and the sha256 of
the canonical (filing_date, lines), the value set a restatement changes. Listing labels (tickers,
min_ticker, max_ticker) are kept apart and never enter the hash. Nothing here reads a database.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date

ENDPOINT_KINDS = {
    "income_statements": "income",
    "balance_sheets": "balance_sheet",
    "cash_flow_statements": "cash_flow",
}
_KEY_FIELDS = frozenset({"cik", "period_end", "timeframe", "fiscal_year", "fiscal_quarter"})
_LABEL_FIELDS = frozenset({"tickers", "min_ticker", "max_ticker"})
_DATE_FIELDS = frozenset({"filing_date"})
NO_FISCAL = -1  # a fiscal year or quarter the vendor did not serve


@dataclass(frozen=True)
class StatementRecord:
    kind: str
    cik: str
    period_end: date
    timeframe: str
    fiscal_year: int
    fiscal_quarter: int
    filing_date: date
    lines_hash: str
    usable_hash: str
    lines: dict[str, float]  # usable lines
    excluded_lines: dict[str, float]  # shares and EPS: carried, never point in time
    labels: dict

    @property
    def key(self) -> tuple:
        return (
            self.kind,
            self.cik,
            self.period_end,
            self.timeframe,
            self.fiscal_year,
            self.fiscal_quarter,
        )


def lines_hash(
    filing_date: date, lines: dict[str, float], excluded: dict[str, float] | None = None
) -> str:
    """sha256 of the canonical filing_date, lines and (when given) excluded lines."""
    payload: dict = {"filing_date": filing_date.isoformat(), "lines": lines}
    if excluded is not None:
        payload["excluded"] = excluded
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def usable_hash(filing_date: date, lines: dict[str, float]) -> str:
    """The stability hash: usable lines rounded to 9 significant digits (a relative 1e-9
    tolerance, so float repr noise never reads as a restatement)."""
    return lines_hash(filing_date, {k: float(f"{v:.9g}") for k, v in lines.items()})


def is_excluded_line(name: str) -> bool:
    """Shares and EPS lines: carried, never judged (silently restated by the vendor)."""
    return "shares" in name or "earnings_per_share" in name


def parse_statement_page(kind: str, page: dict) -> list[StatementRecord]:
    """Records of one page. A result with no cik, period_end, timeframe or filing_date, or a
    field that is neither a key, a label, a date nor a number, raises: nothing is skipped."""
    out = []
    for item in page.get("results") or []:
        unknown = [
            k
            for k, v in item.items()
            if k not in _KEY_FIELDS | _LABEL_FIELDS | _DATE_FIELDS
            and v is not None
            and (isinstance(v, bool) or not isinstance(v, int | float))
        ]
        if unknown:
            raise ValueError(f"statement result with non-numeric field(s) {unknown}")
        missing = [f for f in ("cik", "period_end", "timeframe", "filing_date") if not item.get(f)]
        if missing:
            raise ValueError(f"statement result without {missing}")
        filing = date.fromisoformat(item["filing_date"])
        numeric = {
            k: float(v)
            for k, v in sorted(item.items())
            if k not in _KEY_FIELDS | _LABEL_FIELDS | _DATE_FIELDS and v is not None
        }
        lines = {k: v for k, v in numeric.items() if not is_excluded_line(k)}
        excluded = {k: v for k, v in numeric.items() if is_excluded_line(k)}
        out.append(
            StatementRecord(
                kind=kind,
                cik=str(item["cik"]),
                period_end=date.fromisoformat(item["period_end"]),
                timeframe=str(item["timeframe"]),
                fiscal_year=(
                    NO_FISCAL if item.get("fiscal_year") is None else int(item["fiscal_year"])
                ),
                fiscal_quarter=(
                    NO_FISCAL if item.get("fiscal_quarter") is None else int(item["fiscal_quarter"])
                ),
                filing_date=filing,
                lines_hash=lines_hash(filing, lines, excluded),
                usable_hash=usable_hash(filing, lines),
                lines=lines,
                excluded_lines=excluded,
                labels={k: item[k] for k in sorted(_LABEL_FIELDS) if k in item},
            )
        )
    return out
