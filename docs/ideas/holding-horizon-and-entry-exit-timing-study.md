# Holding horizon and entry and exit timing: a counted study

**Status:** Idea, 2026-12-22. Owner origin, typed to the chief between 02:00Z and 02:06Z 12-22: "we wouldvwant to pptimize holding times and entry or ecot times as well ibdont know if we everboptimized the hold horizons". Nothing is queued; this is a request to design the study, not a step.

## What is known (from the chief's search and the lead's check, not a full audit)

- Family 1 exit and entry timing was read once on a small grid (iteration 4, 2026-09-29).
- Corpus IC was flat per square-root horizon at 10 sessions. Corrected 2026-12-23: single features were measured at 1, 5, 21 and 63 sessions in the counted 1d sweep (ledger 2026-12-16a; `alpha.ic_measure.horizons`), so a menu of long horizons is no longer blind to them and names that sweep in `informed_by`. That no book has been tested at 10 sessions or more is unverified beyond the grep below.
- The 442 book is a daily h = 5 book. Its horizon was set by the path to the first book, not chosen by a horizon sweep.
- The IC measure reports each feature's IC term structure. That ranks features by horizon; it does not choose a book's holding period, and it does not time entries and exits inside a session.
- No pending todo or idea doc was found that sweeps holding horizon or entry and exit slot. Unverified beyond a grep of pending todos and docs/ideas.

## The study, as it should be declared

1. A fixed, written grid before any run: holding horizons in sessions (for example 1, 2, 5, 10, 20, 40, 60) crossed with entry and exit slot offsets for the intraday-capable families (open, 15m offsets, close; the auction hold is the first instance and its step 1 scan is running).
2. Every cell is a counted look, charged to n_looks under E18; selection is Romano-Wolf StepM over the whole grid, never the best cell reported alone.
3. Executable returns only (market-on-open entry and exit through the kernel `panel.forward_returns`); costs never enter the statistic, and promotion needs positive net expectation (turnover grows as the horizon shrinks, so the shortest horizons pay for it there).
4. Overlap handled by the existing persistent overlap rule (each new horizon needs its own attestation battery before a counted read, so the grid is gated by that cost, about 35 hours a horizon on the current machine). Coverage checked 2026-12-23: the StepM records cover plain attempts at 1, 5, 21 and 63 sessions, and persistent attempts, the kind slow stored features need, at 5 only. A slower book at 21 or 63 therefore still needs its own certificate, but a menu of 1, 5, 21 and 63 reuses more than 10, 20, 40 and 60 would.
5. The result is a horizon-and-timing surface per book, read once, on the search data before 2025-12-24, never tuned afterwards. Corrected 2026-12-23: the first version put this read on each book's unsearched span, which would have spent the forward span on a grid. Only one frozen cell is confirmed forward, once.

## A second form: choose the horizon inside the training folds (2026-12-23)

The grid charges every cell and shows the whole surface. A nested form puts a fixed menu of holding periods in the spec and picks one inside each training window, as the 442 draft picks its ridge penalty. The tested series is then one attempt.

- It answers "does a book that chooses its own holding period earn more than zero", not "which period is best".
- The report hides the per-horizon results. Once a person or agent reads them, each is a look and is charged.
- It needs its own null battery with the choice inside the simulation, a memory and an embargo that cover the longest horizon on the menu, and one rule for scoring the switch between periods. Today's runner holds one horizon per book, so this is a build.
- Recommended for slower books. Family 1 keeps the grid in `docs/plans/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md`, since its question is the timing itself.

## Where it queues

After the 442 counted read, because every new horizon needs its own attested null battery and the heavy slot is held by the 442 chain until then. First cheap step with no battery: read the term structure already recorded at 1, 5, 21 and 63 sessions. Measuring a new horizon is not free: each new cell is a counted attempt (E21), and nothing is charged while the owner's hold of 2026-12-22 stands. A todo is filed when the owner or lead rules the first step; the chief owns no lane.
