# Roadmap: IndicAgent

Phase goals and the plan boxes still open. Order, dates and later milestones: `todos/PRIORITIES.md`. Position: `STATE.md`.
History: `MILESTONES.md`, `milestones/`, and git (`git log -p .planning/ROADMAP.md` holds the earlier, long form of this
file).

## Milestones

- v1.0 to v3.4: shipped or closed (`MILESTONES.md`, `milestones/v3.4-ROADMAP.md`). Phase numbers are stable ids.
- v3.5 Unified Research Pipeline, phases 183 to 188 and 193 to 195, active. Design:
  `docs/plans/2026-09-26-unified-research-to-production-design.md` (adopted with E18; section 16 is the original sequence, for the record).

## Phases

Finished plans, summaries and evidence that nothing cites are in git only: `git show 2482870a4:<path>` for the plans of
phases 186 and 187 cut earlier, `git show d4c1f5753:<path>` for what the 2026-12-31 records cleanup cut.

Complete: 183 research layer (11 plans), 184 multi-timeframe research inputs (10; its last four plans moved, below), 185
daily data foundation (53), 186 old ensemble chain retirement (31; 186-28 moved), 187 research core (16; 17 and 18 moved),
189 IBKR fetch consolidation (vendor since deleted), 190 provider history plane (7), 191 unified raw bar table (25). Phase 192
(Massive flat files and identity, closed todo) ran through todos; its raw load and step 7 are done.

What 184, 186 and 187 left open, each in one todo:

| Plan | What it was | Now in |
|---|---|---|
| 184-11 | IC term structure by lag, a record nothing reads | built: `runner.py` imports `term_structure_lag`; whether to keep it is todo 614's |
| 184-12 | dry S0 on the rebuilt table; the daily half went into the 442 S0 | todo 584, intraday half |
| 184-13, 184-14 | economic block in S0; economic members and the one-session shift test | todo 858, second stage |
| 186-28 | `ic_engine` re-scope close (D-35): the fresh IC writer run on the rebuilt table | todo 584, intraday stage |
| 187-17 | one database role per writer | todo 833 |
| 187-18 | research package split and the renames of design section 15 ([draft](phases/187-research-core-recipe-book-selection-construction/187-18-DESIGN-DRAFT.md)) | todo 614 |

Phase 184 left supported: daily books with 1d, 1h, 15m and 5m sources and 1h books with 1d sources, horizon 1, equal weight; other
routes are refused at spec load until an E17 cell certifies them (scope: `184-RESEARCH.md` in the phase directory).

### Phase 188: Forward runner and capital tier

**Goal:** a frozen book runs forward on the same code that tested it, and capital is sized on it. The minimum slice (todo 745) is
active now (owner 2026-12-23); the capital part waits for a confirmed book.

- [ ] 188-01 to 188-07 (the minimum slice, todo 745)

### Phase 193: Regime layer and recipes

**Goal:** every sector, industry and group has a dated regime reading that a recipe can recompute, and every registered feature,
signal and regime has a recipe a test can recompute. Depends on the 442 read. Todos 858 and 865; not planned yet.

### Phase 194: One data rebuild

**Goal:** one rebuild after which dividends, identity, universe, flags and features agree. Its event stage (todo 846) starts first,
after the 442 read and its replay, and comes before the next book's counted run; the rebuild stage depends on phase 193's code.
Todos 846, 851, 837, 864, 844 and 614; not planned yet.

### Phase 195: Intraday answer

**Goal:** the 1h, 15m and 5m sweeps are read, one ledger entry each. Depends on phase 194 and a daily book. Todo 584; not planned yet.

Todos 847, 832 and 859 stay todos: each is one test or a condition.

## Parked

- 145 stratification dimension (now segment labels, todo 847); 147 I7 evaluation (v2.x); 149, 150 precedent engine (predictors enter books as members)
- 151 waves 6-7 interaction sweep (superseded by `interaction_family`); 152, 153 IC governance (folded into phase 188)
- 155 alternative data (no source); 156, 157 portfolio and sizing (phase 188); 158, 159 live execution (after a confirmed book)
- 168 cost-hurdle construction; 169 symbol state query layer (design only)
