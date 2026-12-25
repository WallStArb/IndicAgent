# Earnings events: table design, migration draft and the filing audit protocol

Status: DRAFT 2026-12-19, unapplied. Nothing is run, counted or labelled. Source: todo 742 (`.planning/todos/deferred/742-earnings-event-table-and-window-kernel.md`), the family 2 skeleton (`docs/plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md`) and the prereg draft (`docs/plans/2026-12-18-earnings-announcement-premium-prereg-draft.md`). Part 1, the pure parser, is on main: `src/intelligence/earnings_event.py` (landed d22e3cc48, 27 unit tests). This document covers the three parts still owed.

## 1. What is built and what is owed

| Piece | State | Moves a code key |
|---|---|---|
| Item 2.02 heading parser, event selection, `window_sessions` | landed, pure, outside every pinned closure | no |
| 200-filing precision and recall audit (section 4) | protocol only; the labels file does not exist | no |
| `earnings_events` table and its single writer (sections 2 and 3) | design only | no (new table, new service) |
| 3-session window kernel, its panel field and its registry entry | not designed here beyond the interface in section 5 | yes |

## 2. Table design

One row per (accession_number, cik): a joint filing by a parent and a subsidiary repeats one accession under several ciks and each keeps its event (parser behaviour, measured: 100 to 126 such accessions per month).

| Column | Type | Rule |
|---|---|---|
| `accession_number` | text | primary key part; from the held record |
| `cik` | text | primary key part; ten digits as held |
| `ticker` | text, null | as served by the vendor at capture; informational, never a join key (instrument mapping goes through the point-in-time map, not this column) |
| `filing_date` | date | the vendor's date; a date, not an acceptance time |
| `available_from` | timestamptz | end of `filing_date`, midnight America/New_York starting the next day, stored UTC; the rule is the one of `short_interest.py` (a decision on the close of the filing day cannot see it, the next session's can) |
| `source_capture` | text | the capture directory name (`20261126`) the record was read from |
| `source_file` | text | file name within the capture (`2020-01__p0001.json.gz`) |
| `source_sha256` | text | checked against the capture manifest before parsing |
| `parser_version` | text | the git sha of `earnings_event.py` that produced the row |
| `inserted_at` | timestamptz | default `now()` |

Insert-only: a unique key on (accession_number, cik); no update, no delete, no truncate. The guard is the pattern of `production/migrations/660_short_interest.sql`: a plpgsql function that raises `check_violation`, a row trigger `BEFORE UPDATE OR DELETE` and a statement trigger `BEFORE TRUNCATE` (migration 376 has only a foreign key with `ON DELETE RESTRICT`, which is not the pattern). The writer inserts with `ON CONFLICT DO NOTHING` and then compares: when the stored row for (accession_number, cik) differs from the row it would write in any column except `inserted_at`, it raises, so a content change is loud and never skipped. A change of parser rule is a new table named for its concept (version suffixes are banned by the naming rule), never an edit or a second row under the same key. Hypertable: no. About 4,000 to 7,000 rows a year, a plain table. Compression: not needed at this size; the compressed-by-default ruling (owner 2026-11-28) covers compute tables, and this is a record table.

Coverage is data, never inferred: the held text is empty for 2005 to 2009 and 2013 to 2019 (vendor depth, re-queried 2026-12-05), so a name-session in a gap has no event because the data is missing, not because nothing happened. The writer also records the months it read and their row counts in a sibling `earnings_event_coverage` row per (capture, month): `rows_read`, `rows_event`, `file_sha256`. The panel reads coverage to mask gap years, so a gap is never a zero.

## 3. Writer and migration draft

Writer: a new module under `services/` named for the concept (`earnings_event_writer`), class `EarningsEventWriter`, one oneshot batch, the single writer of both tables (DAG invariant 3: the parser computes, the writer persists; the parser holds no DB handle), a `BaseBatch` subclass like `ShortInterestWriter`. It reads the capture manifest, checks each file's sha256, calls `records_from_page_bytes` and `earnings_events`, and inserts through the batch path. Registration: a `production/dag_manifest.yaml` row with its layer (the service registry steps of `.claude/rules/python-services.md`), a systemd oneshot unit named by the same concept rule (`inactive (dead)` between runs is correct; it exports no lag, so no `alert.lag.*` APR key is added), naming per `docs/foundation/naming-system.md`. The unit has no timer: a capture is static; the run is by hand after the labelled audit passes.

Migration draft (number TO FILL at landing: the next free number after 687, checked against `tests/unit/test_migration_number_uniqueness.py` and the unpushed batch of 4b7f1e):

```sql
CREATE TABLE earnings_events (
    accession_number text        NOT NULL,
    cik              text        NOT NULL,
    ticker           text,
    filing_date      date        NOT NULL,
    available_from   timestamptz NOT NULL,
    source_capture   text        NOT NULL,
    source_file      text        NOT NULL,
    source_sha256    text        NOT NULL,
    parser_version   text        NOT NULL,
    inserted_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (accession_number, cik)
);
CREATE INDEX earnings_events_filing_date_idx ON earnings_events (filing_date);
-- plus the insert-only trigger refusing UPDATE and DELETE, and earnings_event_coverage
-- (capture, month, rows_read, rows_event, file_sha256; primary key (capture, month)).
```

Not a compressed-hypertable column type change, so the VACUUM rule does not apply. Applied live with `psql -f` only in the same breath as its commit.

## 4. Unfreeze dependency

Todo 742 is gated "key unfreeze after family 1 (todo 736)". What the gate protects is the code keys, and only the kernel and registry entry move them. The table, writer and migration are a new service and a new table: they import no pinned closure module and are imported by none (confirm at landing by running the freeze log's closure check, `logs/lead/closure-freeze-1217.md`, a local git-ignored file, on the landing diff; `services/__init__.py` is in a closure and must not be edited, and any APR key the writer seeds must lie outside the pinned APR set), so they may land during the freeze if the lead rules it. The kernel, the panel field and the registry entry wait for the key unfreeze, and no spec hash exists before them. Order: audit passes, then table and writer, then (after the unfreeze) kernel and registry entry, then the spec and its hash, then the ledger entry declaring the looks, then the first counted run.

## 5. Window kernel interface (the key-moving part)

Declared here only so the table fits it. The kernel reads `earnings_events` and the session calendar, and for each name-session returns the indicator that the session is inside the window of an event known by the decision time: `window_sessions(filing_date, sessions, length=3)` from the parser module, length 3 from the preregistration (design value, pinned, never swept). Rule: the event is knowable from `available_from`; a feature at decision time T may use it only when T is at or after `available_from` (midnight New York time after `filing_date`); day 0 of the window is the first session open after that, as in skeleton item 2 and `publication_available_at` of `short_interest.py`. A name with no event in the last 63 sessions carries 0 where coverage exists, and is masked where coverage is missing. Registry entry, panel field name and spec: TO FILL after the unfreeze; they move `rebuild_code_key` and the persistent hash.

## 6. Audit protocol (500 labelled filings in three strata; before any look)

The lead's brief said 200 filings. The review showed that 100 accepted filings cannot support a 0.98 precision bound (Wilson lower bound 0.963 at zero errors), so the draw is 300 accepted and 200 rejected (500 rows); the lead may cut it back and accept a weaker precision bound.

Purpose: measure what the heading rule finds and misses, before any event date is joined to a return.

1. Frame. Every 8-K record in the held pages for the scored years (2010 to 2012 and 2020-01 to the capture end), one row per (accession, cik), from `filings_8k_text/20261126`. The frame is built read-only and its size and sha256 are written first.
2. Seed and draw. Seed 20261219 (an integer fixed in this document before any draw, a date and not tuned); `random.Random(seed).sample` over the frame sorted by (accession_number, cik); the Python version and the frame sha are recorded with the sample. Strata drawn separately:
   - accepted stratum A: 300 filings the parser accepts as item 2.02 (precision needs the size: at 0 errors in 100 the Wilson 95 percent lower bound is only 0.963);
   - rejected stratum R1 (miss-prone): 100 rejects whose `items_text` matches, case-insensitively, `2\.02|results of operations and financial condition`;
   - rejected stratum R2 (base): 100 rejects that do not match that pattern.
3. Labelling. The 500 rows are shuffled into one file with no stratum column and no parser answer; the stratum key is a separate file committed by sha before labelling. One labeller reads the held text (`items_text`) and writes one label per row into `docs/research/evidence/earnings_event_audit_labels.csv`: `accession_number, cik, label, class, note`. `label` is `event` (the filing reports results of operations under item 2.02, by heading or by the body naming it) or `not_event`; for `event` rows `class` is `heading` or `vendor_dropped_heading` (the body says "this Item 2.02" or reports results but the vendor text carries no 2.02 heading). The labels file does not exist yet; this document claims no label. The parser answer is joined to the labels only after the labels file is committed.
4. Report. Precision = events in A over 300. Recall = N_A p_A / (N_A p_A + N_R1 q_1 + N_R2 q_2), with N the frame counts of each stratum and p, q the labelled event rates; the interval is a seeded bootstrap (resample within strata, 2,000 replicates, seed 20261219), percentile 95 percent, since a Wilson interval covers one proportion only. Reported separately: the `vendor_dropped_heading` count and its rate among all frame rejects; and the Wilson 95 percent upper bound of q_2, with the number of missed events in R2 it allows (R2 holds most of the frame, so 0 of 100 events still allows a large absolute count; this bound is disclosed, not hidden inside the recall point estimate).
5. Decision rule, declared now: the audit passes if the precision point estimate is at least 0.98 with a Wilson lower bound of at least 0.95, and the recall point estimate is at least 0.95 with its bootstrap lower bound reported (not gated, because R2 cannot establish a tight bound at 100 rows); below them the parser rule is amended (a new `parser_version`) and the audit is redrawn with a new seed written first. These two values are the audit's own design values for a data-quality gate, not an APR parameter of research; they are written here, not in `src/`. If recall fails only because of `vendor_dropped_heading`, the amendment adds a body rule (the heading-less "Item 2.02" phrase in the first lines) and is re-audited, never loosened silently.
6. Nothing joins an event date to a return until the audit report is committed.

Cost: labelling 500 filings is a read of about 500 short passages; compute none; no heavy slot.

## 7. Open points

- Migration number and the exact trigger text: at landing.
- Whether the table belongs under the key freeze's allowance: the lead rules (section 4).
- 2005 to 2009 and 2013 to 2019 stay uncovered; EDGAR is closed as a source (todo 735), so the span is the held years.
