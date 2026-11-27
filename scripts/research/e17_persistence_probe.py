"""Todo 586 probe: which E17 statistic holds size for persistent predictors (design note
docs/plans/2026-11-13-e17-persistence-robust-statistic.md). Read-only over src/: it draws the
persistent battery's own H0 panels and predictors (null_battery_persistent), builds both arms'
weights exactly as the battery does, and scores the SAME weights with every candidate statistic,
so every comparison is paired.

Candidates, each applied to both arms (member: R1 on the member alpha; book: book.book_timing):

    on D_s (timing.timing_series, the tested series of today's book statistic)
      orig            Bartlett, Newey-West lag (hac.hac_mean_test): today's book arm, and the
                      member arm of an intraday book
      d_andrews_self  Bartlett, Andrews (1991) AR(1) plug-in lag from D's own lag-1 autocorrelation
      d_andrews_w     Bartlett, Andrews AR(1) plug-in lag from the weights' persistence rho_w
      d_nw94          Bartlett, Newey-West (1994) automatic lag
      d_flat_w        flat-top kernel, weight 1 to lag ceil(tau_w), then the NW Bartlett taper
      d_sb            stationary bootstrap of D (Politis-Romano), mean block ceil(tau_w)
    on the influence series psi (timing.timing_influence; for an intraday book the same function
    over (session, bar x name) columns, which reproduces timing_series' per-(bar, name) fbar_L)
      infl            Bartlett, NW lag (hac.hac_total_test, overlap 0): today's daily member arm
      psi_andrews_w   Bartlett, Andrews AR(1) lag from rho_w
      psi_nw94        Bartlett, NW94 automatic lag
      psi_flat_w      flat-top to ceil(tau_w), then the NW taper
      psi_sb          stationary bootstrap of psi, mean block ceil(tau_w)

rho_w is the pooled lag-1 autocorrelation of the session weight vectors over the tested
sessions, tau_w = -1 / ln(rho_w), capped at n / 4.

Passes and seeds (declared before any pass ran, 2026-11-13):
  h0     --pass h0 --sims 1000: seed = 10,000 * position-in-scenarios() + i, i < 1000, the
         seeds of 184-05 (positions 0-25) and of its Part B (26-38, run with --seed-base 260000
         over the 13 filtered cells, which is the same formula). `orig` on the book arm and `infl`
         on the daily member arm must reproduce the committed counts exactly (fidelity check).
  power  --pass power --sims 500: seed = 50,000,000 + 10,000 * position + i. The target gains
         c * z, z the member-0 alpha standardized per row, c = 0.004 for a daily book and
         0.0015 for an hourly book (fixed before any power draw; aimed at power near one half
         at 0.05, so differences between statistics are visible).
  confirm --pass h0 --seed-base 60000000 --sims 2000: a fresh-seed rerun of the chosen
         statistic's cells, judged against the 99% binomial bound for 2,000 draws.

    .venv/bin/python scripts/research/e17_persistence_probe.py <out.json> --pass h0
        [--sims 1000] [--workers 16] [--seed-base 0] [--cells a,b]

Exit status: 0 when every pass completed and the fidelity checks held, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from scipy.stats import binom
from scipy.stats import t as student_t

sys.path.insert(0, ".")
from services._batch_utils import make_worker_pool  # noqa: E402
from src.intelligence.research import null_battery_persistent as nbp  # noqa: E402
from src.intelligence.research.book import book_timing  # noqa: E402
from src.intelligence.research.combiner import EqualWeight  # noqa: E402
from src.intelligence.research.construction import RankVolNeutral  # noqa: E402
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol  # noqa: E402
from src.intelligence.research.timing import (
    timing_influence,
    timing_series,
    timing_test,
)  # noqa: E402
from src.intelligence.statistics.hac import (  # noqa: E402
    hac_mean_test,
    hac_total_test,
    newey_west_lag,
)

ALPHAS = (0.05, 0.01, 0.00167)
BOOT = 499
PLANT = {1: 0.004, 7: 0.0015}
STATS = (
    "orig",
    "d_andrews_self",
    "d_andrews_w",
    "d_nw94",
    "d_flat_w",
    "d_sb",
    "infl",
    "psi_andrews_w",
    "psi_nw94",
    "psi_flat_w",
    "psi_sb",
)


# --- long-run variance helpers -----------------------------------------------------------


def _autocov(d: np.ndarray, max_lag: int) -> np.ndarray:
    """gamma_0..gamma_max_lag of a demeaned series (sum over the overlap / n), via FFT."""
    n = len(d)
    size = 1 << (2 * n - 1).bit_length()
    f = np.fft.rfft(d, size)
    acf = np.fft.irfft(f * np.conj(f), size)[: max_lag + 1] / n
    return acf


def _lrv(d: np.ndarray, lag: int, flat: int = 0) -> float:
    """Flat-top (weight 1 to `flat`) then Bartlett taper of `lag` further lags."""
    top = min(flat + lag, len(d) - 1)
    g = _autocov(d, top)
    k = np.arange(1, top + 1)
    w = np.where(k <= flat, 1.0, 1.0 - (k - flat) / (lag + 1))
    return float(g[0] + 2.0 * (w * g[1:]).sum())


def _andrews_lag(rho: float, n: int) -> int:
    rho = min(max(rho, -0.999), 0.999)
    a1 = 4 * rho * rho / ((1 - rho) ** 2 * (1 + rho) ** 2)
    return int(min(max(math.ceil(1.1447 * (a1 * n) ** (1 / 3)), 0), n // 2))


def _nw94_lag(d: np.ndarray) -> int:
    n = len(d)
    pre = newey_west_lag(n)
    g = _autocov(d, pre)
    s0 = g[0] + 2 * g[1:].sum()
    s1 = 2 * (np.arange(1, pre + 1) * g[1:]).sum()
    if s0 <= 0:
        return pre
    gamma = 1.1447 * ((s1 / s0) ** 2) ** (1 / 3)
    return int(min(math.floor(gamma * n ** (1 / 3)), n // 2))


def _sb_index(rng: np.random.Generator, n: int, block: float, reps: int) -> np.ndarray:
    """Stationary bootstrap indices [reps, n], mean block length `block` (vectorized)."""
    new = rng.random((reps, n)) < 1.0 / max(block, 1.0)
    new[:, 0] = True
    start = rng.integers(n, size=(reps, n))
    pos = np.maximum.accumulate(np.where(new, np.arange(n), 0), axis=1)
    return (np.take_along_axis(start, pos, axis=1) + (np.arange(n) - pos)) % n


def _boot_p(x: np.ndarray, stat: float, block: float, rng: np.random.Generator) -> float:
    """One-sided p of `stat` (the sum of x's tested series) against the sum of a stationary
    bootstrap of the demeaned x: H0 imposed by centring."""
    d = x - x.mean()
    sums = d[_sb_index(rng, len(d), block, BOOT)].sum(axis=1)
    return float((1 + (sums >= stat).sum()) / (BOOT + 1))


def _t_p(stat: float, se: float, df: int) -> tuple[float, float]:
    if not se > 0:
        return float("nan"), float("nan")
    t = stat / se
    return t, float(student_t.sf(t, df))


# --- weights persistence ----------------------------------------------------------------


def _weight_persistence(w: np.ndarray, has: np.ndarray, bk: int, tested: np.ndarray) -> float:
    """Pooled lag-1 autocorrelation of the session weight vectors over tested sessions."""
    s_n = len(tested)
    W = np.where(has[:, None], np.nan_to_num(w), 0.0).reshape(s_n, -1)[tested]
    num = float((W[1:] * W[:-1]).sum())
    den = math.sqrt(float((W[1:] ** 2).sum()) * float((W[:-1] ** 2).sum()))
    return num / den if den > 0 else 0.0


# --- the influence series on any book clock ----------------------------------------------


def influence_any(w, fwd, has, trade, bk, warmup, memory):
    """timing_influence over (session, bar x name) columns: fbar_L per (bar position, name), as
    timing_series computes it. Returns (psi, total, tested)."""
    n, m = w.shape
    s_n = n // bk
    if bk == 1:
        return timing_influence(w, fwd, has, trade, warmup_sessions=warmup, memory_sessions=memory)
    ws = np.where(has[:, None], w, 0.0).reshape(s_n, bk * m)
    fs = np.where(trade[:, None], fwd, np.nan).reshape(s_n, bk * m)
    ts = trade.reshape(s_n, bk).any(axis=1)
    return timing_influence(
        ws, fs, np.ones(s_n, dtype=bool), ts, warmup_sessions=warmup, memory_sessions=memory
    )


# --- one arm, every statistic ------------------------------------------------------------


def score_all(w, has, fwd, trade, bk, memory, rng) -> tuple[dict, dict]:
    warmup = nbp._WARMUP_SESSIONS
    series = timing_series(
        w, fwd, has, trade, bars_per_session=bk, warmup_sessions=warmup, memory_sessions=memory
    )
    tested = np.isfinite(series)
    D = series[tested]
    n = len(D)
    psi, total, n_tested = influence_any(w, fwd, has, trade, bk, warmup, memory)
    psi = psi[np.isfinite(psi)]
    rho_w = _weight_persistence(w, has, bk, tested)
    tau_w = -1.0 / math.log(rho_w) if 0 < rho_w < 1 else 1.0
    tau_w = min(tau_w, n / 4)
    q = math.ceil(tau_w)
    d = D - D.mean()
    dp = psi - psi.mean()
    nw = newey_west_lag(n)
    rho_d = float((d[1:] @ d[:-1]) / (d @ d))
    lags = {
        "d_andrews_self": _andrews_lag(rho_d, n),
        "d_andrews_w": _andrews_lag(rho_w, n),
        "d_nw94": _nw94_lag(d),
        "psi_andrews_w": _andrews_lag(rho_w, len(psi)),
        "psi_nw94": _nw94_lag(dp),
        "q": q,
    }
    out = {}
    h = hac_mean_test(series)
    out["orig"] = (h.t, h.p)
    sumD = float(D.sum())
    for name, lag in (
        ("d_andrews_self", lags["d_andrews_self"]),
        ("d_andrews_w", lags["d_andrews_w"]),
        ("d_nw94", lags["d_nw94"]),
    ):
        out[name] = _t_p(sumD, math.sqrt(n * max(_lrv(d, lag), 0.0)), n - 1)
    out["d_flat_w"] = _t_p(sumD, math.sqrt(n * max(_lrv(d, nw, flat=q), 0.0)), n - 1)
    out["d_sb"] = (float("nan"), _boot_p(D, sumD, tau_w, rng))
    hi = hac_total_test(total, psi, n_tested, 0)
    out["infl"] = (hi.t, hi.p)
    npsi = len(psi)
    for name in ("psi_andrews_w", "psi_nw94"):
        out[name] = _t_p(total, math.sqrt(npsi * max(_lrv(dp, lags[name]), 0.0)), n_tested - 1)
    out["psi_flat_w"] = _t_p(
        total, math.sqrt(npsi * max(_lrv(dp, newey_west_lag(npsi), flat=q), 0.0)), n_tested - 1
    )
    out["psi_sb"] = (float("nan"), _boot_p(psi, total, tau_w, rng))
    meta = {"tau_w": tau_w, "rho_d": rho_d, "n": n, "sum_check": abs(total - sumD), **lags}
    return out, meta


def _plant(target: np.ndarray, alpha: np.ndarray, coef: float) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = np.nanmean(alpha, axis=1, keepdims=True)
        sd = np.nanstd(alpha, axis=1, keepdims=True)
        z = np.where(sd > 0, (alpha - mu) / sd, 0.0)
    return target + coef * np.nan_to_num(z)


def simulate(position: int, power: bool, seed: int) -> dict:
    sc = nbp.scenarios()[position]
    bk, memory = sc.book_bars_per_session, nbp.cell_memory_sessions(sc)
    resid, target = nbp.null_returns(sc, seed)
    alphas = [nbp.member_alpha(sc, seed, resid, i) for i in range(len(sc.members))]
    if power:
        target = _plant(target, alphas[0], PLANT[bk])
    window = nbp._VOL_WINDOW_SESSIONS * bk
    vol = trailing_vol(resid, window_rows=window, min_finite=window // 2)
    trade = np.zeros(len(resid), dtype=bool)
    trade[nbp._WARMUP_SESSIONS * bk :] = True
    rng = np.random.default_rng((seed, 586))
    w_m, has_m = rank_vol_neutral_weights(
        alphas[0], vol=vol, direction=1.0, coverage_floor=nbp._COVERAGE_FLOOR
    )
    book = book_timing(
        np.stack(alphas, axis=2),
        target,
        vol,
        trade,
        combiner=EqualWeight((1.0,) * len(alphas)),
        rule=RankVolNeutral(1.0, nbp._COVERAGE_FLOOR),
        bars_per_session=bk,
        warmup_sessions=nbp._WARMUP_SESSIONS,
        memory_sessions=memory,
    )
    member_ref = timing_test(
        w_m,
        target,
        has_m,
        trade,
        bars_per_session=bk,
        warmup_sessions=nbp._WARMUP_SESSIONS,
        memory_sessions=memory,
        overlap_sessions=0 if bk == 1 else None,
    ).hac
    res = {}
    for arm, (w, has) in (("member", (w_m, has_m)), ("book", (book.weights, book.has_position))):
        stats, meta = score_all(w, has, target, trade, bk, memory, rng)
        res[arm] = {"stats": stats, "meta": meta}
    # Fidelity: the probe's current statistics are the battery's, bit for bit.
    ref_member = "infl" if bk == 1 else "orig"
    res["fidelity"] = bool(
        res["member"]["stats"][ref_member][0] == member_ref.t
        and res["book"]["stats"]["orig"][0] == book.timing.hac.t
    )
    return res


def _job(args):
    position, power, seed = args
    return position, simulate(position, power, seed)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--pass", dest="pass_", choices=("h0", "power"), required=True)
    ap.add_argument("--sims", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--seed-base", type=int, default=None)
    ap.add_argument("--cells", default=None)
    args = ap.parse_args()
    cells = nbp.scenarios()
    wanted = set(args.cells.split(",")) if args.cells else {c.name for c in cells}
    unknown = wanted - {c.name for c in cells}
    if unknown:
        raise SystemExit(f"unknown cells: {sorted(unknown)}")
    power = args.pass_ == "power"
    base = args.seed_base if args.seed_base is not None else (50_000_000 if power else 0)
    positions = [k for k, c in enumerate(cells) if c.name in wanted]
    jobs = [(k, power, base + 10_000 * k + i) for k in positions for i in range(args.sims)]
    start = time.time()
    draws: dict[int, list[dict]] = {k: [] for k in positions}
    with make_worker_pool(args.workers, blas_threads_per_worker=1) as pool:
        for k, out in pool.map(_job, jobs, chunksize=2):
            draws[k].append(out)
    report, fidelity_fail = [], 0
    for k in positions:
        sc, sims = cells[k], draws[k]
        fidelity_fail += sum(not s["fidelity"] for s in sims)
        for arm in ("member", "book"):
            meta = [s[arm]["meta"] for s in sims]
            row = {
                "cell": sc.name,
                "position": k,
                "diagnostic": sc.name in nbp.DIAGNOSTIC_CELLS,
                "arm": arm,
                "sims": len(sims),
                "tau_w_mean": statistics.mean(m["tau_w"] for m in meta),
                "max_sum_check": max(m["sum_check"] for m in meta),
                "lags_mean": {
                    key: statistics.mean(m[key] for m in meta)
                    for key in (
                        "d_andrews_self",
                        "d_andrews_w",
                        "d_nw94",
                        "psi_andrews_w",
                        "psi_nw94",
                        "q",
                    )
                },
                "stats": {},
            }
            for stat in STATS:
                tps = [s[arm]["stats"][stat] for s in sims]
                ts = [t for t, _ in tps if np.isfinite(t)]
                row["stats"][stat] = {
                    "rejected": {str(a): sum(p < a for _, p in tps) for a in ALPHAS},
                    "bound": {str(a): int(binom.ppf(0.99, len(tps), a)) for a in ALPHAS},
                    "mean_t": statistics.mean(ts) if len(ts) > 1 else None,
                    "sd_t": statistics.stdev(ts) if len(ts) > 1 else None,
                }
            report.append(row)
            print(
                f"{sc.name:30s} {arm:6s} tau_w {row['tau_w_mean']:7.1f} "
                + " ".join(
                    f"{s}:{row['stats'][s]['rejected']['0.05']}/{row['stats'][s]['rejected']['0.01']}"
                    for s in STATS
                ),
                flush=True,
            )
    record = {
        "schema": "e17_persistence_probe_v1",
        "pass": args.pass_,
        "seed_base": base,
        "sims": args.sims,
        "boot": BOOT,
        "plant": PLANT if power else None,
        "fidelity_failures": fidelity_fail,
        "report": report,
        "seconds": time.time() - start,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(record, indent=1))
    print(f"fidelity failures: {fidelity_fail}; {time.time() - start:.0f} s")
    return 1 if fidelity_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
