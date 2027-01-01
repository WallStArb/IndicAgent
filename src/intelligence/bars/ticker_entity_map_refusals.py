"""What the increment does with a ticker keyed only by CIK whose issuer, or whose string, we already
hold (todo 857, lead's ruling 2027-01-01). Pure compute.

- 1a: a new security, when no name of that issuer and the same type ended shortly before it (another
  class or a unit of a held issuer, or a preferred beside one still trading).
- 1b: a rename, only proposed, when exactly one such name ended and exactly one such ticker appeared,
  within ``RENAME_SESSIONS``, with no day both traded, a steady price and, for preferreds, the same
  terms in the name. One miss holds it.
- Held: when-issued lines, and a ticker that is already one of our symbols (a person looks).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from src.intelligence.bars.ticker_entity_map_pit import PitRecord

# A same-type name of the issuer that ended this recently may be the new ticker under its old one.
RECENT_SESSIONS = 10
RENAME_SESSIONS = 5
TEST_TICKERS = frozenset({"ZZZTT"})  # the vendor's test symbols: never placed, never reported

NEW, RENAME, HELD = "new", "rename", "held"


@dataclass(frozen=True)
class Ruling:
    verdict: str  # NEW, RENAME or HELD
    rule: str
    renamed_from: str = ""  # RENAME: the held symbol


def _terms(name: str | None) -> tuple[frozenset[str], frozenset[str]]:
    text = (name or "").lower()
    rates = frozenset(re.findall(r"\d+(?:\.\d+)?%", text))
    return rates, frozenset(re.findall(r"series ([a-z0-9]{1,3})\b", text))


def rule_cik_keyed(
    ticker: str,
    record: PitRecord,
    *,
    held: Mapping[str, str],  # {symbol held under the issuer's CIK: its latest span's ticker}
    own_symbol: bool,  # the ticker is already one of our symbols
    records: Mapping[str, PitRecord],  # the last captured record of every ticker
    listed: Mapping[str, PitRecord],  # the newest capture
    closes: Mapping[str, Mapping[date, float]],
    sessions: Sequence[date],
    new_tickers: Collection[str],  # listed tickers without a span
    price_jump: float,
) -> Ruling:
    if re.search(r"when[- ]issued", record.name or "", re.IGNORECASE):
        return Ruling(HELD, "1a-when-issued")
    index = {day: i for i, day in enumerate(sessions)}
    first = min(closes[ticker])
    ended = []
    for symbol, was in sorted(held.items()):
        if was == ticker or was in listed or was not in closes:
            continue  # still trading, or ended before the day files read here
        old = records.get(was)
        if old is not None and old.type != record.type:
            continue
        if index[first] - index[max(closes[was])] <= RECENT_SESSIONS:
            ended.append((symbol, was, old))
    if ended:
        rivals = [
            t
            for t in new_tickers
            if records[t].cik == record.cik and records[t].type == record.type
        ]
        if len(ended) != 1 or len(rivals) != 1:
            return Ruling(HELD, "1b-several-candidates")
        symbol, was, old = ended[0]
        last = max(closes[was])
        if old is None:
            return Ruling(HELD, "1b-old-type-unknown")
        if set(closes[was]) & set(closes[ticker]) or last >= first:
            return Ruling(HELD, "1b-both-traded")
        if index[first] - index[last] > RENAME_SESSIONS:
            return Ruling(HELD, "1b-gap")
        ratio = closes[ticker][first] / closes[was][last]
        if max(ratio, 1 / ratio) >= price_jump:
            return Ruling(HELD, "1b-price")
        if record.type == "PFD":
            terms = _terms(record.name)
            if not (terms[0] or terms[1]) or terms != _terms(old.name):
                return Ruling(HELD, "1b-terms")
        return Ruling(RENAME, "1b", symbol)
    if own_symbol:
        return Ruling(HELD, "1c-own-symbol")
    return Ruling(NEW, "1a")
