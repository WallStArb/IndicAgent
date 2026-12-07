# Ensemble-variant winner's curse: peer-group decision for OQ7 (stub)

Date: 2026-07-09. Status: decided and pre-registered; the ensemble chain it served was deleted in phase 186. Full text: git history before this commit.

Question (measurement-ic-engine OQ7, todo 069): which peer group should the winning ensemble weighting variant's IC shrink toward before `ops_ensemble_weight_compare.py` renders a verdict.

Decision: no shrinkage peer group at ensemble-variant grain; `shrink_ic()` stays a feature-grain tool. Reasons:
- Selection here is a pairwise champion-vs-challenger CI ordering per stratum (win iff challenger `ic_ci_lower` > champion `ic_ci_upper` and walk-forward stable), not a k-way argmax. The decision does not consume the point estimate, so shrinking it changes no verdict.
- Non-overlap of two 95% CIs needs a gap of about 3.92 SE against 2.77 SE for a 5% z-test, so about p < 0.006 per stratum, and positively correlated errors on identical data make it stricter still.
- With 2 comparands the leave-one-out prior is the loser's own noisy IC; the variants are neither exchangeable nor independently measured. Cross-strata pooling answers a different question (per-stratum noise, not variant selection).

Biases that remain, and the instrument chosen for each:
- Across-strata multiplicity (about 36 strata, roughly 0.2 expected false WINs, about 20% chance of one): per-stratum paired-difference p-value plus BH-FDR across the strata of a run; WIN = D-10 and BH survival. Pre-registered before the first E1/E2 judgment; the implementing commit carries a methodology-change-ledger entry (the E4 clean pattern).
- Post-selection reporting bias: the citable in-sample number is `ic_ci_lower`; the unbiased estimate is the OOS measurement per `docs/plans/OOS-EVAL-PROTOCOL.md`, required before the champion's IC enters any cost-hurdle, Kelly or promotion chain. The D-15 caveat narrows to "OOS confirmation pending" once the BH step lands.
- Sequential-ladder multiplicity (E1/E2/E3/E4 rounds): each round appends a ledger entry; each OOS confirmation prefers holdout data not previously cited for a promotion claim.

Revisit triggers: a real population of 5+ simultaneous variants (hierarchical shrinkage becomes viable); Bayesian averaging over 3+ variants (dissolves champion selection); measured OOS IC systematically below `ic_ci_lower` (formal post-selection inference); the stratum family growing well past 36 cells; any relaxation of the D-10 rule (re-derive the reporting rule).

Outcome: BH-FDR alpha seeded by migration 204; kernel helper in `src/intelligence/statistics/ic_math.py`; ledger entry in `docs/plans/methodology-change-ledger.md` (todo 069).
