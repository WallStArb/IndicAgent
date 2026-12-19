---
status: deferred
gate: "the first regime-conditioned family is registered (lead ruling 2026-12-01)"
priority: P3
filed: 2026-07-12
source: todo 026 P2a, split out after verifying it's the one item in 026 with no
  fork and no fix landed anywhere else
---

# Multi-seed HMM restart, keep best log-likelihood (todo 026 P2a)

**Restart mechanism built 2026-07-31** — `alpha.hmm.n_restarts` APR key (migration 277,
default 1, byte-identical to prior single-seed behavior at default) and the multi-seed loop
in `regime_writer.py` are in, with tests proving both the default-preserving property and
best-log-likelihood selection on synthetic seeds. Remaining scope: the empirical
before/after validation (log-likelihood + label-agreement delta on a few real symbols) and
any corpus-wide rollout decision — deliberately not attempted here, needs live corpus
compute time this session avoided touching.

## Gap

`regime_writer.py:513-547` fits `GaussianHMM` with a single fixed seed
(`alpha.hmm.random_state`, APR default 42). On EM non-convergence it retries **once, same
seed, doubled `n_iter`** (`retry_model` at line 531) — this is a convergence retry, not a
multi-seed-restart-and-keep-best-log-likelihood strategy. GaussianHMM's EM objective is
non-convex; a single seed (even a converged one) can land in a worse local optimum than a
different seed would find, and there is currently no way to know whether that's happening.

No seed-stability check exists either (the related, but distinct, todo 034 secondary
finding): nothing compares label agreement or log-likelihood spread across multiple seeds
to flag a fit as brittle. Note: that specific check is scoped separately, bundled into
todo 026's gated P4a work (rolling refit) and into todo 036's proposed
`RegimeModelIntegrityMonitor` (closed 2026-09-27, superseded; seed-stability folded here) — this todo is narrower, just the fit-time
restart-and-keep-best mechanism itself.

## Proposed scope

Fit with `alpha.hmm.n_restarts` (new APR key, default 3-5) different seeds derived
deterministically from `hmm_random_state` (e.g. `hmm_random_state + i`, keeps the
existing hashlib-safe deterministic-per-symbol RNG property from the HMM improvement
plan), keep the model with the highest converged log-likelihood. Replaces the current
single-retry-on-non-convergence block, not additive to it — the multi-seed loop
subsumes the retry case (a seed that doesn't converge simply loses on log-likelihood
to one that does).

## Not yet done

Nothing built yet. No empirical evidence current single-seed fits are landing in bad
local optima — this is a robustness gap, not a proven bug, so scope any fix to the
restart mechanism itself and measure before/after log-likelihood + label-agreement
delta on a few symbols before rolling out corpus-wide.

## References

- `.planning/todos/deferred/026-hmm-regime-audit-optimization.md` — original P2a finding,
  this todo's source
- `.planning/todos/completed/034-hmm-walk-forward-refit.md` — where the seed-stability
  check idea originated (folded into 026, not the same item as this todo)
- `.planning/todos/completed/036-regime-model-integrity-monitor.md` — proposed runtime
  monitor that would consume a seed-stability score; closed 2026-09-27 (superseded, phase 188 owns monitoring)
- `services/regime_writer.py:513-547` — current single-seed fit + convergence-retry code

## Triage 2026-09-26 (backlog review with the owner)

Fold into the 248 refit: decide `alpha.hmm.n_restarts` before the refit (measure log-likelihood and label agreement on a few symbols), not after.

## Note 2026-09-30 (plan 186-13)

The single-fit `n_restarts` path and the `alpha.hmm.n_restarts` key are deleted (walk-forward is the
only mode). The multi-seed question now applies per walk-forward segment: each segment's fit is
still one seed with a same-seed doubled-`n_iter` retry (`_walk_forward_hmm_full`). It stays pending.


## Status 2026-12-01 (measured; build deferred, trigger-based; lead f9 ruling)

Measured read-only with `scripts/ops/ops_hmm_prior_seed_measure.py` (deleted 2026-12-19 as unreferenced; recover it from git history before the last commit that held it, `git log --diff-filter=D -- scripts/ops/ops_hmm_prior_seed_measure.py`) (1d, the kernel's own fit on real bars from each name's proven start, 5 seeds `hmm_random_state + i`, first and last walk-forward segment of 51 series from 26 names; report `logs/lead/prep-687-108.md`):

- Another seed finds a better training log-likelihood (over 1e-6 per bar) in 61 percent of first segments and 43 percent of last segments (median gap 0.023 and 1e-6 per bar; p90 0.39 and 0.18).
- More than 5 percent of the segment's bars get a different label under the best-likelihood seed in 51 percent of first segments and 30 percent of last segments (mean disagreement 29 and 19 percent). Every fit converged.
- So fixed-seed regime labels are seed-brittle. A higher likelihood is not proof of a better regime, and nothing counted reads a regime-origin column yet (ledger 2026-11-25c). The occupation gate is not applied to the compared decodes.

Ruling: `alpha.hmm.n_restarts` (migration 277) stays at 1. Trigger: the first regime-conditioned family being registered. It then lands at the next re-pin with a methodology-change entry and a regime-column recompute: 5 restarts at 1d, a measured value at 1h and 15m, 5m only after a timed fit (1d fits cost about 0.2 s each; intraday cost is unmeasured). Not claimable until the trigger fires.

Caveats: a 1d sample of 26 names; 5m and the other intraday timeframes are unmeasured (fit cost and segment count are far larger there). The last-segment decodes in the measure use the stationary prior, where production seeds the last segment from the previous label, so the leading bars (up to the hold length) mix in a prior effect. A higher likelihood is not a better regime, and the occupation gate is not applied to these decodes.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Walk-forward HMM fits one seed per segment. Measured 2026-12-01 (1d, 51 series): another seed beats the production seed's likelihood in 61 percent of first and 43 percent of last segments, and more than 5 percent of bars relabel in 51 and 30 percent: fixed-seed labels are seed-brittle. Build deferred, trigger-based (the first regime-conditioned family registered); then it lands at a re-pin with a methodology-change entry and a regime recompute; `alpha.hmm.n_restarts` stays 1. Not claimable. Re-pin batch step 5 (todo 723).
