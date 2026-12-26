---
objective: O1
gate: "the first tradeable book is read"
priority: P1
filed: 2026-09-26
source: adopted unified design (todo 436), section 6.1 (UD-22)
---

# generated_family: register the first grammar over daily OHLCV on the 931 names (attempt 3b)

## What

Discovery without preconceptions: a registered grammar enumerates candidate predictors from
primitives (returns, volume, range, overnight and intraday legs, calendar position, SCH sector
aggregates) with causal operators (lag, difference, trailing mean, z-score and rank,
cross-sectional demean and rank, products of two terms), windows from a fixed menu, depth 2.
Selection and weighting only inside training folds (in-fold IC, then ridge); one grammar
configuration plus selector is one attempt.

1. Write and register the grammar spec (the only preconception is the grammar).
2. Enumerate lazily: never materialize the library (about 5,000 candidates x 931 names x 5,000
   sessions is about 93 GB in float32); per-fold sufficient statistics one candidate block at a
   time, as `combiner.py` does for ridge.
3. Declared memory per generated expression from its windows (E17 L rule, design section 4.5);
   S3 causality probe on a sample of generated members.
4. Run as attempt 3b once the S1 residual target exists on the 931 names and E17's H0 battery has
   ridge cells.

## Done when

The grammar is registered, the enumerator and in-fold selector pass synthetic power and H0 checks,
and attempt 3b is recorded.

## Dividends (todo 428, closed 2026-09-26)

A daily-clock spec declares `panel.total_return: {suspect_yield: <x>}`. Price-only daily returns
carry every ex-dividend drop as a loss, which biases daily targets and can manufacture
price-level signals on high-yield names. See `research/dividends.py`; state the suspect_yield
(0.10 is the value the reference checks used) in the pre-registration.

## Note 2026-11-09

The grammar's primitives come from the data adjacency register (todo 603); its candidates share one look-count budget with the discovery sweep (todo 601).

## Owner decision 2026-12-05: the hypothesis-generating machine

The owner wants the machine to generate hypotheses, test them at scale, and propose new ideas inside existing families and new families. This todo's grammar is the generation half of that standing program; the scouting ladder (todo 603) is the other half. Schedule: built now as a build-ahead lane and landed in the re-pin window after the scope-all stage's compute; its first generated families run after the named families in the queue. The scope stands as written (a registered grammar with in-fold selection, never materialized); the first version is over daily OHLCV, and intraday primitives follow the timeframes-by-default rule once the daily version has run.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Owner decision 2026-12-05: the grammar is the generation half of the standing hypothesis-generating machine (it proposes members inside families and new families). Built now as a build-ahead lane, landed in the re-pin window after the scope-all stage's compute; the first generated families run after the named families. First version over daily OHLCV as written.

## Merged from todo 744 (triage 2026-12-13)

- [ ] (744) Before any panel is read, fix: terminal set, operator set, maximum depth and size, enumeration order, in-fold selection rule, panel set and seed.
- [ ] (744) A battery cell for the grammar size; a failed cell refuses the run. Then the spec and its hash.
