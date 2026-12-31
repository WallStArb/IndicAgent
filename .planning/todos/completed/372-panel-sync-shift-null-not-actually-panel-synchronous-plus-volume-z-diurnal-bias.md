# 372: the shift null was not panel-synchronous, and volume_z has no time-of-day adjustment (stub)

Status: closed 2026-09-24.

- The shift null moved each symbol by its own count of active dates, so the panel did not shift together. Fixed in 5dd25cd15 and
  cfc4a5b20: it shifts on the shared calendar, counts only usable replicates and refuses when fewer than half are.
- `volume_z` is not adjusted for the time of day. The morning and afternoon split reported with H-A and H-B showed the open's
  volume did not drive H-A; both tests failed (`docs/research/summary-cards/legacy-ha-extreme-volume-divergence.md`,
  `legacy-hb-confirmed-reversal.md`).

Cut 2026-12-31. Full text: `git show d4c1f5753:.planning/todos/completed/372-panel-sync-shift-null-not-actually-panel-synchronous-plus-volume-z-diurnal-bias.md`.
