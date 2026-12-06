---
status: pending
objective: O1
priority: P1
filed: 2026-09-26
source: adopted unified design (todo 436), sections 4.1 and 4.5; Fable review items 3 and 6
---

# Attempt 1 as single-family books plus a pod book; E17 memory rule for fitted combiners

## What

1. `spec.py` `_check_book` refuses a book whose families differ in panel, horizon or factor spec,
   so families 1 (15m, horizon 2) and 2 (session legs, horizon 1) cannot share a book. Run them as
   two single-family books, then a pod book whose series is the session-level sum of their E17 D_s
   series (its own book type and attempt).
2. The runner passes `memory_sessions = max(slot_histories)` for books, which ignores a fitted
   combiner's training reach and a partial-adjustment rate below 1. Set L = member memory +
   combiner training reach + horizon-rule reach, and add ridge and kappa cells to E17's H0 battery
   before any attempt uses them.
3. Anchor combiner refits to calendar dates rather than the panel's first row, so forward runs
   refit on the same dates.

Owned by the phase 183 session (owner of `runner.py`, `timing.py`); coordinate before editing.

## Done when

Attempts 1a, 1b and 1c are runnable and the H0 battery covers fitted combiners.

## Owner decision 2026-12-05: the combined-feature book, first new research design

The owner approved this as the point of the system: after the books built from the selected cells, the first new research design is one book over every admitted daily feature at once, a regularized linear combination (ridge, walk-forward, in-fold signs), judged as one counted attempt. A combined forecast gains significance with the square root of its breadth, which is how many weak, imperfectly correlated signals become edge; the single-cell selection at the vintage bar keeps only the strongest cells. This todo's scope is that book's prerequisites, unchanged in substance: the multi-input battery certificate at the real member count (E17's memory rule for fitted books, combiner and partial-adjustment reach, with H0 cells), the spec, the registration and the run. Unpaused; it runs as soon as its certificate and battery cells are attested, beside the frozen daily residual family, which needs no build. Its results report by segment (todo 747).
