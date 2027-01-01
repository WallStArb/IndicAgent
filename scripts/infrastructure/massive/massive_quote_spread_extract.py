"""Keep every name's quoted half-spread by minute from a full quote day, so the day file can go.

The owner allowed the full-day tick files to be deleted once a checked extract is kept (2026-12-31, todo
830). The statistic is the one of ``scripts/research/quote_half_spread.py`` (ledger 2026-12-19a
declaration 3): half-spread over mid in bp, valid when bid > 0, ask > bid and at most 2,000 bp,
weighted by the time it stood between 09:30 and 16:00 New York. Each ``q_<day>.npz`` holds, for
every ticker of the day:

- ``tick``, ``NUM``, ``DEN``: spread x seconds and valid seconds by 5-minute slot, the arrays
  ``window_spread_table.py`` reads, equal to the last bit to what the sampled reader writes;
- ``NUM_1M``, ``DEN_1M``: the same by minute;
- ``BID_SIZE_1M``, ``ASK_SIZE_1M``: quoted size x seconds over the same valid quotes, as the vendor gives it.

A day whose tickers are not contiguous fails: the reader takes each quote to stand until the next
row of its name.

    massive_quote_spread_extract extract --data-root <checkout> --day 2026-04-15
    massive_quote_spread_extract check --data-root <checkout> --day 2026-04-15   # against the sampled reader, from the full file
    massive_quote_spread_extract verify --data-root <checkout>                   # every file's sha256
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.infrastructure.massive import massive_download as md
from scripts.research import quote_half_spread as reader
from src.core.service_utils import format_iso_ts
from src.intelligence.research.member_store import mem_available_bytes

OUT = "data/massive/tape_extracts/quote_spread"
CHECKS = "tape_extracts/checks.jsonl"  # under data/massive; read by massive_tape_retire
SECOND = 10**9
DAY_SECONDS = reader.SLOTS * reader.SLOT_NS // SECOND
MAX_NAMES = 20_000
SIZES = ("BID_SIZE_1M", "ASK_SIZE_1M")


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
        self.minute = Grid(60, ("NUM_1M", "DEN_1M", *SIZES))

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
        use = np.nonzero(((end > start) & valid)[keep])[0]
        sizes = [rows[c].to_numpy(dtype="float64")[use] for c in ("bid_size", "ask_size")]
        if not all(np.isfinite(s).all() for s in sizes):
            raise ValueError("a valid quote has no size")
        name, start, end, half = name[use], start[use], end[use], half[use]
        self.five.add(name, start, end, {"NUM": half, "DEN": None})
        self.minute.add(
            name, start, end,
            {"NUM_1M": half, "DEN_1M": None, **dict(zip(SIZES, sizes, strict=True))},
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
    prices = ("ask_price", "bid_price", "ask_size", "bid_size")
    with subprocess.Popen(["pigz", "-dc", str(source)], stdout=subprocess.PIPE) as unzip:
        yield from pd.read_csv(
            unzip.stdout,
            usecols=["ticker", *prices, "sip_timestamp"],
            dtype={"ticker": "str", **dict.fromkeys(prices, "float64"), "sip_timestamp": "int64"},
            keep_default_na=False,
            na_values=dict.fromkeys(prices, [""]),
            chunksize=reader.CHUNK_ROWS,
        )
        if unzip.wait():
            raise RuntimeError(f"{source}: pigz exited {unzip.returncode}")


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
    for chunk in _chunks(source):
        if mem_available_bytes() < min_free_gib * 2**30:
            raise SystemExit(f"under {min_free_gib} GiB of memory free: stopped")
        rows += len(chunk)
        sums.add(chunk)
    arrays = sums.finish()
    out.mkdir(parents=True, exist_ok=True)
    path, part = out / f"q_{day}.npz", out / f"q_{day}.part.npz"
    np.savez_compressed(part, rows=rows, **arrays)
    with np.load(part, allow_pickle=False) as again:
        if any(not np.array_equal(again[k], v) for k, v in arrays.items()):
            raise RuntimeError(f"{part}: does not read back as written")
    part.replace(path)
    line = {
        "day": str(day), "source_sha256": source_sha256, "source_bytes": source.stat().st_size,
        "rows": rows, "names": len(arrays["tick"]), "bytes": path.stat().st_size,
        "sha256": md.sha256_file(path), "recorded_at": format_iso_ts(dt.datetime.now(dt.UTC)),
    }  # fmt: skip
    with (out / "manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(line) + "\n")
    print(f"extracted {day}: {rows} rows, {line['names']} names, {line['bytes'] / 2**20:.0f} MiB")


def check_record(key: str, source_sha256: str, extract_sha256: str, rows: int) -> dict:
    return {
        "key": key, "source_sha256": source_sha256, "extract_sha256": extract_sha256, "rows": rows,
        "checked_at": format_iso_ts(dt.datetime.now(dt.UTC)),
    }  # fmt: skip


def check(data_root: Path, day: dt.date, sample: Path, keep: Path | None) -> None:
    """The sampled reader over the full file must give the same bits as the extract. ``keep`` takes
    the reader's own output, in the form window_spread_table.py reads."""
    key = "spring" if day < dt.date(2026, 9, 1) else "nov"
    names = json.loads(sample.read_text())[key]["read"]
    sums = reader.SlotSums(names, _open_ns(day))
    rows = 0
    for chunk in _chunks(_source(data_root, day)):
        rows += len(chunk)
        sums.add(
            chunk.ticker.to_numpy(dtype=str), chunk.sip_timestamp.to_numpy(),
            chunk.bid_price.to_numpy(), chunk.ask_price.to_numpy(),
        )  # fmt: skip
    sums.finish()
    with np.load(data_root / OUT / f"q_{day}.npz", allow_pickle=False) as held:
        index = {name: i for i, name in enumerate(held["tick"].tolist())}
        five = {"NUM": held["NUM"], "DEN": held["DEN"]}
        minute = {"NUM": held["NUM_1M"], "DEN": held["DEN_1M"]}
        held_rows = int(held["rows"])
    if rows != held_rows:
        raise SystemExit(f"{day}: {rows} rows in the file, {held_rows} in the extract")
    present = [i for i, name in enumerate(names) if name in index]
    absent = [i for i, name in enumerate(names) if name not in index]
    at = [index[names[i]] for i in present]
    for field, want in (("NUM", sums.weighted), ("DEN", sums.seconds)):
        if not np.array_equal(five[field][at], want[present]) or want[absent].any():
            raise SystemExit(f"{day}: {field} differs from the sampled reader")
        by_minute = minute[field].reshape(len(index), reader.SLOTS, 5).sum(axis=2)
        if not np.allclose(by_minute, five[field], rtol=1e-9, atol=1e-6):
            raise SystemExit(f"{day}: {field} by minute does not add up to its 5-minute slots")
    path, record = data_root / OUT / f"q_{day}.npz", records(data_root / OUT)[str(day)]
    if md.sha256_file(path) != record["sha256"]:
        raise SystemExit(f"{path} is not the recorded extract")
    if keep:
        keep.mkdir(parents=True, exist_ok=True)
        np.savez(
            keep / f"q_{day}.npz",
            tick=np.array(names), NUM=sums.weighted, DEN=sums.seconds, rows=rows,
        )  # fmt: skip
    with (data_root / "data/massive" / CHECKS).open("a") as checks:
        line = check_record(_key(day), record["source_sha256"], record["sha256"], rows)
        checks.write(json.dumps(line) + "\n")
    print(f"checked {day}: {rows} rows, {len(present)} names equal to the last bit")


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
    parser.add_argument("--sample", type=Path, help="qsample.json of the sampled reader")
    parser.add_argument("--keep", type=Path, help="with check: where the reader's output is kept")
    parser.add_argument("--min-free-gib", type=float, default=12.0)
    args = parser.parse_args(argv)
    if args.mode == "verify":
        return verify(args.data_root)
    if args.day is None:
        parser.error(f"{args.mode} needs --day")
    if args.mode == "extract":
        extract(args.data_root, args.day, args.min_free_gib)
    else:
        sample = args.sample or args.data_root / "data/quote_spread_20261231/qsample.json"
        check(args.data_root, args.day, sample, args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
