# AlphaEmitter: stage 4 emission mechanisms

**Status:** closed, never built. `alpha_events`, `alpha_publisher` and the emission stage were deleted in phase 186; position weights come from a construction rule (unified design, UD-04). The threshold sweep's verdict is in `docs/research/summary-cards/legacy-em-cal-emission-threshold.md`.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/research/measurement-alpha-emission.md`

## Ideas worth keeping

- Calibrate a trade threshold empirically: per (timeframe, regime), maximise net return per event after cost floors, subject to a minimum event count; a stratum below the floor inherits the timeframe threshold rather than fitting its own.
- Calibrate on in-sample data only; the holdout is looked at once, through the single authoritative gate.
- Rejected: a continuous emission channel (duplicates the stored score), a researcher-defined cross-timeframe confirmation gate (cross-timeframe agreement belongs in a feature whose IC is measured), and per-symbol thresholds (more cells than any sample supports).
