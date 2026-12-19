---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: cleanup inventory 2026-12-19 (4b7f1e); the 8e832b295 STATE.md rewrite dropped the marker; lead ruling 2026-12-19
claimable: false
---

# Replace the STATE.md string gate in the intraday rebuild preconditions with a measured check

Not claimable until the quiet window: this edits `services/rebuild_preconditions.py`, which `services/corpus_rerun.py` imports (`fetch_landed_markers`, line 1109), so no edit while a corpus run is live or resumable.

`GRID_MARKER_NEEDLE = "Derived grid COMPLETE"` (`services/rebuild_preconditions.py:48`) is read from `.planning/STATE.md` by `fetch_landed_markers` (line 714); an intraday stage refuses without it (line 215), a 1d stage waives it. The string was dropped from STATE.md by the 8e832b295 rewrite, so a documentation edit silently broke a run precondition. Until this todo lands, one dated STATE.md line carries the string with the measured grid row counts (cleanup commit of 2026-12-19).

Change: the marker becomes a measured check through the passed connection, like the other markers (the derived 15m and 1h rows exist for the same symbols as 5m over the intraday scope, and the latest session is present), so no prose edit can break it. Delete `GRID_MARKER_NEEDLE`, `STATE_RELATIVE_PATH` use for this marker and the STATE.md read; update `tests/unit/test_rebuild_preconditions.py` to feed the measured result. Done when the precondition passes and fails on the measured grid with no STATE.md involved, a unit test pins both, and an independent opus review (a run-start guard) is clear. Estimate 1 h (not measured).
