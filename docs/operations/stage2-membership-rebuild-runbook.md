# Stage 2 membership rebuild after the pit-map placement amendment (done)

Executed 2026-11 (todo 609). Full procedure:
`git show b1ffe15d8:docs/operations/stage2-membership-rebuild-runbook.md`. The adopted amendments behind it:
[membership after the archive end](../plans/2026-11-15-stage2-membership-after-archive-end-amendment-draft.md) and
[unplaced names](../plans/2026-11-20-pit-map-unplaced-names-measurement-and-amendment-draft.md). What stays useful:

- The membership dump taken before the reset is `data/backups/stage2-membership-pre605-20261121/`
  (copy on ubuntu2, `/home/bg/backups/indicagent/`). Restore it into a scratch database only: a
  `pg_restore --clean` into `indicagent` would drop the current membership.
- Todo 716 reuses the placement path, in this order. One heavy job at a time, and never run a load
  or a derivation (steps 2 and 3) while `logs/corpus_rerun_quiesce.json` exists.
  1. Place the pit runs. Build a scratch map with
     `.venv/bin/python -m services.ticker_entity_map_writer --pit-anchor --map-dir <current map dir>
     --pinned-map-digest <digest> --pinned-spans-sha256 <spans sha256> --out <new scratch dir>
     --version-date <today>`, have it reviewed, rehearse with `--pit-install <map dir>
     --install-digest <digest> --install-spans-sha256 <sha256 the build printed>` (rolls back), then
     repeat with `--apply` and keep the install id for `--rollback`. After a Massive load cites the
     new spans, rollback refuses without `--accept-loaded-rows`.
  2. Massive 1d load for the new spans: `RUN609_NEWMAP=<new map dir> bash
     scripts/ops/bars/run_609.sh s4` (dry run; read each year's line), then
     `RUN609_CONFIRM=s4 ... s4 --apply`. Then the split audit
     (`scripts.ops.bars.ops_massive_split_audit`).
  3. Canonical: `.venv/bin/python -m services.bar_derivation --stage daily --symbols <the names>
     --apply`.
  4. Membership: the two membership tables are insert only, so rebuilding months already built
     needs a reset by a new owner-approved migration (605 matches only the 2026-11 build). Then
     `services.security_type_writer` (rehearsal, then `--apply`), `bash
     scripts/ops/bars/run_609.sh s5` (rehearsal; read the counts) and `RUN609_CONFIRM=s5 bash
     scripts/ops/bars/run_609.sh s5 --apply`. Read the script's step markers first.
  5. Repin before the next closed-list month is built: run
     `.venv/bin/python -m services.universe_membership_report`, set
     `CLOSED_LIST_CANDIDATES_SHA256` in `src/intelligence/universe_membership.py` to the digest it
     prints, record digest and line count in a dated preregistration amendment, run
     `tests/unit/test_universe_membership.py` and
     `tests/unit/services/test_universe_membership_report.py`, then rerun the report: it must print
     MATCH.
