---
objective: O1
status: pending
priority: P2
filed: 2026-12-04
source: lead indicagent-e2 Lane B brief 2026-12-04 (post-sweep queue family 1, built ahead on wip/short-interest-pit by indicagent-61)
claimable: false
---

# Short interest: a point-in-time table from the captured files

## What

Queue family 1 (`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`) reads days to cover and
its change. Massive's short interest files carry no publication date, so the settlement date
would be lookahead. Built on `wip/short-interest-pit` (code only; this file and its PRIORITIES row live on main):

- `scripts/infrastructure/finra/finra_schedule_capture.py`: FINRA's schedule pages (live and every
  monthly Internet Archive capture), raw, with a sha256 manifest.
- `src/intelligence/short_interest.py`: the schedule parser, the calendar in force (latest
  capture wins, every change kept), availability at the end of the publication date, and the
  version rule (a revision is available no earlier than its capture).
- `services/short_interest_writer.py`: the one writer of both tables; streams every Massive
  capture, checks every file's sha256, compares on rerun in SQL, and proves the load per file key
  before commit.
- Migration 654: `short_interest` and `short_interest_publication`, insert-only, with the
  `short_interest_current` view (symbol resolved on read through the Massive ticker spans, NULL
  kept) and `short_interest_publication_current` (with `confirmed`); APR keys
  `feature.short_interest.unconfirmed_buffer_sessions` and three `infra.finra_capture.*`.

## Scope

- [x] Revision check across the four captures: 0 value changes on 2,259,557 shared keys.
- [x] Calendar: 312 settlement dates parse from 96 captured pages (weekday-checked, row-count-checked); all 214 Massive settlement dates are covered; one date moved between captures (2021-12-15).
- [x] Tests reproduce FINRA's published dates, including the two non-derivable ones and the moved one.
- [x] `migration_dry_run` executes and rolls back.
- [x] Load proof in a rolled-back rehearsal on the real captures (migration plus writer in one transaction): 2,286,916 rows, 0 revised, 312 current calendar dates, the proof passes for 37,000 files. It found three defects the unit tests could not (the manifest hashes the body, 198 duplicate keys in one capture, a stored calendar that disagreed with the Python `confirmed` rule); fixed.
- [x] Independent review (Opus, two rounds, 2026-12-04): 5 material findings, then 2 more, all fixed.
- [ ] Apply 654 and run the writer with `--apply`: runbook block B3c (`logs/lead/landing-runbook-batch-723.md`), after chain-post-ic DONE and B3b (lead ruling 2026-12-04). Held, not applied.
- [ ] The reader and the kernels (family 1's build, after the ruling).

## Boundaries

No apply and no feature build until the lead rules. Outside every pinned closure.
