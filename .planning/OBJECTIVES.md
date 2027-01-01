# Objectives

**Status:** active (owner confirmed 2026-11-28 in the lead session; seeded 2026-11-27 from goals the owner already stated)

The owner owns this file: the owner sets, reorders, confirms and retires objectives. The lead proposes changes in a commit for the owner to accept and turns each objective into todos (PLANNING-SYSTEM.md, "Objectives"). Every todo numbered above 687 names one objective id in its frontmatter (`objective: O1`); `tests/unit/test_todo_priorities_link_integrity.py` holds that the id is one of the rows below.

Status values: `draft` (seeded, awaiting the owner), `active`, `done`, `retired`. An id is never reused.

| Id | Outcome | Done when | Constraints and vetoes | Priority | Status | Source |
|---|---|---|---|---|---|---|
| O1 | Hypotheses on features, signals, regimes and factors are tested fast and counted honestly, to find statistically significant edge that survives costs. | The counted answer is read for every timeframe: each attempt is declared before its record, passes its StepM battery, and has a ledger result entry per timeframe. 1d is done (run `9e302e3b`); 1h, 15m and 5m remain. | No real-data test or corpus compute before the data gate passes for its scope (E21); every look counted, selection by StepM; costs never enter a test statistic; a tradeable daily book comes before intraday (owner 2026-12-24); price and time data strategies come before fundamentals and filings (owner 2026-12-25); `tools/gate.py`'s capture replay bit-identical after research or statistics edits; the owner rules on ledger vetoes (for example todo 547). | 1 | active | CLAUDE.md "Goal (owner 2026-10-28)"; STATE.md strategic plan (owner rule 2026-10-30, 2026-11-04); done-criterion confirmed by the owner 2026-12-24, relayed by the chief at 21:35 EST ("yes to both and use opus to recine abswers abd begacior") |
| O2 | The compute universe's data is optimal, so the feature and IC work can start and its results are believable. | The data gate passes at every scope a counted test reads (scope 1d passes since 2026-11-21; 1h and 5m wait on the scope-all rerun), with no material defect left (a split-shaped or wrong-scale break in a name-year the compute reads) and the rest disclosed with class counts. | Gates by materiality, not completeness (owner 2026-11-20); raw is permanent and last-wins (528); Massive is the yardstick; low-value names get no more effort (owner 2026-11-15); what Massive serves us, except full trades and quotes, is captured and verified on both hosts before the plan ends 2027-01-09, or has a written reason. | 2 | active | STATE.md "Goal (owner 2026-11-15)"; CLAUDE.md "Data gates are by materiality" (owner 2026-11-20) |
| O3 | The harness improves on evidence: the owner gives objectives, the lead turns them into tasks and assigns the workers, and no session waits for the owner to start it. | Ongoing; judged at each monthly retro: owner interventions and idle session time fall while critical-path landings hold (signals from `logs/harness/signals.jsonl` and `tools/code_health.py`), and the kept share of harness changes is reported. | Owner veto on CLAUDE.md and anything irreversible or outward-facing; no session changes its own permissions, hooks or sandbox; harness changes pass the Done-Coding SOP and an independent review. | 3 | active | `docs/foundation/harness-improvement-sop.md` (owner ruling 2026-11-27); owner ruling 2026-11-27 on objectives; spawning dropped 2026-12-31 (`spawn yes`) |
| O4 | The system trades personal live capital on edge that has survived out-of-sample proof. | A frozen book is selected by StepM, shows positive net expectation after costs, confirms once on its own unsearched forward span (E15 to E18), and the owner sizes it. | The owner decides every capital and broker step; nothing sizes a live trade before the out-of-sample proof; gated on O1, and (owner 2026-12-05) on the order, portfolio and execution arms being built first: finding edge comes before any capital step. | 4 | active | `.planning/PROJECT.md` "Core Value", Endgame (confirmed 2026-07-05); CLAUDE.md principles ("earn capital through proof") |
| O5 | (Withdrawn draft) A selected book is frozen as soon as the counted answer is read and accrues its forward span under the forward runner. | Not applicable: withdrawn before adoption. | Owner 2026-12-05: the present goal is to find real edge; capital is a future state behind the OMS, PMS and the portfolio management arm. Reopen when the owner opens the capital phase; the design is kept in `docs/plans/2026-12-05-path-to-first-frozen-book.md`. | - | retired | Proposed 2026-12-05 (indicagent-3b), withdrawn by the owner the same day |

## Key results

Owner 2026-12-25, typed in the lead window: "OKR yes - update objectives if it needs a refresh as well - we need clear
measurements and defined goals". The measures and targets below are the lead's draft; the owner may veto or reset any.
An objective is met only by its done-criterion above; a key result shows whether we are getting there. Each measures the
research machine or the data. None targets a Sharpe, a return or a count of selected signals: a session chasing one
would find it by overfitting. Read and refreshed at the weekly todo triage from the sources named
in the table. Wording and readings refreshed 2026-12-31 (owner yes, 15:57 EST); no target changed.

| Key result | Measure | Source | 2026-12-31 | Target |
|---|---|---|---|---|
| K1.1 | Timeframes with a counted answer read | ledger result entries | 1 of 4 (1d) | 4 of 4 |
| K1.2 | Books registered, run once and read | `research_run`, ledger | 0 | 1 (442); no date until the owner lifts the hold |
| K1.3 | Median days, hold days excluded, from an idea's log entry to its counted result; rejections reported separately | idea log, ledger, queue | not measured | set after the baseline (2027-01-15) |
| K1.4 | Uncharged screen verdicts per week | hypothesis queue | not measured | status only, no target |
| K2.1 | Clocks whose data gate passes | data gate records | 1 (1d) | 1d, 1h, 15m, 5m |
| K2.2 | Sessions the latest canonical 1d bar is behind | `market_data_ohlcv_tradeable` | 0 (complete through 12-30 except names under a recorded hold, `STATE.md`) | at most 1 |
| K2.3 | Traded sessions with no bar and no written reason | `ops_unloaded_days` | 302,913 on 2026-12-25 (about 297,000 after the archive end); not re-read since the 12-28 switch | 0 in name-years a counted test reads; the rest disclosed by reason, and a new reason class needs review |
| K2.4 | Massive capture families (not full trades or quotes) verified on both hosts before 2027-01-09 | todo 843 | in progress; the count is not taken yet | each one, or a written reason |
| K3.1 | Owner interventions noted in 7 days (hand-noted, so a floor) | `tools/harness_signals.py --summary 7` | 0 noted, so not evidence of none (3 on 2026-12-25) | falling |
| K3.2 | Hours a day with two or more sessions idle while critical-path work they could do is open (owner 2026-12-31). The script counts idle time only while a `claimable: true` todo is open: a proxy that misses unmarked work and can count light work | `tools/harness_signals.py --summary 7` | 12.3 by the new rule (13.2 before it); coverage 72% after the power cut | under 1; a low reading while no todo is claimable is not evidence that it is met |
| K3.3 | Share of commits that fix an earlier landing's defect, 7 days; a missing `fixes <sha>` is a review finding | git log, `tools/code_health.py` | 8.6% (6.8% on 2026-12-25) | falling |
| K4.1 | Books confirmed on their own forward span with positive net expectation | ledger | 0 | status only; no target |
