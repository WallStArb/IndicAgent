"""Prereg 8 diagnostics of a ridge_multi book (todo 442 plan 2, T19).

Read from the multi-input ridge's sinks (`combiner_multi.walk_forward_ridge_multi`'s
`fold_lambdas_out`, `fold_weights_out` and `fold_moments_out`), which never change the forecast:

- `lambda_path`: the lambda chosen at every refit;
- `sign_stability`: per member, the share of consecutive refits whose weight signs agree, over the
  pairs where the member is present in both (a zero weight is an absent member, not a sign), and
  the share of judged members whose sign never flips;
- `origin_contribution`: for each feature-origin group, the book's mean E17 D_s with that group's
  members removed, refitted on each recorded fold's moments at the fold's own lambda, and its
  difference from the full book's mean through the same path.

Member coverage per cell (T9's present counts) and turnover are already on the record
(`member_coverage`, `turnover`); this module does not repeat them.

These are diagnostics, never tests: nothing here enters a statistic, and nothing writes a
`research_run` row (plan 2 G11; the module imports no ledger).

Leaving a group out is exact, not an approximation: in the walker's moments (`_fit_moments`) the
finite-target count, every per-member term and every pair term depend only on their own members,
so the kept rows and columns of a fold's `gram`, `cov_y`, `mu` and `sd` are the moments the walker
would build on a stack without the group, and the solve at the fold's lambda is the fold's fit on
that stack. Only lambda is not re-chosen (the inner cross-validation is not rerun). The forecast
is built row block by row block through the `RowSource`, weighted by a row-local construction
callable and reduced to per-session D_s as it goes: no `[n, m]` forecast plane is kept per group,
and one pass over the source serves every group (each row block is read once and predicted per
group).

D_s is linear in the weights: D_s = sum_j w[s, j] * excess[s, j], with excess = live * (r - fbar_L)
depending only on the forward returns, the trade mask and L (`timing.timing_series`). So
`timing_excess` builds that plane once (one `[n, m]` float64 plane) and every group reduces
against it. Its arithmetic follows `timing_series` line by line for a daily book (one bar a
session, the only ridge_multi shape); a test pins the two equal on synthetic arrays, since
`timing.py` is in the battery's closure and is not edited to share the code.

The `weigh` callable must be row-local (row r's weights read only row r's forecast): R1
(`portfolio.rank_vol_neutral_weights` over the rows' vol) with the identity horizon rule is. A
smoothing horizon rule (kappa below 1) is not, and its caller must not stream it here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence

import numpy as np

from src.intelligence.research.combiner_multi import RowSource, _predict_rows
from src.intelligence.research.timing import MIN_HISTORY_SESSIONS

# (lo, hi, forecast rows [hi - lo, m]) -> (weights [hi - lo, m], has_position [hi - lo])
Weigh = Callable[[int, int, np.ndarray], tuple[np.ndarray, np.ndarray]]


def lambda_path(fold_lambdas: Sequence[float]) -> dict:
    """The lambda of every refit, in refit order, and how often each grid value was chosen."""
    per_refit = [float(x) for x in fold_lambdas]
    values, counts = np.unique(np.asarray(per_refit, dtype=np.float64), return_counts=True)
    return {
        "refits": len(per_refit),
        "per_refit": per_refit,
        "counts": {repr(float(v)): int(c) for v, c in zip(values, counts, strict=True)},
    }


def sign_stability(fold_weights: Sequence[np.ndarray], members: Sequence[str]) -> dict:
    """Per member, the share of consecutive refit pairs with agreeing weight signs, over the pairs
    where the member's weight is nonzero in both (None when it has no such pair); and the share of
    judged members whose sign never flips."""
    w = np.asarray(fold_weights, dtype=np.float64) if len(fold_weights) else np.zeros((0, 0))
    w = w.reshape(0, len(members)) if w.size == 0 else w
    if w.ndim != 2 or w.shape[1] != len(members):
        raise ValueError(f"weights of shape {w.shape}, {len(members)} member names")
    signs = np.sign(w)
    both = (signs[1:] != 0) & (signs[:-1] != 0)
    pairs = both.sum(axis=0)
    flips = ((signs[1:] != signs[:-1]) & both).sum(axis=0)
    judged = pairs > 0
    agreement: dict[str, float | None] = {
        name: float((pairs[j] - flips[j]) / pairs[j]) if judged[j] else None
        for j, name in enumerate(members)
    }
    n_judged = int(judged.sum())
    return {
        "agreement": agreement,
        "members_judged": n_judged,
        "never_flips_share": (
            float((judged & (flips == 0)).sum() / n_judged) if n_judged else None
        ),
    }


def timing_excess(
    fwd: np.ndarray,
    trade: np.ndarray,
    *,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
) -> tuple[np.ndarray, np.ndarray]:
    """(excess [n, m] float64, tested [n] bool) of a daily book: D_s = sum_j w[s, j] *
    excess[s, j] on the tested sessions, as `timing.timing_series` computes it."""
    if memory_sessions < 1 or min_history_sessions < 1:
        raise ValueError(
            f"memory_sessions and min_history_sessions must be positive, got "
            f"{memory_sessions} and {min_history_sessions}"
        )
    n, m = fwd.shape
    if trade.shape != (n,):
        raise ValueError(f"trade {trade.shape} does not align with fwd {fwd.shape}")
    lag = memory_sessions
    in_trade = trade[:, None]
    finite = np.isfinite(fwd) & in_trade
    r = np.where(finite, np.nan_to_num(fwd), 0.0)
    scored = np.broadcast_to(in_trade, (n, m)).any(axis=1)

    def below(values: np.ndarray) -> np.ndarray:
        """Sum over scored sessions with index below s - lag, for each session s."""
        total = np.cumsum(np.where(scored.reshape(-1, *[1] * (values.ndim - 1)), values, 0), axis=0)
        out = np.zeros(total.shape)
        out[lag + 1 :] = total[: n - lag - 1]
        return out

    prior_sessions = np.concatenate([[0], np.cumsum(scored)[:-1]])
    tested = (
        scored
        & (prior_sessions >= max(warmup_sessions, 1))
        & (below(scored.astype(np.float64)) >= min_history_sessions)
    )
    excess = np.zeros((n, m))
    rows = np.flatnonzero(tested)
    if rows.size:
        count = below(finite.astype(np.float64))[rows]
        with np.errstate(invalid="ignore", divide="ignore"):
            fbar = np.where(count > 0, below(r)[rows] / count, 0.0)
        live = finite[rows] & (count >= min_history_sessions)
        excess[rows] = np.where(live, r[rows] - fbar, 0.0)
    return excess, tested


def session_series(
    weights: np.ndarray,
    excess: np.ndarray,
    tested: np.ndarray,
    rows: tuple[int, int] | None = None,
) -> np.ndarray:
    """D_s over `rows` (default every row) from position weights (zero where a row holds no
    position), NaN on the sessions that are not tested."""
    lo, hi = rows if rows is not None else (0, len(weights))
    d = (weights * excess[lo:hi]).sum(axis=1)
    return np.where(tested[lo:hi], d, np.nan)


def _fits(moments: Sequence[dict], keep: np.ndarray) -> list:
    """(p, q, mu, sd, b) of each recorded fold on the members in `keep`, b None where the refit at
    the fold's lambda is not finite or no member is kept."""
    fits = []
    eye = np.eye(int(keep.sum()))
    for fold in moments:
        b = None
        if keep.any():
            gram = fold["gram"][np.ix_(keep, keep)]
            b = np.linalg.solve(gram + fold["lam"] * eye, fold["cov_y"][keep])
            b = b if np.all(np.isfinite(b)) else None
        fits.append((fold["p"], fold["q"], fold["mu"][keep], fold["sd"][keep], b))
    return fits


def forecast_blocks(
    source: RowSource,
    moments: Sequence[dict],
    keeps: Sequence[np.ndarray],
    *,
    n: int,
    min_members: int,
    block_rows: int,
) -> Iterator[tuple[int, int, list[np.ndarray]]]:
    """(lo, hi, [forecast rows [hi - lo, m] per keep mask]) over [0, n) in blocks of
    `block_rows`, each source row read once for every mask: each recorded fold's forecast on the
    members a mask keeps, refitted on the fold's moments at its own lambda; NaN where no recorded
    fold forecasts, where a fold's refit is not finite, and where a cell holds fewer than
    `min_members` kept members."""
    if block_rows < 1:
        raise ValueError(f"block_rows must be positive: {block_rows}")
    _, m, k = source.shape
    masks = [np.asarray(keep, dtype=bool) for keep in keeps]
    if any(mask.shape != (k,) for mask in masks):
        raise ValueError(f"every keep mask is [K] = [{k}]")
    fits = [_fits(moments, mask) for mask in masks]
    for lo in range(0, n, block_rows):
        hi = min(n, lo + block_rows)
        outs = [np.full((hi - lo, m), np.nan) for _ in masks]
        for f, fold in enumerate(moments):
            a, z = max(lo, fold["p"]), min(hi, fold["q"])
            if a >= z or all(fit[f][4] is None for fit in fits):
                continue
            rows = np.asarray(source.rows(a, z))
            for mask, fit, out in zip(masks, fits, outs, strict=True):
                _, _, mu, sd, b = fit[f]
                if b is not None:
                    out[a - lo : z - lo] = _predict_rows(rows[..., mask], mu, sd, b, min_members)
        yield lo, hi, outs


def streamed_means(
    source: RowSource,
    moments: Sequence[dict],
    keeps: Sequence[np.ndarray],
    *,
    weigh: Weigh,
    excess: np.ndarray,
    tested: np.ndarray,
    min_members: int,
    block_rows: int,
) -> list[float]:
    """The mean D_s over the tested sessions of the book on the members each mask keeps (NaN when
    no session is tested), streamed block by block in one pass over the source."""
    n = len(tested)
    totals = [0.0] * len(keeps)
    for lo, hi, forecasts in forecast_blocks(
        source, moments, keeps, n=n, min_members=min_members, block_rows=block_rows
    ):
        for i, forecast in enumerate(forecasts):
            w, has_position = weigh(lo, hi, forecast)
            d = session_series(np.where(has_position[:, None], w, 0.0), excess, tested, (lo, hi))
            totals[i] += float(np.nansum(d))
    tested_n = int(tested.sum())
    return [t / tested_n if tested_n else float("nan") for t in totals]


def origin_contribution(
    source: RowSource,
    moments: Sequence[dict],
    origins: Sequence[str],
    *,
    weigh: Weigh,
    excess: np.ndarray,
    tested: np.ndarray,
    min_members: int,
    block_rows: int,
) -> dict:
    """For each origin group (`origins` is each stack column's origin, in stack order): the mean
    D_s without the group's members and the full mean less it (the group's contribution). One
    pass over the source serves the full book and every group."""
    k = source.shape[2]
    if len(origins) != k:
        raise ValueError(f"{len(origins)} origins for {k} stack columns")
    labels = np.asarray(origins, dtype=object)
    groups = sorted(set(origins))
    keeps = [np.ones(k, dtype=bool), *(labels != g for g in groups)]
    full, *without = streamed_means(
        source,
        moments,
        keeps,
        weigh=weigh,
        excess=excess,
        tested=tested,
        min_members=min_members,
        block_rows=block_rows,
    )
    return {
        "full_mean": full,
        "tested_sessions": int(tested.sum()),
        "groups": {
            g: {
                "members": int((labels == g).sum()),
                "mean_without": w,
                "contribution": full - w,
            }
            for g, w in zip(groups, without, strict=True)
        },
    }
