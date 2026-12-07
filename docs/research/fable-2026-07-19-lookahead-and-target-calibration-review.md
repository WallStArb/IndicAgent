# Lookahead gradient and return-target calibration review (stub)

Date: 2026-07-19 (Q1 addendum 2026-07-20). Status: answered; the IC-engine chain it measured was deleted in phase 186, the findings stand as methodology. Full text: git history before this commit.

Q1, the lookahead gradient. Uniform bar-count lookaheads (1/5/20/60 on every timeframe) collide with the intraday same-session completeness gate. Measured completeness of `executable_open_to_open` forward returns:

| tf | fast(1) | mid(5) | slow(20) | extended(60) |
|---|---|---|---|---|
| 5m | 0.972 | 0.917 | 0.713 | 0.196 |
| 15m | 0.920 | 0.762 | 0.182 | 0.000 |
| 1h | 0.689 | 0.077 | 0.000 | 0.000 |
| 1d | 1.000 | 0.999 | 0.995 | 0.985 |

Cells with rows but low completeness are the silent-wrong-answer case (a "morning entries only" population). Day-denominated temporal parameters must scale per tf.
Full-corpus, stride-corrected confirmation: the horizon-response diagnostic had no stride (overlapping returns), which faked a flat 1d CI; fixed with stride = max(5, horizon). At 1d every horizon >= 20 has IC/CI < 1 (median |IC| 0.0076 vs half-width 0.0155 at 20; 0.0175 vs 0.0271 at 60), so the 60-bar tier is not measurable. 5m h=66 is excluded on population (first ~12 bars only); 1h h=4 is flat with 22.5% completeness.
Confirmed per-tf grid (fast/mid/slow/extended), to pre-register at the next corpus rebuild: 5m 1/6/12/39; 15m 1/2/5/10; 1h 1/2/-/-; 1d 1/2/5/10. A tf with no tier is absent from that family by design, not via empty cells. Intraday extended stays session-bounded (an overnight-inclusive return type would be a target-definition change).

Q2, 091 residual (21% SUSPECT, 4 of 19 cells). Cause: dependence length exceeds the bootstrap block size, about 4x for `ctf_momentum` (tau ~300 bars vs block 78 on 5m) up to about 750x for `flight_quality` at 1h (macro divergence, months-scale). No block size rescues the latter. Close-out: a dependence-length diagnostic (integrated tau per feature and tf, once per corpus run) writing a lower-trust flag when tau materially exceeds block size; do not close 091 without the flag.

Q3, Component F (vol-normalized target A/B). Q3a: the vol-side BH-FDR must pool into one family across the run (per-stratum families inflated `vol_only` as a correction-strength artifact); the aggregate verdict is conditioned on a stratum reliability floor (`n_independent`). The `1d/high_bull/extended` rank-correlation collapse (-0.0400, others 0.41-0.83) is effective-N attenuation, not a vol-normalization disagreement. Q3b: entanglement with the lookahead grid is resolved by conditioning, not sequencing.

Outcome: ledger addendum in `docs/plans/methodology-change-ledger.md` (Component F, E8); per-tf grid cells in migration 269 lineage.
