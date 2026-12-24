"""Score V1 to V5 and the V5 ceiling on the development half, from files only.

    python -m scripts.research.dividend_validation.run --data DIR --yahoo DIR --alpaca DIR

Only development-half names are scored or printed; the sampled V1 names stay sealed.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from scripts.research.dividend_validation import population, score, yahoo_pull
from scripts.research.dividend_validation.halves import (
    DEVELOPMENT,
    half_of,
    require_development,
)
from services.dividend_event_writer import derive_yahoo_events
from src.intelligence.bars import massive_dividends_v2 as v2

ALPACA_START = date(2016, 1, 4)


def read_statements(path: Path) -> dict:
    with gzip.open(path, "rt") as f:
        return score.fiscal_years(json.loads(line) for line in f)


def pulled_witnesses(root: Path, sample: set[str]) -> tuple[dict, Counter]:
    """Witnesses of the pulled development names. The sealed folder is never opened."""
    out, seen = {}, Counter()
    for line in (root / "manifest.jsonl").read_text().splitlines():
        m = json.loads(line)
        if m["folder"] != yahoo_pull.OPEN:
            continue
        require_development([m["symbol"]])
        if m["symbol"] in sample:
            raise RuntimeError("a sampled name sits in the development folder")
        seen[m["status"]] += 1
        if m["status"] != "ok":
            continue
        text = gzip.decompress((root / m["file"]).read_bytes()).decode()
        rows = [
            (date.fromisoformat(r["date"]), float(r["close"]), float(r["dividend"]))
            for r in csv.DictReader(io.StringIO(text))
        ]
        try:
            derived = derive_yahoo_events(rows)
        except ValueError:
            seen["unusable"] += 1
            continue
        out[m["symbol"]] = score.Witness(
            rows[0][0],
            rows[-1][0],
            tuple((e.ex_date, e.dividend_yield) for e in derived.events),
        )
    return out, seen


def stored_witnesses(inputs: population.Inputs) -> dict:
    events = defaultdict(list)
    for symbol, ex_date, amount, prev_close in inputs.yahoo_events:
        events[symbol].append((ex_date, amount / prev_close))
    return {
        symbol: score.Witness(first, last, tuple(sorted(events[symbol])))
        for symbol, (first, last) in inputs.yahoo_coverage.items()
        if half_of(symbol) == DEVELOPMENT
    }


def alpaca_names(root: Path, inputs: population.Inputs) -> set[str]:
    """Development names with at least one Alpaca cash dividend. The raw files also hold
    records of other names; they are dropped unread beyond their ticker and date."""
    out = set()
    for line in (root / "manifest.jsonl").read_text().splitlines():
        m = json.loads(line)
        if m["status"] != 200:
            continue
        body = json.loads(gzip.decompress((root / m["file"]).read_bytes()))
        for x in body["corporate_actions"].get("cash_dividends", []):
            symbol = inputs.index.spans.symbol_of(x["symbol"], date.fromisoformat(x["ex_date"]))
            if symbol and half_of(symbol) == DEVELOPMENT:
                out.add(symbol)
    return out


def group_key(group: v2.Group) -> str:
    return f"{group.security_type}|{group.era}|{group.state}"


def keyed(table: dict) -> dict:
    return {group_key(g): v for g, v in sorted(table.items(), key=lambda kv: group_key(kv[0]))}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--yahoo", type=Path, required=True)
    parser.add_argument("--alpaca", type=Path, required=True)
    args = parser.parse_args()

    inputs = population.load_inputs(args.data / "inputs.pkl")
    index, collapsed = inputs.index, inputs.collapsed
    years = read_statements(args.data / f"statements_{DEVELOPMENT}.jsonl.gz")
    symbols = sorted(s for s in index.by_symbol if half_of(s) == DEVELOPMENT)
    require_development(symbols)
    members = [(s, a) for s, a in population.member_cells(inputs) if half_of(s) == DEVELOPMENT]
    member_names = sorted({s for s, _ in members})
    claimable = [s for s in member_names if index.security_type(s) in v2.CLAIMABLE_TYPES]
    sample = set(json.loads((args.yahoo / "v1_sample.json").read_text()))
    out: dict = {
        "development_names": len(member_names),
        "member_cells": len(members),
        "sampled_names_sealed": len(sample),
    }

    def claim(symbol, statements, claimed=score.ALL_GROUPS):
        return score.claim_of(inputs, collapsed, symbol, statements, claimed)

    def vetoed(symbol):
        return score.veto_years(score.statements_for(inputs, years, symbol))

    bare = {s: claim(s, ()) for s in claimable}
    ruled = {s: claim(s, vetoed(s)) for s in member_names if s in index.by_symbol}

    # V1
    pulled, pull_status = pulled_witnesses(args.yahoo, sample)
    stored = stored_witnesses(inputs)
    out["yahoo_development_pull"] = dict(pull_status)
    out["v1"] = {}
    name_years = {}
    for label, witnesses in (("silent_unsampled", pulled), ("yahoo_covered", stored)):
        for veto, claims in (("veto", ruled), ("no_veto", bare)):
            rows = [
                ny
                for s, w in sorted(witnesses.items())
                if claims.get(s) and index.security_type(s) in v2.CLAIMABLE_TYPES
                for ny in score.v1_name_years(claims[s], index.security_type(s), w)
            ]
            name_years[label, veto] = rows
    for veto in ("veto", "no_veto"):
        name_years["pooled", veto] = (
            name_years["silent_unsampled", veto] + name_years["yahoo_covered", veto]
        )
    for (label, veto), rows in name_years.items():
        out["v1"][f"{label}|{veto}"] = keyed(score.v1_score(rows))
    v1 = score.v1_score(name_years["pooled", "veto"])

    # V2
    def v2_rows(keep=lambda year: True):
        return [
            o
            for s in claimable
            if bare[s]
            for o in score.v2_observations(
                bare[s],
                index.security_type(s),
                population.is_live(index.by_symbol[s]),
                filter(keep, score.statements_for(inputs, years, s)),
            )
        ]

    observations = v2_rows()
    without_null = v2_rows(lambda year: not year.preferred_null)
    out["v2_excluding_null_preferred"] = keyed(score.v2_score(without_null))
    out["v2_excluding_null_preferred_pooled"] = score.v2_pooled(without_null)
    v2_table = score.v2_score(observations)
    out["v2"] = keyed(v2_table)
    out["v2_pooled_disclosure"] = score.v2_pooled(observations)

    # V3
    out["v3"] = {str(k): v for k, v in score.v3_changes(inputs, years, member_names).items()}

    # V4
    pairs, per_name = [], 0
    for s, w in sorted(stored.items()):
        spans = index.by_symbol.get(s)
        if not spans:
            continue
        closes = inputs.prev_close.get(s, {})
        massive = [
            (e.ex_date, e.amount / closes[e.ex_date], closes[e.ex_date])
            for e in collapsed.events.get(s, ())
            if closes.get(e.ex_date)
        ]
        witness = [(d, y) for d, y in w.events if any(x.covers(d) for x in spans) and y > 0]
        found = score.match_events(massive, witness)
        per_name += bool(found)
        pairs += [score.Pair(s, *m) for m in found]
    out["v4"] = score.v4_score(pairs)

    # V5
    passing = frozenset(
        g for g in score.ALL_GROUPS if v1.get(g, {}).get("pass") and v2_table.get(g, {}).get("pass")
    )
    out["groups_passing_development"] = sorted(map(group_key, passing))
    cells = score.cells_of(inputs, members, {s: sorted(c.reported) for s, c in ruled.items() if c})
    out["cells_by_group"] = dict(
        sorted(
            Counter(
                (group_key(c.group) if c.group else "unclaimable_type")
                + ("|live" if c.live else "|dead")
                for c in cells
            ).items()
        )
    )
    alpaca = alpaca_names(args.alpaca, inputs)
    silent = set(population.silent_trading_members(inputs))
    open_span = {
        s for s in member_names if s in index.by_symbol and population.is_live(index.by_symbol[s])
    }

    def in_span(c):
        return any(x.covers(c.as_of) for x in index.by_symbol.get(c.symbol, ()))

    def yahoo_stored(c):
        span = inputs.yahoo_coverage.get(c.symbol)
        return bool(span) and span[0] <= c.as_of <= span[1]

    out["v5"] = {}
    for label, claimed in (
        ("all_groups_claimed", score.ALL_GROUPS),
        ("statement_scorable_all_claimed", score.STATEMENT_SCORABLE_GROUPS),
        ("development_passing", passing),
        # not evidence-based: what would be claimable if V2 alone came out well held out
        ("v1_passing_ignoring_v2", frozenset(g for g in v1 if v1[g]["pass"])),
        ("no_group_claimed", frozenset()),
    ):
        claims = {s: claim(s, vetoed(s), claimed) for s in member_names if s in index.by_symbol}

        def massive(c, claims=claims):
            found = claims.get(c.symbol)
            return bool(found) and found.known(c.as_of)

        def held(c, massive=massive):
            return massive(c) or yahoo_stored(c)

        def with_silent(c, held=held):
            return held(c) or (c.symbol in silent and in_span(c))

        def with_open(c, held=held):
            return held(c) or (c.symbol in open_span and in_span(c))

        def alpaca_events_only(c, base=with_silent):
            return base(c) or (c.as_of >= ALPACA_START and c.symbol in alpaca and in_span(c))

        def alpaca_silence_zero(c, base=with_silent):
            return base(c) or (c.as_of >= ALPACA_START and in_span(c))

        def perfect_pre2016_events_only(c, base=alpaca_events_only):
            return base(c) or c.as_of < ALPACA_START

        def perfect_pre2016_silence_zero(c, base=alpaca_silence_zero):
            return base(c) or c.as_of < ALPACA_START

        def wide_events_only(c, base=with_open):
            return base(c) or c.as_of < ALPACA_START or (c.symbol in alpaca and in_span(c))

        def open_alpaca_events_only(c, base=with_open):
            return base(c) or (c.as_of >= ALPACA_START and c.symbol in alpaca and in_span(c))

        def open_alpaca_silence_zero(c, base=with_open):
            return base(c) or (c.as_of >= ALPACA_START and in_span(c))

        rows = {
            "c2_yahoo_every_open_name_alpaca_events_only": open_alpaca_events_only,
            "c2_yahoo_every_open_name_alpaca_silence_zero": open_alpaca_silence_zero,
            "massive_v2_only": massive,
            "a_held": held,
            "b_plus_yahoo_silent": with_silent,
            "b2_yahoo_every_open_name": with_open,
            "c_alpaca_events_only": alpaca_events_only,
            "c_alpaca_silence_zero": alpaca_silence_zero,
            "d_pre2016_perfect_alpaca_events_only": perfect_pre2016_events_only,
            "d_pre2016_perfect_alpaca_silence_zero": perfect_pre2016_silence_zero,
            "d2_pre2016_perfect_wide_yahoo_alpaca_events_only": wide_events_only,
        }
        table = {}
        for name, known in rows.items():
            r = score.v5_score(cells, known, claimed)
            r["outside"] = keyed(r["outside"])
            r["gaps"] = keyed(r["gaps"])
            r["worst_stratum"] = group_key(r["worst_stratum"]) if r["worst_stratum"] else None
            table[name] = r
        out["v5"][label] = table

    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
