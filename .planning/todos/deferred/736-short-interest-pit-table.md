---
objective: O1
gate: "the short-interest family is unparked: a daily-target test that passes its null size check"
priority: P2
filed: 2026-12-04
source: lead indicagent-e2 Lane B brief 2026-12-04 (post-sweep queue family 1, built ahead by indicagent-61 (landed as ab74af90b and 65104fc12))
claimable: false
---

# Short interest: a point-in-time table from the captured files

## What

Queue family 1 (`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`) reads days to cover and
its change. Massive's short interest files carry no publication date, so the settlement date
would be lookahead. Built on main (ab74af90b, 65104fc12; this file and its PRIORITIES row live on main):

- `scripts/infrastructure/finra/finra_schedule_capture.py`: FINRA's schedule pages (live and every
  monthly Internet Archive capture), raw, with a sha256 manifest.
- `src/intelligence/short_interest.py`: the schedule parser, the calendar in force (latest
  capture wins, every change kept), availability at the end of the publication date, and the
  version rule (a revision is available no earlier than its capture).
- `services/short_interest_writer.py`: the one writer of both tables; streams every Massive
  capture, checks every file's sha256, compares on rerun in SQL, and proves the load per file key
  before commit.
- Migration 660 (renumbered from 654 by lead ruling 2026-12-07: todo 741 keeps 654; 65104fc12 renamed it on main): `short_interest` and `short_interest_publication`, insert-only, with the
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
- [ ] Apply 660 and run the writer with `--apply`: runbook block B3c (`logs/lead/landing-runbook-batch-723.md`), after chain-post-ic DONE and B3b (lead ruling 2026-12-04). Migration 660 is applied and the table is empty (read 2026-12-26); the writer has not run.
- [x] The reader, kernels, snapshot loader and panel fields `short_interest_level` and `short_interest_change`, built on main (ab74af90b, 65104fc12; former head 80893f9f2): repro_frozen bit-identical, independent review clean after one fix, rolled-back rehearsal on the real captures matched an independent SQL computation on 4,500 name-sessions.
- [ ] Landing, a separate batch after the B2 batch and its pinned run. Measured 2026-12-05 on the family 1 head rebased onto the B2 prestage head (be7b165fa): `rebuild_code_key` stays 7cd366e06267, but all three job keys move (proposer c314a87c3ec4 to 8199ab2c8de2, regime_volatility 70d6027189f6 to 596245aabcd3, monitoring b47ea19f1b58 to 9c6a3aacd57c), and the suite fails on the recorded battery code keys (daily_residual, seasonality, and the committed pass records test). So it waits until the intraday stage's compute is done, lands with a recorded methodology-change entry, and re-records the daily_residual and seasonality battery passes (`scripts/research/bind_battery_pass.py`); no chain or scope-all slot re-records them.
- [x] Restatement rate between far-apart captures (probe `scripts/research/short_interest_restatement_probe.py`, run 2026-12-22 on the captures of 2026-11-10 and 2026-12-19, 39 days apart; read-only, no database): 2,258,967 keys (ticker, settlement date) in both captures, 0 with a different short_interest, avg_daily_volume or days_to_cover (0 changed values). Key sets: 602 keys only in the November capture, all from 7 tickers the December capture lacks entirely; 40,936 keys only in the December capture, of which 40,433 are settlement dates after 2026-10-15 (the November capture's last) and 503 are history of 10 tickers new to the December capture (211 tickers new in all). No ticker present in both captures gained or lost a settlement date. The earlier line follows for the record. (K3.6 review 2026-12-13): measure the restatement rate between captures far apart. The first capture dates all history at FINRA publication, so a restated figure would be look-ahead; the four-capture check above (0 changes) spans too little time to show it. The writer's `revisions` count reports it.
- [ ] Settle before family 1 is pre-registered (K3.6 review 2026-12-13):
  (a) [wording settled 2026-12-22, no code change] `families/short_interest.py` measures the 45-day staleness bound as the settlement date to the date of the decision time, the open of session d+1 (`session - current > max_age_days`, days in calendar); the prereg draft said "at d", which reads one to three days later than the code. The prereg draft line 26 now says "more than 45 calendar days before the open of session d+1", the code's rule, which expires figures one to three days earlier than "at d" would (conservative).
  (b) [filed as todo 824, 2026-12-22] `short_interest_source.py` orders by symbol, settlement, available_at, capture_id but not ticker: two tickers mapped to one symbol would tie in Postgres order (0 overlapping spans on 2026-12-13).
  (c) The first capture may already hold FINRA revisions (0 revisions across the 5 captures on disk says nothing about before the first): the prereg says so.

## State 2026-12-23 (senior dev 332de5)

Readiness checklist: section 13 of the family 1 prereg draft. The open blocker not listed here before: no H0 battery covers the family (horizon 21), so the runner refuses it. The reader is in the runner, StepM and ic_measure closures through `snapshot.py`, so the `NULL_BATTERY` wiring and the reader change (S1 from `short_interest / avg_daily_volume`, not the floored served field) land after the 442 counted read.

## Family 1 parked 2026-12-23 (lead ruling)

PARKED, not retired: days to cover fails the null size check (75 of 300 rejections at 0.05 against a
bound of 29 at 100 names, 84 of 100 at 1,000 names; the persistence-corrected test is no better). Rates,
mechanism and the reopening condition: `docs/ideas/idea-notes.md`, section 1. The `NULL_BATTERY`
wiring at e44d0e553 (branch removed 2026-12-30, commit in ~/backups bundles) is not to be landed while the family is parked. The writer apply for the
table (B3c) is a separate item and is unchanged.

## Boundaries

No apply and no feature build until the lead rules. Outside every pinned closure.

Source note (from the retired IDEAS entry on short interest and short volume families): source FINRA directly (twice-monthly short interest, daily TRF short volume) so each row carries a publication date; Massive's endpoints key short interest on settlement date only, which leaks the publication lag. Short volume is a later family on the same capture.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-04, P2, held (lead indicagent-e2): the point-in-time `short_interest` table for post-sweep queue family 1, built ahead (49147676d, landed as ab74af90b and 65104fc12) and rehearsed on the real captures (2,286,916 rows, load proof passed, two Opus reviews). Availability is the end of FINRA's publication date from its captured calendar, never the settlement date. Applying migration 660 (renumbered from 654, lead ruling 2026-12-07; the branch file is renamed at its landing) and the writer is runbook block B3c, after chain-post-ic DONE and the 652 and 653 applies. The reader and kernels are the family's later build; the preregistration draft is `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. Measured 2026-12-05: the reader and panel fields are built (wip head 80893f9f2) but move the proposer, regime_volatility and monitoring job keys and the recorded battery code keys, so landing waits for the intraday stage's compute and carries a methodology-change entry and the two battery pass re-records.
