import os
import sys
import time

sys.path.insert(0, os.environ["REPO"])
import psycopg

from src.config.settings import Settings
from src.intelligence.features.kernels.bar_statistics import build_bar_statistics_series
from src.intelligence.features.kernels.distribution import build_distribution_series
from tests.unit.intelligence import kernel_parity_reference as ref

cfg = ref.build_config(ref.load_manifest()["real_config"])
with psycopg.connect(Settings().database_url, autocommit=True) as c:
    names = [
        r[0]
        for r in c.execute(
            """select symbol from market_data_ohlcv_tradeable where timeframe='1d' and "timestamp">='2025-09-01' group by symbol order by count(*) desc, symbol limit 20"""
        ).fetchall()
    ]
    tb = td = 0.0
    rows = 0
    for s in names:
        r = c.execute(
            """select "timestamp", high, low, close from market_data_ohlcv_tradeable where symbol=%s and timeframe='1d' order by "timestamp" """,
            (s,),
        ).fetchall()
        bars = [
            {"ts": x[0], "high": float(x[1]), "low": float(x[2]), "close": float(x[3])} for x in r
        ]
        t = time.perf_counter()
        build_bar_statistics_series(bars, cfg)
        tb += time.perf_counter() - t
        t = time.perf_counter()
        build_distribution_series(bars, cfg)
        td += time.perf_counter() - t
        rows += len(bars)
print(
    f"20 names {rows} daily rows: bar_statistics {tb:.1f}s ({tb/rows*1e6:.0f} us/row, {tb/20:.2f} s/name); distribution {td:.1f}s ({td/20:.2f} s/name)"
)
