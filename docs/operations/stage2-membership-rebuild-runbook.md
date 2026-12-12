# Stage 2 membership rebuild after the pit-map placement amendment (done)

Executed 2026-11 (todo 609). Full procedure is in git history. What stays useful:

- The membership dump taken before the reset is `data/backups/stage2-membership-pre605-20261121/`
  (copy on ubuntu2, `/home/bg/backups/indicagent/`). Restore it into a scratch database only: a
  `pg_restore --clean` into `indicagent` would drop the current membership.
- Todo 716 reuses the pit-run placement path. Build a scratch map with
  `.venv/bin/python -m services.ticker_entity_map_writer --pit-anchor --map-dir <current map dir>
  --pinned-map-digest <digest> --pinned-spans-sha256 <spans sha256> --out <new scratch dir>
  --version-date <today>`, have it reviewed, rehearse with `--pit-install <map dir>
  --install-digest <digest> --install-spans-sha256 <sha256 the build printed>` (rolls back), then
  repeat with `--apply` and keep the install id for `--rollback`. After a Massive load cites the new
  spans, rollback refuses without `--accept-loaded-rows`.
