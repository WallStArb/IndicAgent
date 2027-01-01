"""Keep every name's quoted half-spread by minute from a full quote day, so the day file can go.

The owner allowed the full-day tick files to be deleted once a checked extract is kept (2026-12-31, todo
830). The statistic is the one of ``scripts/research/quote_half_spread.py`` (ledger 2026-12-19a
declaration 3): half-spread over mid in bp, valid when bid > 0, ask > bid and at most 2,000 bp,
weighted by the time it stood between 09:30 and 16:00 New York. Each ``q_<day>.npz`` holds, for
every ticker of the day:

- ``tick``, ``NUM``, ``DEN``: spread x seconds and valid seconds by 5-minute slot, the arrays
  ``window_spread_table.py`` reads, equal to the last bit to what the sampled reader writes;
- ``NUM_1M``, ``DEN_1M``: the same by minute;
- ``MID_1M``, ``BID_SIZE_1M``, ``ASK_SIZE_1M``: mid and quoted sizes x seconds over the same valid quotes, sizes as
  the vendor gives them;
- ``LOCKED_1M``, ``CROSSED_1M``, ``WIDE_1M`` (over the limit), ``ONE_SIDED_1M``: seconds an invalid quote stood.

Gone with the day file: single quotes, and every quote outside 09:30 to 16:00.

A day whose tickers are not contiguous fails: the reader takes each quote to stand until the next
row of its name.

    massive_quote_spread_extract extract --data-root <checkout> --day 2026-04-15
    massive_quote_spread_extract check --data-root <checkout> --day 2026-04-15   # every name again, from the full file
    massive_quote_spread_extract verify --data-root <checkout>                   # every file's sha256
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
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv

from scripts.infrastructure.massive import massive_download as md
from scripts.research import quote_half_spread as reader
from src.core.service_utils import format_iso_ts
from src.intelligence.research.member_store import mem_available_bytes

OUT = "data/massive/tape_extracts/quote_spread"
CHECKS = "tape_extracts/checks.jsonl"  # under data/massive; read by massive_tape_retire
SECOND = 10**9
DAY_SECONDS = reader.SLOTS * reader.SLOT_NS // SECOND
MAX_NAMES = 20_000
MINUTES = DAY_SECONDS // 60
BLOCK_ROWS = 50_000  # rows x minutes held at once for a name out of time order
PRICES = ("bid_price", "ask_price", "bid_size", "ask_size")
COLUMNS = ("sip_timestamp", *PRICES)
INVALID = ("LOCKED_1M", "CROSSED_1M", "WIDE_1M", "ONE_SIDED_1M")
MINUTE_FIELDS = ("NUM_1M", "DEN_1M", "MID_1M", "BID_SIZE_1M", "ASK_SIZE_1M", *INVALID)


class Grid:
    """Sums by [name, slot] of values x seconds held, added in row order."""

    def __init__(self, slot_seconds: int, fields: tuple[str, ...]) -> None:
        self._ns, self._slots = slot_seconds * SECOND, DAY_SECONDS // slot_seconds
        self.sums = {f: np.zeros(MAX_NAMES * self._slots) for f in fields}

    def add(self, name, start, end, values: dict[str, np.ndarray | None]) -> None:
        """`start` and `end` are ns after the open, inside the day; None counts the seconds."""
        first = start // self._ns
        count = (end - 1) // self._ns - first + 1
        rep = np.repeat(np.arange(len(start)), count)
        slot = first[rep] + np.arange(len(rep)) - np.repeat(np.cumsum(count) - count, count)
        held = np.minimum(end[rep], (slot + 1) * self._ns) - np.maximum(start[rep], slot * self._ns)
        held = held / 1e9
        at = name[rep] * self._slots + slot
        for field, value in values.items():
            np.add.at(self.sums[field], at, held if value is None else held * value[rep])

    def arrays(self, names: int) -> dict[str, np.ndarray]:
        return {f: v.reshape(MAX_NAMES, self._slots)[:names] for f, v in self.sums.items()}


class DaySpread:
    """Every name's sums over one day file, fed in file order."""

    def __init__(self, open_ns: int) -> None:
        self._open, self._close = open_ns, open_ns + reader.SLOTS * reader.SLOT_NS
        self._last: pd.DataFrame | None = None
        self._index: dict[str, int] = {}
        self.five = Grid(300, ("NUM", "DEN"))
        self.minute = Grid(60, MINUTE_FIELDS)

    def _codes(self, ticker: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(each row's name index, whether it is its name's last row here)."""
        starts = np.nonzero(np.r_[True, ticker[1:] != ticker[:-1]])[0]
        codes = []
        for i, name in enumerate(ticker[starts]):
            known = self._index.get(name)
            if known is None:
                known = self._index[name] = len(self._index)
            elif i or known != len(self._index) - 1:
                raise ValueError(f"{name}: its rows are not together in the file")
            codes.append(known)
        if len(self._index) > MAX_NAMES:
            raise ValueError(f"more than {MAX_NAMES} names")
        last = np.zeros(len(ticker), dtype=bool)
        last[np.r_[starts[1:], len(ticker)] - 1] = True
        return np.repeat(np.array(codes), np.diff(np.r_[starts, len(ticker)])), last

    def add(self, rows: pd.DataFrame, final: bool = False) -> None:
        if self._last is not None:
            rows = pd.concat([self._last, rows], ignore_index=True)
        name, last = self._codes(rows["ticker"].to_numpy(dtype=object))
        at = rows["sip_timestamp"].to_numpy()
        bid, ask = rows["bid_price"].to_numpy(), rows["ask_price"].to_numpy()
        end = np.where(last, self._close, np.r_[at[1:], 0])
        # the file's last row so far stands until the next one is read
        keep = slice(None) if final else slice(0, -1)
        self._last = None if final else rows.iloc[-1:]
        valid = (bid > 0) & (ask > bid)
        mid2 = ask + bid
        half = np.where(valid, (ask - bid) / np.where(mid2 > 0, mid2, 1.0) * 1e4, 0.0)
        valid &= half <= reader.MAX_HALF_SPREAD_BP
        start = np.clip(at, self._open, self._close) - self._open
        end = np.clip(end, self._open, self._close) - self._open
        stood = (end > start)[keep]
        bad = np.nonzero(stood & ~valid[keep])[0]
        if len(bad):
            b, a = bid[bad], ask[bad]
            two = (b > 0) & (a > 0)
            why = (two & (a == b), two & (a < b), two & (a > b), ~two)
            self.minute.add(name[bad], start[bad], end[bad],
                            {f: w * 1.0 for f, w in zip(INVALID, why, strict=True)})  # fmt: skip
        use = np.nonzero(stood & valid[keep])[0]
        sizes = [rows[c].to_numpy(dtype="float64")[use] for c in ("bid_size", "ask_size")]
        if not all(np.isfinite(s).all() for s in sizes):
            raise ValueError("a valid quote has no size")
        name, start, end, half = name[use], start[use], end[use], half[use]
        self.five.add(name, start, end, {"NUM": half, "DEN": None})
        self.minute.add(
            name, start, end,
            {"NUM_1M": half, "DEN_1M": None, "MID_1M": mid2[use] / 2,
             "BID_SIZE_1M": sizes[0], "ASK_SIZE_1M": sizes[1]},
        )  # fmt: skip

    def finish(self) -> dict[str, np.ndarray]:
        if self._last is None:
            raise ValueError("an empty day file")
        held, self._last = self._last, None
        self.add(held, final=True)
        names = len(self._index)
        return {"tick": np.array(list(self._index)), **self.five.arrays(names),
                **self.minute.arrays(names)}  # fmt: skip


def _chunks(source: Path) -> Iterator[pd.DataFrame]:
    """The day file's rows, parsed as the sampled reader parses them. Fails on a truncated gzip."""
    with subprocess.Popen(["pigz", "-dc", str(source)], stdout=subprocess.PIPE) as unzip:
        yield from pd.read_csv(
            unzip.stdout,
            usecols=["ticker", *COLUMNS],
            dtype={"ticker": "str", **dict.fromkeys(PRICES, "float64"), "sip_timestamp": "int64"},
            keep_default_na=False,
            na_values=dict.fromkeys(PRICES, [""]),
            chunksize=reader.CHUNK_ROWS,
        )
        if unzip.wait():
            raise RuntimeError(f"{source}: pigz exited {unzip.returncode}")


def _guarded[T](parts: Iterator[T], min_free_gib: float) -> Iterator[T]:
    for part in parts:
        if mem_available_bytes() < min_free_gib * 2**30:
            raise SystemExit(f"under {min_free_gib} GiB of memory free: stopped")
        yield part


def _open_ns(day: dt.date) -> int:
    opened = dt.datetime.combine(day, dt.time(9, 30), reader.NEW_YORK)
    return int(opened.timestamp()) * SECOND


def _source(data_root: Path, day: dt.date) -> Path:
    return data_root / reader.QUOTES / f"{day:%Y/%m}" / f"{day}.csv.gz"


def _key(day: dt.date) -> str:
    return f"us_stocks_sip/quotes_v1/{day:%Y/%m}/{day}.csv.gz"


def records(out: Path) -> dict[str, dict]:
    """{day: its newest manifest line}."""
    manifest = out / "manifest.jsonl"
    lines = manifest.read_text().splitlines() if manifest.exists() else []
    return {r["day"]: r for r in map(json.loads, lines)}


def extract(data_root: Path, day: dt.date, min_free_gib: float) -> None:
    source, out = _source(data_root, day), data_root / OUT
    vendor = {
        r["key"]: r
        for r in map(
            json.loads, (data_root / "data/massive/tapes/manifest.jsonl").read_text().splitlines()
        )
    }[_key(day)]
    source_sha256 = md.sha256_file(source)
    if source_sha256 != vendor["sha256"]:
        raise RuntimeError(f"{source} is not the file recorded when it was downloaded")
    sums, rows = DaySpread(_open_ns(day)), 0
    for chunk in _guarded(_chunks(source), min_free_gib):
        rows += len(chunk)
        sums.add(chunk)
    arrays = sums.finish()
    out.mkdir(parents=True, exist_ok=True)
    path, part = out / f"q_{day}.npz", out / f"q_{day}.part.npz"
    np.savez_compressed(part, rows=rows, **arrays)
    with np.load(part, allow_pickle=False) as again:
        if any(not np.array_equal(again[k], v) for k, v in arrays.items()):
            raise RuntimeError(f"{part}: does not read back as written")
    with part.open("rb") as written:
        os.fsync(written.fileno())
    part.replace(path)
    line = {
        "day": str(day), "source_sha256": source_sha256, "source_bytes": source.stat().st_size,
        "rows": rows, "names": len(arrays["tick"]), "bytes": path.stat().st_size,
        "sha256": md.sha256_file(path), "recorded_at": format_iso_ts(dt.datetime.now(dt.UTC)),
    }  # fmt: skip
    with (out / "manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(line) + "\n")
    print(f"extracted {day}: {rows} rows, {line['names']} names, {line['bytes'] / 2**20:.0f} MiB")


def check_record(key: str, source_sha256: str, extract_sha256: str, rows: int, names: int) -> dict:
    return {
        "key": key, "source_sha256": source_sha256, "extract_sha256": extract_sha256, "rows": rows,
        "names": names,
        "checked_at": format_iso_ts(dt.datetime.now(dt.UTC)),
    }  # fmt: skip


def minute_sums(
    at: np.ndarray, bid, ask, bid_size, ask_size, open_ns: int
) -> dict[str, np.ndarray]:
    """One name's minute arrays by another route than the extract's: each field's running total at
    every minute edge, then differences. Rows out of time order are summed minute by minute."""
    edges = np.arange(MINUTES + 1) * 60.0
    close_ns = open_ns + DAY_SECONDS * SECOND
    start = (np.clip(at, open_ns, close_ns) - open_ns) / 1e9
    end = (np.clip(np.append(at[1:], close_ns), open_ns, close_ns) - open_ns) / 1e9
    two = (bid > 0) & (ask > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        half = (ask - bid) / (ask + bid) * 1e4
    ok = two & (ask > bid) & (half <= reader.MAX_HALF_SPREAD_BP)
    values = {
        "NUM_1M": np.where(ok, half, 0.0),
        "DEN_1M": ok * 1.0,
        "MID_1M": np.where(ok, (ask + bid) / 2, 0.0),
        "BID_SIZE_1M": np.where(ok, bid_size, 0.0),
        "ASK_SIZE_1M": np.where(ok, ask_size, 0.0),
        "LOCKED_1M": (two & (ask == bid)) * 1.0,
        "CROSSED_1M": (two & (ask < bid)) * 1.0,
        "WIDE_1M": (two & (ask > bid) & ~ok) * 1.0,
        "ONE_SIDED_1M": ~two * 1.0,
    }
    # a quote that stood for no time counts for nothing, whatever its fields hold
    values = {f: np.where(end > start, v, 0.0) for f, v in values.items()}
    if (np.diff(at) < 0).any():
        out = {f: np.zeros(MINUTES) for f in values}
        for i in range(0, len(at), BLOCK_ROWS):
            part = slice(i, i + BLOCK_ROWS)
            lo = np.maximum(start[part, None], edges[None, :-1])
            held = np.clip(np.minimum(end[part, None], edges[None, 1:]) - lo, 0.0, None)
            for f, v in values.items():
                out[f] += v[part] @ held
        return out
    row = np.searchsorted(start, edges, side="right") - 1  # the quote standing at each edge
    into = np.where(row >= 0, edges - start[row], 0.0)
    out = {}
    for field, value in values.items():
        before = np.concatenate([[0.0], np.cumsum(value * (end - start))])
        total = np.where(row >= 0, before[row] + value[row] * into, 0.0)
        out[field] = np.diff(total)
    return out


def _names(source: Path) -> Iterator[tuple[str, dict[str, np.ndarray]]]:
    """(ticker, its columns) of the day file, by pyarrow: not the parser the extract used."""
    with subprocess.Popen(["pigz", "-dc", str(source)], stdout=subprocess.PIPE) as unzip:
        batches = pacsv.open_csv(
            unzip.stdout,
            read_options=pacsv.ReadOptions(block_size=1 << 26),
            convert_options=pacsv.ConvertOptions(
                include_columns=["ticker", *COLUMNS],
                column_types={"ticker": pa.string(), "sip_timestamp": pa.int64(),
                              **dict.fromkeys(PRICES, pa.float64())},
                null_values=[""],
                strings_can_be_null=False,
            ),
        )  # fmt: skip
        name, parts = None, []
        for batch in batches:
            runs = pc.run_end_encode(batch["ticker"])
            begin = 0
            for value, stop in zip(runs.values.to_pylist(), runs.run_ends.to_pylist(), strict=True):
                if value != name:
                    if parts:
                        yield name, _joined(parts)
                    name, parts = value, []
                parts.append(batch.slice(begin, stop - begin))
                begin = stop
        if parts:
            yield name, _joined(parts)
        if unzip.wait():
            raise RuntimeError(f"{source}: pigz exited {unzip.returncode}")


def _joined(parts: list[pa.RecordBatch]) -> dict[str, np.ndarray]:
    table = pa.Table.from_batches(parts)
    return {c: table[c].to_numpy() for c in COLUMNS}


def compare(extract: dict[str, np.ndarray], names, open_ns: int) -> tuple[int, int]:
    """(names, rows) of the day, every name's every array recomputed and compared; raises on any
    difference. NUM and DEN are compared with the sampled reader itself, to the last bit."""
    index = {name: i for i, name in enumerate(extract["tick"].tolist())}
    seen: set[str] = set()
    rows = 0
    for name, c in names:
        if name in seen or name not in index:
            raise ValueError(f"{name}: twice in the day file, or not in the extract")
        seen.add(name)
        rows += len(c["sip_timestamp"])
        at = index[name]
        one = reader.SlotSums([name], open_ns)
        one.add(
            np.full(len(c["sip_timestamp"]), name),
            c["sip_timestamp"],
            c["bid_price"],
            c["ask_price"],
        )
        one.finish()
        for field, want in (("NUM", one.weighted[0]), ("DEN", one.seconds[0])):
            if not np.array_equal(extract[field][at], want):
                raise ValueError(f"{name}: {field} differs from the sampled reader")
        minutes = minute_sums(*(c[k] for k in COLUMNS), open_ns)
        if set(minutes) != set(MINUTE_FIELDS):
            raise ValueError("the check does not cover every minute array")
        for field, want in minutes.items():
            # a running total carries its own rounding, in proportion to the day's total; a time in
            # float seconds is good to about 4e-12 s, which counts when a large size stood for microseconds
            atol = 1e-9 * max(1.0, float(np.abs(want).sum()))
            if field in ("BID_SIZE_1M", "ASK_SIZE_1M"):
                sizes = c["bid_size" if field == "BID_SIZE_1M" else "ask_size"]
                atol += 1e-10 * float(np.nanmax(np.abs(sizes), initial=0.0))
            if not np.allclose(extract[field][at], want, rtol=1e-9, atol=atol):
                raise ValueError(f"{name}: {field} differs from its second computation")
    if not seen or seen != set(index):
        raise ValueError(f"{len(seen)} names in the day file, {len(index)} in the extract")
    return len(seen), rows


def check(data_root: Path, day: dt.date, min_free_gib: float) -> None:
    """Recompute every name from the full file and compare; then record that it passed."""
    path, record = data_root / OUT / f"q_{day}.npz", records(data_root / OUT)[str(day)]
    if md.sha256_file(path) != record["sha256"]:
        raise SystemExit(f"{path} is not the recorded extract")
    with np.load(path, allow_pickle=False) as held:
        extract = {k: held[k] for k in held.files}
    names, rows = compare(
        extract, _guarded(_names(_source(data_root, day)), min_free_gib), _open_ns(day)
    )
    if rows != int(extract["rows"]):
        raise SystemExit(f"{day}: {rows} rows in the file, {int(extract['rows'])} in the extract")
    line = check_record(_key(day), record["source_sha256"], record["sha256"], rows, names)
    with (data_root / "data/massive" / CHECKS).open("a") as checks:
        checks.write(json.dumps(line) + "\n")
    print(f"checked {day}: {rows} rows, all {names} names equal")


def verify(data_root: Path) -> int:
    out = data_root / OUT
    bad = [
        day for day, r in records(out).items()
        if not (out / f"q_{day}.npz").is_file() or md.sha256_file(out / f"q_{day}.npz") != r["sha256"]
    ]  # fmt: skip
    print(f"{len(records(out))} recorded, damaged or missing: {bad or 'none'}")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=("extract", "check", "verify"))
    parser.add_argument("--data-root", type=Path, required=True, help="the checkout holding data/")
    parser.add_argument("--day", type=dt.date.fromisoformat)
    parser.add_argument("--min-free-gib", type=float, default=12.0)
    args = parser.parse_args(argv)
    if args.mode == "verify":
        return verify(args.data_root)
    if args.day is None:
        parser.error(f"{args.mode} needs --day")
    if args.mode == "extract":
        extract(args.data_root, args.day, args.min_free_gib)
    else:
        check(args.data_root, args.day, args.min_free_gib)
    return 0


if __name__ == "__main__":
    sys.exit(main())
