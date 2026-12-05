---
objective: O1
status: pending
priority: P2
filed: 2026-12-04
source: lead indicagent-e2 ruling 2026-12-04, after the Massive statements restatement probe (indicagent-61); shared by post-sweep queue families 2 and 3 (`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`)
claimable: true
---

# EDGAR Financial Statement Data Sets: raw capture and a point-in-time loader

## Why

Massive's income statements, balance sheets and cash flow are latest-known and overwritten without
notice. Comparing the 20261110 and 20261204 captures (24 days): 136,721 of 424,592 income
statement rows changed, 4,416 moved `filing_date` to a later filing with the old value gone, and
8,173 changed a value with `filing_date` unchanged, a revised value shown as available at the
original date. They are never a point-in-time source (`docs/reference/data-adjacency-register.md`).
Queue family 2 (earnings events, EPS surprise) and family 3 (fundamentals) need values as first
filed, each with its availability time.

The SEC's Financial Statement Data Sets give that: each quarterly zip holds `sub` (one row per
filing, with `accepted`, the acceptance timestamp), `num` (every reported value with tag, `ddate`,
`qtrs`, `uom`), `tag` and `pre`. Values are as filed in that submission. A restatement is a later
filing with a later `accepted`, so history is never overwritten.

## Scope

- [x] Capture tool built (2026-12-04, `wip/735-edgar-fsds-capture`): `scripts/infrastructure/edgar/edgar_fsds_capture.py`
      (manifest with sha256, resumable, `--refresh` keeps changed copies as revisions, `--verify`),
      migration 655 (APR keys). The run waits on one owner input: the SEC answers 403 without a
      User-Agent that names the requester with a contact address, so `infra.edgar_capture.user_agent`
      is seeded empty and the tool refuses to run until the owner sets it (never invented or defaulted).
- [ ] Raw capture under law 528: every quarterly zip from 2009 Q2 to the latest, stored byte-exact
      with its URL, fetch time, size and sha256 in a manifest; a re-fetch that differs is kept as a
      revision, never overwritten. SEC fair-access rules: a declared User-Agent with a generic
      client name (no personal details), rate under the SEC limit, both APR keys (`infra.*`).
- [ ] Loader: one writer (a `BaseBatch` subclass) into a point-in-time table keyed on
      (cik, adsh, tag, version, ddate, qtrs, uom, segments, coreg), with `available_at` =
      `sub.accepted` converted to UTC. One migration. Amendments (10-K/A, 10-Q/A) load as their
      own filings; the reader picks the latest `accepted` at or before the decision time.
- [ ] Reader: value as known at t for (cik, tag, period), and the instrument join by CIK as of t
      (point in time, delisted names kept).
- [ ] Load proof: rows per (quarter file, table) in the database equal the file's rows.
- [ ] Tests: an amended filing does not change what a read before its `accepted` returns; a known
      filing's `accepted` reproduces EDGAR's index.

## Failure modes

- Using `period`, `filed` (a date, no time) or `ddate` as availability: lookahead. Only
  `accepted` counts, and an after-close acceptance enters at the next session's open.
- Reading Massive statements anywhere in this path.
- Dropping a filing or a value because it looks odd: raw is permanent (law 528).
- Tag drift: the same concept under several tags across years. The tag map is a registry row with
  provenance, not code.

## Gates

Tests, an independent review, `migration_dry_run` with rollback, the load proof. No feature or
kernel build in this todo; families 2 and 3 build theirs on the reader.

## Cost

About 40 build hours, shared: whichever of families 2 and 3 goes first pays it, and the other then
needs about 16 hours of its own.
