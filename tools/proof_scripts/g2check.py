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
sym, tf, since = sys.argv[1:4]
with psycopg.connect(Settings().database_url, autocommit=True) as c:
    rows = c.execute(
        """select "timestamp", open, high, low, close, volume from market_data_ohlcv_tradeable
      where symbol=%s and timeframe=%s and "timestamp">=%s and "timestamp"<'2025-10-01' order by "timestamp" """,
        (sym, tf, since),
    ).fetchall()
n = len(rows)


def f(k):
    return np.array([float(r[k]) for r in rows])


inp = {
    "ts": np.array([int(r[0].astimezone(UTC).timestamp() * 1e9) for r in rows], dtype=np.int64),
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
cols = [
    "ret_autocorr_1",
    "ret_autocorr_5",
    "abs_ret_autocorr_1",
    "variance_ratio_fast",
    "variance_ratio_slow",
    "streak_z",
    "vwap_dev_sigma",
    "vwap_dev_sigma_velocity",
    "momentum_vol_regime_product",
    "quarter_momentum_product",
    "variance_ratio_momentum_product",
]
full = compute_kernels(reg, inp, cfg, cols)
s = n // 3
sub = {k: (v[s:] if hasattr(v, "__len__") and len(v) == n else v) for k, v in inp.items()}
part = compute_kernels(reg, sub, cfg, cols)
print(sym, tf, "rows", n, "start", s)
for o in cols:
    mem = reg.effective_memory_bars(reg.by_output(o).name, cfg)
    a, b = full[o][s:], part[o]
    neq = ~((a == b) | (np.isnan(a) & np.isnan(b)))
    last = int(np.flatnonzero(neq).max()) + 1 if neq.any() else 0
    fin = int(np.isfinite(a[mem:]).sum())
    print(
        f"  {o:34s} declared memory {mem:5d}  last differing offset {last:5d}  {'OK' if last<=mem else 'LATE'}  finite after {fin}"
    )
o = "momentum_vol_regime_product"
a, b = full[o][s:], part[o]
neq = ~((a == b) | (np.isnan(a) & np.isnan(b)))
idx = np.flatnonzero(neq)
idx = idx[idx > 263]
print(
    "late mismatches",
    len(idx),
    "max abs diff",
    np.nanmax(np.abs(a[idx] - b[idx])) if len(idx) else 0,
    "max rel",
    np.nanmax(np.abs(a[idx] - b[idx]) / np.maximum(np.abs(a[idx]), 1e-12)) if len(idx) else 0,
)
for u in ("hv_ratio", "momentum_z_fast"):
    a2, b2 = compute_kernels(reg, inp, cfg, [u])[u][s:], compute_kernels(reg, sub, cfg, [u])[u]
    n2 = ~((a2 == b2) | (np.isnan(a2) & np.isnan(b2)))
    i2 = np.flatnonzero(n2)
    print(
        u,
        "mismatches",
        len(i2),
        "last",
        int(i2.max()) if len(i2) else None,
        "max abs",
        float(np.nanmax(np.abs(a2[i2] - b2[i2]))) if len(i2) else 0,
    )
u = "hv_ratio"
a2, b2 = compute_kernels(reg, inp, cfg, [u])[u][s:], compute_kernels(reg, sub, cfg, [u])[u]
d = np.abs(a2 - b2)
i = np.flatnonzero(d > 1e-9)
print(
    "hv mismatches >1e-9:",
    len(i),
    "first",
    i[:5],
    "last",
    i[-3:] if len(i) else None,
    "vals",
    a2[i[:3]],
    b2[i[:3]],
)
k = reg.by_output(u)
print(
    "kernel",
    k.name,
    "memory",
    k.memory(cfg),
    "inputs",
    k.inputs,
    "cfg hv",
    cfg.hv_fast,
    cfg.hv_slow,
    cfg.hv_ratio_window,
)
o = "momentum_vol_regime_product"
a, b = full[o][s:].astype(np.float32), part[o].astype(np.float32)
neq = ~((a == b) | (np.isnan(a) & np.isnan(b)))
print(
    "float32 (stored dtype) last differing offset for",
    o,
    int(np.flatnonzero(neq).max()) + 1 if neq.any() else 0,
    "declared 263",
)
