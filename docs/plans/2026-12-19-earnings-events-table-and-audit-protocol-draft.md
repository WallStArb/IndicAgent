# Earnings events: table design, migration draft and the 200-filing audit protocol

Status: DRAFT 2026-12-19, unapplied. Nothing is run, counted or labelled. Source: todo 742 (`.planning/todos/deferred/742-earnings-event-table-and-window-kernel.md`), the family 2 skeleton (`docs/plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md`) and the prereg draft (`docs/plans/2026-12-18-earnings-announcement-premium-prereg-draft.md`). Part 1, the pure parser, is on main: `src/intelligence/earnings_event.py` (landed d22e3cc48, 27 unit tests). This document covers the three parts still owed.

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

Insert-only: a unique key on (accession_number, cik); `ON CONFLICT DO NOTHING`; no update, no delete; a trigger refuses both (trigger text TO FILL at landing from the existing insert-only tables; not yet checked against `production/migrations/376_dividend_events.sql`). A change of parser rule is a new `parser_version` run into a new table or a recorded supersession, never an edit of a row. Hypertable: no. About 4,000 to 7,000 rows a year, a plain table. Compression: not needed at this size; the compressed-by-default ruling (owner 2026-11-28) covers compute tables, and this is a record table.

Coverage is data, never inferred: the held text is empty for 2005 to 2009 and 2013 to 2019 (vendor depth, re-queried 2026-12-05), so a name-session in a gap has no event because the data is missing, not because nothing happened. The writer also records the months it read and their row counts in a sibling `earnings_event_coverage` row per (capture, month): `rows_read`, `rows_event`, `file_sha256`. The panel reads coverage to mask gap years, so a gap is never a zero.

## 3. Writer and migration draft

Writer: `services/earnings_event_writer.py`, class `EarningsEventWriter`, one oneshot batch, the single writer of both tables (DAG invariant 3: the parser computes, the writer persists; the parser holds no DB handle). It reads the capture manifest, checks each file's sha256, calls `records_from_page_bytes` and `earnings_events`, and inserts through the `BaseWriter` batch path. Registration in `production/dag_manifest.yaml`, systemd unit `indicagent-earnings-event-writer.service` (oneshot, `inactive (dead)` between runs is correct), naming per `docs/foundation/naming-system.md`. The unit has no timer: a capture is static; the run is by hand after the labelled audit passes.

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

Todo 742 is gated "key unfreeze after family 1 (todo 736)". What the gate protects is the code keys, and only the kernel and registry entry move them. The table, writer and migration are a new service and a new table: they import no pinned closure module and are imported by none (confirm against `logs/lead/closure-freeze-1217.md` at landing), so they may land during the freeze if the lead rules it. The kernel, the panel field and the registry entry wait for the key unfreeze, and no spec hash exists before them. Order: audit passes, then table and writer, then (after the unfreeze) kernel and registry entry, then the spec and its hash, then the ledger entry declaring the looks, then the first counted run.

## 5. Window kernel interface (the key-moving part)

Declared here only so the table fits it. The kernel reads `earnings_events` and the session calendar, and for each name-session returns the indicator that the session is inside the window of an event known by the decision time: `window_sessions(filing_date, sessions, length=3)` from the parser module, length 3 from the preregistration (design value, pinned, never swept). Rule: the event is knowable from `available_from`; a feature at decision time T may use it only when T is at or after `available_from` (filing_date plus one session). A name with no event in the last 63 sessions carries 0 where coverage exists, and is masked where coverage is missing. Registry entry, panel field name and spec: TO FILL after the unfreeze; they move `rebuild_code_key` and the persistent hash.

## 6. Audit protocol (200 filings; before any look)

Purpose: measure what the heading rule finds and misses, before any event date is joined to a return.

1. Frame. Every 8-K record in the held pages for the scored years (2010 to 2012 and 2020-01 to the capture end), one row per (accession, cik), from `filings_8k_text/20261126`. The frame is built read-only and its size and sha256 are written first.
2. Seed and draw. A fixed integer seed, written in this document before the draw (TO FILL: seed = 20261219; a date, chosen now, not tuned). Sort the frame by (accession, cik); draw with `random.Random(seed).sample`. Two strata, drawn separately so each rate has its own denominator:
   - accepted stratum: 100 filings the parser accepts as item 2.02;
   - rejected stratum: 100 filings the parser rejects, of which 50 drawn from rejects whose text contains "2.02" or the item title (the miss-prone class) and 50 from rejects that do not (the base class).
3. Labelling. One labeller reads the filing text on the held page (`items_text`), not the parser output, and writes one label per row into `docs/research/evidence/earnings_event_audit_labels.csv`: `accession_number, cik, label, class, note`. `label` is `event` (the filing reports results of operations under item 2.02, by heading or by the body naming it) or `not_event`. For `event` rows the `class` is `heading` (a 2.02 heading line is present) or `vendor_dropped_heading` (the body says "this Item 2.02" or reports results but the vendor text carries no 2.02 heading). The labels file does not exist yet; this document does not claim any label. Labelling is done by a session, and the file is committed with its sha before the parser's answer is joined to it (labels blind to the parser result).
4. Report. Precision = labelled `event` among the accepted stratum. Recall estimated per stratum then combined with the stratum weights from the frame counts: accepted share and the two rejected-stratum event rates, with Wilson intervals. The `vendor_dropped_heading` class is reported separately from heading misses, with its count and its rate among frame rejects, since measured pre-audit it is the largest miss class (17 of 30 hand-read rejects in one month; those 30 are a probe, not the audit).
5. Decision rule, declared now: the audit passes if precision is at least 0.98 and the estimated recall of item 2.02 events at or above 0.95, both lower interval bounds read against these values; below them the parser rule is amended (a new `parser_version`) and the audit is redrawn with a new seed written first. These two values are the audit's own design values for a data-quality gate, not an APR parameter of research; they are written here, not in `src/`. If recall fails only because of `vendor_dropped_heading`, the amendment adds a body rule (the heading-less "Item 2.02" phrase in the first lines) and is re-audited, never loosened silently.
6. Nothing joins an event date to a return until the audit report is committed.

Cost: labelling 200 filings is a read of about 200 short passages; compute none; no heavy slot.

## 7. Open points

- Migration number and the exact trigger text: at landing.
- Whether the table belongs under the key freeze's allowance: the lead rules (section 4).
- 2005 to 2009 and 2013 to 2019 stay uncovered; EDGAR is closed as a source (todo 735), so the span is the held years.
