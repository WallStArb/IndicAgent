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


def _trade(ticker, at, price, size, conditions="", correction="0", exchange=12, delay=0):
    sent = OPEN + at - delay
    return f'{ticker},"{conditions}",{correction},{exchange},7,{sent},{price},9,{OPEN + at},{size},1,0,0'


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
    _trade("A", 7 * S, 55.0, 300, exchange=4, delay=11 * S),  # reported late: shares only
    _trade("A", 8 * S, 10.0088, 20, "37", exchange=4),  # 0.88 of a cent, off exchange
    _trade("NA", 60 * S, 5.0, 0.5, "37"),
]
QUOTES = [f"A,{OPEN + 2 * S},10.0,10.2,1,1", f"A,{OPEN + 3 * S},9.9,10.3,1,1"]


@pytest.fixture
def root(tmp_path):
    _put(tmp_path, x, [HEAD, *TRADES])
    _put(tmp_path, quotes, [QUOTE_HEAD, *QUOTES])
    quotes.extract(tmp_path, DAY, 0.0)
    return tmp_path


def _extract(root):
    x.extract(root, DAY, 10_000, 200_000, 0.0)
    return pl.read_parquet(x.files(root, str(DAY))["t"])


def test_each_column_by_hand(root):
    frame = _extract(root)
    assert frame.select("ticker", "minute").rows() == [("A", 329), ("A", 330), ("NA", 331)]
    row = frame.row(1, named=True)
    assert row["trades"] == 7 and row["shares"] == 40_970
    assert row["dollars"] == pytest.approx(
        500 + 101_000 + 303_000 + 3_600 + 2_000 + 16_500 + 200.176
    )
    assert (row["odd_shares"], row["off_shares"]) == (70, 10_320)
    assert (row["large_shares"], row["block_shares"]) == (40_000, 30_000)
    assert (row["priced_shares"], row["late_shares"]) == (40_270, 300)
    assert (row["first"], row["last"], row["high"], row["low"]) == (10.0, 10.0088, 10.1, 10.0)
    # the closing print has no side
    assert (row["buy_tick"], row["sell_tick"]) == (30_020, 200)
    assert (row["sweep_buy"], row["sweep_sell"]) == (30_000, 0)
    assert (row["retail_buy"], row["retail_sell"]) == (20, 0)
    up, last = np.log(1.01) * 1e4, np.log(1.00088) * 1e4
    assert row["move_sq"] == pytest.approx(2 * up**2 + last**2)
    assert row["move_lag"] == pytest.approx(-(up**2) - up * last)
    # no quote before 10.1 at 2 s: the one stamped 2 s is not earlier, so the tick rule signs it
    assert (row["buy_quote"], row["sell_quote"]) == (30_000, 220)
    assert row["eff_dollars"] == pytest.approx(2_200.176)
    assert row["eff_cost"] == pytest.approx((2_000 * 0.1 + 200.176 * 0.0912) / 10.1 * 1e4)


def test_a_trade_at_a_mid_that_rounds_is_signed_by_the_tick():
    bid, ask, price = next(
        (b / 100, (b + 1) / 100, (2 * b + 1) / 200)
        for b in range(1_000, 2_000)
        if (b / 100 + (b + 1) / 100) / 2 > (2 * b + 1) / 200
    )
    n = 2
    c = {"conditions": np.array([""] * n, object), "correction": np.zeros(n, int),
         "exchange": np.full(n, 12), "participant_timestamp": np.zeros(n, int),
         "price": np.array([price - 0.01, price]), "size": np.array([1.0, 5.0]),
         "sip_timestamp": np.array([OPEN, OPEN + 5])}  # fmt: skip
    quote = {"sip_timestamp": np.array([OPEN + 2]), "bid_price": np.array([bid]), "ask_price": np.array([ask])}  # fmt: skip
    got = x.name_rows(c, OPEN, 1e4, 2e5, quote)
    assert (got["buy_quote"][0], got["sell_quote"][0]) == (5.0, 0.0)
    again = x.quote_columns(c, quote, OPEN)
    assert again["buy_quote"][0] == 5.0


def test_a_recorded_quote_day_must_be_on_disk(root):
    quotes._source(root, DAY).unlink()
    with pytest.raises(RuntimeError, match="not on disk"):
        _extract(root)


def test_names_in_the_vendors_case_blind_order(tmp_path):
    names = ["AC", "ACRpD", "ACRE", "ADCpA", "ADCT"]
    _put(
        tmp_path, x, [HEAD, *(_trade(n, i * S, 10 + i / 100, 100) for n in names for i in range(3))]
    )
    _put(
        tmp_path,
        quotes,
        [QUOTE_HEAD, *(f"{n},{OPEN},10.0,10.1,1,1" for n in ["ACRpD", "ACRE", "ADCT"])],
    )
    quotes.extract(tmp_path, DAY, 0.0)
    assert _extract(tmp_path)["ticker"].to_list() == names
    x.check(tmp_path, DAY, 0.0)


def test_a_corrected_trade_counts_once_from_its_corrected_record(tmp_path):
    # 1: the original time with the corrected data; 12: the correction time with the wrong data
    lines = [
        _trade("A", 1 * S, 10.0, 100),
        _trade("A", 2 * S, 10.2, 700, correction="1"),
        _trade("A", 90 * S, 99.0, 500, correction="12"),
        *(_trade("A", 3 * S, 9.0, 50, correction=c) for c in ("7", "8", "10", "11")),
    ]
    _put(tmp_path, x, [HEAD, *lines])
    frame = _extract(tmp_path)
    assert frame["shares"].to_list() == [800.0]
    assert frame["priced_shares"].to_list() == [800.0]
    assert frame["high"].to_list() == [10.2]
    # every corrected or cancelled record is kept as it came, so the rule can be redone later
    kept = pl.read_parquet(x.files(tmp_path, str(DAY))["a"])
    assert kept["correction"].to_list() == ["1", "12", "7", "8", "10", "11"]
    x.check(tmp_path, DAY, 0.0)


def test_a_summary_of_another_recipe_is_not_a_checked_one(root, monkeypatch):
    _extract(root)
    x.check(root, DAY, 0.0)
    checks = {
        r["key"]: r
        for r in map(json.loads, (root / "data/massive" / quotes.CHECKS).read_text().splitlines())
    }
    sha256 = x._vendor(root, x._key(DAY))["sha256"]
    assert x.unchecked(root, x._key(DAY), sha256, checks) is None
    monkeypatch.setattr(x, "RECIPE", x.RECIPE + 1)
    assert x.unchecked(root, x._key(DAY), sha256, checks)
    with pytest.raises(SystemExit, match="another recipe"):
        x.check(root, DAY, 0.0)


def test_the_auction_prints_and_cancels_are_kept_row_for_row(root):
    _extract(root)
    prints = pl.read_parquet(x.files(root, str(DAY))["a"])
    assert prints["conditions"].to_list() == ["8", "", "16"]
    assert prints["correction"].to_list() == ["0", "8", "0"]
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
            price += float(rng.choice([0, 0.0012, 0.0088]))
            delay = int(rng.choice([0, 0, 11 * S]))
            exchange = rng.choice([4, 12])
            lines.append(
                _trade(
                    name, at, round(price, 4), size, condition, correction, exchange, delay=delay
                )
            )
        for at in np.sort(rng.integers(-19_000 * S, 38_000 * S, 90)):
            bid = round(float(rng.uniform(0, 10)), 2)
            held.append(f"{name},{OPEN + at},{bid},{round(bid + rng.uniform(-0.1, 0.4), 2)},1,1")
    _put(tmp_path, x, [HEAD, *lines])
    _put(tmp_path, quotes, [QUOTE_HEAD, *held])
    quotes.extract(tmp_path, DAY, 0.0)
    _extract(tmp_path)
    x.check(tmp_path, DAY, 0.0)


@pytest.mark.parametrize(
    "field", ["trades", *x.SUMS, *x.SIGNED, *x.QUOTED, *x.PRICES, "prints", "name"]
)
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


def test_trade_and_quote_files_in_different_orders(tmp_path):
    names = ["AA", "AAp", "AAA", "AAB"]
    lines = [
        _trade(n, (i + 1) * S, 10 + k + i / 100, 100) for k, n in enumerate(names) for i in range(3)
    ]
    _put(tmp_path, x, [HEAD, *lines])
    order = [("AA", 0), ("AAA", 2), ("AAB", 3), ("AAp", 1)]
    _put(
        tmp_path, quotes, [QUOTE_HEAD, *(f"{n},{OPEN},{9.9 + k},{10.0 + k},1,1" for n, k in order)]
    )
    quotes.extract(tmp_path, DAY, 0.0)
    frame = _extract(tmp_path)
    assert frame["ticker"].to_list() == names
    assert frame["buy_quote"].to_list() == [300.0] * 4  # each name against its own quote
    assert frame["eff_dollars"].to_list() == pytest.approx(frame["priced_dollars"].to_list())
    x.check(tmp_path, DAY, 0.0)


@pytest.mark.parametrize("kind", ["t", "a"])
def test_a_summary_with_rows_past_the_full_files_fails_the_check(root, kind):
    _extract(root)
    paths = x.files(root, str(DAY))
    frame = pl.read_parquet(paths[kind])
    pl.concat([frame, frame.tail(1)]).write_parquet(paths[kind])
    line = quotes.records(root / x.OUT)[str(DAY)]
    line |= {f"{k}_sha256": x.md.sha256_file(p) for k, p in paths.items()}
    (root / x.OUT / "manifest.jsonl").write_text(json.dumps(line) + "\n")
    with pytest.raises(SystemExit, match="same rows"):
        x.check(root, DAY, 0.0)
