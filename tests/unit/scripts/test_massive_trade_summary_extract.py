"""The trade summary: each column by hand on a few trades, and a check that refuses any change."""

import datetime as dt
import gzip
import json

import numpy as np
import polars as pl
import pytest

from scripts.infrastructure.massive import massive_quote_spread_extract as quotes
from scripts.infrastructure.massive import massive_trade_summary_extract as x

DAY = dt.date(2026, 4, 15)
OPEN = quotes._open_ns(DAY)
S = quotes.SECOND
HEAD = (
    "ticker,conditions,correction,exchange,id,participant_timestamp,price,sequence_number,"
    "sip_timestamp,size,tape,trf_id,trf_timestamp"
)
QUOTE_HEAD = "ticker,sip_timestamp,bid_price,ask_price,bid_size,ask_size"


def _trade(ticker, at, price, size, conditions="", correction="0", exchange=12):
    return f'{ticker},"{conditions}",{correction},{exchange},7,1,{price},9,{OPEN + at},{size},1,0,0'


def _put(root, module, lines):
    source = module._source(root, DAY)
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
    record = {"key": module._key(DAY), "sha256": x.md.sha256_file(source)}
    with (root / "data/massive/tapes/manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(record) + "\n")


TRADES = [
    _trade("A", -1, 10.0, 100, "12"),  # the minute before the open
    _trade("A", 0, 10.0, 50, "37"),
    _trade("A", 1 * S, 10.1, 10_000, "8", exchange=4),
    _trade("A", 2 * S, 10.1, 30_000, "14,41"),
    _trade("A", 3 * S, 9.0, 400, "2"),  # averaged: shares only
    _trade("A", 4 * S, 10.0, 200),
    _trade("A", 5 * S, 10.0, 999, correction="8"),  # cancelled
    _trade("A", 6 * S, 10.0, 777, "16"),  # official open: no volume
    _trade("NA", 60 * S, 5.0, 0.5, "37"),
]
QUOTES = [f"A,{OPEN + 2 * S},10.0,10.2,1,1", f"A,{OPEN + 3 * S},9.9,10.3,1,1"]


@pytest.fixture
def root(tmp_path):
    _put(tmp_path, x, [HEAD, *TRADES])
    _put(tmp_path, quotes, [QUOTE_HEAD, *QUOTES])
    return tmp_path


def _extract(root):
    x.extract(root, DAY, 10_000, 200_000, 0.0)
    return pl.read_parquet(x.files(root, str(DAY))["t"])


def test_each_column_by_hand(root):
    frame = _extract(root)
    assert frame.select("ticker", "minute").rows() == [("A", 329), ("A", 330), ("NA", 331)]
    row = frame.row(1, named=True)
    assert row["trades"] == 5 and row["shares"] == 40_650
    assert row["dollars"] == pytest.approx(500 + 101_000 + 303_000 + 3_600 + 2_000)
    assert (row["odd_shares"], row["off_shares"]) == (50, 10_000)
    assert (row["large_shares"], row["block_shares"]) == (40_000, 30_000)
    assert row["priced_shares"] == 40_250
    assert (row["first"], row["last"], row["high"], row["low"]) == (10.0, 10.0, 10.1, 10.0)
    assert (row["buy_tick"], row["sell_tick"]) == (40_000, 200)
    # no quote before 10.1 at 2 s: the one stamped 2 s is not earlier, so the tick rule signs it
    assert (row["buy_quote"], row["sell_quote"]) == (40_000, 200)
    assert row["eff_dollars"] == pytest.approx(2_000)
    assert row["eff_cost"] == pytest.approx(2_000 * 0.1 / 10.1 * 1e4)


def test_the_auction_prints_are_kept_row_for_row(root):
    _extract(root)
    prints = pl.read_parquet(x.files(root, str(DAY))["a"])
    assert prints["conditions"].to_list() == ["8", "16"]
    assert ",".join(prints.columns) == HEAD


def test_a_day_without_quotes_has_no_quote_columns(tmp_path):
    _put(tmp_path, x, [HEAD, *TRADES])
    assert np.isnan(_extract(tmp_path)["buy_quote"].to_numpy()).all()
    x.check(tmp_path, DAY, 0.0)


@pytest.mark.parametrize("seed", range(4))
def test_both_routes_agree_on_random_trades_across_chunks(tmp_path, monkeypatch, seed):
    rng = np.random.default_rng(seed)
    monkeypatch.setattr(x, "CHUNK_ROWS", 37)
    lines, held = [], []
    for name in ("A", "B", "NA", "Z"):
        for at in rng.integers(-19_000 * S, 38_000 * S, 200):  # not in time order
            price = round(float(rng.uniform(9.9, 10.1)), 2)
            size = float(rng.choice([0.25, 50, 100, 12_000, 30_000]))
            condition = str(rng.choice(["", "37", "14,41", "2", "8", "16", "32", "12", "17"]))
            correction = str(rng.choice(["0", "0", "0", "1", "8", "12"]))
            lines.append(_trade(name, at, price, size, condition, correction, rng.choice([4, 12])))
        for at in np.sort(rng.integers(-19_000 * S, 38_000 * S, 90)):
            bid = round(float(rng.uniform(0, 10)), 2)
            held.append(f"{name},{OPEN + at},{bid},{round(bid + rng.uniform(-0.1, 0.4), 2)},1,1")
    _put(tmp_path, x, [HEAD, *lines])
    _put(tmp_path, quotes, [QUOTE_HEAD, *held])
    _extract(tmp_path)
    x.check(tmp_path, DAY, 0.0)


@pytest.mark.parametrize("field", ["trades", *x.SUMS, *x.QUOTED, *x.PRICES, "prints", "name"])
def test_any_change_fails_the_check(root, field):
    frame = _extract(root)
    paths = x.files(root, str(DAY))
    if field == "prints":
        pl.read_parquet(paths["a"]).head(1).write_parquet(paths["a"])
    elif field == "name":
        frame.head(2).write_parquet(paths["t"])
    else:
        add = pl.when(pl.col("minute") == 330).then(1).otherwise(0)
        frame.with_columns((pl.col(field) + add).cast(frame[field].dtype)).write_parquet(paths["t"])
    line = quotes.records(root / x.OUT)[str(DAY)]
    line |= {f"{k}_sha256": x.md.sha256_file(p) for k, p in paths.items()}
    (root / x.OUT / "manifest.jsonl").write_text(json.dumps(line) + "\n")
    with pytest.raises((SystemExit, ValueError)):
        x.check(root, DAY, 0.0)
    assert not (root / "data/massive" / quotes.CHECKS).exists()
