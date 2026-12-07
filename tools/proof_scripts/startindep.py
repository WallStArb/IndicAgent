import os
import sys

sys.path.insert(0, os.environ["REPO"])
from datetime import UTC

import numpy as np
import psycopg

from src.config.settings import Settings
from src.intelligence.features.contract.registry import compute_kernels, default_registry
from tests.unit.intelligence import kernel_parity_reference as ref

cfg = ref.build_config(ref.load_manifest()["real_config"])
sym = sys.argv[1]
tf = sys.argv[2]
nsess = int(sys.argv[3])
with psycopg.connect(Settings().database_url, autocommit=True) as c:
    rows = c.execute(
        """select m."timestamp", m.open, m.high, m.low, m.close, m.volume
      from market_data_ohlcv_tradeable m
      where m.symbol=%s and m.timeframe=%s and m."timestamp">= %s and m."timestamp"< '2025-10-01'
      order by m."timestamp" """,
        (sym, tf, sys.argv[4]),
    ).fetchall()
n = len(rows)
print("rows", n, rows[0][0], rows[-1][0])
ts = np.array([int(r[0].astimezone(UTC).timestamp() * 1e9) for r in rows], dtype=np.int64)


def f(k):
    return np.array([float(r[k]) for r in rows])


inp = {
    "ts": ts,
    "open": f(1),
    "high": f(2),
    "low": f(3),
    "close": f(4),
    "volume": f(5),
    "volume_basis": np.ones(n, dtype=np.int64),
    "symbol": np.array([sym] * n, dtype=object),
    "tf": np.array([tf] * n, dtype=object),
}
reg = default_registry()
for e in reg.external_inputs:
    if e.name.startswith("ext_"):
        inp[e.name] = np.zeros(n)
outs = {
    "session_vp": [
        o
        for o in next(k for k in reg.kernels if k.name == "session_vp").outputs
        if not o.startswith("_")
    ],
    "session_levels": [
        o
        for o in next(k for k in reg.kernels if k.name == "session_levels").outputs
        if not o.startswith("_")
    ],
    "calendar_above_wk_vwap": ["above_wk_vwap"],
}
allout = [o for v in outs.values() for o in v]
full = compute_kernels(reg, inp, cfg, allout)
day = ts // (86400 * 10**9)
starts_day = np.flatnonzero(np.diff(day, prepend=-1) != 0)  # first bar of each date
print("sessions", len(starts_day))


def sub(s):
    return {k: (v[s:] if hasattr(v, "__len__") and len(v) == n else v) for k, v in inp.items()}


reach = {o: reg.anchored_reach(o, cfg, tf) for o in allout}
s_i = 20
s = starts_day[s_i]
part = compute_kernels(reg, sub(s), cfg, allout)
# first agreeing bar offset per column: scan bar offsets from the start (agreement is monotone in practice; verified to the end)
res = {}
for o in allout:
    a, b = full[o][s:], part[o]
    neq = ~((a == b) | (np.isnan(a) & np.isnan(b)))
    last_bad = int(np.flatnonzero(neq).max()) if neq.any() else -1
    res[o] = last_bad + 1
print("sessions in slice", len(starts_day), "start session", s_i, "bars after start", n - s)
over = {o: (res[o], reach[o]) for o in allout if res[o] > reach[o]}
print("columns converging AFTER the declared reach:", over)
print(
    "max converged offset / min,max declared reach:",
    max(res.values()),
    min(reach.values()),
    max(reach.values()),
)
for o in sorted(allout, key=lambda o: -res[o])[:6]:
    print(" ", o, "converged at bar", res[o], "declared reach", reach[o])
print(
    "ATR-free:",
    {
        o: (res[o], reach[o])
        for o in ("va_position", "in_lvn", "gap_filled", "opening_gap_pct", "above_wk_vwap")
    },
)
