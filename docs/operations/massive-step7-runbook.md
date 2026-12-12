# Massive admission step 7: canonical drop and one-pass rebuild without IBKR

Status: done 2026-11-16 (canonical rebuilt from raw under the policy below; the pre-run checks A1 to A11, the B and C steps and Part D passed). Part F (IBKR raw delete) is done too (owner ruling 2026-11-13, ledger E22 in `docs/plans/methodology-change-ledger.md`). Condensed 2026-12-12: the A to D command scripts, the estimates and the not-built list are removed; the full text stands at commit `ebcbf9f7a`. This file stays because scripts, tests and the bar source policy evidence cite its section ids (A2, A8, D1) and its `SEAM=` line. Part G (huge pages) is written and not executed.

Informed by: the owner rulings of 2026-11-13 in `.planning/todos/completed/600-massive-flat-files-all-history-vendor.md` ("IBKR is removed entirely"; then "use Massive for every date it has"), `docs/plans/2026-11-10-massive-admission-db-design.md` (sections 5, 8, 8b, 8c), `docs/plans/archive/2026-11-10-massive-admission-refinement-review.md`, `docs/plans/archive/2026-11-11-split-horizon-fresh-check.md`.

## What step 7 does

Canonical `market_data_ohlcv` is a pure function of raw, policy and the pinned split horizon. Step 7 switches the policy and rebuilds canonical from raw in one pass: TRUNCATE, then every timeframe rebuilt by its own writer (5m by selection, 1d by the daily stage, 15m and 1h by the grid stage). `ohlcv_raw` is not touched until Part F.

One stage. The policy (`ops_massive_policy_plan.py --switch`, one plan per timeframe):

| Timeframe | Defaults | Symbol rows |
|---|---|---|
| 5m, 1d | Massive [1990-01-01, archive end), Alpaca [archive end, open); no fallback anywhere | Alpaca, no fallback, over each identity gap-list span clipped to [2016-01-04, archive end) |
| 1m, 4h | Massive [1990-01-01, open) | none |
| 15m, 1h | derived, unchanged | none |

The archive end is the recorded pin `config/bars/massive_archive_end.json` (2026-11-16: the first NYSE session after the manifest's last file day, 2026-11-13, when it was ruled), read by `src.intelligence.bars.archive_end.resolve_archive_end`, the one function the plan, the delta, the identity witness and the entity map writer share; a missing or malformed pin raises, and a rehearsal passes `--archive-end DAY` explicitly. It is never recomputed from the manifest, so a file added later does not move it. Massive holds no bar before its first file (2003-09-10) and no 1m or 4h bar, so those slots select nothing and leave canonical by construction. The Massive default still starts at 1990-01-01 because selection raises on a slot no policy row covers (`rank_vendors`, `resolve_policy`) and IBKR raw stays in the database through the rebuild: a policy that left the pre-2003 span uncovered would crash the rebuild, where this one keeps selection loud on a real coverage hole. Every active IBKR default and symbol row is retired; no row with IBKR as primary or fallback stays active (`ibkr_rows(plan)` is empty, and the builder refuses otherwise).

What leaves canonical, accepted by ruling (2026-11-13), each listed in the evidence and the data adjacency register:

- every slot before 2003-09-10 (1d: 643,922 rows, IBKR, 703 names; survivors only and on IBKR's pre-2008 close definition);
- canonical 1m (9,775,958 IBKR rows, 2026-03-23 to 2026-10-01; nothing in research reads 1m, Massive's minute files stay on disk as the archive);
- gap-list spans before 2016-01-04 that the identity witness (A11) does not place, and IBKR slots inside gap spans from 2016-01-04 (the gap rows carry no fallback);
- `predecessor_history`: bars an incumbent served under today's ticker before the security existed (SPAC shells, merged-away predecessors; 34 names on 1d, 53 on 5m, every lost session before both the name's first map span and its list_date);
- `vendor_has_no_bar`: sessions or 5m buckets where the incumbent had a traded bar and Massive's own file under the map's ticker has no trade (1d: 2,341 slots on 138 names, 0.04 percent of the span; 5m: IBKR 35,728 bars on 646 names, Alpaca 4,416 on 462; missing stays missing; zero load holes, i.e. no case where Massive's file holds the trade and raw lacks it);
- `outside_session`: IBKR 5m bars stamped outside the NYSE regular session (5m: 30,141 bars on 648 names, B4 gate check of 2026-11-15); canonical 5m is session-bound and extended hours stay in raw only (standing ruling);
- zero-volume IBKR placeholders (the tradeable view drops them anyway).

The lists behind these counts (1d and 5m, one row per name-session or bar with its cause) are B4's `switch_losses.csv` and the day-file and minute-file checks of its `unexplained` rows; they go into the step 7 evidence and the data adjacency register.

## Tools

| Tool | Role |
|---|---|
| `scripts/ops/bars/ops_canonical_summary_card.py` | the card: counts and order-independent content digests per timeframe, symbol, vendor, kind, UTC month |
| `scripts/ops/bars/ops_massive_policy_plan.py` | `--switch` builds one plan per timeframe; `--snapshot` and `--restore` for rollback |
| `scripts/ops/bars/ops_massive_switch_delta.py` | the expected delta per (timeframe, month) with every lost slot classified; `--verify` is the D1 gate |
| `scripts/ops/bars/ops_identity_witness.py` | the design 8c identity witness for gap-list spans |
| `scripts/ops/bars/ops_canonical_rebuild.py` | `--preflight`, `--rebuild` (span-major, resumable), `--finish` |
| `scripts/ops/bars/ops_seam_witness.py` | level continuity across a seam against Massive's own split-adjusted raw |

The pinned gap list and the archive end:

```bash
GAP=data/ticker_entity_map/20261115_6195ae11abff/gap_list.csv   # install 6195ae11abff-20261115T130255Z, the one B4 reads
SEAM=2026-11-16                  # the archive end (the first NYSE session after the manifest's last file day, 2026-11-13)
```

## Checks kept by id

A9 (policy snapshot via `ops_massive_policy_plan --snapshot`, the rollback input), B1 (the before-card), B4 (the expected delta, `switch_delta.csv`) and C2 (plan apply) are cited by scripts; full text at `ebcbf9f7a`.

A2. The section 8a load checks are the admission record and gate nothing (owner ruling 2026-11-13: the 8a runner compares against IBKR and is archived at tag `archive/massive-8a-load-checks`, not landed). The r5j and r5k out dirs were copied to `data/backups/massive-8a-admission-record/` with their sha256 recorded.

A8. d2-v6 under the switch policy. The daily rule reads `alpaca_era_start` from the first Alpaca-primary default (it moves from 2016-01-04 to the archive end) and carries IBKR volume-basis and zero-volume guards. Gate: a unit test that runs the daily rule over the switch plan's rows (Massive default, Alpaca gap rows with no fallback, Alpaca after the archive end) passes. Built: `tests/unit/bars/test_daily_rule_switch_plan.py` (six cases through the real `defaults_for` and `gap_rows` shapes; landed 2026-11-13).

D1. The expected delta, exactly: `ops_canonical_summary_card --card` before and after, then `ops_massive_switch_delta --verify <card_before> <card_after>` plus `ops_selection_gate --compare --timeframes 5m`. Gate: `--verify` exits 0 (the compare passes the B3 reading, exit 3 accepted only when the report shows no residue other than `unreviewed_basis_flags`): every (timeframe, month) of 5m and 1d holds exactly B4's `expected_after` rows, 1m and 4h hold none, and the Alpaca gap groups are byte-identical. Verify is count-exact per (timeframe, month); Massive-era content correctness is owned by the split continuity, canonical recompute and `split_horizon_fresh` checks (D3, D4, D7). Abort and rollback: any unexplained difference; raw is untouched, so rollback is a policy restore plus a rebuild under a fresh state file.

D2 to D4 (done): seam witness at `SEAM` for 1d and 5m (zero `unexplained` among names with no split in the window), NVDA split canaries (2024-06-07 10:1 against Massive divided by the split; 2006 and 2007 splits against IBKR's own adjusted series), and the full audit (`split_horizon_fresh` 0 fails, no new red `split_continuity` or `canonical_recompute`). D7 `split_horizon_fresh` (todo 626) stays in the integrity monitor.

## Part F: IBKR raw delete (done)

Predicate (lead 2026-11-14): `vendor = 'ibkr' AND timestamp >= '2003-09-10'`; the 672,245 earlier 1d rows stay, the only history before Massive's first file. `ohlcv_raw` is a compressed hypertable, so the delete went chunk by chunk (decompress, delete, recompress) with replication-slot and free-space checks, the compression policy job unscheduled for the run, then a bare `VACUUM ohlcv_raw;` and the matching `ohlcv_revision` delete. IBKR raw held 365.4M rows on 2026-11-13. The raw last-wins law (528) keeps every vendor answer; this deletion is the owner's one explicit exception (E22). The code, gateway and key removals landed 2026-11-13; the IBKR rows of the ask ledger `ohlcv_request` went after the raw delete, except every ask a retained pre-2003-09-10 row still cites.

## Abort and rollback register (kept)

Raw is untouched before Part F, so every rollback is a policy change plus a rebuild. Silent failures and their catch:

- A missing split leaves a step in canonical Massive history: the A3 sweep, D4 `split_continuity`, the D3 canary. A split recorded after the rebuild's horizon leaves older 5m bars on the old scale: D7 `split_horizon_fresh`; reselect the name.
- A plan leaves an IBKR row as primary, fallback or kept row: the builder refuses (`ibkr_rows`), and C2's count query.
- The delta does not match the rebuild: D1 `--verify` per (timeframe, month); the gap list read must be the pinned `$GAP` (its sha256 sits in every plan's evidence).
- d2-v6 misreads the moved `alpaca_era_start` or a no-fallback gap row: the A8 unit test.
- A reused ticker or predecessor history placed under today's security: the 8c continuity gate and D4; retract by load id, then rebuild the name.
- A split recorded before it executes divides Massive 1d at once under d2-v6 while 5m waits: C3 refuses while any such row exists; align d2-v6 with `splits_known_at` before a recapture applies future rows.
- The compression job compresses a chunk the rebuild is still filling: C3 unscheduled job 1078; C8 rescheduled it.

## Part G: huge pages for shared_buffers (after step 7; written, not executed)

Scheduled by the lead inside the post-rebuild quiet window with the D5 restart list, never earlier. Today `huge_pages=try` falls back silently (`HugePages_Total` 0), so the 14 GB `shared_buffers` sits in swappable 4 kB pages. Huge pages cannot be swapped and cut page-table overhead.

G0. Precheck: the WAL archive is current and no fingerprinted run is in flight (`logs/corpus_rerun_quiesce.json` absent). There is no streaming standby (retired 2026-12-04), so `pg_stat_replication` shows `streaming` for the archive receiver and proves nothing about a standby. On ubuntu1 `psql ... -c "select slot_name, active from pg_replication_slots where slot_name = 'ubuntu2_archive'"` returns `t`.

G1. Size. `docker exec timescaledb postgres -C shared_memory_size_in_huge_pages -D /var/lib/postgresql/18/docker` prints the page count (about 7,200 at 14 GB, 2 MB pages); reserve that plus 2%.

G2. Reserve on the host: `echo "vm.nr_hugepages = <N>" | sudo tee -a /etc/sysctl.d/99-indicagent.conf && sudo sysctl -p /etc/sysctl.d/99-indicagent.conf`. Check `grep HugePages_Total /proc/meminfo` equals N (a fragmented host may reserve fewer; reserving right after the restart window starts, before the page cache refills, helps).

G3. Fail loud. Add `"-c", "huge_pages=on"` to the timescaledb `command` in `production/docker-compose.yml` (on makes startup fail instead of silently falling back), commit, then from `production/` run `docker compose up -d --no-deps --no-build timescaledb`, run `ALTER SYSTEM RESET effective_cache_size` (the compose flag now carries it), and run `scripts/ops/db/ops_pg_settings_baseline.py`; no drift entry.

G4. Verify. `HugePages_Free` has dropped by about N minus a few; `show huge_pages` is `on`; `indicagent` accepts connections; slot `ubuntu2_archive` is active again; swap `used` has not grown.

Restart order (the old D5, carried here because Part G reuses the window). Skip it while `logs/corpus_rerun_quiesce.json` exists: the quiesce record owns these timers then. Otherwise re-enable the timers (`indicagent-bar-derivation-daily.timer`, `indicagent-bar-derivation-grid.timer`, `indicagent-bar-reconciliation-audit.timer`, `indicagent-dividend-event-writer-yahoo.timer`, `indicagent-regime-coverage-auditor.timer`) and `indicagent-compression-auditor.service`; start `indicagent-service-auditor.service` by hand without enabling it; the Alpaca nightly timer (`indicagent-alpaca-nightly.timer`) last.

Rollback: remove the `huge_pages=on` flag, recreate the container (back to `try`), set `vm.nr_hugepages = 0` in the sysctl file and apply it. Data is untouched; the restart is the only outage.
