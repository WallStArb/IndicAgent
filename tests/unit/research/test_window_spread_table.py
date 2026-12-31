import numpy as np

from scripts.research import quote_half_spread as q
from scripts.research import window_spread_table as w
from src.intelligence.trading_cost import SpreadCalibrationSpec

S = 10**9


def _sums(chunks, names=("A", "B")):
    sums = q.SlotSums(list(names), 0)
    for rows in chunks:
        ticker, at, bid, ask = zip(*rows, strict=True)
        sums.add(np.array(ticker), np.array(at), np.array(bid), np.array(ask))
    sums.finish()
    return sums


def test_a_quote_stands_until_the_next_one_across_slots_and_chunks():
    rows = [
        ("A", -5 * S, 99.0, 101.0),  # stands from the open: 100 bp
        ("B", 0, 50.0, 50.0),  # locked: not valid
        ("Z", 0, 1.0, 2.0),  # not sampled
        ("A", 450 * S, 99.5, 100.5),  # 50 bp, from the middle of slot 1 to the close
        ("B", 300 * S, 49.0, 51.0),
    ]
    whole = _sums([rows])
    np.testing.assert_allclose(whole.weighted[0, :3], [300 * 100, 150 * 100 + 150 * 50, 300 * 50])
    np.testing.assert_allclose(whole.seconds[0], 300.0)
    assert whole.seconds[1, 0] == 0 and whole.seconds[1, 1] == 300
    for split in range(1, len(rows)):
        parts = _sums([rows[:split], rows[split:]])
        np.testing.assert_allclose(parts.weighted, whole.weighted)
        np.testing.assert_allclose(parts.seconds, whole.seconds)


def test_a_spread_over_the_limit_is_not_valid():
    assert _sums([[("A", 0, 1.0, 2.0)]]).seconds.sum() == 0


def test_the_draw_is_seeded_and_capped_a_bucket():
    rows = [(f"S{i:03d}", "CS", 1e6, False) for i in range(300)] + [("BIG", "CS", 3e8, True)]
    first = q.draw(rows, "nov")
    assert first == q.draw(rows[::-1], "nov")
    assert [len(b["names"]) for b in first] == [200, 0, 0, 0, 0, 0, 0, 0, 1]


def test_the_table_loads_as_a_calibration_and_weights_names_by_bucket():
    buckets = np.repeat(np.arange(9), 5)
    level = np.repeat(np.arange(9, 0, -1.0), 5) + np.tile(np.arange(5) / 10, 9)
    day = (buckets, {name: level for name in w.WINDOWS})
    counts = np.zeros(9, dtype=int)
    counts[8] = 10
    windows = w.summarize([day, day], counts)
    spec = SpreadCalibrationSpec.from_dict({"bucket_edges_usd": q.EDGES, "windows": windows})
    assert spec.half_spread_bp(1e6, "mid_session", 0.5) == 9.2
    assert not spec.windows["mid_session"].band_assumed
    assert windows["open"]["name_weighted"]["0.5"] == 1.2  # only the largest bucket has names
