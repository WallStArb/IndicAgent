---
objective: O2
gate: "the owner asks for quotes again; void after 2027-01-09, when the Massive plan ends"
priority: P1
filed: 2026-12-23
source: lead cbcddc 2026-12-23, owner "we want files"
claimable: false
---

# Quote window files before the Massive plan ends

Parked 2026-12-23: no quote download and no sizing. Owner 2026-12-23 ~22:00Z (relayed by the lead): "I dont see
the value for quotes when you have executions". The `quotes_v1` code stays.

Deadline: 2027-01-09. Keep raw quote ticks, as files, for a sample of pre-2026 sessions, so trading costs can be
studied without reading 2026. Held `quotes_v1` full days are all 2026, about 10.6 GB each.

- [x] `massive_tape_windows` takes `quotes_v1`: the same open and close windows, raw rows, each name's last quote
      before each window, its own output directory and manifest; held full days untouched; trades behaviour unchanged.
- [x] Independent review before the first real run (it deletes the downloaded source).
- [ ] After the trades pull ends: size one pre-2026 session (kept bytes, download time, peak disk), then propose the
      day count and sampling rule to the lead.
- [ ] Capture the ruled sample, then verify it in todo 830's closing `--hash` run.

Landed 2026-12-23: `--family quotes_v1`, output `data/massive/tapes_windows_quotes`. Before the first destructive
run, once the trades pull has ended: run `filter_day` (never `capture_day`, which deletes its source) on one held
full quote day into a scratch directory, rows, bytes and time only. Filter time is estimated at 20 to 50 minutes a
day (review, from samples).
