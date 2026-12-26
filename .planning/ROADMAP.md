# Roadmap: IndicAgent

What is left and in what order. Position: `STATE.md`. Todo order: `todos/PRIORITIES.md`. Ideas to test:
`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`. History: `MILESTONES.md`, `milestones/`, and git
(`git log -p .planning/ROADMAP.md` holds the earlier, long form of this file).

## Milestones

- v1.0 to v3.4: shipped or closed (`MILESTONES.md`, `milestones/v3.4-ROADMAP.md`). Phase numbers are stable ids.
- v3.5 Unified Research Pipeline, phases 183-188, active. Design:
  `docs/plans/2026-09-26-unified-research-to-production-design.md` (adopted with E18; section 16 is the sequence).

## Next, in order

| # | Milestone | Done when | Blocked by | Where |
|---|---|---|---|---|
| 1 | First counted book (442) | One run and one read, on the ledger | rehearsal, Part C (about 35 h), owner registration and hold lift | `docs/plans/2026-12-05-path-to-first-frozen-book.md`, todo 442 |
| A | Alongside 1: new daily bars | The feed switch is applied and a nightly brings every member's bar | 442's landing window for canonical writes | todo 650 |
| B | Alongside 1: Massive captures, by 2027-01-09 | Everything served is captured, verified and mirrored | date; a price source after 01-09 is not yet decided | todos 830, 836, 843 |
| 2 | Sealed forward test | A selected book accrues its forward span | none for the build | phase 188, todo 745 |
| 3 | Next daily book | A member list passes the power screen, then rehearsal and run | more unlike members (0.03 power as listed) | todo 847 |
| 4 | Dividend data repaired | Stored dividends rebuilt | the 442 read | todo 846 |
| 5 | Intraday counted answer | 1h, 15m, 5m sweeps read | intraday data gate | todo 584, `docs/plans/2026-12-04-post-alltf-ic-sequence.md` |
| 6 | Families after the answer | Books from the selection set, then preregistered families | 5, or the owner's daily-first order | the hypothesis queue |
| 7 | Capital | A book confirms once on its forward span with positive net expectation | 2 and elapsed time | phase 188 capital part |

## Phases

Plan files of phases 186 and 187 that ran and that nothing open cites are in git, `git show 2482870a4:<path>`; each keeps its
SUMMARY in the phase directory.

Complete: 183 research layer (11 plans), 185 daily data foundation (53), 189 IBKR fetch consolidation (vendor since
deleted), 190 provider history plane (7), 191 unified raw bar table (25). Phase 192 (Massive flat files and identity,
todo 600) ran through todos; its raw load and step 7 are done.

### Phase 184: Multi-timeframe research inputs

**Goal:** predictors computed on any timeframe can enter a book on one clock without a lookahead, a filled value or a
second implementation of a feature. Supported at close: daily books with 1d, 1h, 15m and 5m sources and 1h books with
1d sources, horizon 1, equal weight; other routes are refused at spec load until an E17 cell certifies them. Scope
B1-B8 and requirements: `184-RESEARCH.md` in the phase directory. Depends on phases 183, 185 and 186's kernel registry.
Plans 01-10 complete.

- [ ] 184-11-PLAN.md - IC term structure by lag as a record nothing reads; `term_structure_lag.py` exists, unwired
- [ ] 184-12-PLAN.md - dry S0 on the rebuilt table; folded into the 442 S0 grid, intraday half follows todo 584
- [ ] 184-13-PLAN.md - economic block in S0 (branch `wip/184-batch-prebuilt`); the ALFRED reload it waited on closed 2026-12-16
- [ ] 184-14-PLAN.md - economic members and the one-session shift test; after 184-11 and 184-13

### Phase 186: Old ensemble chain retirement and ic_engine re-scope

**Goal:** one route from research to capital. 31 of 32 plans complete; the 1d corpus is stored and measured.

- [ ] 186-28 ic_engine re-scope close (D-35): the 186-14 fresh IC writer run on the rebuilt table; folded into todo
  584's intraday stage

### Phase 187: Research core: recipe book, selection, construction

**Goal:** every look at the vintage is recorded and priced, and every book tests the construction. Plans 01-16
complete; 17 and 18 wait on the first feature family. The StepM battery the counted read needed passed (ledger 2026-12-15c).

- [ ] 187-17-PLAN.md - single_writer enforced by per-writer database roles (`wip/187-17-replan-1216`)
- [ ] 187-18-PLAN.md - research package split and the terminology renames of design section 15 (`wip/187-18-design-draft`)

### Phase 188: Forward runner and capital tier

**Goal:** a frozen book runs forward on the same code that tested it, and capital is sized on it. Depends on a frozen
book and the forward feed (todo 650); sizing and capital depend on a confirmed book.

- [ ] 188-01 to 188-07 (the minimum slice, todo 745, built now: owner 2026-12-23)

## Parked

- 145 stratification dimension; 147 I7 evaluation (v2.x); 149, 150 precedent engine (predictors enter books as members)
- 151 waves 6-7 interaction sweep (superseded by `interaction_family`); 152, 153 IC governance (folded into phase 188)
- 155 alternative data (no source); 156, 157 portfolio and sizing (phase 188); 158, 159 live execution (after a confirmed book)
- 168 cost-hurdle construction; 169 symbol state query layer (design only)
