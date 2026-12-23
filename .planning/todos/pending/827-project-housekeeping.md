---
objective: O3
status: pending
priority: P2
filed: 2026-12-23
source: owner, relayed by the chief about 02:05Z 2026-12-23
claimable: true
---

# Project housekeeping: worktrees, branches, logs, dead code, memory

Owner: "you need to start doing serious project housekeeping worktrees logs dead code things no longer needed old memory sumnarized consoldated deketed if not necessary". Rule: `CLAUDE.md` "Cleanup (owner 2026-12-05)".

End state: only what the future state needs is kept. Ideas worth keeping are summarized first.

Scope, checkable, one area per pass, listing before deleting:

- [ ] Worktrees and branches (local and remote): remove merged and abandoned ones; list each unmerged one with a ruling from the lead.
- [ ] `logs/`: delete old run logs and scratch; keep what a ledger entry, gate, plan or todo cites (check by search before deleting).
- [ ] Memory: merge and shorten; delete resolved lane and handoff notes; keep the index under its limit.
- [ ] Dead code, scripts and tests of deleted logic: measure reachability first; anything in a fingerprinted or pinned closure waits until E17, Part C and the 442 read are done.
- [ ] Old documents belong to todo 826, not here.

Guards: never a live or locked worktree, a dirty or unmerged one without a ruling, a running job's inputs (E17 worktree and logs, the tape pull and its worktree and data), frozen captures, or anything a ledger entry cites. No data is deleted under this todo: the owner's words do not cover it.

Report: what was removed with counts and sizes, and what was kept and why.
