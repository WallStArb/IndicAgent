# Todo Priorities

**Scope:** `pending/` only: small, single-session todos. Phases (ROADMAP.md) are a separate track; phase-scoped or hard-gated work lives in `deferred/` with a status line. This file is the single source for todo prioritization; ranking is the owner's judgment, not automated. A "Gate:" line rots: re-check a deferred gate against live state before citing it.

**Tiers:** P0 = fix soon, real gap or bug. P1 = high value, quick, unblocked. P2 = real value, not urgent. P3 = hygiene, docs, process. Principles and the Musk step order: `CLAUDE.md`; phase status, runs and the path: `.planning/STATE.md`; history lives in git and each todo's closure note. Process rules: `docs/research/roadmap-and-priorities-decisions-archive.md`.

Every idea family for testing, with status and looks: [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md).

## Critical path

Ranked 2026-12-21 by what each step unblocks and what it costs. Heavy means it holds the heavy slot; one heavy job at a time. Effort figures marked "est" come from the todo or runbook, not a fresh measurement. Live state: `.planning/STATE.md`. Reranked 2026-12-24 to the owner's ruling that a daily book comes before intraday.

| Rank | Todo | Impact (counted test it unblocks) | Effort |
|---|---|---|---|
| 1 | [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | The first book candidate, the combined-feature ridge book. E17 passed and the book smoke ran (2026-12-24). Then the coverage-denominator fix lands on the owner's yes, Part C reruns at that head, bind commit, registration entry, migration 692, the owner's lift of the hold, the one book run and one `select_books` read | Part C about 35 h (est), book run about 2 to 4 days (est), both heavy. Launch checks by hand are listed in the todo |
| 2 | [745](pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md) | A daily book earns nothing until a sealed forward span accrues, and calendar time cannot be bought back (owner 2026-12-23: build it now). Plans 188-01 to 07 landed; nothing lands or applies before the 442 read | Build beside the heavy slot; applies after the read |
| 3 | [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | Daily bars for every member, which the forward span and the next daily book both read. Needs a Massive split source (649) | Code and tests beside the heavy slot; policy change and applies after the read |
| 4 | [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | Part C passed for the pre-batch StepM hash only (ledger 2026-12-17c declared, 2026-12-21a the result); a rerun is owed before the 442 book run, at the coverage-fix head once it lands. Parts A and B remain a draft | Part C rerun about 35 h, heavy (part of rank 1) |
| 5 | [584](pending/584-corpus-rerun-fix-manifest.md) | Intraday pin gate, after the daily book: migration 678 (applied 2026-12-23, ledger 2026-12-23a), Class A fill (1,184 names), 32-name 5m load, slot_coverage refresh | Apply and loads hours (est); slot_coverage about 87 min serial (est); heavy for the fill and refresh |

Parked until after the counted read (`claimable: false`; each touches battery-closure code, a shared write or a timer unit): 601, 733, 789, 780 (the migration 676 apply), 747 (S0 wiring) and the branch deletions. Each keeps its row below. The auction hold (deferred [801](deferred/801-auction-to-auction-hold-register-and-run.md)) is off the ranked path: it waits for 457 and has nothing scheduled.

## P0: Gates the data gate or the next counted test

| Todo | Why now |
|---|---|
| [584](pending/584-corpus-rerun-fix-manifest.md) | Intraday rerun manifest (lead ruling 2026-11-29: stays P0). The 1d half is done. Holds the open 770 items and the merged intraday gates. |
| [588](pending/588-184-admission-holes-from-wave-review.md) | Gates the first counted test with an input member. Parts A, B landed. Next: part C dry S0 build; the 1d half (442's own panel) comes before the bind. |
| [830](pending/830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md) | New 2026-12-23. Deadline 2027-01-09: hash, day coverage and re-pull of the tape outputs, after the running pull ends. |
| [839](pending/839-sharpe-ignores-hold-overlap-and-power-bar-is-not-the-selection-bar.md) | New 2026-12-23. Stored Sharpe ignores the five-session overlap (years to confirm up to about 5 times too short); power gate below the selection bar. Plan no test date from the Sharpe. Code after the 442 read. |
| [842](pending/842-stale-arbitration-quarantine-flags-drop-good-massive-bars.md) | New 2026-12-24. Stale arbitration quarantine flags drop good daily bars, clustered on stress days; wait for the 442 read. |

## P1: On the path to the next counted test

Ordered by the path in `.planning/STATE.md`; none lands in an armed chain.

**The counted 1d answer (order: diagnostic, new battery, re-record record and measure, `select_books` read by hand)**

| Todo | Why now |
|---|---|
| [746](pending/746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md) | Determinism proof is vacuous. Rule from `logs/lead/746-ruling-draft.md` (the `ic_sweep_recheck --replay-head` tooling it carried is on main; branch archived 2026-12-16); Arm 1 retargets to the records of run `9e302e3b` (recorded 2026-12-16). |

**After the counted 1d read: the intraday run**

| Todo | Why now |
|---|---|

**Then the ridge book, the disclosure and the runner**

| Todo | Why now |
|---|---|
| [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | Combined-feature ridge book. E17 passed and the book smoke ran (2026-12-24); next the coverage-denominator fix (owner yes), the Part C rerun at that head, bind, registration entry and the run. Manual launch checks in the todo. |
| [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | Part C passed for the pre-batch hash only; a rerun is owed before the 442 book run, at the coverage-fix head once it lands. Parts A and B remain a draft. |
| [747](pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md) | Parked until after the counted 1d read. Owner decision. The state axis landed (`279f30c10`); runner wiring from `wip/747-wiring-1214` after the counted read; carries the per-state IC disclosure. |
| [614](pending/614-refactor-audit-2026-11-14.md) | Slot K: `measure.chunked` is outside the `ic_measure` job keys, so an edit would not move them. Hash it and guard `src` imports. |

**Nightly integrity**

| Todo | Why now |
|---|---|
| [649](pending/649-splits-after-the-massive-seam-need-a-detector.md) | Splits after the Massive seam have no working detector for Massive bars. A Massive split source is a precondition of 650. Single-name reselect is in 650. |
| [836](pending/836-dated-massive-pulls-before-the-plan-ends.md) | New 2026-12-23. Deadline 2027-01-09: weekly day and minute aggregate pulls and a second REST reference capture on 2027-01-06. |
| [843](pending/843-whole-market-capture-and-one-freshness-monitor.md) | Revised 2026-12-24 (owner). Capture everything Massive serves, every symbol; one freshness monitor. First, files only and before 2027-01-09: whole-table statements, forex and crypto bars, then the filing families never captured (index, Forms 3 and 4, insiders, 8-K disclosures, 13-F), once the tape pull ends about 12-26. 10-Q text needs the SEC: owner to approve the source and give a contact email. Database loads wait for the 442 read. |
| [845](pending/845-10q-text-from-the-sec.md) | Owner 2026-12-24: 10-Q text. SEC source approved; no request until the owner gives a contact email. Report format and space before a bulk pull. |

## P2: Real value, not urgent

**Time to a counted answer**

| Todo | Why now |
|---|---|
| [745](pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md) | Owner 2026-12-23: build the sealed forward test now, apart from the capital phase; freeze record and input capture first, runner ready by the first selection. Plans 188-01 to 07 landed 2026-12-23; nothing from 188 lands or applies before the 442 read. |
| [457](pending/457-family1-slot-subsets-through-the-runner.md) | Built on `wip/457-824-rebased-1223`; lands 457, 824, 820 in one push after the 442 read, before the intraday measure. Needs re-review; the owner rules the pass rule first. |
| [820](pending/820-narrow-the-persistent-stepm-closure-to-named-functions.md) | Built and re-reviewed on `wip/820-narrow-stepm` (1c80ffaf2), stacked on 457 and 824. Needs the owner's yes on its ledger entry and `gate.py` on the final head; lands after the 442 read. |
| [844](pending/844-post-442-feature-layer-batch.md) | New 2026-12-24. Feature-layer batch after the 442 read: widen 820 to all three batteries first, date-only columns out, candidate lane, intraday disk limit, frozen-book feature store. |
| [800](pending/800-idea-lane-prereg-drafts-register-and-run.md) | Parked until the heavy slot frees (not claimable). Four idea-lane preregistration drafts (earnings premium 2 series, rolling beta x regime 8, H-B low risk 6, discreteness parked 1) wait on their blockers. |
| [818](pending/818-apr-guard-hardening.md) | Mostly landed in the key-move batch (live audit at run start, label and value checks); dividend keys guarded (690 applied). Left: apply migration 692 (before the 442 book run, audit right after) and the legacy current-value rows. |
| [799](pending/799-book-launch-check-compares-the-power-records-bar-inputs.md) | Parked until the closure freeze lifts (not claimable). `book_launch_check` compares only the share and the planted IC, not `budget_m`, `screen_alpha` or `power_code_key`; a changed bar passes silently. A tightening ledger-amendment candidate. |
| [792](pending/792-selection-time-record-for-canonical-bars.md) | Parked until the raw-kind stack has landed (not claimable). No record dates a canonical selection, so a split recorded after the last selection is undetectable; SITM 5m stayed 3x-stepped for eight days. |
| [841](pending/841-otel-metrics-init-never-fails-loud.md) | New 2026-12-23, P2. A dead collector leaves services running with no metrics; the documented hard failure never raises. |
| [787](pending/787-gate-show-added-research-lines-run.md) | New 2026-12-15, P2. The 779 gate lists added research lines and does not show they run. |

**Runner, measure and research**

| Todo | Why now |
|---|---|

**Data, costs and the capital phase**

| Todo | Why now |
|---|---|
| [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | Massive forward feed: daily files become the source (owner 2026-12-23; Alpaca pulls stopped, G0 dead). Code and tests can be built beside the battery; policy change and applies wait for the 442 read. |
| [516](pending/516-spin-off-action-type-as-a-research-layer-distribution.md) | CTVA is held. Count spin-offs among members (they read as losses), then decide the `spin_off` action type. |
| [437](pending/437-first-cut-cost-model-commission-and-spread.md) | Raised to P1 2026-12-23. First cut built (`trading_cost.py`, quoted half-spread calibration); open: fee rates and the first net expectation before a promotion decision. |
| [837](pending/837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md) | New 2026-12-23, parked. Tier floors declared (ledger 2026-12-19a), not built; after the 442 read, ordered against 770 and 584. |
| [536](pending/536-forward-span-read-guard-for-ad-hoc-queries.md) | Owner installs the forward-span guard hook (action sheet 10) before the first forward-span read. |
| [833](pending/833-approved-security-hardening-steps.md) | New 2026-12-23. Owner-approved; first window between E17 and Part C, the rest after the 442 read. Details in the lead's local runbook. |
| [826](pending/826-platform-prior-ideas-into-one-design-input.md) | Widened 2026-12-23 (owner): consolidate architecture, idea and research docs into one source of truth, then delete or stub what is replaced; plan first, review per area; docs only, with 825. |
| [827](pending/827-project-housekeeping.md) | New 2026-12-23 (owner). Housekeeping: worktrees, branches, logs, memory, dead code (closures wait for the runs); no data deletion. |

## P3: Hygiene, docs, process

**Quick close** (small; do not expand the scope)

| Todo | Why now |
|---|---|
| [789](pending/789-commodity-ts-proxy-threshold-missing-live-hardcoded-fallback.md) | Parked until after the counted 1d read. Not claimable, low. `alpha.commodity_regime.ts_proxy_threshold` is seeded but missing live; `commodity_momentum_ts.py:115` falls back to a hardcoded 0.25 (APR violation). |
| [685](pending/685-harness-signals-logger-and-the-lead-retro.md) | Quick close. Run `harness_signals.py --summary 14`, record the `1850fb596` judgment, drop the orient line. |
| [397](pending/397-universe-dimension-views-and-instruments-boundary-test.md) | Quick close. CI boundary test on raw `FROM instruments` reads with a shrink-only allow-list; no views. |

**Timers, pipeline and performance**

| Todo | Why now |
|---|---|
| [733](pending/733-ohlcv-load-lineage-file-manifest.md) | Parked until after the counted 1d read. Code and migration 652 are on main. Reader check, then `ops_load_lineage_compact.py --apply` and `--verify` in a quiet window on the lead's go, then reclaim space. |

**Code, docs and data residue**

| Todo | Why now |
|---|---|
| [656](pending/656-integration-test-harness-redesign.md) | Task 4: integration baseline is still 2026-11-05 (`_LIVE_BUILD_ONLY`). |
| [512](pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md) | Move the exclusion rule to a canonical doc, repoint the CLAUDE.md link, recheck the 14 candidates, close. |
| [780](pending/780-retire-the-frozen-unread-apr-keys-and-tables.md) | Parked until after the counted 1d read. Code and migration 676 are on main (migration held until the 746 replays and the counted read; apply between heavy runs). |

**Not in this list:** `deferred/` (each file names its gate). `completed/` is history from before the removal rule.
