---
objective: O2
status: pending
priority: P0
filed: 2026-12-23
source: lead handoffs and memory, 2026-12-23
claimable: false
---

# Tape outputs: integrity pass before the archive plan ends

Deadline: 2027-01-09. The Massive plan ends then, and a lost or damaged tape day cannot be re-fetched.

Starts when the running tape pull has finished.

- [ ] sha256 manifest over the tape outputs (kept window files and earlier full day files).
- [ ] Days on disk checked against the expected session list; missing or failed days listed.
- [ ] Re-pull every missing or failed day, then repeat the checks.
- [x] Land `wip/tape-windows` (`massive_tape_windows.py` and its test, the +15 minute version the pull runs).

## Tool

`python -m scripts.infrastructure.massive.massive_tape_integrity --data-root <checkout> --through <last session>`
checks records, files and session coverage and prints the days to pull by route; add `--hash` once nothing heavy
is running to verify sha256 and write `data/massive/tape_sha256.txt`. Session 2025-12-23 is on no pull list
(found 2026-12-23): it is in the tool's missing list.
Closing proof: a `--hash` run that exits 0 after the last re-pull, before 2027-01-09. It reads each full-day file
twice (sha256, then `gzip -t`), so run it as the one heavy job.

## Second copy

- [ ] `data/massive/tapes` (593 GB) has no second copy, and after 2027-01-09 it cannot be re-fetched. Make one, or record
      the owner's choice not to (owner call, open). Todo 737 is recompression, not a copy.

## Status 2026-12-24: pull running with wider windows

Later the same day: 132 records on the current list; 2025-12-23 is on it, in the narrow manifest and not yet the wide one.

Windows are now open-1 to open+46 and close-46 to close+15 minutes; 402 sessions are being captured into
`data/massive/tapes_windows_46` (19 done at 00:22Z, finish about 12-26 or 27). About 420 GB projected against 772 GB free
and a 370 GB floor (360 allowed). The narrow `tapes_windows` directory goes only after every day's wide copy is
verified to contain it.
