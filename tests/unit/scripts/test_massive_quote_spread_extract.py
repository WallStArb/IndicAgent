"""The all-name extract gives the sampled reader's numbers to the last bit, however it is chunked."""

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
