# Sensitivity x regime interaction primitives (stub)

Status: stub 2026-12-18. The 321-line idea (Fable rigor pass 2026-09-18, never run) is carried into
`docs/plans/archive/2026-12-18-rolling-beta-regime-interaction-prereg-draft.md`, which holds the test design.
The full prior text is in git history (`git log --follow -- docs/ideas/signal-sensitivity-regime-interaction-primitives.md`).
This path stays because `docs/research/construction-verdict-ledger.md` cites it ("revision required after its 2026-09-18 review").

## Idea worth keeping

A per-instrument sensitivity (beta to a macro proxy) and a market-level state (the regime of that same proxy) were measured by
separate pipelines and never multiplied. The interaction (beta times state) needs no new measurement. Candidate pairs were
rates (TLT beta x curve state), credit (HYG-IEF x credit state), equity (SPY beta or realized-vol sensitivity x vol state) and
dollar (UUP x dollar state).

## Findings that still bind a test

1. Point in time. The ITR `instrument_tags` loading was overwritten in place on each calibration run, so one loading per
   (symbol, tag) existed at any moment. Joining today's loading to a 2019 state is a structural lookahead. A test must use a
   rolling per-bar beta (the `equity_beta_z` and `rate_beta_z` features, rolling OLS vs SPY and TLT), never a stored tag loading.
2. Confounding, not small-sample noise, was the demonstrated failure. Empirical tag loadings carried common-beta artifacts
   (SPY tagged with a uranium sensitivity at passes_fdr true); filtering on significance removed none of 144 routing collisions.
   Peer-mean shrinkage does not cure a shared-factor confound; orthogonalizing the target factor against a control set first does
   (todo 380 design, reviewed by three outside reviewers).
3. The per-bar rolling beta features and the tag loadings measured the same quantity twice. Use the per-bar features only.
4. The regime join reads the group state once per (group, timeframe, timestamp) as a broadcast lookup, not a per-row DB call.

## Not carried

The ITR tag consumers, the `ic_engine` routing patch and the old shrinkage module notes describe code on the removed ensemble
chain. The SSFI cross-reference (`docs/ideas/from-ssfi/signal-factor-sensitivity-cross-asset.md`, kept intact) holds the
cross-asset hierarchy.
