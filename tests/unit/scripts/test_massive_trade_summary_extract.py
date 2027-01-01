"""The trade summary: each column by hand on a few trades, and a check that refuses any change."""

import csv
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


def _day_bar(root, lines):
    """The vendor's day bar of these trades: shares of the uncorrected volume prints from 04:00 to 20:00."""
    volume = {}
    for row in csv.DictReader(lines):
        minute = (int(row["sip_timestamp"]) - OPEN) // (60 * S) + 330
        held = row["correction"] == "0" and not x.codes(row["conditions"]) & x.NOT_VOLUME
        volume[row["ticker"]] = volume.get(row["ticker"], 0.0) + (
            float(row["size"]) if held and 0 <= minute < 960 else 0.0
        )
    bar = x.day_bar_path(root, DAY)
    bar.parent.mkdir(parents=True, exist_ok=True)
    rows = ["ticker,volume", *(f"{t},{v}" for t, v in volume.items())]
    bar.write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))


def _put(root, module, lines):
    source = module._source(root, DAY)
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
    record = {"key": module._key(DAY), "sha256": x.md.sha256_file(source)}
    with (root / "data/massive/tapes/manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(record) + "\n")
    if module is x:
        _day_bar(root, lines)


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


def test_neither_record_of_a_corrected_pair_counts_and_both_are_kept(tmp_path):
    lines = [
        _trade("A", 1 * S, 10.0, 100),
        _trade("A", 2 * S, 10.2, 700, correction="1"),
        _trade("A", 90 * S, 99.0, 500, correction="12"),
        *(_trade("A", 3 * S, 9.0, 50, correction=c) for c in ("7", "8", "10", "11")),
    ]
    _put(tmp_path, x, [HEAD, *lines])
    frame = _extract(tmp_path)
    assert frame["shares"].to_list() == [100.0]
    assert frame["priced_shares"].to_list() == [100.0]
    kept = pl.read_parquet(x.files(tmp_path, str(DAY))["a"])
    assert kept["correction"].to_list() == ["1", "12", "7", "8", "10", "11"]
    line = quotes.records(tmp_path / x.OUT)[str(DAY)]
    assert (line["corrected_1_shares"], line["corrected_12_shares"]) == (700.0, 500.0)
    x.check(tmp_path, DAY, 0.0)


def test_excluded_and_late_prints_are_kept_but_not_derivatively_priced_ones(tmp_path):
    lines = [
        _trade("A", 1 * S, 10.0, 100),
        _trade("A", 2 * S, 10.0, 101, "35"),
        _trade("A", 3 * S, 10.0, 102, "22"),
        _trade("A", 4 * S, 10.0, 103, delay=11 * S),
        _trade("A", 5 * S, 10.0, 104, "10"),
        _trade("A", 6 * S, 10.0, 105, "10", delay=11 * S),
        _trade("A", 7 * S, 10.0, 106, "53,10"),
    ]
    _put(tmp_path, x, [HEAD, *lines])
    assert _extract(tmp_path)["priced_shares"].to_list() == [100.0]
    kept = pl.read_parquet(x.files(tmp_path, str(DAY))["a"])
    assert kept["size"].to_list() == ["101", "102", "103"]
    line = quotes.records(tmp_path / x.OUT)[str(DAY)]
    assert (line["derived_prints"], line["derived_shares"]) == (3, 315.0)
    x.check(tmp_path, DAY, 0.0)


def _set_bar(root, volumes):
    rows = ["ticker,volume", *(f"{t},{v}" for t, v in volumes.items())]
    x.day_bar_path(root, DAY).write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))


def test_volume_that_is_not_the_vendors_fails_the_check(tmp_path):
    _put(tmp_path, x, [HEAD, _trade("A", 1 * S, 10.0, 100)])
    _extract(tmp_path)
    _set_bar(tmp_path, {"A": 99})
    with pytest.raises(SystemExit, match="vendor"):
        x.check(tmp_path, DAY, 0.0)
    assert not (tmp_path / "data/massive" / quotes.CHECKS).exists()
    x.day_bar_path(tmp_path, DAY).unlink()
    with pytest.raises(SystemExit, match="vendor"):
        x.check(tmp_path, DAY, 0.0)


def test_a_name_the_vendor_has_no_bar_for_is_explained_only_without_a_pricing_print(tmp_path):
    _put(tmp_path, x, [HEAD, _trade("A", 1 * S, 10.0, 100), _trade("B", 1 * S, 10.0, 7, "37")])
    _extract(tmp_path)
    _set_bar(tmp_path, {"A": 100})
    x.check(tmp_path, DAY, 0.0)
    assert json.loads((tmp_path / "data/massive" / quotes.CHECKS).read_text())["vendor"] == {
        "equal": 1,
        "no_bar_no_price_print": 1,
    }
    _set_bar(tmp_path, {"B": 7})
    with pytest.raises(SystemExit, match="no_vendor_bar"):
        x.check(tmp_path, DAY, 0.0)


@pytest.mark.parametrize("counted", [(0, 1), (0, 12), (0, 1, 12)])
def test_a_wrong_correction_rule_fails_against_the_vendor_however_few_names(
    tmp_path, monkeypatch, counted
):
    lines = [_trade(f"N{i}", 1 * S, 10.0, 100) for i in range(300)]
    lines[1:1] = [
        _trade("N0", 2 * S, 10.0, 70, correction="1"),
        _trade("N0", 3 * S, 10.0, 50, correction="12"),
    ]
    _put(tmp_path, x, [HEAD, *lines])
    monkeypatch.setattr(x, "STANDING", counted)
    _extract(tmp_path)
    with pytest.raises(SystemExit, match="correction rule is wrong"):
        x.check(tmp_path, DAY, 0.0)


def test_the_vendors_known_differences_are_counted_by_cause(tmp_path):
    lines = [
        _trade("A", 1 * S, 10.0, 100),
        _trade("B", 1 * S, 10.0, 100),
        _trade("B", 2 * S, 10.0, 40, "22"),
        _trade("C", 1 * S, 10.0, 100),
        _trade("C", -20_000 * S, 10.0, 7),
    ]
    _put(tmp_path, x, [HEAD, *lines])
    _set_bar(tmp_path, {"A": 100, "B": 100, "C": 107})
    _extract(tmp_path)
    x.check(tmp_path, DAY, 0.0)
    line = json.loads((tmp_path / "data/massive" / quotes.CHECKS).read_text())
    assert line["vendor"] == {"equal": 1, "equal_without_22": 1, "equal_with_outside": 1}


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
    assert prints["conditions"].to_list() == ["8", "2", "", "16", ""]
    assert prints["correction"].to_list() == ["0", "0", "8", "0", "0"]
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


# A day bar that counts the code-1 record, as the vendor built 2025-10-06 and 2025-04-24
CORRECTED = [
    _trade("A", 1 * S, 10.0, 100),
    _trade("A", 2 * S, 10.0, 40, "22"),
    _trade("A", 3 * S, 10.2, 700, correction="1"),
    _trade("A", 90 * S, 10.2, 500, correction="12"),
    *(_trade(f"N{i}", 1 * S, 10.0, 100) for i in range(5)),
]


def _minute_bars(root, volumes):
    """{(ticker, minutes from the open): volume} as the vendor's minute bars."""
    path = x.minute_bar_path(root, DAY)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = ["ticker,volume,window_start"]
    rows += [f"{t},{v},{OPEN + at * 60 * S}" for (t, at), v in volumes.items()]
    path.write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))


def _corrected_day(tmp_path, day_volume, minute_volume=None):
    _put(tmp_path, x, [HEAD, *CORRECTED])
    _extract(tmp_path)
    _set_bar(tmp_path, {"A": day_volume, **{f"N{i}": 100 for i in range(5)}})
    if minute_volume is not None:
        _minute_bars(tmp_path, {("A", 0): minute_volume})
    return tmp_path


def _line(root):
    return json.loads((root / "data/massive" / quotes.CHECKS).read_text())


@pytest.mark.parametrize("minute", [140, 100])  # with and without the code-22 print
def test_a_day_bar_that_counts_the_code_1_record_is_recorded_with_both_volumes(tmp_path, minute):
    x.check(_corrected_day(tmp_path, 840, minute), DAY, 0.0)
    line = _line(tmp_path)
    assert line["vendor_counts_code1"] == [
        {"ticker": "A", "ours": 140.0, "vendor": 840.0, "code1": 700.0}
    ]
    assert line["vendor"] == {"vendor_counts_code1": 1, "equal": 5}


@pytest.mark.parametrize(
    ("day_volume", "minute_volume"),
    [
        (
            840,
            840,
        ),  # the minute bar counts it too: then the vendor counts the trade and our rule is wrong
        (840, None),  # no minute bars to hold it against
        (840, 141),  # the minute bar fits neither reading
        (841, 140),  # a made-up volume: one share more than the code-1 record
        (640, 140),  # the code-12 shares, not the code-1 ones
        (1340, 140),  # both records
        (-560, 140),  # under ours by the code-1 shares
    ],
)
def test_any_other_difference_on_a_corrected_name_still_fails(tmp_path, day_volume, minute_volume):
    with pytest.raises(SystemExit, match="vendor"):
        x.check(_corrected_day(tmp_path, day_volume, minute_volume), DAY, 0.0)
    assert not (tmp_path / "data/massive" / quotes.CHECKS).exists()


def test_a_name_the_minute_bars_do_not_hold_is_not_confirmed_by_their_silence(tmp_path):
    lines = [_trade("A", 3 * S, 10.2, 700, correction="1"), _trade("B", 1 * S, 10.0, 100)]
    _put(tmp_path, x, [HEAD, *lines])
    _extract(tmp_path)
    _set_bar(tmp_path, {"A": 700, "B": 100})
    _minute_bars(tmp_path, {("B", 0): 100})
    with pytest.raises(SystemExit, match="vendor"):
        x.check(tmp_path, DAY, 0.0)


def test_two_minute_bars_for_one_minute_confirm_nothing(tmp_path):
    root = _corrected_day(tmp_path, 840, 140)
    path = x.minute_bar_path(root, DAY)
    text = gzip.decompress(path.read_bytes()).decode()
    path.write_bytes(gzip.compress((text + f"A,840,{OPEN + S}\n").encode()))
    with pytest.raises(SystemExit, match="vendor"):
        x.check(root, DAY, 0.0)


# Beside enough names that the tolerance would swallow a single stray one
MANY = [
    _trade("A", 1 * S, 10.0, 100),
    _trade("A", 3 * S, 10.2, 700, correction="1"),
    _trade("A", 90 * S, 10.2, 500, correction="12"),
    *(_trade(f"N{i:03d}", 1 * S, 10.0, 100) for i in range(400)),
]


def _many_day(tmp_path, changed):
    _put(tmp_path, x, [HEAD, *MANY])
    _extract(tmp_path)
    _set_bar(tmp_path, {"A": 100, **{f"N{i:03d}": 100 for i in range(400)}, **changed})
    _minute_bars(tmp_path, {("A", 0): 100})
    return tmp_path


@pytest.mark.parametrize("volume", [101, 600, 1300, 99])  # one more; plus code 12; both; one less
def test_an_unexplained_volume_on_a_corrected_name_fails_however_small(tmp_path, volume):
    with pytest.raises(SystemExit, match="correction rule is wrong"):
        x.check(_many_day(tmp_path, {"A": volume}), DAY, 0.0)
    assert not (tmp_path / "data/massive" / quotes.CHECKS).exists()


def test_a_stray_volume_on_a_name_without_a_pair_passes_and_is_listed(tmp_path, capsys):
    x.check(_many_day(tmp_path, {"N007": 101}), DAY, 0.0)
    assert _line(tmp_path)["vendor_unexplained"] == [
        {"ticker": "N007", "ours": 100.0, "vendor": 101.0, "cause": "differs"}
    ]
    assert "1 names unexplained" in capsys.readouterr().out


@pytest.mark.parametrize(("at", "conditions"), [(-400 * 60 * S, ""), (2 * S, "16")])
def test_a_corrected_record_outside_the_hours_or_without_volume_still_bars_the_tolerance(
    tmp_path, at, conditions
):
    lines = [
        _trade("A", 1 * S, 10.0, 100),
        _trade("A", at, 10.2, 700, conditions, correction="1"),
        *(_trade(f"N{i:03d}", 1 * S, 10.0, 100) for i in range(400)),
    ]
    _put(tmp_path, x, [HEAD, *lines])
    _extract(tmp_path)
    _set_bar(tmp_path, {"A": 101, **{f"N{i:03d}": 100 for i in range(400)}})
    with pytest.raises(SystemExit, match="correction rule is wrong"):
        x.check(tmp_path, DAY, 0.0)
