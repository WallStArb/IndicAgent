"""The all-name extract gives the sampled reader's numbers to the last bit, however it is chunked."""

import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from scripts.infrastructure.massive import massive_quote_spread_extract as x
from scripts.research import quote_half_spread as reader

OPEN = 1_796_308_200 * x.SECOND


def _rows(seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    for name, n in (("A", 900), ("AA", 1), ("NA", 700), ("ZZZ", 1500)):
        at = np.sort(rng.integers(OPEN - 3600 * x.SECOND, OPEN + 25_000 * x.SECOND, n))
        bid = np.round(rng.uniform(-1, 30, n), 4).clip(0)
        ask = np.round(bid + rng.choice([-0.01, 0.0, 0.01, 0.07, 30.0], n), 4)
        frames.append(
            pd.DataFrame(
                {"ticker": name, "sip_timestamp": at, "bid_price": bid, "ask_price": ask,
                 "bid_size": rng.integers(1, 900, n).astype(float),
                 "ask_size": rng.integers(1, 900, n).astype(float)}
            )
        )  # fmt: skip
    return pd.concat(frames, ignore_index=True)


def _extract(rows: pd.DataFrame, chunk: int) -> dict[str, np.ndarray]:
    day = x.DaySpread(OPEN)
    for i in range(0, len(rows), chunk):
        day.add(rows.iloc[i : i + chunk].reset_index(drop=True))
    return day.finish()


@pytest.mark.parametrize("chunk", [1, 7, 900, 901, 10_000])
def test_every_name_equals_the_sampled_reader_to_the_last_bit(chunk):
    rows = _rows()
    names = ["A", "AA", "NA", "ZZZ"]
    want = reader.SlotSums(names, OPEN)
    want.add(
        rows.ticker.to_numpy(dtype=str), rows.sip_timestamp.to_numpy(),
        rows.bid_price.to_numpy(), rows.ask_price.to_numpy(),
    )  # fmt: skip
    want.finish()
    got = _extract(rows, chunk)
    assert got["tick"].tolist() == names
    assert np.array_equal(got["NUM"], want.weighted) and np.array_equal(got["DEN"], want.seconds)
    for five, minute in (("NUM", "NUM_1M"), ("DEN", "DEN_1M")):
        assert np.allclose(got[minute].reshape(4, 78, 5).sum(axis=2), got[five])
    assert got["DEN"].max() > 0


def test_sizes_are_weighted_by_the_time_the_quote_stood():
    rows = pd.DataFrame(
        {"ticker": ["A", "A"], "sip_timestamp": [OPEN, OPEN + 90 * x.SECOND], "bid_price": [10.0, 0.0],
         "ask_price": [10.1, 0.0], "bid_size": [200.0, 1.0], "ask_size": [300.0, 1.0]}
    )  # fmt: skip
    got = _extract(rows, 10)
    assert got["BID_SIZE_1M"][0, :3].tolist() == [12_000.0, 6_000.0, 0.0]
    assert got["ASK_SIZE_1M"][0, :3].tolist() == [18_000.0, 9_000.0, 0.0]
    assert got["DEN_1M"].sum() == 90.0


def test_a_name_that_comes_back_later_fails():
    rows = _rows()
    with pytest.raises(ValueError, match="not together"):
        _extract(pd.concat([rows, rows[rows.ticker == "A"]], ignore_index=True), 500)


def _day_file(rows: pd.DataFrame, root, day) -> None:
    source = x._source(root, day)
    source.parent.mkdir(parents=True)
    rows.to_csv(source, index=False, compression="gzip")
    record = {"key": x._key(day), "sha256": x.md.sha256_file(source)}
    (root / "data/massive/tapes/manifest.jsonl").write_text(json.dumps(record) + "\n")


@pytest.fixture
def held(tmp_path, monkeypatch):
    monkeypatch.setattr(x, "_open_ns", lambda day: OPEN)
    day = dt.date(2026, 12, 3)
    rows = _rows()
    swap = rows.index[rows.ticker == "ZZZ"][700:702]  # out of time order, inside the day
    rows.loc[swap] = rows.loc[swap[::-1]].to_numpy()
    _day_file(rows.astype({"sip_timestamp": "int64"}), tmp_path, day)
    x.extract(tmp_path, day, 0.0)
    return tmp_path, day


def _passed(root) -> bool:
    return (root / "data/massive" / x.CHECKS).exists()


def test_the_check_covers_every_name_and_records_how_many(held):
    root, day = held
    x.check(root, day, 0.0)
    (line,) = (root / "data/massive" / x.CHECKS).read_text().splitlines()
    assert json.loads(line)["names"] == 4 and json.loads(line)["rows"] == 3101
    assert x.verify(root) == 0


@pytest.mark.parametrize("field", ["NUM", "DEN", *x.MINUTE_FIELDS])
@pytest.mark.parametrize("damage", ["scaled", "reversed"])
def test_any_array_changed_for_one_name_fails_the_check(held, field, damage):
    root, day = held
    path = root / x.OUT / f"q_{day}.npz"
    with np.load(path) as z:
        arrays = {k: z[k].copy() for k in z.files}
    assert arrays[field][2].any()
    arrays[field][2] = arrays[field][2] * 1.0001 if damage == "scaled" else arrays[field][2][::-1]
    _rewrite(root, day, arrays)
    with pytest.raises(ValueError, match="NA: "):
        x.check(root, day, 0.0)
    assert not _passed(root)


def test_a_missing_or_an_extra_name_fails_the_check(held):
    root, day = held
    with np.load(root / x.OUT / f"q_{day}.npz") as z:
        whole = {k: z[k] for k in z.files}
    keep = [0, 1, 3]
    _rewrite(root, day, {k: v if k == "rows" else v[keep] for k, v in whole.items()})
    with pytest.raises(ValueError, match="NA: "):
        x.check(root, day, 0.0)
    extra = {k: v if k == "rows" else np.concatenate([v, v[:1]]) for k, v in whole.items()}
    extra["tick"] = np.array([*whole["tick"], "GHOST"])
    _rewrite(root, day, extra)
    with pytest.raises(ValueError, match="4 names in the day file, 5"):
        x.check(root, day, 0.0)
    assert not _passed(root)


def _rewrite(root, day, arrays) -> None:
    """An extract with a bug: wrong inside, its manifest line in order."""
    path = root / x.OUT / f"q_{day}.npz"
    np.savez_compressed(path, **arrays)
    line = x.records(root / x.OUT)[str(day)] | {"sha256": x.md.sha256_file(path)}
    (root / x.OUT / "manifest.jsonl").write_text(json.dumps(line) + "\n")


def _agrees(rows: pd.DataFrame) -> bool:
    got = _extract(rows, 10_000) | {"rows": len(rows)}
    columns = {c: rows[c].to_numpy() for c in x.COLUMNS}
    return x.compare(got, [(rows.ticker[0], columns)], OPEN) == (1, len(rows))


def _one_quote(at: int, held: int, bid: float, ask: float, junk: float = 1.0) -> pd.DataFrame:
    return pd.DataFrame(
        {"ticker": ["A", "A"], "sip_timestamp": [at, at + held], "bid_price": [bid, 0.0],
         "ask_price": [ask, 0.0], "bid_size": [500.0, junk], "ask_size": [1200.0, junk]}
    )  # fmt: skip


@pytest.mark.parametrize(("bid", "ask"), [(10.0, 10.1), (9.1, 10.9), (750_000.0, 750_900.0)])
def test_a_right_extract_passes_when_a_quote_stood_for_microseconds(bid, ask):
    rng = np.random.default_rng(1)
    for _ in range(300):
        at = OPEN + int(rng.integers(0, 23_000 * x.SECOND))
        assert _agrees(_one_quote(at, int(rng.integers(1_000, 2_000_000)), bid, ask))


@pytest.mark.parametrize("junk", [1e7, 1e10, np.inf])
def test_a_junk_size_on_an_invalid_quote_does_not_loosen_the_check(junk):
    rows = _one_quote(OPEN, 1_000, 10.0, 10.1, junk)
    got = _extract(rows, 10)
    got["BID_SIZE_1M"] = got["BID_SIZE_1M"] * 0.0
    columns = {c: rows[c].to_numpy() for c in x.COLUMNS}
    with pytest.raises(ValueError, match="BID_SIZE_1M"):
        x.compare(got, [("A", columns)], OPEN)


def test_a_quote_without_a_size_that_never_stood_in_the_session_is_ignored():
    rows = pd.DataFrame(
        {"ticker": ["A"] * 3, "sip_timestamp": [OPEN - 9, OPEN - 5, OPEN + 60 * x.SECOND],
         "bid_price": [10.0] * 3, "ask_price": [10.1] * 3, "bid_size": [np.nan, 2.0, 3.0],
         "ask_size": [np.nan, 2.0, 3.0]}
    )  # fmt: skip
    assert _agrees(rows)


def test_rows_out_of_time_order_are_summed_in_blocks(monkeypatch):
    rows = _rows()
    rows = rows[rows.ticker == "ZZZ"].sample(frac=1.0, random_state=2).reset_index(drop=True)
    monkeypatch.setattr(x, "BLOCK_ROWS", 64)
    assert _agrees(rows)


def test_the_check_stops_when_memory_is_short(held, monkeypatch):
    root, day = held
    monkeypatch.setattr(x, "mem_available_bytes", lambda: 2**30)
    with pytest.raises(SystemExit, match="memory"):
        x.check(root, day, 12.0)
    assert not _passed(root)
