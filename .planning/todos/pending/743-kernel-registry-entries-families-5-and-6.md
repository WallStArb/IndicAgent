---
objective: O1
status: pending
priority: P3
filed: 2026-12-05
source: indicagent-61 prereg skeletons for queue families 2, 5, 6, 7, lead indicagent-e2 request 2026-12-05
claimable: false
---

# Kernel registry entries for queue families 5 and 6 (divergence, realized skewness and semivariances)

## What

Families 5 (cross-timeframe divergence) and 6 (RSkew and the semivariance difference from 5m) read input members whose kernels are not in the kernel registry; their specs need the registry entries and the source tf's `config_projection_hash` (a live value from the sweep's APR snapshot), so no spec hash exists yet.

## Scope

- [ ] Divergence kernel over two tfs (small) and its registry entry; the two concepts named from the concept list before the sweep is read.
- [ ] RSkew and normalized semivariance difference kernels over 5m returns, 5-session window, and their registry entries.
- [ ] Draft specs and hashes after the registry entries exist; the registrations stay unfiled until the counted all-timeframe answer lands.

## Boundaries

Registry and kernel edits move code keys: not before the intraday stage's compute is done and the key freeze ends.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P3, not claimable (lead indicagent-e2): queue families 5 and 6 need kernel registry entries (divergence, RSkew, semivariance difference) and the source tf's provenance hash before their spec hashes exist. Registry edits move code keys: after the intraday stage's compute.
