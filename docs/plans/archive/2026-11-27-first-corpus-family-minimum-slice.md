# First corpus family on stored 1d columns: the minimum slice (archived)

Date: 2026-11-27 (indicagent-b9 for the lead). Archived 2026-12-05.
Outcome: the build landed with todo 669 (99a1b527c, migration 624: the persistent h5 route, plain
StepM attests every 1d horizon, `select_books` refuses an unattested horizon); the statistic work
the note's correction asked for is `src/intelligence/statistics/stepm_persistent.py` with its
`null_battery_persistent_h5_stepm` attestation, both on main. Open: the battery runs and the
route's admission (todo 669); the daily residual gating cells are todo 731. The family that uses
the slice first is H-B (`docs/plans/archive/2026-12-18-low-risk-family-prereg-draft.md`); the rules that bind
every family are in `docs/plans/2026-11-24-family-order-after-1d-corpus.md`.

Ideas kept:

- Build the shared route once: the horizon-5 stored-1d route, its battery cells and the selection
  statistic are a cost every corpus family pays, so they are one build, not one per family.
- Selection uses the statistic the member is certified on (ruled 2026-11-27): the record statistic
  and the StepM selection statistic are certified separately; a battery pass for the member is not
  a pass for the selection.
- One route at a time: certificates for horizons or source timeframes no family uses are deleted,
  not built; a column the sweep proposes gets its certificate when a family is written for it.

Full text: git history, `docs/plans/2026-11-27-first-corpus-family-minimum-slice.md` as of
`e2e6dbac2`.
