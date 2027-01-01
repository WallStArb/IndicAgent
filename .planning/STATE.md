---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2027-01-01T00:30:00.000Z"
progress:
  total_phases: 13
  completed_phases: 9
  total_plans: 72
  completed_plans: 56
  percent: 69
---

# Project State

Current position and standing rulings only. Phases: `ROADMAP.md`. Goals: `OBJECTIVES.md`. All order:
`todos/PRIORITIES.md`. A todo holds its own scope (ownership table: `PLANNING-SYSTEM.md`). History: git,
`MILESTONES.md`, `milestones/v3.4-STATE.md`. Replace stale bullets; no dated narrative.

## Owner rulings 2026-12-26, regime data (relayed by the chief, read in the chief window at 18:30 EST)

- Words as typed: "1 yes 2 is there little value to understanding a singke securitues trebd? if the compute and storage
  costvdontvearn its place wevcan remove=dekete it  - it needs to earn its value".
- 1 done 2026-12-26: `market_regimes` and `macro_features` are empty. The old values are only in
  `~/backups/oldregimes-20261226/` and on the standby (never cleaned up); recomputing would not match them (865).
- 2, on dropping the old per-stock trend regime values at the next rebuild: the lead reads it as conditional (remove only
  if they do not earn their compute and storage). Measured (todo 858): the trend HMM columns and `regime` label take about
  0.72 GB and about 5.3 core-hours a rebuild (estimate), nothing reads them for a decision and no sound result shows
  value; lead: the condition is met, drop them at the next rebuild after the 442 read, `regime_coverage_auditor` moved
  to `regime_volatility` first.

## Owner rulings 2026-12-30 and 31 (typed in the chief or lead window; exact words quoted)

- `ban` ("yes to all 3", 12-30): a strategy assembled from past 2003 to 2025 results gets no pass on those years and is
  tested forward; published-research strategies, the blend included, as today. Ledger entry owed (reviewed).
- Chief directives count as the owner typing (12-30, CLAUDE.md). `materiality` and `closures`: done.
- `partc` ("partc yes", 12-30): the closures move lands; the 12-26 Part C records are void (ledger 2026-12-30a).
- Unmerged branches ("cleanup allbthe unmerged get this right", 12-30): the lead decides each; held branches are listed in todo 827.
- `e17` and `midday` ("both yes if its what renaissance and jim simons would do", 12-31 09:21 EST): run the 2-day
  certification and drop the blend if it fails; fill at the 10:00 to 15:30 average, two promotion safeguards. Lead
  judgement: both meet the project standard. `midday` can change until registration. Not a hold lift.
- Goals, signals, removal rule, read guard, old ideas (12-31 15:57 EST, chief window: "goals yes, signals yes, removal yes, guard
  yes, ideas yes makevsure wevarecaligned with jim simins abd rebaissance"): `OBJECTIVES.md` wording refreshed with no target
  changed; O3 cites the harness signals log; the data-exclusion rule is `docs/foundation/data-exclusion-rule.md`; six old idea todos
  close into their idea homes. The guard (owner action sheet, section 10) is the owner's own install step, still open.
- `backup` ("yes dekete backup") and `backup2` ("delete all old backups we can start fresh later when things are
  cleaned", 12-31 10:01 EST): delete the 12-20 and 12-27 database backups after a fresh one verifies; bundles and
  `refs/keep` not covered. `archives` ("arcjives delete yes unless its something absolutely necessary materiality test",
  12-31 about 13:00 EST): the `~/backups` bundles and log archives are deleted; `oldregimes-20261226` stays, `refs/keep` was
  not asked about.
- `alerts` ("alerts no", 12-31): no outward notification; the lead reads firing alerts at each heartbeat.
- cleanse (chief window 12-31 evening): "we need to cleanse our disk of anythingbthat doesntbearn its keep"; "we have
  1.6tb of shit". A direction to clean, not a yes to delete a named item; tick files stay until asked (no re-fetch
  after 01-09).
- rules review (same evening): "i mrant refine but we have many things that are rules which mught be unaligbed and in
  conflict with my goals and what is realistic and efficiebt".
- `rules`, `ticks` (chief window, 12-31 after 23:33 EST): "rules yes, ticks yes". Yes to spawn, kafka, suite (rerun on code,
  test or database changes), planreview, claimreview, simplify, retro, idle, apr (logs/lead/rules-value-1231.md). Ticks: delete
  full-day trade and quote files after the two extracts (spread by name and minute, 33 quote days; open and close
  trades, 93 trade days) are saved and checked; told it is permanent.

## Strategic plan (read first)

- Design: `docs/plans/2026-09-26-unified-research-to-production-design.md` (ADOPTED, E18; section 16 is the
  original sequence, for the record). One pipeline from data to a frozen book; costs never enter a test statistic but promotion needs
  positive net expectation; every look is counted and selection is Romano-Wolf StepM; each book gets its own
  forward span; raw data is permanent, derived data is cache. Evidence rules E15-E18 (E21 adopted 2026-11-13).

- Research record: `docs/research/construction-verdict-ledger.md` (frozen 2026-10-28; later attempts are in `research_run`); check both before recommending a candidate.
- Owner rule (2026-10-30, 2026-11-04): no real-data hypothesis test and no corpus compute until the data gate passes for the scope
  it reads (E21). Lifted for the 1d price-derived families (ledger 2026-11-22) and the feature-vector families (ledger 2026-11-28a), with
  the exclusions named there; intraday still waits for its own gate.

## Handoff (standing lead; the loop is in the `lead-loop` skill)

Goal (owner 2026-12-03): the counted answer at every timeframe as soon as possible; the 1d answer is the first step. Pick every assignment by whether it shortens that path. The clean-data rule (E21, above) holds.

Position:

- Owed before any launch: a rerun of the 1d member verdicts (good for 30 hours; last full run 2026-12-28).
- Data: the Massive archive is loaded raw. Canonical 1d is Massive, past the pinned archive end 2026-11-16 (`config/bars/massive_archive_end.json`) too since the 12-28 switch (CRH and FTAI on Alpaca rows), complete through 12-30 except names under a recorded hold (about 90 a session, checked 12-31); canonical 5m after that date is still Alpaca; no IBKR; 1m and 4h are not canonical. The step 7 rebuild, D5 timers and Part F are done.
- Universe: stage 2 membership is 1,042,561 rows over 12,857 symbols (`universe_membership`, verified 2026-12-12). Years 2003 to 2006 and 2009 stay under the 2,950 member floor and are disclosed, not chased.
- Pin gate: `d2_landed` passes for all 12,857 members, with held verdicts pinned in `infra.corpus_rerun.d2_landed.held_verdicts` (migrations 670, 672 and 674 on main).
- Counted looks: 1,896 on `vintage_1` (`research_run` and `research_run_series`, run `9e302e3b-de41-4866-ac15-4aec348bceed`, verified 2026-12-16 after the measure; 3,672 1d `feature_ic_scores` rows; declared by ledger 2026-12-15d). `alpha.research.budget_m` is 30; earlier counts were reset (ledgers 2026-12-03b and 2026-12-14c). Earlier families (daily residual, H-C seasonality, family 9, family 10) are ideas to reopen with provenance, not evidence. Ideas to test: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`; their order: `todos/PRIORITIES.md`.
- Platform rulings (owner 2026-12-23, relayed by the chief: "yes 1-7, no 8"; `docs/ideas/platform-blueprint.md` section 11; todo 745, ledger 2026-12-23b): sealed forward test built now; model-shaped books start forward after the training cutoff, promotion on a shrunk gross figure; holding-period study after the hold lifts; platform step is the phase after the 442 read; no agent autonomy over capital or orders.
- Security (owner 2026-12-23, typed in the lead window: "yes to all - i will keep github respository public"): the repo stays public; the hardening steps in the lead's gitignored audit are approved, as is the read-API exception to DAG invariant 5.
- Small names (owner 2026-12-26 about 11:37 EST, typed in the chief window, relayed: "small names abodutely yes"): a book may trade names under $25M a day if its own cost and capacity clear (ledger 2026-12-26b).
- Load all names (owner 2026-12-26, typed in the chief window, relayed: "load all names now, flag only gates compute but i have instructed this many times"; earlier 12-24: "we want complete data across all symbols we have from massive not just ones we care about now"): price loading is for every name in the Massive files; `is_active` and the membership flags gate compute only, never which names get bars. Owner 2026-12-31 at 19:14 EST, typed in the chief window on the missing 5m history: "we should have all thatvdata in our database", "we have data scrub and sata lane gurads"; at 19:15: "we should have built andvsave all tf 5m to 1hr"; at 19:16: "wevshpuldntbneed to rebuil each tf frombfiles thatscwasteful abd takesba long tomevi assume". So raw 5m and canonical 5m, 15m and 1h are stored for every loaded name and kept current nightly (857, after the 442 read and its segment replay; the raw load by 01-22): one pass over the minute files writes raw 5m, and the rest is built from the database, never re-read from files, with a completeness check over all three, because the existing one judges `tier_5m` months only. Features and quality gates may stay on `tier_5m`.
- Data feed (owner 2026-12-25 about 15:1x EST, relayed by the chief, exact: "we need to use both", "yes massive raw data shpuld be pulled daily as well files etc"; supersedes the 12-23 Massive-only ruling): the Alpaca nightly is re-enabled and the Massive daily raw load and files run too. That ruling ordered the raw load only. No quote downloads (840 parked). The 12-28 switch moved canonical 1d to Massive; 5m stays on Alpaca after 2026-11-16 until its own policy change, under the landing window rule in `PRIORITIES.md` (`docs/plans/2026-12-23-massive-forward-feed-plan.md`).
- Rulings in force: Massive is the yardstick (an incumbent-defect call needs a third witness); survivorship is measured and disclosed, never a gate; extended hours are raw only; low-value names get no more repair effort by hand, and still load; materiality gates data defects (CLAUDE.md).
- Thermal limits (owner 2026-12-23: "we need to relax this - its never been an issue before there was a single incident", "ok make sure this is aligned in all our docs"; `docs/operations/guarded-run-runbook.md`): guarded launch gate 75 C, hand-run vendor pulls pause above 80 C and resume at 75 C or less, `infra.stepm_battery.workers` 8; watchdog STOP 92, CONT 80, TERM 100; DIMMs are critical at 85 C, so nothing stops a job between 85 and 92 C.

Owner 2026-12-24, relayed by the chief at 21:35 EST ("yes to both and use opus to recine abswers abd begacior"): O1's
done-criterion is replaced (`OBJECTIVES.md`), and todo 650 activates only the `tier_5m` members (about 3,000 active).
The flags apply after 650 part C, on a current membership month.

## Holds and rulings on the first counted book (442)

Owner ruling 2026-12-24 about 17:02 EST, relayed by the chief, exact: "id do A", answering "Go with A?" after this step
was described: where no dividend is on record, 442 uses the price change alone and keeps the company, and the dividend
yield feature is dropped; a missed dividend looks like a small loss, unmeasured on delisted names; the 2026-12-22 hold
still applies. Scope: 442 only; not a hold lift, not a change to the 95% bar for anything else. A large dead-name bound
goes back to the owner before anything counted runs. The ledger entry is filed with the implementation.

- The 1d counted answer is read: run `9e302e3b` (key `1bee60d66539`, head `52dfd9e4e`, horizon 2026-12-01), 1,896 attempts,
  1,864 candidates, 62 selected (h1 36, h5 20, h21 3, h63 3), controls as expected (ledger 2026-12-16a, on the passing 0.05
  battery of ledger 2026-12-15c). Selection is not a claim of edge. The read is not repeated without a new ledger entry.

Hold (owner 2026-12-22, typed in the lead window: "no attempts count against us until we dial this in"): no step that charges a
look runs until the owner lifts it. Bar (owner, relayed by the chief before 23:32Z): "yes, lift the hold only after the read script is fixed
and reviewed, the 442 path is rehearsed uncharged, and Part C passes, and after you ask me". Rerun rule (owner, relayed by the chief before 23:34Z): "yes, allow one declared
rerun when a run recorded no result"; the rerun counts as an extra test; write it in the ledger before the 442 book run. Waiver (owner,
relayed by the chief before 23:58Z): "yes, waive the all-timeframe condition for 442"; the book registers and is judged on
the 1d attempts only, and later intraday tests do not re-judge it; quote it in the registration entry. 2026 stays unseen
(owner, relayed before 00:07Z 12-23: "yes keep it unseen if jimnsimons and renaisance would"): the 33-session auction
restatement is parked, rechecks use older days, confirmation reads 2026 once. Synthetic batteries (E17, Part C) charge none and continue.

One heavy job at a time, none 01:00 to 05:00Z.

442 runs on option A for dividends (ruling above, todo 846). Owner, typed in the lead window 2026-12-24 before it: "We
also need to fix/correct our dividend data if you are planning to use it as a feature". The feature rebuild
(`docs/plans/2026-12-24-dividend-data-fix.md`) follows the 442 read. Part C passed both blocks at 578452d18 on
2026-12-26 (ledger 2026-12-26e); those records are void since 2026-12-30 (ledger 2026-12-30a) and Part C runs again.

Where 442 stands: todo 442 and `docs/plans/2026-12-05-path-to-first-frozen-book.md`. Unlanded:
184-13's code (`refs/keep/a3562b395`, todo 858).

Owner rulings on order and ideas: a daily book comes before intraday (2026-12-24, "yes"). 2026-12-25, edge session: the owner's idea ("am gaps and buying pressure based on fund or market mechaincs") may be explored and canon must not rule it out; no rule changed, no hold lifted; what a count of it needs is in `docs/ideas/2026-12-25-price-time-ideas.md`.
847: 442 is hard to promote at the open unless its forecast changes very slowly (synthetic cost screen, todo 847); no change to Part C or the read; the fill target is ruled (below), ahead of the read.
Fill (owner 2026-12-28 about 07:00 EST, lead window: no fills right at the open or right at the close). The lead's rulings of 14:10 to about 15:30 EST carry it out: the 442 book target is ln(w[T+1+h] / w[T+1]), w the mean 5-minute close from open plus 30 minutes to close minus 30, one derived table from raw 5-minute bars (no stored 1-minute bars; missing below 20% of the window's bars, 14 of 66 on a full day); IC targets stay open to open. Filed as ledger 2026-12-31c.
Security window (port binds, SSH key-only, Grafana password, Cloudflare check): deferred until after the 442 read (owner 2026-12-24, todo 833).

Before the 442 bind: a dry S0 build of the book's exact panel at the bind commit, and a rehearsal that passes at the final head before Part C (ledger 2026-12-24e; scope declaration and order in todo 442). The registration entry lists the ridge-floor refits by date (todo 442).

Build-ahead lanes land in slot K or after it, never inside a run's hold (owner 2026-12-05): 442, 847's segment labels, 584's certificates and 603 (the grammar included). A proposal is a hypothesis, never evidence: pre-registration and a ledger declaration precede its first real-data read.

Timers: heavy-slot probe every 5 min (`logs/heavy_slot.state`), Alpaca nightly, derivation grid 05:45Z and daily 12:30Z, borrow capture 12:30Z, bar audit 06:00Z and 10, 14, 18, 22Z, regime coverage auditor 06:00Z, Yahoo dividends 06:30Z, split feed auditor 07:45Z, ubuntu2 mirror pull 04:30Z (no `--delete`), Massive reference capture 11:00Z and nightly 12:00Z (todo 857). The service auditor reports health only (todo 841).

Working rules (binding, beyond CLAUDE.md): while a run holds the heavy slot every other heavy job waits for a gap; a worker pushes only `wip/*`, except a todo claim; nothing unpushed stays on shared main; a landing is reviewed as Done-Coding SOP step 2 in CLAUDE.md says (owner 2026-12-01, 2026-12-08), and a claimed or spawned lane always is. New session: read this, `todos/PRIORITIES.md`, `ROADMAP.md`, message the lead before starting a lane; never two backfills at once; kill by PID only.

## Decisions waiting on the owner

Commands, checks, deadlines and recommendations for the owner-only items below: `docs/operations/owner-action-sheet.md`.

Rulings:

- Todo 601 (holds the closed todo 558): the pre-rebuild feature candidate list is the owner's to change; silence keeps the lane owners' list.
- The 27 `compute_eligible_1d = false` names and the entity classes stay excluded from the E21 lift until the owner rules (ledger 2026-11-22; 2026-11-28a did not cover them). The lead first names the set: 33,886 instruments carry the flag (2026-11-28), so the ledger's 27 is a narrower list (action sheet 6.6).
- `shadow_registry` (todo 745): lead keeps it until the first book freeze.
- Veto windows open, no action unless vetoed: ledger 2026-11-23b (R-1, R-2) and 2026-11-25e (todo 675), plus every "owner veto reserved" entry.
- The lead's charter rulings of 2026-12-05 (fundamentals stable-key dating is forward-only by default; a charter look stays inside the vintage_1 selection universe) get ledger entries after the owner's yes (typed in the acting session, or through the chief).

Physical or credential steps:

- Host cooling (ledger 2026-11-24b), optional since the owner relaxed the limits on 2026-12-23: clean the unit and fan path, add airflow over the DIMMs. No alert receiver exists by owner decision (2026-12-05); the DIMM alerts stay loaded and the channel is the sessions' status lines.

## Open items that are not verdicts

- Midterm spec (committed 2026-10-01): forward window to 2027-05-03, result recorded by todo 483.
- Economic series (todo 858): backfilled FRED availability is assumed, not measured.
- HMM columns are available to preregistration and stay out of every family until one names them.
- Not citable as pass or fail: the N1 nonlinear combiner (structurally inconclusive) and every E17 battery record and certificate before 2026-12-05 (voided by the owner).
- Survivorship: every universe reads current state; phase 185 D0 bounds past verdicts.

## Delete-after list (disk housekeeping)

Everything under `data/` and `logs/` is git-ignored. Never delete `logs/research/snapshots` while it holds snapshots, the step A and B evidence under `logs/research/`, or `.venv`.

## Process pointers

- Owner confirmations for CLAUDE.md edits 5.64.12 and 5.64.13 and migration 689: `docs/operations/owner-action-sheet.md` section 21.
- Data dictionary: run `tools/check_data_dictionary.py --live` at every landing that touches UCR feature rows or kernels (`docs/reference/data-dictionary.md`).

## Key decisions (load-bearing)

- The HMM seed is APR `alpha.hmm.random_state` (initially 42): changing it invalidates every regime-derived output.
- Executable returns only, open to open: `panel.forward_returns` is the one target definition (IC targets stay open to open; the 442 book target follows ledger 2026-12-31c); new code never
  reads a target table.

- `ON CONFLICT` on partial indexes in TimescaleDB: column list plus WHERE clause, not `ON CONSTRAINT`.
- Provider history plane (phase 190): `HistoryProvider` protocol in `src/providers/base.py`, one fetcher with a
  provider registry, per-provider budgets from `infra.<provider>.*`; concrete provider leaves import only inside
  `src/providers/` (test_provider_leaf_boundary).
