# Holding horizon and entry and exit timing: a counted study

**Status:** Idea, 2026-12-22. Owner origin, typed to the chief between 02:00Z and 02:06Z 12-22: "we wouldvwant to pptimize holding times and entry or ecot times as well ibdont know if we everboptimized the hold horizons". Nothing is queued; this is a request to design the study, not a step.

## What is known (from the chief's search and the lead's check, not a full audit)

- Family 1 exit and entry timing was read once on a small grid (iteration 4, 2026-09-29).
- Corpus IC was flat per square-root horizon at 10 sessions; horizons of 20 to 60 sessions were never measured.
- The 442 book is a daily h = 5 book. Its horizon was set by the path to the first book, not chosen by a horizon sweep.
- The IC measure reports each feature's IC term structure. That ranks features by horizon; it does not choose a book's holding period, and it does not time entries and exits inside a session.
- No pending todo or idea doc was found that sweeps holding horizon or entry and exit slot. Unverified beyond a grep of pending todos and docs/ideas.

## The study, as it should be declared

1. A fixed, written grid before any run: holding horizons in sessions (for example 1, 2, 5, 10, 20, 40, 60) crossed with entry and exit slot offsets for the intraday-capable families (open, 15m offsets, close; the auction hold is the first instance and its step 1 scan is running).
2. Every cell is a counted look, charged to n_looks under E18; selection is Romano-Wolf StepM over the whole grid, never the best cell reported alone.
3. Executable returns only (market-on-open entry and exit through the kernel `panel.forward_returns`); costs never enter the statistic, and promotion needs positive net expectation (turnover grows as the horizon shrinks, so the shortest horizons pay for it there).
4. Overlap handled by the existing persistent overlap rule (the StepM attestation covers h = 5; each new horizon needs its own attestation battery before a counted read, so the grid is gated by that cost, about 35 hours a horizon on the current machine).
5. The result is a horizon-and-timing surface per book, read once, on the unsearched span of each book, never tuned afterwards.

## Where it queues

After the 442 counted read, because every new horizon needs its own attested null battery and the heavy slot is held by the 442 chain until then. First cheap step with no battery: extend the IC term structure the IC measure already writes to horizons of 20 to 60 sessions as a screen (a read, not a test), then declare the grid. A todo is filed when the owner or lead rules the first step; the chief owns no lane.
