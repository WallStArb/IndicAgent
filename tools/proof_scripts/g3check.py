import os
import sys
import time

sys.path.insert(0, os.environ["REPO"])
import numpy as np
import psycopg

from src.config.settings import Settings
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.features.kernels.bar_statistics import (
    BAR_STATISTICS_COLUMNS,
    build_bar_statistics_series,
)
from tests.unit.intelligence import kernel_parity_reference as ref

cfg = ref.build_config(ref.load_manifest()["real_config"])
reg = default_registry()
for sym in sys.argv[1:]:
    with psycopg.connect(Settings().database_url, autocommit=True) as c:
        rows = c.execute(
            """select "timestamp", high, low, close from market_data_ohlcv_tradeable where symbol=%s and timeframe='1d' order by "timestamp" """,
            (sym,),
        ).fetchall()
    bars = [
        {"ts": r[0], "high": float(r[1]), "low": float(r[2]), "close": float(r[3])} for r in rows
    ]
    t = time.perf_counter()
    full = list(build_bar_statistics_series(bars, cfg).values())
    dt = time.perf_counter() - t
    print(sym, "daily rows", len(bars), f"build {dt:.1f}s = {dt/len(bars)*1e6:.0f} us/row")
    for col in BAR_STATISTICS_COLUMNS:
        reach = reg.by_output(col).builder_reach[col](cfg)
        bad = 0
        fin = 0
        for end in range(reach + 5, len(bars), max(1, len(bars) // 40)):
            cut = list(build_bar_statistics_series(bars[end - reach : end + 1], cfg).values())[-1]
            a = getattr(full[end], col)
            b = getattr(cut, col)
            fin += np.isfinite(a)
            if not ((a == b) or (np.isnan(a) and np.isnan(b))):
                bad += 1
        print(f"  {col:12s} reach {reach:4d}  truncation mismatches {bad}  finite checked {fin}")
