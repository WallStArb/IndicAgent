---
objective: O1
status: deferred
gate: "key unfreeze after family 1 (todo 736)"
priority: P3
filed: 2026-12-05
source: indicagent-61 prereg skeletons for queue families 2, 5, 6, 7 (docs/plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md), lead indicagent-e2 request 2026-12-05
---

# Earnings events: item 2.02 parser, event table and window kernel (queue family 2)

## What

Queue family 2 (announcement premium, `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`) has no machine form until three pieces exist; its spec hash cannot be computed before them.

## Scope

- [ ] Item 2.02 parser over `filings_8k_text` `items_text` (event dates only, no values); precision and recall audited on a hand-labelled sample of 200 filings before any look.
- [ ] `earnings_events` table: single writer, insert-only, availability the end of `filing_date`; the held text covers 2010 to 2012 and 2020 on only (vendor depth gap, re-queried 2026-12-05).
- [ ] The 3-session window kernel and the panel field it reads; then the spec and its hash.

## Labeller lane (parked, lead ruling 2026-12-22)

The 200-filing precision and recall audit needs a hand-labelling session (a labeller lane): draw by the protocol of `docs/plans/archive/2026-12-19-earnings-events-table-and-audit-protocol-draft.md` section 6, label, then score the parser. 200 labels, not 500, unless the synthetic power note of the prereg draft (section 11 item 3) says the precision bound needs more. Parked until the family is un-deferred; no event date is joined to a return before it.

## Date-cluster measurement (lead ruling 2026-12-22)

The family stays parked until `scripts/research/earnings_premium_cluster_measure.py` has run; the gate is its detectable mean at 80 percent power, at most 50 bp to register at announcement-date clusters (prereg draft open list, item 0). Run slot (lead ruling 2026-12-22): the measurement is not run fresh. It is a long database read plus several GB, a heavy job, and the heavy slot has no clean window before the 442 counted read (day timers from 05:20Z and 05:45Z to about 09:30Z, the E17 battery from about 09:40Z, Part C after it). It runs in the first heavy slot after Part C (about 2026-12-25 evening), or earlier if a reusable `daily_residual_h5` panel snapshot appears (the script's `--snapshot`). Its runtime and memory have not been measured: nothing is known beyond the estimate above.

## Boundaries

Held until the key unfreeze and the family 1 landing batch (todo 736). No event date joined to a return before the registration is filed.

## Merged from todo 743 (triage 2026-12-13)

- [ ] (743) Divergence kernel over two tfs and its registry entry; name the two concepts before the sweep is read (families 5).
- [ ] (743) RSkew and normalized semivariance difference kernels over 5m returns, 5-session window, with registry entries (family 6).
- [ ] (743) Draft specs and hashes only after the entries exist; registry edits move code keys, so not before the key freeze ends.

## Parked (from STATE, 2026-12-25)

The earnings premium is underpowered at 36 quarterly clusters; its date-cluster measurement runs in the first heavy slot
after Part C.
