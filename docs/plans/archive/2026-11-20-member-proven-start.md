# Member proven start and the stage 2 data gate (archived)

Date: 2026-11-20 (the s8 investigation, todo 609). Archived 2026-12-05.
Outcome: fixes A and B landed (the gate read translates the raw kind; `member_proven_start` and
`ops_member_history_audit --apply`); the member history audit is clean with 0 findings, and proven
starts are written for 11,163 inactive members (STATE, 2026-11-24 truth pass). The 11,163 without
a start were the inactive members the active-only verdict never judged; the gate's 5m failure was
a kind-label defect, not an unloaded tier.

Ideas kept:

- A proven start needs a writer that judges dead names too: an active-universe verdict cannot
  certify members that are inactive by design.
- The gate shares one store with the rebuild (`integrity_monitor` `proven_start_1d` facts), so the
  gate and the rebuild cannot disagree about where a name's history begins.
- A kind-label defect presents as an unloaded tier: check the raw kind translation before
  concluding data is missing.

Full text: git history, `docs/plans/2026-11-20-member-proven-start.md` as of `e2e6dbac2`.
