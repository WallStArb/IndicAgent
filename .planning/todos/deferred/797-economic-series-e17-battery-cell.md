---
objective: O1
gate: "the 184 batch (`wip/184-batch-prebuilt`) has landed and the counted reads are done"
priority: P2
filed: 2026-12-17
source: plan 184-14 task 2 (economic members and the one-session shift test); 4b7f1e finding on the centred rank, lead request 2026-12-17
claimable: false
---

# Economic series: an E17 battery cell so an economic member can leave the refusal

Not claimable until the 184 batch (`wip/184-batch-prebuilt`) has landed and the counted reads are done: the cell edits the battery and the runner, both in the persistent-hash and e17 closures.

Plan 184-14 builds economic members on the book clock and a one-session shift test recorded with every attempt that uses one, and refuses them outside synthetic mode (184-REVIEWS row 9): no battery certificate covers an economic member, so `_check_input_members` raises for real and exploration runs. This todo is the cell that removes that refusal.

Done when: an E17 battery cell exists for a step-function daily series (values change only at release dates, monthly and weekly cadences) aligned to the book clock with max-age staleness (NaN beyond `max_age_sessions`), with its null and planted calibration run through the battery's own path, a certificate that covers it, and `admit` accepting the economic kind. Then the real and exploration refusal is deleted and its test with it.

Finding to design around (4b7f1e, 2026-12-17). An economic series holds one value per row, the same for every symbol (`member_input` returns it broadcast to `[n, m]`). Under the `centred` signal (`families/features.py`, the per-row centred rank) every symbol ties, so the member's alpha is 0 on every row. A book of that member scores a degenerate statistic, and the planted release-time-edge test the plan asks for (the value predicts the return of the session it is released in; unshifted t large, shifted t collapses) cannot be built on it. A usable economic member needs a signal that gives the series a cross-sectional shape, a per-symbol loading (a beta to the series, fitted in-fold) or an interaction with a feature, or a timing statistic that reads the series as a market-level exposure. Pick that first, then plant the edge on the cell. The wiring tests in `tests/unit/research/test_economic_shift_test.py` use an identity shift for this reason and check the plumbing only.

Stated limits of 184-14 as built, each loud: economic members run in synthetic mode only; a ridge_multi book with an economic member is refused at the start of `run_book` (the shift test rereads an in-memory stack and a ridge_multi book streams its members to a store; extend the shift test to a stored stack in this todo if a ridge_multi economic book is wanted); the shift test never feeds selection and carries no verdict.

Keys: the batch moves the persistent hash and the e17 key (the runner and `evidence.py` are whole in those closures); the cell moves them again. Record the final keys at the landing head, not here. Estimate: a design half day for the signal, then the cell and certificate (not measured).
