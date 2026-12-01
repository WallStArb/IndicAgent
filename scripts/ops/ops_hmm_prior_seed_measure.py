"""Read-only measure for todos 687 (the stationary prior of an absorbing fitted chain) and 108
(multi-seed HMM restart). Writes nothing: bars are read through the tradeable view in a read-only
session and the report goes to stdout as JSON.

For a deterministic sample of 1d series and both regime families (trend, volatility) it runs the
kernel's own pieces (`_walk_forward_hmm_full`, `_fit_with_retry`, `_alpha_pass_jit`) on the real
bars with the live APR values:

687: of the first segment's fit (the only place a series starts from the stationary prior, with
the segments after a fit failure): is the fitted chain reducible (a row with self-transition
within 1e-6 of 1 and a stationary component under 1e-12)? how many bars does the label differ
from the same segment decoded with a uniform prior, and does bar 0 differ? how many walk-forward
segments seed from the stationary prior (the first, plus those after a failed fit)?

108: refit the first and last segment with `n_seeds` seeds (hmm_random_state + i): the spread
of the training log-likelihood per bar, how often another seed beats the production seed, and
the share of the segment's bars whose label differs between the production seed's decode and
the best-likelihood seed's decode.

One core, nice it; 1d only (cheap). Run:
  nice -n 19 .venv/bin/python scripts/ops/ops_hmm_prior_seed_measure.py --names 24 > report.json
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
import psycopg
from sklearn.preprocessing import StandardScaler

project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root))

from services.backfill_feature_factory import (
    _fetch_bars_from_db,
    default_data_horizon,
)  # noqa: E402
from services.batch_support.db import load_config_service_sync  # noqa: E402
from services.corpus_universe import corpus_universe  # noqa: E402
from src.config.settings import get_settings  # noqa: E402
from src.intelligence.features.kernels import _hmm  # noqa: E402

TF = "1d"
EPS_ABSORBING = 1e-6
EPS_STATIONARY = 1e-12


def _segment_inputs(obs: np.ndarray, params, spec) -> tuple[int, int, str, int, np.ndarray] | None:
    """(boundary, seg_end, covariance type, n_components, scaled training slice) of the first
    segment, exactly as `_walk_forward_hmm_full` forms it; None when the series has no boundary."""
    n_components, cov_type = spec.model_fields(params)
    refit_every, warmup = params.walk_forward_schedule(TF)
    boundary = max(warmup, n_components * params.hmm_min_obs_factor)
    if boundary >= len(obs):
        return None
    return boundary, min(boundary + refit_every, len(obs)), cov_type, n_components, obs[:boundary]


def _decode(model, scaler, obs_seg, cov_type, ridge, vocab, min_hold, prior):
    label_map = _hmm._build_label_map(model.means_, vocab=vocab)
    log_emit = _hmm._compute_log_emit(
        scaler.transform(obs_seg), model.means_, model.covars_, cov_type, ridge
    )
    log_a = np.log(np.maximum(model.transmat_, 1e-300))
    raw, _ = _hmm._alpha_pass_jit(log_emit, log_a, prior)
    states = _hmm._smooth_states(raw, min_hold)
    return np.array([label_map[int(s)] for s in states])


def _first_diff_run(a: np.ndarray, b: np.ndarray) -> int:
    """Length of the run of differing labels starting at bar 0."""
    differ = a != b
    return int(len(differ) if differ.all() else np.argmin(differ)) if differ[:1].any() else 0


def measure_series(obs: np.ndarray, params, spec, n_seeds: int) -> dict:
    out: dict = {}
    inputs = _segment_inputs(obs, params, spec)
    if inputs is None:
        return {"status": "no_boundary"}
    boundary, seg_end, cov_type, k, train = inputs
    n_train = len(train)
    scaler = StandardScaler()
    train_scaled = scaler.fit_transform(train)
    eff_cov = cov_type if n_train >= params.hmm_full_cov_min_obs else "diag"
    ridge = params.hmm_covariance_ridge
    min_hold = params.hmm_min_hold_bars
    seg = obs[boundary:seg_end]

    # 687: the first segment seeds from the stationary prior
    try:
        model, converged = _hmm._fit_with_retry(
            train_scaled, k, eff_cov, params.hmm_n_iter, params.hmm_random_state
        )
    except ValueError as error:
        return {"status": "fit_failed", "error": str(error)[:120]}
    a = model.transmat_
    stationary = _hmm._stationary_distribution(a)
    reducible = bool(
        (np.diag(a) >= 1 - EPS_ABSORBING).any() and (stationary < EPS_STATIONARY).any()
    )
    lab_stat = _decode(model, scaler, seg, eff_cov, ridge, spec.vocab, min_hold, stationary)
    lab_unif = _decode(model, scaler, seg, eff_cov, ridge, spec.vocab, min_hold, np.full(k, 1 / k))
    diff = lab_stat != lab_unif
    out["687"] = {
        "converged": bool(converged),
        "reducible": reducible,
        "min_stationary": float(stationary.min()),
        "segment_bars": len(seg),
        "bars_label_differs_stationary_vs_uniform": int(diff.sum()),
        "bar0_differs": bool(diff[0]),
        "leading_run": _first_diff_run(lab_stat, lab_unif),
    }

    # 108: the same fit under n_seeds seeds, on the first and the last segment
    def spread(start: int, end: int) -> dict:
        tr = obs[:start]
        sc = StandardScaler()
        tr_s = sc.fit_transform(tr)
        ec = cov_type if len(tr_s) >= params.hmm_full_cov_min_obs else "diag"
        fits = []
        for i in range(n_seeds):
            try:
                m, conv = _hmm._fit_with_retry(
                    tr_s, k, ec, params.hmm_n_iter, params.hmm_random_state + i
                )
            except ValueError:
                continue
            fits.append((float(m.score(tr_s)) / len(tr_s), bool(conv), i, m))
        if len(fits) < 2 or fits[0][2] != 0:
            return {"status": "too_few_fits"}
        best = max(fits, key=lambda f: f[0])
        seg_obs = obs[start:end]
        lab = {}
        for ll, _c, i, m in fits:
            lab[i] = _decode(
                m,
                sc,
                seg_obs,
                ec,
                ridge,
                spec.vocab,
                min_hold,
                _hmm._stationary_distribution(m.transmat_),
            )
        lls = [f[0] for f in fits]
        return {
            "n_fits": len(fits),
            "ll_per_bar_seed0": fits[0][0],
            "ll_spread_per_bar": max(lls) - min(lls),
            "best_minus_seed0_per_bar": best[0] - fits[0][0],
            "best_seed": best[2],
            "labels_differ_share_best_vs_seed0": float((lab[best[2]] != lab[0]).mean()),
            "converged_share": float(np.mean([f[1] for f in fits])),
        }

    refit_every, _w = params.walk_forward_schedule(TF)
    out["108_first"] = spread(boundary, seg_end)
    last_start = boundary + ((len(obs) - boundary - 1) // refit_every) * refit_every
    out["108_last"] = spread(last_start, len(obs)) if last_start > boundary else {"status": "same"}
    return out


def walk_counts(obs: np.ndarray, params, spec) -> dict:
    n_components, cov_type = spec.model_fields(params)
    refit_every, warmup = params.walk_forward_schedule(TF)
    with _hmm.pinned_blas_threads():
        segs = _hmm._walk_forward_hmm_full(
            obs, n_components, cov_type, params.hmm_n_iter, params.hmm_random_state, refit_every,
            warmup, params.hmm_min_hold_bars, params.hmm_full_cov_min_obs,
            params.hmm_min_state_occupation, vocab=spec.vocab,
            min_obs_factor=params.hmm_min_obs_factor, covariance_ridge=params.hmm_covariance_ridge,
        )  # fmt: skip
    failed = [s["gate_info"].get("reason") == "fit_failed" for s in segs]
    stationary_seeds = 1 + sum(failed[:-1]) if segs else 0  # the first, and each after a failure
    return {
        "segments": len(segs),
        "fit_failed": int(sum(failed)),
        "stationary_seeded_segments": int(stationary_seeds),
        "degenerate_or_unconverged": int(
            sum(1 for s in segs if s["is_degenerate"] or not s["converged"])
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--names", type=int, default=24)
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--sample-seed", type=int, default=7)
    parser.add_argument("--no-walk", action="store_true", help="skip the full walk-forward counts")
    args = parser.parse_args()
    report: dict = {"series": [], "tf": TF}
    with psycopg.connect(get_settings().database_url) as conn:
        conn.execute("SET default_transaction_read_only = on")
        cfg = load_config_service_sync(conn)
        params = _hmm.HmmConfig.from_values(cfg.get_sync)
        block_rows = _hmm.load_rolling_block_rows(cfg.get_sync)
        horizon = default_data_horizon()
        names = [c.symbol for c in corpus_universe(conn)]
        sample = sorted(random.Random(args.sample_seed).sample(names, min(args.names, len(names))))
        for symbol in sample:
            bars = _fetch_bars_from_db(conn, symbol, TF, until=horizon)
            if len(bars) < 400:
                report["series"].append({"symbol": symbol, "status": "short", "bars": len(bars)})
                continue
            close = np.array([float(b["close"]) for b in bars])
            volume = np.array([float(b.get("volume") or 0.0) for b in bars])
            for fam, spec in _hmm.FAMILY_SPECS.items():
                obs, _valid = spec.build_observations(close, volume, params, block_rows)
                entry = {"symbol": symbol, "family": fam, "bars": len(bars), "obs": len(obs)}
                if len(obs):
                    with (
                        _hmm.pinned_blas_threads()
                    ):  # one BLAS thread is part of the kernel's definition
                        entry.update(measure_series(obs, params, spec, args.seeds))
                    if not args.no_walk:
                        entry["walk"] = walk_counts(obs, params, spec)
                report["series"].append(entry)
                print(f"measured {symbol} {fam}", file=sys.stderr, flush=True)
        conn.rollback()
    json.dump(report, sys.stdout, indent=1, default=float)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
