# Real-panel gate for launcher, column-screen and open_tf diffs (dropped)

**Date:** 2026-12-02. **Outcome:** not built; todo 726 dropped in the 2026-12-13 triage (new gate tooling with no named blocker, against compute over rehearsal).

**Idea worth keeping:** two guards passed unit tests on hand-fed values and failed on their first live run (`idle_session_timeout` after a long `open_tf` build; the column screen's dividend_yield guard comparing stored rows with bars, fixed in 2d30e83ca). If that shape recurs, run the pilot column screen and the first `open_tf` chunk on a small fixed name set in `tools/gate.py`.

Full text: `git log --follow -- docs/plans/2026-12-02-real-panel-gate-design.md`.
