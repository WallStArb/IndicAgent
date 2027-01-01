"""Keep a per name and minute summary of a full trade day, and its auction prints row for row.

Lead 2027-01-01 (todo 830): the summary is kept before a full-day trade file may be deleted. Minutes run from 04:00 to 20:00 New
York; only minutes with a trade have a row. ``t_<day>.parquet`` holds, per ``ticker`` and ``minute`` (0 is 04:00):

- ``trades``, ``shares``, ``dollars``: every trade that counts toward volume;
- ``odd_shares`` (under 100 shares), ``off_shares`` (exchange 4, the off-exchange facilities), ``large_shares`` and
  ``block_shares`` (at least ``--large-shares`` shares, at least ``--block-dollars`` dollars): parts of ``shares``;
- ``priced_shares``, ``priced_dollars`` (their ratio is the VWAP), ``first``, ``last``, ``high``, ``low``: trades whose price is
  that minute's. Averaged, contingent, prior-reference, derivatively priced, cash, next-day, seller and out-of-sequence
  prints count in ``shares`` only;
- ``buy_tick``, ``sell_tick``: priced shares by the tick rule, against the last different price of the day;
- where the day's full quote file is held: ``buy_quote``, ``sell_quote``, priced shares against the mid of the last valid quote
  before the trade (at the mid, the tick rule decides); ``eff_dollars`` and ``eff_cost``, the priced dollars that had such a
  quote and their sum of dollars x distance from the mid in bp (the ratio is the effective half-spread).

``a_<day>.parquet`` holds every opening, closing, reopening and cross print and the official open and close prices, all
columns as text. Before 2013-12 the tape carries no odd lots, and before about 2006 no off-exchange code: zero there is
not a measurement. Corrections follow the tape's codes: 0, 1 and 2 stand, the rest are cancelled or duplicate records.

    massive_trade_summary_extract extract --data-root <checkout> --day 2026-04-15
    massive_trade_summary_extract check --data-root <checkout> --day 2026-04-15    # from the full file, by another route
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_quote_spread_extract as quotes
from scripts.research import quote_half_spread as reader
from src.core.service_utils import format_iso_ts

OUT = "data/massive/tape_extracts/trade_summary"
TRADES = Path("data/massive/tapes/trades_v1")
CHUNK_ROWS = 1_000_000
MINUTE_NS = 60 * quotes.SECOND
MINUTES = 16 * 60
OPEN_MINUTE = 330  # 09:30, counted from 04:00
NOT_VOLUME = frozenset((15, 16, 38, *range(201, 208)))
NOT_PRICED = NOT_VOLUME | {2, 5, 7, 10, 13, 20, 21, 22, 29, 30, 31, 32, 33, 52, 53}
AUCTION = frozenset((8, 9, 15, 16, 17, 18, 19, 25, 28, 38, 55))
STANDING = (0, 1, 2)
OFF_EXCHANGE = 4
COLUMNS = ("conditions", "correction", "exchange", "price", "sip_timestamp", "size")
SUMS = (
    "shares", "dollars", "odd_shares", "off_shares", "large_shares", "block_shares",
    "priced_shares", "priced_dollars", "buy_tick", "sell_tick",
)  # fmt: skip
QUOTED = ("buy_quote", "sell_quote", "eff_dollars", "eff_cost")
PRICES = ("first", "last", "high", "low")


def codes(text: str | None) -> frozenset[int]:
    return frozenset(int(c) for c in (text or "").split(",") if c)


def _flags(conditions: np.ndarray, banned: frozenset[int]) -> np.ndarray:
    """Whether each row carries one of `banned`."""
    unique, at = np.unique(conditions.astype(str), return_inverse=True)
    return np.array([bool(codes(u) & banned) for u in unique])[at]


def tick_sign(price: np.ndarray) -> np.ndarray:
    """+1, -1 against the last different price; 0 before the first change."""
    step = np.sign(np.diff(price, prepend=price[:1]))
    at = np.maximum.accumulate(np.where(step != 0, np.arange(len(step)), 0))
    return step[at]


def name_rows(
    c: dict[str, np.ndarray], open_ns: int, large: float, block: float,
    quote: dict[str, np.ndarray] | None,
) -> dict[str, np.ndarray]:  # fmt: skip
    """One name's minute rows. `quote` None leaves the quote columns null; an empty one signs by tick."""
    order = np.argsort(c["sip_timestamp"], kind="stable")
    c = {k: v[order] for k, v in c.items()}
    minute = (c["sip_timestamp"] - open_ns) // MINUTE_NS + OPEN_MINUTE
    counts = np.isin(c["correction"], STANDING) & ~_flags(c["conditions"], NOT_VOLUME)
    counts &= (minute >= 0) & (minute < MINUTES)
    price, size, minute = c["price"][counts], c["size"][counts], minute[counts]
    off = c["exchange"][counts] == OFF_EXCHANGE
    priced = ~_flags(c["conditions"][counts], NOT_PRICED) if len(price) else np.zeros(0, bool)
    dollars = price * size
    sign = np.zeros(len(price))
    sign[priced] = tick_sign(price[priced])
    values = {
        "shares": size,
        "dollars": dollars,
        "odd_shares": size * (size < 100),
        "off_shares": size * off,
        "large_shares": size * (size >= large),
        "block_shares": size * (dollars >= block),
        "priced_shares": size * priced,
        "priced_dollars": dollars * priced,
        "buy_tick": size * (sign > 0),
        "sell_tick": size * (sign < 0),
    }
    if quote is not None:
        mid = prevailing_mid(c["sip_timestamp"][counts], quote)
        known = priced & np.isfinite(mid)
        side = np.where(known & (price != mid), np.sign(price - np.where(known, mid, 0.0)), sign)
        with np.errstate(invalid="ignore"):
            away = np.where(known, np.abs(price - mid) / mid * 1e4, 0.0)
        values["buy_quote"] = size * (priced & (side > 0))
        values["sell_quote"] = size * (priced & (side < 0))
        values["eff_dollars"] = dollars * known
        values["eff_cost"] = dollars * away
    trades = np.bincount(minute, minlength=MINUTES)
    used = np.nonzero(trades)[0]
    out = {"minute": used.astype("int16"), "trades": trades[used].astype("int64")}
    for field, value in values.items():
        out[field] = np.bincount(minute, weights=value, minlength=MINUTES)[used]
    for field in QUOTED if quote is None else ():
        out[field] = np.full(len(used), np.nan)
    at, p = minute[priced], price[priced]
    prices = {f: np.full(MINUTES, np.nan) for f in PRICES}
    prices["last"][at] = p  # the last write to a minute stands
    prices["first"][at[::-1]] = p[::-1]
    for field, ufunc in (("high", np.fmax), ("low", np.fmin)):
        ufunc.at(prices[field], at, p)
    return out | {f: v[used] for f, v in prices.items()}


def prevailing_mid(at: np.ndarray, quote: dict[str, np.ndarray]) -> np.ndarray:
    """The mid of the last quote strictly before each trade; NaN when it is not valid."""
    stamps = quote["sip_timestamp"]
    if not len(stamps):
        return np.full(len(at), np.nan)
    order = np.argsort(stamps, kind="stable")
    bid, ask = quote["bid_price"][order], quote["ask_price"][order]
    row = np.searchsorted(stamps[order], at, side="left") - 1
    with np.errstate(invalid="ignore", divide="ignore"):
        half = (ask - bid) / (ask + bid) * 1e4
        mid = np.where((bid > 0) & (ask > bid) & (half <= reader.MAX_HALF_SPREAD_BP), (ask + bid) / 2, np.nan)  # fmt: skip
    return np.where(row >= 0, mid[row], np.nan)


def _source(data_root: Path, day: dt.date) -> Path:
    return data_root / TRADES / f"{day:%Y/%m}" / f"{day}.csv.gz"


def _key(day: dt.date) -> str:
    return f"us_stocks_sip/trades_v1/{day:%Y/%m}/{day}.csv.gz"


def _trade_names(
    source: Path, prints: list[pa.Table]
) -> Iterator[tuple[str, dict[str, np.ndarray]]]:
    """(ticker, its columns) by pyarrow; the auction prints of every batch go to `prints`, as text."""
    with subprocess.Popen(["pigz", "-dc", str(source)], stdout=subprocess.PIPE) as unzip:
        header = unzip.stdout.readline().decode().strip().split(",")  # type: ignore[union-attr]
        batches = pacsv.open_csv(
            unzip.stdout,
            read_options=pacsv.ReadOptions(column_names=header, block_size=1 << 26),
            convert_options=pacsv.ConvertOptions(
                column_types=dict.fromkeys(header, pa.string()), strings_can_be_null=False
            ),
        )
        name, parts = None, []
        for batch in batches:
            table = pa.Table.from_batches([batch])
            unique = pc.unique(batch["conditions"]).to_pylist()
            kept = [u for u in unique if codes(u) & AUCTION]
            prints.append(table.filter(pc.is_in(table["conditions"], pa.array(kept, pa.string()))))
            typed = {
                "conditions": batch["conditions"],
                "correction": pc.cast(pc.if_else(pc.equal(batch["correction"], ""), "0", batch["correction"]), pa.int64()),
                "exchange": pc.cast(batch["exchange"], pa.int64()),
                "price": pc.cast(batch["price"], pa.float64()),
                "sip_timestamp": pc.cast(batch["sip_timestamp"], pa.int64()),
                "size": pc.cast(batch["size"], pa.float64()),
            }  # fmt: skip
            runs = pc.run_end_encode(batch["ticker"])
            begin = 0
            for value, stop in zip(runs.values.to_pylist(), runs.run_ends.to_pylist(), strict=True):
                if value != name:
                    if parts:
                        yield name, _joined(parts)
                    name, parts = value, []
                parts.append({k: v.slice(begin, stop - begin) for k, v in typed.items()})
                begin = stop
        if parts:
            yield name, _joined(parts)
        if unzip.wait():
            raise RuntimeError(f"{source}: pigz exited {unzip.returncode}")


def _joined(parts: list[dict[str, pa.Array]]) -> dict[str, np.ndarray]:
    return {
        k: np.concatenate([p[k].to_numpy(zero_copy_only=False) for p in parts]) for k in COLUMNS
    }


_NO_QUOTES = {"sip_timestamp": np.zeros(0, "int64"), "bid_price": np.zeros(0), "ask_price": np.zeros(0)}  # fmt: skip


class QuoteSide:
    """The quotes of each traded name in turn; both files run through the tickers in the same order."""

    def __init__(self, names: Iterator[tuple[str, dict[str, np.ndarray]]]) -> None:
        self._names, self._held, self._past = names, next(names, None), ""

    def of(self, ticker: str) -> dict[str, np.ndarray]:
        while self._held and self._held[0] < ticker:
            if self._held[0] <= self._past and self._past:
                raise ValueError(f"{self._held[0]}: quote names are not in order")
            self._past, self._held = self._held[0], next(self._names, None)
        return self._held[1] if self._held and self._held[0] == ticker else _NO_QUOTES


def summarise(
    names: Iterator[tuple[str, dict[str, np.ndarray]]], open_ns: int, large: float, block: float,
    quote_names: Iterator[tuple[str, dict[str, np.ndarray]]] | None,
) -> tuple[pl.DataFrame, int, int]:  # fmt: skip
    """(the summary, names, rows of the file)."""
    side = QuoteSide(quote_names) if quote_names is not None else None
    parts: list[pl.DataFrame] = []
    last, rows, count = "", 0, 0
    for ticker, columns in names:
        if ticker <= last:
            raise ValueError(f"{ticker}: names are not in order")
        last, count, rows = ticker, count + 1, rows + len(columns["price"])
        got = name_rows(columns, open_ns, large, block, side.of(ticker) if side else None)
        if len(got["minute"]):
            parts.append(pl.DataFrame(got).insert_column(0, pl.lit(ticker).alias("ticker")))
    if not parts:
        raise ValueError("no trade in the file")
    return pl.concat(parts), count, rows


def _vendor(data_root: Path, key: str) -> dict:
    lines = (data_root / "data/massive/tapes/manifest.jsonl").read_text().splitlines()
    return {r["key"]: r for r in map(json.loads, lines)}[key]


def _quote_names(data_root: Path, day: dt.date):
    source = quotes._source(data_root, day)
    return quotes._names(source) if source.is_file() else None


def extract(data_root: Path, day: dt.date, large: float, block: float, min_free_gib: float) -> None:
    source, out = _source(data_root, day), data_root / OUT
    if md.sha256_file(source) != (sha := _vendor(data_root, _key(day))["sha256"]):
        raise RuntimeError(f"{source} is not the file recorded when it was downloaded")
    prints: list[pa.Table] = []
    quote_names = _quote_names(data_root, day)
    frame, names, rows = summarise(
        quotes._guarded(_trade_names(source, prints), min_free_gib),
        quotes._open_ns(day), large, block, quote_names,
    )  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    auction = pl.from_arrow(pa.concat_tables(prints))
    line = {"day": str(day), "source_sha256": sha, "rows": rows, "names": names,
            "minutes": len(frame), "prints": len(auction), "large_shares": large, "block_dollars": block,
            "quotes": quote_names is not None}  # fmt: skip
    for kind, table in (("t", frame), ("a", auction)):
        path, part = out / f"{kind}_{day}.parquet", out / f"{kind}_{day}.part"
        table.write_parquet(part, compression="zstd", compression_level=9)
        if not pl.read_parquet(part).equals(table, null_equal=True):
            raise RuntimeError(f"{part}: does not read back as written")
        with part.open("rb") as written:
            os.fsync(written.fileno())
        part.replace(path)
        line |= {f"{kind}_sha256": md.sha256_file(path), f"{kind}_bytes": path.stat().st_size}
    line["recorded_at"] = format_iso_ts(dt.datetime.now(dt.UTC))
    with (out / "manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(line) + "\n")
    size = (line["t_bytes"] + line["a_bytes"]) / 2**20
    print(f"extracted {day}: {rows} rows, {names} names, {size:.1f} MiB")


def _blocks(source: Path) -> Iterator[pl.DataFrame]:
    """Whole names at a time, parsed by pandas: not the parser the extract used."""
    with subprocess.Popen(["pigz", "-dc", str(source)], stdout=subprocess.PIPE) as unzip:
        held: list[pd.DataFrame] = []
        for chunk in pd.read_csv(
            unzip.stdout, dtype=str, keep_default_na=False, chunksize=CHUNK_ROWS
        ):
            last = chunk["ticker"].iloc[-1]
            whole = chunk["ticker"] != last
            if whole.any():
                yield pl.from_pandas(pd.concat([*held, chunk[whole]], ignore_index=True))
                held = []
            held.append(chunk[~whole])
        if held:
            yield pl.from_pandas(pd.concat(held, ignore_index=True))
        if unzip.wait():
            raise RuntimeError(f"{source}: pigz exited {unzip.returncode}")


def block_summary(rows: pl.DataFrame, open_ns: int, large: float, block: float) -> pl.DataFrame:
    """The quote-free columns again, by polars expressions over whole names."""

    def has(banned: frozenset[int]) -> pl.Expr:
        return pl.col("codes").list.eval(pl.element().is_in(sorted(banned))).list.any()

    size, price = pl.col("size"), pl.col("price")
    f = (
        rows.with_columns(
            pl.col("size", "price").cast(pl.Float64), pl.col("exchange").cast(pl.Int64),
            pl.col("sip_timestamp").cast(pl.Int64),
            pl.col("conditions").str.split(",").list.eval(pl.element().filter(pl.element() != "").cast(pl.Int64)).alias("codes"),
            pl.when(pl.col("correction") == "").then(pl.lit("0")).otherwise(pl.col("correction")).cast(pl.Int64).alias("correction"),
        )
        .with_columns(((pl.col("sip_timestamp") - open_ns).floordiv(MINUTE_NS) + OPEN_MINUTE).cast(pl.Int16).alias("minute"))
        .filter(pl.col("correction").is_in(STANDING) & ~has(NOT_VOLUME) & pl.col("minute").is_between(0, MINUTES - 1))
        .sort("ticker", "sip_timestamp", maintain_order=True)
        .with_columns(has(NOT_PRICED).not_().alias("priced"), (size * price).alias("value"))
    )  # fmt: skip
    signed = (
        f.filter("priced")
        .with_columns(pl.col("price").diff().over("ticker").sign().alias("step"))
        .with_columns(
            pl.when(pl.col("step") == 0).then(None).otherwise(pl.col("step"))
            .forward_fill().over("ticker").fill_null(0).alias("sign")
        )
        .group_by("ticker", "minute", maintain_order=True)
        .agg(
            size.sum().alias("priced_shares"), pl.col("value").sum().alias("priced_dollars"),
            size.filter(pl.col("sign") > 0).sum().alias("buy_tick"),
            size.filter(pl.col("sign") < 0).sum().alias("sell_tick"),
            price.first().alias("first"), price.last().alias("last"),
            price.max().alias("high"), price.min().alias("low"),
        )
    )  # fmt: skip
    counted = f.group_by("ticker", "minute", maintain_order=True).agg(
        pl.len().cast(pl.Int64).alias("trades"), size.sum().alias("shares"),
        pl.col("value").sum().alias("dollars"),
        size.filter(size < 100).sum().alias("odd_shares"),
        size.filter(pl.col("exchange") == OFF_EXCHANGE).sum().alias("off_shares"),
        size.filter(size >= large).sum().alias("large_shares"),
        size.filter(pl.col("value") >= block).sum().alias("block_shares"),
    )  # fmt: skip
    return counted.join(signed, on=["ticker", "minute"], how="left").sort("ticker", "minute")


def differs(got: pl.DataFrame, want: pl.DataFrame) -> str | None:
    """The first column of `want` that `got` does not hold, or None."""
    if not got.select("ticker", "minute", "trades").equals(
        want.select("ticker", "minute", "trades")
    ):
        return "ticker, minute or trades"
    for field in want.columns[3:]:
        a = got[field].fill_null(float("nan")).to_numpy()
        b = want[field].to_numpy()
        b = np.nan_to_num(b, nan=0.0) if field in SUMS else b
        if field in PRICES:
            if not np.array_equal(a, b, equal_nan=True):
                return field
        elif not np.allclose(a, b, rtol=1e-9, atol=1e-6):
            return field
    return None


def quote_columns(
    trades: dict[str, np.ndarray], quote: dict[str, np.ndarray], open_ns: int
) -> pl.DataFrame:
    """One name's quote columns again, by polars' as-of join."""
    f = pl.DataFrame(trades).with_columns(
        ((pl.col("sip_timestamp") - open_ns).floordiv(MINUTE_NS) + OPEN_MINUTE).cast(pl.Int16).alias("minute")
    )  # fmt: skip
    allowed = [u for u in f["conditions"].unique().to_list() if not codes(u) & NOT_PRICED]
    f = (
        f.filter(pl.col("correction").is_in(STANDING) & pl.col("conditions").is_in(allowed)
                 & pl.col("minute").is_between(0, MINUTES - 1))
        .sort("sip_timestamp", maintain_order=True)
        .with_columns(pl.col("price").diff().sign().alias("step"))
        .with_columns(pl.when(pl.col("step") == 0).then(None).otherwise(pl.col("step")).forward_fill().fill_null(0).alias("tick"))
    )  # fmt: skip
    bid, ask = pl.col("bid_price"), pl.col("ask_price")
    q = (
        pl.DataFrame({k: quote[k] for k in ("sip_timestamp", "bid_price", "ask_price")})
        .sort("sip_timestamp", maintain_order=True)
        .with_columns(
            pl.when((bid > 0) & (ask > bid) & ((ask - bid) / (ask + bid) * 1e4 <= reader.MAX_HALF_SPREAD_BP))
            .then((ask + bid) / 2).alias("mid")
        )
        .select((pl.col("sip_timestamp") + 1).alias("sip_timestamp"), pl.col("mid"))  # strictly before
    )  # fmt: skip
    j = f.join_asof(q, on="sip_timestamp").with_columns(
        pl.when(pl.col("mid").is_null() | (pl.col("price") == pl.col("mid"))).then(pl.col("tick"))
        .otherwise((pl.col("price") - pl.col("mid")).sign()).alias("side"),
        (pl.col("price") * pl.col("size")).alias("value"),
    )  # fmt: skip
    known = pl.col("mid").is_not_null()
    return j.group_by("minute").agg(
        pl.col("size").filter(pl.col("side") > 0).sum().alias("buy_quote"),
        pl.col("size").filter(pl.col("side") < 0).sum().alias("sell_quote"),
        pl.col("value").filter(known).sum().alias("eff_dollars"),
        (pl.col("value") * (pl.col("price") - pl.col("mid")).abs() / pl.col("mid") * 1e4).sum().alias("eff_cost"),
    ).sort("minute")  # fmt: skip


def check_quotes(held: pl.DataFrame, data_root: Path, day: dt.date, min_free_gib: float) -> None:
    side = QuoteSide(_quote_names(data_root, day))
    rows = dict(held.select("ticker", "minute", *QUOTED).partition_by("ticker", as_dict=True))
    for ticker, trades in quotes._guarded(_trade_names(_source(data_root, day), []), min_free_gib):
        quote, got = side.of(ticker), rows.get((ticker,))
        want = quote_columns(trades, quote, quotes._open_ns(day))
        if got is None:
            if len(want):
                raise ValueError(f"{ticker}: not in the summary")
            continue
        both = got.select("minute").join(want, on="minute", how="left").fill_null(0.0)
        for field in QUOTED:
            if not np.allclose(got[field], both[field], rtol=1e-9, atol=1e-6):
                raise ValueError(f"{ticker}: {field} differs from its second computation")


def files(data_root: Path, day: str) -> dict[str, Path]:
    return {kind: data_root / OUT / f"{kind}_{day}.parquet" for kind in ("t", "a")}


def unchecked(data_root: Path, key: str, source_sha256: str, checks: dict[str, dict]) -> str | None:
    """Why the summary of a full trade day does not stand for it yet, or None."""
    passed = checks.get(f"{key}#summary")
    if passed is None or passed["source_sha256"] != source_sha256:
        return "no passed check of its summary"
    want = {"t": passed["extract_sha256"], "a": passed["prints_sha256"]}
    for kind, path in files(data_root, key.rsplit("/", 1)[1].split(".")[0]).items():
        if not path.is_file() or md.sha256_file(path) != want[kind]:
            return "the summary is not the one checked"
    return None


def check(data_root: Path, day: dt.date, min_free_gib: float) -> None:
    out = data_root / OUT
    record = quotes.records(out)[str(day)]
    paths = files(data_root, str(day))
    if any(md.sha256_file(p) != record[f"{k}_sha256"] for k, p in paths.items()):
        raise SystemExit(f"{day}: a summary file is not the recorded one")
    held, prints = pl.read_parquet(paths["t"]), pl.read_parquet(paths["a"])
    rows, names, at, seen = 0, 0, 0, 0
    pattern = rf"(?:^|,)(?:{'|'.join(map(str, sorted(AUCTION)))})(?:,|$)"
    for block in quotes._guarded(_blocks(_source(data_root, day)), min_free_gib):
        rows, names = rows + len(block), names + block["ticker"].n_unique()
        want = block_summary(
            block, quotes._open_ns(day), record["large_shares"], record["block_dollars"]
        )
        field = differs(held.slice(at, len(want)), want)
        if field:
            raise SystemExit(f"{day}: {field} differs from its second computation")
        at += len(want)
        auction = block.filter(pl.col("conditions").str.contains(pattern))
        if not prints.slice(seen, len(auction)).equals(auction):
            raise SystemExit(f"{day}: the auction prints are not those of the full file")
        seen += len(auction)
    if (rows, names, at, seen) != (record["rows"], record["names"], len(held), len(prints)):
        raise SystemExit(f"{day}: the summary and the full file do not cover the same rows")
    if record["quotes"]:
        check_quotes(held, data_root, day, min_free_gib)
    line = quotes.check_record(
        f"{_key(day)}#summary", record["source_sha256"], record["t_sha256"], rows, names
    )
    with (data_root / "data/massive" / quotes.CHECKS).open("a") as checks:
        checks.write(json.dumps(line | {"prints_sha256": record["a_sha256"]}) + "\n")
    print(f"checked {day}: {rows} rows, all {names} names equal, {seen} auction prints")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=("extract", "check"))
    parser.add_argument("--data-root", type=Path, required=True, help="the checkout holding data/")
    parser.add_argument("--day", type=dt.date.fromisoformat, required=True)
    parser.add_argument("--large-shares", type=float, default=10_000)
    parser.add_argument("--block-dollars", type=float, default=200_000)
    parser.add_argument("--min-free-gib", type=float, default=12.0)
    args = parser.parse_args(argv)
    if args.mode == "extract":
        extract(args.data_root, args.day, args.large_shares, args.block_dollars, args.min_free_gib)
    else:
        check(args.data_root, args.day, args.min_free_gib)
    return 0


if __name__ == "__main__":
    sys.exit(main())
