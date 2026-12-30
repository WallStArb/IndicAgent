# Todo Priorities

**Scope:** all order: the dated plan, the todo ranks (`pending/` only) and the later milestones. Phase goals and plan boxes are in `ROADMAP.md`; gated work is in `deferred/`, where each file names its gate. Ranking is the owner's judgment, not automated. A gate rots: re-check it against live state before citing it.

**Tiers:** P0 = fix soon, real gap or bug. P1 = high value, quick, unblocked. P2 = real value, not urgent. P3 = hygiene, docs, process. Principles and the Musk step order: `CLAUDE.md`; where we are: `.planning/STATE.md`; history lives in git. Process rules: `docs/research/roadmap-and-priorities-decisions-archive.md`.

Every idea family for testing, with status and looks: [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md).

**Landing window rule:** code and tests proceed on branches now. Anything that changes the 442 panel or canonical data lands either before the dividend rebuild starts or after the 442 read, never in between. It applies to 457, 650 part C, 733, 745 and 614.
Reading since option A (lead, 2026-12-24): no dividend rebuild runs before the 442 read, so the window closes at 442's final dry S0.

## The next three weeks

The one dated plan (owner 2026-12-26). Each line passes or fails; the lead updates it at the weekly triage and drops a
week when it ends. Ranks below say what each todo gets us.

Order (lead 2026-12-26): the price fix, then the daily blend, then the test-process redesign, then the universe rule and
retests; the regime layer before the next feature rebuild.

| By | Deliverable | Done when | Who, or what blocks it | Needs the owner |
|---|---|---|---|---|
| 12-28 | 650 switched, ahead of the daily blend (owner 2026-12-26, relayed: "this needs fixing now") | the latest canonical 1d bar is at most one session behind (K2.2) | 166a8e runs the reviewed sheet from 07:30 EST, lead on canonical writes | no |
| 12-31 | Test-process plan | few certified test shapes and the path to several counted tests a week, reviewed; its owner decisions sent | 859 and [the design](../../docs/plans/2026-12-26-test-cadence-design.md); questions held until the blend is read | yes or no per decision |
| 01-06 | 442 rebuilt on stocks and ready to run | [the proposal](../../docs/plans/2026-12-27-442-universe-and-fill-proposal.md) built and reviewed, determinism proof, certificate and Part C rerun, power record redone, registration filled, rehearsal passes | 166a8e builds; compute about 69 h plus unmeasured steps | fill time, then hold lift and registration |
| 01-15 | 442 counted and read | ledger result entry (K1.2 = 1) | follows the hold lift | hold lift |
| 01-08 | Every listed name loads | the identity increment is installed after the switch and the nightly keeps it current (857) | 166a8e after the switch | no |
| 01-08 | Massive captured | every 843 family verified on both hosts or given a written reason; 830 hashes exit 0; 01-06 captures pulled (836) | 7ad43e; the tape pull is running | no |
| 01-15 | After 442 | a selected book has its sealed forward test running (745); if not selected, the next counted test is named | blocked by the 442 read | the daily before intraday order, if no daily book passes power |
| 01-15 | Idea speed and tests per week | K1.3 baseline recorded; counted results and screen verdicts reported at the weekly triage (K1.4) | lead | target sign-off |
| 01-15 | Universe per strategy | the spec eligibility predicate is built for every strategy (837); 442's is built with its rebuild | 166a8e, after 442 is pinned | design decisions 2 and 3 |
| 01-15 | Intraday gate | the 1h and 5m data gate has a dated pass or a named blocker (K2.1) | blocked by the switch and 857 | no |

Passed 2026-12-27: 442 Part C (both blocks), the switch dry run and rehearsal, the `/simplify` push check, the ten
retest screens (none clears power and cost), one home per idea. Off the critical path and taken after the switch: 849,
787, 841, 397, 437.

## Phases after the blend's read

Bigger todos and ideas become GSD phases (owner 2026-12-26, relayed: "we will need to turn some of thevbigger
todo/ideas$plans into formsl gsd plans/phases"). Order (lead), weighted to what the whole project reuses (owner:
"we shpuld likely focus on things that have more ultilty to to entire project"); none is planned or launched yet.

1. Sealed forward test (745, phase 188), first if the blend is selected.
2. Certified test shapes (859).
3. Macro and sector regime layer (858); it gates the next feature rebuild.
4. One data rebuild: dividends (846), per-strategy universe and tier floors (837, design
   `docs/plans/2026-12-26-per-strategy-universe-design.md`), the listing gaps (848) and the dated company-to-ticker table
   (810), which SEC data, news, the universe and rename handling all need.

Precedent search (similar past cases; owner 2026-12-26: raise it) gets no phase of its own
([design](../../docs/research/intel-precedent-engine.md)). Its synthetic kill test follows the eight-row screen in 859, and its
no-look monitor and lookup join 858's second stage, gating nothing. The forecast fails power and cost on our estimates, so it
displaces nothing and waits for the 442 read and a second combined book.

Widest reuse: 810, the freshness and gap monitor (843), 859. Not phases: the price switch (650), loading every name
(857), the daily blend (442) and the audit leftovers (614, fixed when the file is touched). GSD is
`@opengsd/gsd-core` 1.26.0 since 2026-12-27 (owner); no further change before the blend's read.

## Critical path

A daily book comes before intraday (owner 2026-12-24). One heavy job at a time. The steps of the first
book, with gates and estimates: [path to the first frozen book](../../docs/plans/2026-12-05-path-to-first-frozen-book.md);
where it and this file differ on order, this file wins.

| Rank | Todo | What it gets us |
|---|---|---|
| 1 | [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | P0, owner's top priority. Daily bars with splits for every member, then flags that follow membership. |
| 2 | [846](pending/846-dividend-data-fix.md) | P0. Option A for 442, then the stored-data repair. |
| 3 | [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | The daily blend, the first book candidate: rehearsal, Part C, final dry S0, bind, run. |
| 4 | [745](pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md) | Build the sealed forward test so a selected book starts earning its span. |
| 5 | [847](pending/847-next-tradeable-daily-book.md) | The next tradeable daily book; power check first. |

Families after these: the daily residual hold (todo 669) is decided before the low-risk family registers (ledger
2026-11-28a); the lead ranks the rest, daily before intraday.

## Later milestones

| Milestone | Done when | Blocked by | Where |
|---|---|---|---|
| Intraday counted answer | 1h, 15m and 5m sweeps read | the intraday data gate (todo 584) | todo 584, [sequence](../../docs/plans/2026-12-04-post-alltf-ic-sequence.md) |
| Families after the answer | books from the selection set, then preregistered families | the intraday answer, or the owner's daily-first order | [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md) |
| Capital | a book confirms once on its forward span with positive net expectation | the sealed forward test (todo 745) and elapsed time | phase 188, capital part |

## Deadline track: the Massive plan ends 2027-01-09

| Todo | What must happen |
|---|---|
| [830](pending/830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md) | P0. Prove the tape outputs complete and hashed, and settle a second copy. |
| [843](pending/843-whole-market-capture-and-one-freshness-monitor.md) | P0. Capture everything Massive serves; one freshness monitor. |
| [836](pending/836-dated-massive-pulls-before-the-plan-ends.md) | P0. Weekly bar pulls and the 2027-01-06 reference captures. |
| [860](pending/860-daily-borrow-flag-snapshot.md) | P0. Capture the broker's borrow flags daily; the history cannot be rebuilt. |
| [861](pending/861-massive-republished-daily-history.md) | P1. The vendor rewrote its daily history 2003 to 2026-02; count what changed after the 442 read, then rule. |

## P1

| Todo | Why |
|---|---|
| [437](pending/437-first-cut-cost-model-commission-and-spread.md) | Promotion needs net expectation: fee rates, shrinkage and a caller are open. |
| [857](pending/857-load-all-names-and-keep-the-identity-map-current.md) | Owner: load every name; about 300 tickers since 11-09 have no raw bar and the Massive plan ends 01-09. |
| [839](pending/839-sharpe-ignores-hold-overlap-and-power-bar-is-not-the-selection-bar.md) | Stored Sharpe ignores the hold overlap; plan no test date from it. |
| [842](pending/842-stale-arbitration-quarantine-flags-drop-good-massive-bars.md) | Stale flags drop good daily bars; re-judge before the window closes if it fits. |
| [859](pending/859-test-cadence-certified-shapes.md) | Owner: several counted tests a week. Screen ideas free, certify each test shape once, stop per-idea batteries. |
| [852](pending/852-edge-seat-skill-and-lane.md) | Senior quant edge lane and its skill; Opus pass over the session skills. |
| [848](pending/848-names-with-no-ticker-span-are-outside-the-universe.md) | 13 names, CRH and WBD among them, are in no universe month; disclose for 442, fix after the read. |

## P2

| Todo | Why |
|---|---|
| [845](pending/845-10q-text-from-the-sec.md) | 10-Q text from the SEC; after price and time strategies make alpha (owner 2026-12-25). No plan deadline. |
| [457](pending/457-family1-slot-subsets-through-the-runner.md) | Count the family 1 slot subsets; built, needs a re-check and the owner's pass rule. |
| [516](pending/516-spin-off-action-type-as-a-research-layer-distribution.md) | Spin-offs read as losses; timing is decided when the count arrives. |
| [536](pending/536-forward-span-read-guard-for-ad-hoc-queries.md) | Owner installs the forward-span read hook. |
| [584](pending/584-corpus-rerun-fix-manifest.md) | Intraday rerun preconditions, after the daily book. |
| [614](pending/614-refactor-audit-2026-11-14.md) | Audit leftovers; hash `measure.chunked` before any further `ic_measure` run. |
| [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | Persistent route Parts A and B, refused cells and the 547 hold. |
| [746](pending/746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md) | Open until a ledger entry quotes the 2026-12-19 confirmation. |
| [747](pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md) | Segment disclosure; bucket definitions enter the ledger before the 442 run. |
| [799](pending/799-book-launch-check-compares-the-power-records-bar-inputs.md) | Launch check gaps, the rehearsal gate included. |
| [826](pending/826-platform-prior-ideas-into-one-design-input.md) | Consolidate architecture and idea docs into one source. |
| [827](pending/827-project-housekeeping.md) | Housekeeping: dead code, worktrees, logs. |
| [837](pending/837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md) | New tier floors and a universe chosen per strategy, after the read; small names ruled yes (ledger 2026-12-26b), two owner decisions open. |
| [841](pending/841-otel-metrics-init-never-fails-loud.md) | A dead collector leaves services silent. |
| [849](pending/849-empty-history-spans-past-the-first-stored-bar.md) | Empty spans hide holes after a name's first bar and move POWI's proven start. |
| [851](pending/851-identity-holes-before-a-names-first-span.md) | Canonical 1d lacks sessions before a name's first identity span; disclose for 442, fix after the read. |
| [854](pending/854-massive-nightly-holds-and-excluded-names.md) | Massive nightly holds to release and three names that fail the unit each night. |
| [862](pending/862-identity-cleared-row-holds-a-set-of-issuer-ids.md) | A cleared identity row holds one CIK; twelve preferred classes stay held until it can hold a reviewed set; after the 442 read. |
| [856](pending/856-1d-verdicts-stop-at-the-capture-set.md) | 1d verdicts judge the capture set only; derived names outside it carry none. |
| [844](pending/844-post-442-feature-layer-batch.md) | Feature-layer batch after the read. |
| [858](pending/858-macro-and-sector-regime-layer.md) | A trend regime for every sector, industry and group, from its members; gates the next feature rebuild (owner 2026-12-26). |

## P3

| Todo | Why |
|---|---|
| [397](pending/397-universe-dimension-views-and-instruments-boundary-test.md) | CI boundary test on raw `instruments` reads. |
| [512](pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md) | Exclusion rule; closing needs the owner's `CLAUDE.md` edit. |
| [685](pending/685-harness-signals-logger-and-the-lead-retro.md) | Harness signals; closing needs the owner's `OBJECTIVES.md` edit. |
| [850](pending/850-database-space-left-after-the-2026-12-25-cleanup.md) | Space left after the cleanup: orphan database files, narrow tapes after 830. |
| [733](pending/733-ohlcv-load-lineage-file-manifest.md) | Compact load lineage; disk only. |
| [780](pending/780-retire-the-frozen-unread-apr-keys-and-tables.md) | Retire unread APR keys after the read; one missing key with a hardcoded fallback. |
| [787](pending/787-gate-show-added-research-lines-run.md) | Gate should show that added research lines run. |
| [792](pending/792-selection-time-record-for-canonical-bars.md) | Record each canonical selection, after 650 part C. |
| [818](pending/818-apr-guard-hardening.md) | APR guard leftovers: migration 692 and unexplained values. |

**Not in this list:** `deferred/` (each file names its gate). `completed/` is history from before the removal rule.
