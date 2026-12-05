# MeasurementEngine — Where the Unification Actually Stands

**Status:** Closed research verdict. The v2.x measurement chain this doc analyzed
(`services/ic_engine.py`, `ensemble_ic_engine.py`, `ensemble_trainer.py`,
`feature_ic_scores`, `alpha_ensemble_ic`) was deleted in phase 186; the measured chain
is the v3.5 pipeline. This page keeps the verdict and its transferable ideas.
**Current design:** [Unified research-to-production design](../plans/2026-09-26-unified-research-to-production-design.md), section 11 (measurement: proposer, IC term structure, member monitoring, S6 ledger).
**Decision:** unification landed on the D1 fallback: a shared kernel, separate tables
and separate services; config unification was the one cheap remaining refactor; table
merges (`predictor_ic_scores`, D11) and service merges stay deferred behind named
triggers. The service-merge trigger is a new measurement grain, not a row count.

Ideas worth keeping:

- Land shared computation in a sibling kernel module, not inside one engine (0b
  shrinkage shipped this way); a shared module with no live-service consumer is a
  standalone script until re-verified.
- Config fallbacks drift silently across sibling engines; verify against `config_state`
  and cite line numbers with a date.
- The measurement gaps that outrank unification (grain, coverage, term structure) are
  the questions the unified design's measure stage now owns.
- The cross-sectional rank IC addendum (cross_sectional_relative_value falsification
  mode) remains the reference for that discussion.
- Verify who actually consumes a module's output before citing a consumer; the 2026-07-06
  review corrected a wrong `ensemble_trainer.py` citation.

Full text as of commit 007deb2d6.
