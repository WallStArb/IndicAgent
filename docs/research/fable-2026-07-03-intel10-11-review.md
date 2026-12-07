# Review of the confluence-persistence and dual-track ideas (intel-10, intel-11) (stub)

Date: 2026-07-03. Status: historical review; its restructure was adopted and folded into the unified design (2026-09-26). Full text: git history before this commit.

Verdict: the statistical hygiene in both ideas is real; the architecture around it is superseded. A confluence is a governed predictor, not a new terminal layer.

Findings (F1 to F10), kept as design rules:
- F1: everything that forecasts is a predictor measured by one engine, weighted once, emitted once, validated by one frame simulator. A confluence is a nonlinear function of feature columns, NULL where the condition is absent (never zero). No bespoke gate machinery, lifecycle tables, event table or live daemon at confluence grain.
- Novel content to keep: gate 1, marginal lift over the additive null (partial IC or incremental OOS R2 against the linear combination of the confluence's own constituents), as a kernel gate mode shared with interaction candidates; mandatory winner's-curse shrinkage on the persisted estimate; occurrence effective-N correction; per-concept calibration monitoring; out_of_scope tracking; conservative combination of simultaneous confluences.
- F3: the gate 1 null must be the calibrated, shrunk additive baseline, so shrinkage and calibration are hard prerequisites.
- F5: no new `confluence_events` table; use the emission tier and frames.
- F7 (One Model, One Book): one forecast per (symbol, tf, bar) is the end state; sparse emission and dense forecast are two read surfaces of the same forecast, so there are no tracks. Promoted to `docs/foundation/principles.md`.
- F8: the cross-sectional relative-value argument is the strongest content and needs a measurement mode, not a track: cross-sectional rank IC across the universe (with the effective-N correction, since correlated symbols on one bar are not independent observations) plus a counterfactual decile-spread simulation, dollar-neutral, executable returns, cost applied per leg. If cross-sectional IC does not beat time-series IC or the spread does not pay net of costs, the idea dies cheaply.
- F9: a named PortfolioTrack with zero code is premature architecture; the portfolio constructor waits for evidence. `docs/research/trade-construction-layer.md` cites this finding.
- F10: restate scoping triggers as the verdict on OOS data, not as machinery completion.

Solid and untouched: the gate template (marginal-lift null, search-level BH-FDR, walk-forward stability, calibration, cost hurdle at executable returns, OOS confirmation, shadow promotion at n >= 100 and bootstrap lower bound > 0), shrinkage-mandatory, frozen-at-fire-time claims, never delete retired.

Outcome: `docs/foundation/principles.md` (One model, one book); `docs/research/trade-construction-layer.md`; the confluence idea is in `docs/research/archive/v3-era-intel-governance-backlog-stub.md`.
