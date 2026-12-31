# Economic series reload from ALFRED release records (done)

Status: ran on 2026-12-16 (todo 482, migrations 683 and 684 applied). Twelve FRED series now carry `release_record` rows;
SP500 stays `assumed_lag`, because ALFRED does not hold it. Migration 683 cites this path.
SP500 must stay out of any delete.

What a rerun needs to know:

- It deletes and refetches rows, so it needs the owner's go and a snapshot of the series and their coverage rows first.
  Prove the snapshot parses into temp tables before deleting anything.
- Run one canary series, then the rest, then the same command again: the second run must change nothing.
- Snapshot days the vendor no longer serves are put back under their old basis; revision rows are never put back as first
  values.
- An as-of read the day before a series' first release must not see the value.

The baseline counts and the "no `fetch` rows" stop in the old text describe the table before this reload.
Every command, count check and the rollback: `git show f68a7b47b:docs/operations/economic-series-alfred-reload-runbook.md`. The 2026-12-16 snapshots are the `482*` files in
`~/backups` on ubuntu1.
