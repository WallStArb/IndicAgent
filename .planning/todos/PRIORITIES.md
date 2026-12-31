# Todo Priorities

**Scope:** all order: the dated plan, the todo ranks (`pending/` only) and the later milestones. Phase goals and plan boxes are in `ROADMAP.md`; gated work is in `deferred/`, where each file names its gate. Ranking is the owner's judgment, not automated. A gate rots: re-check it against live state before citing it.

**Tiers:** P0 = fix soon, real gap or bug. P1 = high value, quick, unblocked. P2 = real value, not urgent. P3 = hygiene, docs, process. Principles and the Musk step order: `CLAUDE.md`; where we are: `.planning/STATE.md`; history lives in git. Process rules: `.planning/PLANNING-SYSTEM.md`.

Every idea family for testing, with status and looks: [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md).

**Weekly triage due:** 2027-01-11. Each triage moves this to the first Monday after both this date and the day it ran (`PLANNING-SYSTEM.md`, "Removal rule").

**Landing window rule:** code and tests proceed on branches now. Canonical data, and anything the 442 panel reads, changes only
"after the replay": after the 442 read and its segment replay (about two days later). It applies to 650's writes, 846, 851, 837,
864, 844, 614, 733's backfill (in 827), 745 and the 457 branch.

## The next three weeks

The one dated plan (owner 2026-12-26). Each line passes or fails; the lead updates it at the weekly triage and drops a
week when it ends. Ranks below say what each todo gets us.

| By | Deliverable | Done when | Blocked by | Needs the owner |
|---|---|---|---|---|
| 01-08 | 442 ready to run | determinism proof, E17 and Part C at the final head, power record, registration filled, rehearsal passed | compute, one heavy job at a time | hold lift by about 01-11 |
| 01-08 | Every listed name loads | the identity increment is installed; the nightly exits 0 on a night that loads new files (857) | none | no |
| before 01-09 | Massive captured | every 843 family verified on both hosts or given a written reason; 01-06 captures pulled; 830 hashes exit 0 | 300 GB free; a gap in the heavy slot for the hash | no |
| 01-15 | 442 counted and read | ledger result entry (K1.2 = 1) | hold lift | hold lift |
| 01-15 | After 442 | selected: its sealed forward test runs (745). Not selected: the next counted test is named (847) | the 442 read | no |
| 01-15 | Idea speed | K1.3 baseline recorded; screen verdicts reported weekly (859) | lead | target sign-off |
| 01-15 | Universe per strategy | the predicate is built and on main; its `tier_5m` equality proof is recorded (837) | lead | no |
| 01-15 | Intraday gate | the 1h and 5m data gate has a dated pass or a named blocker (584, K2.1) | 857 | no |

## Critical path

A daily book comes before intraday (owner 2026-12-24). One heavy job at a time. This table sets the order; the steps of the first
book are in [path to the first frozen book](../../docs/plans/2026-12-05-path-to-first-frozen-book.md).

| Rank | Todo | What it gets us |
|---|---|---|
| 1 | [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | P0. The daily blend, the first counted book. |
| 2 | [830](pending/830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md) | P0, before 01-09. Tape outputs complete and hashed; no second copy (owner 2026-12-28). |
| 3 | [843](pending/843-whole-market-capture-and-one-freshness-monitor.md) | P0, before 01-09. Everything Massive serves, then one freshness monitor. |
| 4 | [857](pending/857-load-all-names-and-keep-the-identity-map-current.md) | P0, by 01-08. Every listed name loads and stays current (owner). |
| 5 | [745](pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md) | P1. The sealed forward test, so a selected book starts earning its span. Moves to rank 1 if 442 is selected. |
| 6 | [846](pending/846-dividend-data-fix.md) | P1, event stage. Dividends, spin-offs and stale flags repaired after the replay, before 847's counted run (lead 2026-12-31), so the next book's returns are right. |
| 7 | [847](pending/847-next-tradeable-daily-book.md) | P1. The next daily book. Its overlap screen on 442's dry S0 reads no return and may run before the read. It may run before the identity rebuild, with the missing names disclosed (lead 2026-12-31). |
| 8 | [832](pending/832-holding-period-and-entry-exit-timing-study-register-and-run.md) | P1. When to trade: spread and volume by minute first (no look), then the blend's fill time if it is selected, then holding period. |
| 9 | [858](pending/858-macro-and-sector-regime-layer.md) and [865](pending/865-ucr-recipe-for-every-feature-signal-and-regime.md) | P1. A regime reading for every sector and industry, and a recipe for every feature, signal and regime. One piece of work, before the rebuild. |
| 10 | [846](pending/846-dividend-data-fix.md) rebuild stage, with [851](pending/851-identity-holes-before-a-names-first-span.md), [837](pending/837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md), [864](pending/864-compute-flags-follow-current-membership.md) and [844](pending/844-post-442-feature-layer-batch.md) | P1. One data rebuild, run once, after which dividends, identity, universe and features agree. |
| 11 | [584](pending/584-corpus-rerun-fix-manifest.md) | P2. The intraday answer, after a daily book. |

The rebuild order: 846's events; 847's counted run if its screen passes; code (614, 844, 858, 865); identity (851), membership
and floors (837), flags (864); one feature rebuild and one regime build. If 847's screen fails, the rebuild moves up.

## Beside the path

| Tier | Todo | Why |
|---|---|---|
| P1 | [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | Split upkeep and the 5m switch. Canonical 1d is switched and complete through 12-30, so it no longer leads. |
| P1 | [437](pending/437-first-cut-cost-model-commission-and-spread.md) | Promotion needs net expectation: fee rates, shrinkage and a caller are open. |
| P1 | [614](pending/614-refactor-audit-2026-11-14.md) | The one batch of key-moving code edits, after the replay. |
| P2 | [859](pending/859-test-cadence-certified-shapes.md) | Certified test shapes. Build one only when a named idea passes the screen. |
| P2 | [799](pending/799-book-launch-check-compares-the-power-records-bar-inputs.md) | Launch check, gate and power-study tooling, before the next power study. |
| P2 | [841](pending/841-otel-metrics-init-never-fails-loud.md) | A dead collector is loud. Branch reviewed; lands when no writer run is live. |
| P3 | [827](pending/827-project-housekeeping.md) | Housekeeping, and the table of held branches. |
| P3 | [685](pending/685-harness-signals-logger-and-the-lead-retro.md) | Two harness tool fixes, then close; closing needs the owner's `OBJECTIVES.md` edit. |
| P3 | [512](pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md) | Exclusion rule; closes when the owner agrees to move the rule out of the todo. |

An idea that passes the screen becomes 847's next book, not a new todo. The [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md)
lists every idea and ranks none. GSD is `@opengsd/gsd-core` 1.26.0 (owner 2026-12-27); no change before the 442 read.

## Later milestones

| Milestone | Done when | Blocked by | Where |
|---|---|---|---|
| Intraday counted answer | 1h, 15m and 5m sweeps read | the intraday data gate (todo 584) | todo 584, [sequence](../../docs/plans/2026-12-04-post-alltf-ic-sequence.md) |
| Families after the answer | books from the selection set, then preregistered families | the intraday answer, or the owner's daily-first order | [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md) |
| Capital | a book confirms once on its forward span with positive net expectation | the sealed forward test (todo 745) and elapsed time | phase 188, capital part |

**Not in this list:** `deferred/` (each file names its gate). `completed/` is history from before the removal rule.
