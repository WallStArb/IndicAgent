---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2026-12-24T01:49:57.996Z"
progress:
  total_phases: 9
  completed_phases: 1
  total_plans: 72
  completed_plans: 56
  percent: 11
---

# Project State

Current position only. History: git, `.planning/MILESTONES.md`, and the archived state at v3.4
close (`.planning/milestones/v3.4-STATE.md`). Earlier handoff text is in git (`git log -p .planning/STATE.md`).
Replace stale bullets with current facts; no dated narrative.

## Strategic plan (read first)

- Design: `docs/plans/2026-09-26-unified-research-to-production-design.md` (ADOPTED, E18; section 16 owns the
  sequence). One pipeline from data to a frozen book; costs never enter a test statistic but promotion needs
  positive net expectation; every look is counted and selection is Romano-Wolf StepM; each book gets its own
  forward span; raw data is permanent, derived data is cache. Evidence rules E15-E18 (E21 adopted 2026-11-13).

- Milestone v3.5 Unified Research Pipeline, phases 183-188 (ROADMAP.md). Goal: test families on features,
  factors and regimes as soon as the data is complete. Order: data gate (Massive admission, step 7) -> 186
  rebuild and the 584 pin -> 184 on the rebuilt table -> 187 selection core -> feature and regime families ->
  188 on a candidate book. Operative sequence: `docs/plans/2026-12-05-path-to-first-frozen-book.md`.
  Since the owner's 2026-12-03 order the first target is the counted answer at every timeframe:
  `docs/plans/2026-12-04-post-alltf-ic-sequence.md`.

- Research record: `docs/research/construction-verdict-ledger.md` (frozen 2026-10-28; later attempts are in `research_run`); check both before recommending a candidate.
- Owner rule (2026-10-30, 2026-11-04): no real-data hypothesis test and no corpus compute until the data gate passes.

## Handoff (standing lead; the loop is in CLAUDE.md)

Goal (owner 2026-12-03): the counted answer at every timeframe as soon as possible; the 1d answer is the first step. Pick every assignment by whether it shortens that path. The clean-data rule (E21) holds: no real-data hypothesis test and no corpus compute until the data gate passes.

Position:

- Data: the Massive archive is loaded raw. Canonical is Massive to the pinned seam 2026-11-16 (`config/bars/massive_archive_end.json`), then Alpaca; no IBKR; 1m and 4h are not canonical. The step 7 rebuild, D5 timers and Part F are done.
- 5m pin data fixes (2026-12-13, owner agreement relayed, todo 770): the order is in `logs/lead/770-final-order-1216.md`.
- Universe: stage 2 membership is 1,042,561 rows over 12,857 symbols (`universe_membership`, verified 2026-12-12). Years 2003 to 2006 and 2009 stay under the 2,950 member floor and are disclosed, not chased.
- Pin gate: `d2_landed` passes for all 12,857 members, with held verdicts pinned in `infra.corpus_rerun.d2_landed.held_verdicts` (migrations 670, 672 and 674 on main).
- Counted looks: 1,896 on `vintage_1` (`research_run` and `research_run_series`, run `9e302e3b-de41-4866-ac15-4aec348bceed`, verified 2026-12-16 after the measure; 3,672 1d `feature_ic_scores` rows; declared by ledger 2026-12-15d). `alpha.research.budget_m` is 30; earlier counts were reset (ledgers 2026-12-03b and 2026-12-14c). Earlier families (daily residual, H-C seasonality, family 9, family 10) are ideas to reopen with provenance, not evidence. Order of families after the counted answer: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.
- Platform rulings (owner 2026-12-23, relayed by the chief of staff (typed before 02:51Z): "yes 1-7, no 8"; `docs/ideas/platform-blueprint.md` section 11): sealed forward test (todo 745) built now, apart from the capital phase; model-shaped books start forward after the training cutoff and promotion uses a shrunk gross figure (ledger 2026-12-23b); holding-period study after the hold lifts; read APIs and requests to the owning service are a narrow exception to topics only (in `CLAUDE.md`); risk gate designed now; platform step is the phase after the 442 read; no agent autonomy over capital or orders.
- Security (owner 2026-12-23, typed in the lead window: "yes to all - i will keep github respository public"): the repo stays public; the hardening steps in the lead's gitignored audit are approved, as is the read-API exception to DAG invariant 5.
- Data feed (owner 2026-12-23 ~21:33Z, typed in the lead window: "we shoudl only be using fast Massive data for now"): Alpaca pulls stop (nightly timer disabled, 650 catch-up stopped part way, raw kept). Massive daily files become the forward feed (todo 650): part A (code, dry runs) is on main; unit not installed, and the selection policy still ranks Alpaca from 2026-11-16, so no new canonical bars until part C, which follows the landing window rule in `PRIORITIES.md` (`docs/plans/2026-12-23-massive-forward-feed-plan.md`). Quote downloads stopped (840 parked).
- Rulings in force: Massive is the yardstick (an incumbent-defect call needs a third witness); survivorship is measured and disclosed, never a gate; extended hours are raw only; low-value names get no more effort; materiality gates data defects (CLAUDE.md).
- Thermal limits relaxed (owner, typed in the lead window, 2026-12-23 about 20:45Z): "we need to relax this - its never been an issue before there was a single incident", then "ok make sure this is aligned in all our docs". Guarded launch gate 75 C (was 60); hand-run vendor pulls pause above 80 C and resume or start at 75 C or less (by a new frozen copy of the hand-run script, not tracked in git); APR `infra.stepm_battery.workers` 8 (was 4). Unchanged: watchdog STOP 92, CONT 80, TERM 100, and the CPU boost-off cap. The DIMM sensors are critical at 85 C, so nothing stops a job between 85 and 92 C.

Owner 2026-12-24, relayed by the chief at 21:35 EST ("yes to both and use opus to recine abswers abd begacior"): O1's
done-criterion is replaced (`OBJECTIVES.md`), and todo 650 activates only the `tier_5m` members (about 3,000 active).
The flags apply after 650 part C, on a current membership month.

Now (mechanics in `docs/foundation/corpus-run-lifecycle.md` and `docs/foundation/counted-answer-runbook.md`; this block
holds only the state):

Owner ruling 2026-12-24 about 17:02 EST, relayed by the chief, exact: "id do A", answering "Go with A?" after this step
was described: where no dividend is on record, 442 uses the price change alone and keeps the company, and the dividend
yield feature is dropped; a missed dividend looks like a small loss, unmeasured on delisted names; the 2026-12-22 hold
still applies. Scope: 442 only; not a hold lift, not a change to the 95% bar for anything else. A large dead-name bound
goes back to the owner before anything counted runs. The ledger entry is filed with the implementation.

- The 1d counted answer is read: run `9e302e3b` (key `1bee60d66539`, head `52dfd9e4e`, horizon 2026-12-01), 1,896 attempts,
  1,864 candidates, 62 selected (h1 36, h5 20, h21 3, h63 3), controls as expected (ledger 2026-12-16a, on the passing 0.05
  battery of ledger 2026-12-15c). Selection is not a claim of edge. The read is not repeated without a new ledger entry.

- Unlanded, reviewed or drafted: `wip/184-batch-prebuilt` (holds 184-13), `wip/187-18-design-draft` (with the 723 re-pin),
  `wip/187-17-replan-1216`, 678 is applied (ledger 2026-12-23a; `listing_end` 3,150 rows) and its slot_coverage refresh is done (ledger 2026-12-23c: 5,170 pass, 170 fail).
Hold (owner 2026-12-22, typed in the lead window: "no attempts count against us until we dial this in"): no step that charges a
look runs until the owner lifts it. Bar (owner, relayed by the chief before 23:32Z): "yes, lift the hold only after the read script is fixed
and reviewed, the 442 path is rehearsed uncharged, and Part C passes, and after you ask me". Rerun rule (owner, relayed by the chief before 23:34Z): "yes, allow one declared
rerun when a run recorded no result"; the rerun counts as an extra test; write it in the ledger before the 442 book run. Waiver (owner,
relayed by the chief before 23:58Z): "yes, waive the all-timeframe condition for 442"; the book registers and is judged on
the 1d attempts only, and later intraday tests do not re-judge it; quote it in the registration entry. 2026 stays unseen
(owner, relayed before 00:07Z 12-23: "yes keep it unseen if jimnsimons and renaisance would"): the 33-session auction
restatement is parked, rechecks use older days, confirmation reads 2026 once. Synthetic batteries (E17, Part C) charge none and continue.
Queue (one heavy job at a time, none 01:00 to 05:00Z):

442 runs on option A for dividends (ruling above, todo 846). Owner, typed in the lead window 2026-12-24 before it: "We
also need to fix/correct our dividend data if you are planning to use it as a feature". The feature rebuild
(`docs/plans/2026-12-24-dividend-data-fix.md`) follows the 442 read; an earlier load of the mapped events is open. E17
and the book smoke passed; the split-segment and recipe fixes are on main. The dry S0 at `0470dc76e` refused:
`dividend_yield` covers 5656 of 11327 names with rows (0.49934, floor 0.5). The unmerged fix `d748d7092`
(`wip/442-coverage-denominator`) counts only names `total_return` keeps (0.858) and is not needed once `dividend_yield`
is dropped. Part C has not run; never launch it at `0470dc76e`. A rehearsal must pass at the final head before Part C
(ledger 2026-12-24e). Todo 820 is merged (ledger 2026-12-25b); Part C is re-declared at the final head.

Ridge floor (2026-12-24): split columns raise the column count in the ridge's `min_obs_fraction` floor (`combiner_multi`). Measured on
the real panel at `d89af426a`: 25 of 194 scored refits (late 2009 to 2011) lose their cross-validation and take lambda 100,
7 more partly; none skipped. Ruled (lead, 2026-12-24): launch as
is and list the refits by date in the registration entry. The paired power check first planned would take 5.5 to 11 days,
and cross-validation picks 100 in about 70% of certified-draw refits anyway, so about 4% of refits would differ; no power
number had been seen. The launch hold on this question is lifted (not the charged-attempt hold above). The run's own power check (gate 0.5) still applies.

Owner 2026-12-24, typed in the lead window, to "Should we aim for a tradeable daily book before any intraday work?": "yes". A daily book comes before intraday.

Owner 2026-12-25, typed in the edge session about 14:45 EST: "am gaps and buying pressure based on fund or market mechaincs can be a demonstable edge if data proves we can predict (maybe its based on market regime?) we should.  I dont want canon to rule out new ideas - we are refining our mandate and north star is learn/adapt like Renaissance and Simons". It changes no rule yet and lifts no hold; what a count of such an idea needs is in `docs/ideas/2026-12-25-price-time-ideas.md`.

Owner 2026-12-24 about 06:00 EST, relayed by the chief, exact: "ok keep pushing", to the chief's recommendation to move the whole security window (port binds, SSH key-only, Grafana password, Cloudflare check) until after the 442 counted result is read. Deferred until after the read; the charged-attempt hold is unchanged.

Owner 2026-12-24 about 07:00 EST, relayed by the chief, exact: "yes fix and refine as jim simons would demand", to: add a second bug fix on top of the certified code and one row to the live database (migration 695) before the book run. Covers that fix and 695 only; the hold on charged attempts stays. Ledger 2026-12-24c: fix head `0470dc76e`, rule commit `9b10f74c6`, Part C re-declared at persistent StepM `ee5244e9dc8a...`.

Before the 442 bind (lead 2026-12-23): a dry S0 build of the book's exact panel at the bind commit (snapshot only, no position or statistic; todo 442), because an S0 refusal at the counted run is charged.
Scope declaration, filed before the launch (lead 2026-12-24, ordered by the owner's "push in most effective way", relayed about 05:46 EST): dry S0 build of the 442 book's panel at `d89af426a`, repeated at `0470dc76e` (same S0 code): `runner._load_panel` on `combined_features_book_h5`'s one family, then every member read through `runner.member_input` (the S2b input alignment, inputs only, no member signal or guard). It reads membership, 1d bars, the 199 stored feature columns, dividend facts and S0's configs, and applies S0's refusals. No S1, weight, statistic, ledger row or look; only hashes, shape, time, memory and the snapshot manifest are printed. A second build is compared by per-file hash. Order after E17: pass check, book smoke, admission exercised uncharged with the real certificate (moved ahead of Part C, since a runner fix after Part C starts voids it), dry S0, Part C. The security window is off this path.

1. `docs/plans/2026-12-05-path-to-first-frozen-book.md`, T1 to T13: the Massive switch and first flags (650) go before
   442's final dry S0, the November membership build after the read. 442: option A (846) and 820, rehearsal at the final
   head, Part C (two blocks, about 35 h), final dry S0, bind commit, registration entry (owner confirmation), migration
   692, hold lift (asked after Part C passes), the book's one run and one `select_books` read. Migration 691 follows the
   read. Beside it: 745 build, 847, and the Massive captures due by 2027-01-09 (830, 843, 836).

2. Intraday pin, after the daily book: todo 584 lists the preconditions.

3. Arm 1 replay passed at the batch head (1,896 of 1,896, 0 mismatches); the next landing that needs the determinism proof re-runs it.
4. 747 (bucket definitions into the ledger before the 442 run), 603 ladder design, 753, 733 backfill on the lead's go.
5. Hygiene: todo 571 and 669 items, 670 full run (needs a full-width RSS smoke and a ledger line).
6. Auction hold: the step 1 scan is read (cell C: the stored 15m open sits 5.5 bp on average from the opening cross, the open-gap tail
   is broad; the median gaps sum to 1.80 bp, under the 2.0 bp stop). The counted restatement at the cross (looks 4 plus 2, exit on
   the 1d close, 32 sessions) is drafted and waits for todo 457 (slot-subset mask, keep gate, per-session weights).
   Earlier opening-slot figures are not tradeable numbers until restated. The earnings premium (742) is parked: underpowered at 36
   quarterly clusters; its date-cluster measurement runs in the first heavy slot after Part C. Ranked family queue: `logs/lead/family-queue-1222.md`.

Build-ahead lanes land in slot K or after it, never inside a run's hold (owner 2026-12-05): 442 (combined-feature ridge book), 747 (segment disclosure), 748 (daily and intraday clocks), 440 and 603 (hypothesis generation). A proposal is a hypothesis, never evidence: pre-registration and a ledger declaration precede its first real-data read.

Timers: the heavy-slot probe every 5 min (publishes `logs/heavy_slot.state`), Alpaca nightly disabled, derivation 05:20 and 05:45Z, bar audit 06:00Z and again 10, 14, 18 and 22Z, regime coverage auditor 06:00Z, Yahoo dividends 06:30Z, split feed auditor 07:45Z; the ubuntu2 mirror pulls at 04:30Z (no `--delete`). The Massive nightly leaf (`ops_massive_nightly`) stays uninstalled.

Service auditor: `services/service_auditor.py` reports health only and restarts nothing (todo 693); restarts belong to each unit's systemd `Restart=` policy.

Working rules (binding): while a run holds the heavy slot every other heavy job waits for a gap; a worker editing anything a timer or service runs works in a detached worktree off origin/main and pushes only `wip/*`; nothing unpushed stays on shared main; every landing gets an independent review; judge tests by the summary line or exit code; one unit suite at a time, logged in `logs/lead/suites/summary.log`; after a dashboard package change, `npm ci` before restarting `indicagent-dashboard`.

## Starting a new session

Read this file, then `.planning/todos/PRIORITIES.md`, `ROADMAP.md`, and the design sections for your work. Message
the lead (ListAgents) before starting a lane. Use a detached worktree off origin/main when the shared checkout is
dirty. Never two backfills at once; kill by PID only; never edit a module an active fingerprinted run imports.

## Decisions waiting on the owner

Commands, checks, deadlines and recommendations for the owner-only items below: `docs/operations/owner-action-sheet.md`.

Rulings:

- Todo 601 (holds the closed todo 558): the pre-rebuild feature candidate list is the owner's to change; silence keeps the lane owners' list.
- The 27 `compute_eligible_1d = false` names and the entity classes stay excluded from the E21 lift until the owner rules (ledger 2026-11-22; 2026-11-28a did not cover them). The lead first names the set: 33,886 instruments carry the flag (2026-11-28), so the ledger's 27 is a narrower list (action sheet 6.6).
- Todo 509 (`shadow_registry`: lead keeps it until the first book freeze).
- Veto windows open, no action unless vetoed: ledger 2026-11-23b (R-1, R-2) and 2026-11-25e (todo 675), plus every "owner veto reserved" entry.
- The lead's charter rulings of 2026-12-05 (fundamentals stable-key dating is forward-only by default; a charter look stays inside the vintage_1 selection universe) get ledger entries after the owner confirms them in the lead's session.

Physical or credential steps:

- Host cooling (ledger 2026-11-24b), optional since the owner relaxed the limits on 2026-12-23: clean the unit and fan path, add airflow over the DIMMs. No alert receiver exists by owner decision (2026-12-05); the DIMM alerts stay loaded and the channel is the sessions' status lines.

## Open items that are not verdicts

- Midterm spec (committed 2026-10-01): forward window to 2027-05-03, result recorded by todo 483.
- Economic series (todo 480): backfilled FRED availability is assumed, not measured.
- HMM columns are available to preregistration and stay out of every family until one names them.
- Not citable as pass or fail: the N1 nonlinear combiner (structurally inconclusive) and every E17 battery record and certificate before 2026-12-05 (voided by the owner).
- Survivorship: every universe reads current state; phase 185 D0 bounds past verdicts.

## Delete-after list (disk housekeeping)

Everything under `data/` and `logs/` is git-ignored. Never delete `logs/research/snapshots` while it holds snapshots, the step A and B evidence under `logs/research/`, or `.venv`.

## Process pointers

- `.planning/todos/PRIORITIES.md` is the sole todo priority source; the research ledger is the sole verdict source.
- Methodology changes go through `docs/plans/methodology-change-ledger.md`.
- Data dictionary (todo 806a, closed 2026-12-19): feature definitions live in UCR; `tools/check_data_dictionary.py --live` (baseline 0, snapshot staleness check) at every landing that touches UCR feature rows or kernels; page `docs/reference/data-dictionary.md`; migration 688 applied live; label outputs `regime` and `regime_volatility` have no row by decision.
- Derived grid COMPLETE (measured 2026-12-19, read-only): the derived 15m and 1h bars exist for the same 1,511 symbols as 5m on the 2026-12-18 session (5m 113,269 rows, 15m 38,855, 1h 10,561), the latest bars are 5m 20:55Z, 15m 20:45Z and 1h 20:30Z, and the same symbol parity holds on 2016-06-15 (3,006), 2021-06-15 (3,343) and 2025-06-16 (3,477 symbols in 5m, 15m and 1h). This line carries the string `services/rebuild_preconditions.py` reads (`GRID_MARKER_NEEDLE`); the measured check (todo 803, landed) replaced that string gate.
- CLAUDE.md edit 2026-12-19 (Version 5.64.12): the "Determinism proof" paragraph names `tools/gate.py`'s capture replay, not `repro_frozen`. Owner confirmation 2026-12-19 09:37Z via the chief, quoted: "ues", read by the chief as "yes" to a question about exactly this step; lead 81bcd1 ruled it counts under the relay rule.
- CLAUDE.md edit 2026-12-22 (Version 5.64.13): dedupe of the lead session paragraph and the guard sentence in Role and ownership (draft `logs/lead/claude-md-dedupe-DRAFT-1219.md`, no rule removed: the timer and step 7 window clause stays). Owner confirmation typed in the lead window 2026-12-22 shortly before 09:18Z (exact time not read): "dedup claude.md".
- Migration 689 (APR guarded-key table and `config_history` trigger, todo 812) applied live 2026-12-19. Owner replies relayed by the chief, exact: "yes if its what jim simons would demand" and, after the chief described the step plainly, "yes fix it as jim.simkns and renaissance weould demand" (no clock time given; the chief's turn ended 17:27 host time). Applied as built; hardening is todo 818.

## Key decisions (load-bearing)

- The HMM seed is APR `alpha.hmm.random_state` (initially 42): changing it invalidates every regime-derived output.
- Executable returns only, open to open: `panel.forward_returns` is the one target definition; new code never
  reads a target table.

- `ON CONFLICT` on partial indexes in TimescaleDB: column list plus WHERE clause, not `ON CONSTRAINT`.
- Provider history plane (phase 190): `HistoryProvider` protocol in `src/providers/base.py`, one fetcher with a
  provider registry, per-provider budgets from `infra.<provider>.*`; concrete provider leaves import only inside
  `src/providers/` (test_provider_leaf_boundary).
