# Massive admission step 7: canonical drop and one-pass rebuild without IBKR

Author: session for the lead (indicagent-32), 2026-11-11; rewritten 2026-11-13 for the owner rulings (worker session for lead indicagent-d0)
Status: prepared, not executed. Every command below is ordered; each carries its gate (what must be true to go on) and its abort rule. Parts A to D never touch raw. Part F (delete IBKR raw with no export; retire IBKR) is written here and runs only after Part D passes.
Informed by: the owner rulings of 2026-11-13 in `.planning/todos/pending/600-massive-flat-files-all-history-vendor.md` ("IBKR is removed entirely"; then "use Massive for every date it has"), `docs/plans/2026-11-10-massive-admission-db-design.md` (sections 5, 8, 8b, 8c), `docs/plans/archive/2026-11-10-massive-admission-refinement-review.md` (F2, F4, F14), `docs/plans/archive/2026-11-11-split-horizon-fresh-check.md`, `scripts/ops/bars/{ops_source_policy,ops_selection_gate,ops_massive_policy_plan,ops_massive_switch_delta,ops_identity_witness}.py`, read-only measurements on the live DB (2026-11-11 and 2026-11-13).

## Run order, Parts D and F (scripts in `logs/massive_step7/`, local files, written 2026-11-15, none run before C8)

Each script refuses unless the one before it left its marker in `logs/massive_step7/partd_status.txt`, halts on the first nonzero step, and never edits `$OUT/delta` (D1 verifies against it).

| Order | Script | Does | Marker on success |
|---|---|---|---|
| after C8 | `run_partc.sh` | C5 to C8 | `PARTC DONE` (and `FINISH OK` in `partc_c8.log`) |
| D1 to D3 | `bash run_partd.sh` | `card_after`, `--verify`, selection gate 5m, seam witness 1d and 5m at `SEAM`, NVDA canaries | `PARTD123 DONE` |
| D4 | `bash run_partd4.sh` (detaches itself, about 77 min) | the full audit, then the gate read: `split_horizon_fresh` 0 fails, no new red `split_continuity` or `canonical_recompute` against the last run before step 7 | `PARTD4 DONE` |
| D5 | `bash run_partd5.sh`, then `--apply` with `SUDO_PASS` exported | restart list of A10 reversed, service auditor started by hand and left disabled, Alpaca nightly last | `PARTD5 DONE` |
| F | `bash run_partf.sh` (dry run), then `PARTF_CONFIRM=delete-ibkr-raw bash run_partf.sh --apply` detached | F3 and F4 below | `PARTF DONE` |

D6 (docs) lands after `PARTD4 DONE`. Part F needs `PARTD123 DONE` and `PARTD4 DONE`; D5 and F are independent of each other.

## What step 7 does

Canonical `market_data_ohlcv` is a pure function of raw, policy and the pinned split horizon. Step 7 switches the policy and rebuilds canonical from raw in one pass: TRUNCATE, then every timeframe rebuilt by its own writer (5m by selection, 1d by the daily stage, 15m and 1h by the grid stage). `ohlcv_raw` is not touched until Part F.

One stage. The policy (`ops_massive_policy_plan.py --switch`, one plan per timeframe):

| Timeframe | Defaults | Symbol rows |
|---|---|---|
| 5m, 1d | Massive [1990-01-01, archive end), Alpaca [archive end, open); no fallback anywhere | Alpaca, no fallback, over each identity gap-list span clipped to [2016-01-04, archive end) |
| 1m, 4h | Massive [1990-01-01, open) | none |
| 15m, 1h | derived, unchanged | none |

The archive end is the recorded pin `config/bars/massive_archive_end.json` (2026-11-16: the first NYSE session after the manifest's last file day, 2026-11-13, when it was ruled), read by `src.intelligence.bars.archive_end.resolve_archive_end`, the one function the plan, the delta, the identity witness and the entity map writer share; a missing or malformed pin raises, and a rehearsal passes `--archive-end DAY` explicitly. It is never recomputed from the manifest, so a file added later does not move it. Massive holds no bar before its first file (2003-09-10) and no 1m or 4h bar, so those slots select nothing and leave canonical by construction. The Massive default still starts at 1990-01-01 because selection raises on a slot no policy row covers (`rank_vendors`, `resolve_policy`) and IBKR raw stays in the database through the rebuild: a policy that left the pre-2003 span uncovered would crash the rebuild, where this one keeps selection loud on a real coverage hole. Every live IBKR default and symbol row is retired; no row with IBKR as primary or fallback stays live (`ibkr_rows(plan)` is empty, and the builder refuses otherwise).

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

| Tool | Role | Writes |
|---|---|---|
| `scripts/ops/bars/ops_canonical_summary_card.py` | the card (counts and order-independent content digests per timeframe, symbol, vendor, kind, UTC month) | files only |
| `scripts/ops/bars/ops_massive_policy_plan.py` | `--switch` builds one plan per timeframe; `--snapshot` and `--restore` for rollback; validates each with the writer's own `parse_plan` | files only |
| `scripts/ops/bars/ops_massive_switch_delta.py` | the expected delta per (timeframe, month) with every lost slot classified; `--verify` is the D1 gate | files only |
| `scripts/ops/bars/ops_identity_witness.py` | the design 8c identity witness for gap-list spans (IBKR stored raw used once as evidence before its deletion) | files only |
| `scripts/ops/bars/ops_canonical_rebuild.py` | `--preflight`, `--rebuild` (span-major, chunk-aligned selection, compress as it goes, resumable), `--finish` | canonical (through `select_and_write`) |
| `scripts/ops/bars/ops_seam_witness.py` | level continuity across a seam against Massive's own split-adjusted raw | files only |
| D7 `split_horizon_fresh` | every canonical Massive 5m bar carries the splits known now, and every route row's canonical 5m seam is continuous (todo 626) | integrity_monitor |

Set once per session:

```bash
cd /home/bg/dev/indicagent
PY=.venv/bin/python
OUT=logs/massive_step7            # all step 7 evidence; mkdir -p "$OUT"
GAP=data/ticker_entity_map/20261115_6195ae11abff/gap_list.csv   # the installed map (reopen install 6195ae11abff-20261115T130255Z, the one B4 reads); pin it
SEAM=2026-11-16                  # the archive end (the first NYSE session after the manifest's last file day, 2026-11-13); D2's --seam reads this
PSQL="env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1"
```

`ops_massive_load --gap-list` defaults to the lexically last directory under `data/ticker_entity_map/`, which sorts by digest, not time. Confirm `$GAP` is the file the sweep used (its sha256 in `logs/massive_sweep/` reports or the sweep command line) before anything below reads it.

## Part A: preconditions (no canonical write yet)

Each line is a gate. Any red stops step 7; nothing below starts.

A1. The raw load sweep is complete. `logs/massive_sweep/status.txt` has an `OK <year>` line for every year 2003 to 2026 (2026 through the archive end), and for every year both `compare_<Y>_5m_pre.json` and `compare_<Y>_5m_post.json` exist. For every year: `real_differences == 0`, `n_canonical` unchanged, and `after.unselected_slots - before.unselected_slots` equals the year's Massive-only count. The 1d row balance lines read `offered == bars out`.
Amendment 2026-11-13: the sweep's scratch logs were deleted uncommitted, so the per-year file checks cannot be re-run; the sweep itself gated on them at load time (2026-11-11, all years green). The evaluable residue is database-side: record per-year, per-kind `ohlcv_raw` row counts into `$OUT/a1_raw_counts.txt` and confirm every year 2003 to 2026 has Massive rows (2026 through the archive end) before treating A1 as green.
Abort: any year missing or unbalanced.

A2. The section 8a load checks are the admission record and gate nothing (owner ruling 2026-11-13: the 8a runner compares against IBKR and is archived at tag `archive/massive-8a-load-checks`, not landed). Copy the r5j and r5k out dirs to `data/backups/massive-8a-admission-record/` and record their sha256 in `$OUT/8a_record.sha256`. Gate: the copy exists and verifies.

A3. Split reconciliation recorded. Todo 608's held classes are ruled (items 2, 3, 4, 7 at minimum listed with a disposition; items 1 and 5 are already ruled). Rerun the lone-break sweep with Massive as the witness:

```bash
$PY -m scripts.ops.bars.ops_split_calendar_audit --sweep --witness massive > "$OUT/split_sweep_massive.txt"
```
Gate: every break is classified (real move, missing split, identity), and every missing market split the sweep finds is either recorded (`massive_reference` row through the writer) or listed with the names it affects. A missing split leaves an unseen step in canonical Massive history; this is the last point it is cheap to fix.

A3 run 2026-11-13 (`logs/massive_step7_a3_20261113/`, indicagent-8a): 1,180 lone breaks; real_move 494, reported 682, unrecorded_split 3 (GSAT, HSIC, TMUS), inseries_rescale 1 (CENT). The sweep reads current canonical, which is still IBKR-sourced, so its breaks are IBKR tape junctions that the switch removes; the gate is about Massive's own tape. Checked against it: CENT and GSAT already carry a current row (`massive_reference` 2007-02-05 x3.0; `calendar_audit` 2021-02-08), so `--apply-rows` skips both; HSIC (2013-03-13) and TMUS (2015-10-27) are continuous in Massive's `sip_flat` close (HSIC about 90, TMUS 39.0 across the break), so no market split exists to record and a rescale row would corrupt the Massive history. Nothing was written. The 682 `reported` breaks stay listed (no fix without vendor agreement) and are IBKR-era junctions that leave canonical at C4.

A4. `split_horizon_fresh` exists and runs (design note `docs/plans/archive/2026-11-11-split-horizon-fresh-check.md`); D7 run once green on it before the switch.

A5. Serve-time currency, zero drift (refinement review F3; repeat immediately before step 7):

```bash
$PY -m scripts.infrastructure.massive.massive_download --restat --drift-report "$OUT/etag_drift.json"
```
Gate: the drift report lists no key. Abort: any drift; re-download it, reload the affected year (A1 gate again).

A6. The rescale canary at unit level (refinement review F2 (b)), on the code being run:

```bash
$PY -m pytest -n 0 -p no:cacheprovider -q \
  "tests/unit/bars/test_split_rescale.py::test_nvda_ten_for_one_canary_matches_the_hand_computed_series" \
  tests/unit/bars/test_split_rescale.py tests/unit/test_bar_selection.py \
  tests/unit/scripts/test_ops_selection_gate.py tests/unit/bars/test_daily_rule_massive.py \
  tests/unit/bars/test_split_horizon_fresh.py tests/unit/scripts/test_ops_massive_policy_plan.py \
  tests/unit/scripts/test_ops_massive_switch_delta.py
```
Gate: exit 0.

A7. Restatement flags. Review them (`$PY -m scripts.ops.bars.ops_restatement_review --all`, then `--mark ... --by ... --note ... --apply`) so the post-rebuild gate can read exit 0, or record the count and require it unchanged before and after.

A8. d2-v6 under the switch policy. The daily rule reads `alpaca_era_start` from the first Alpaca-primary default (it moves from 2016-01-04 to the archive end) and carries IBKR volume-basis and zero-volume guards. Gate: a unit test that runs the daily rule over the switch plan's rows (Massive default, Alpaca gap rows with no fallback, Alpaca after the archive end) passes. Built: `tests/unit/bars/test_daily_rule_switch_plan.py` (six cases through the real `defaults_for` and `gap_rows` shapes; landed 2026-11-13).

A9. Snapshot the live policy (the rollback input; every abort rule after C2 restores from it):

```bash
for tf in 5m 1d 1m 4h; do
  $PY -m scripts.ops.bars.ops_massive_policy_plan --snapshot --timeframe $tf --out "$OUT/policy_before_$tf.json"
done
```
Gate: a restore plan built from it right now is a no-op (every default retired and re-inserted, every symbol row kept, none inserted). 4h is snapshotted as evidence only: its one default closed 2026-10-15 (no open end), so the restore builder and the writer both refuse it, and a rollback has nothing to put back (4h selects no bar before or after the switch; the 2,184 IBKR 4h rows stay in raw until Part F). Checked 2026-11-14: 5m, 1d and 1m restore plans are no-ops, 4h refuses as stated.

```bash
for tf in 5m 1d 1m; do
  $PY -m scripts.ops.bars.ops_massive_policy_plan --restore "$OUT/policy_before_$tf.json" --timeframe $tf --out "$OUT/restore_noop_$tf.json"
done
```

Restore procedure, named R below (any abort after C2 applied a plan):

```bash
for tf in 5m 1d 1m; do
  $PY -m scripts.ops.bars.ops_massive_policy_plan --restore "$OUT/policy_before_$tf.json" --timeframe $tf --out "$OUT/restore_$tf.json"
  $PY -m scripts.ops.bars.ops_source_policy --plan "$OUT/restore_$tf.json"            # dry run
  $PY -m scripts.ops.bars.ops_source_policy --plan "$OUT/restore_$tf.json" --apply
done
```

A10. Quiesce (design step 0 and F14). Stop, and keep stopped until Part D passes:

```bash
sudo systemctl disable --now indicagent-bar-derivation-daily.timer indicagent-bar-derivation-grid.timer \
  indicagent-bar-reconciliation-audit.timer indicagent-dividend-event-writer-yahoo.timer \
  indicagent-regime-coverage-auditor.timer indicagent-alpaca-nightly.timer \
  indicagent-compression-auditor.service indicagent-service-auditor.service
systemctl is-enabled indicagent-bar-derivation-daily.timer indicagent-alpaca-nightly.timer   # must print disabled
```
Stop and disable together: a reboot or power loss inside the 14 to 20 h window must not restart a writer, and D5 re-enables the same list (`systemctl enable --now`). The service auditor goes with them: it lists every indicagent unit, treats a stopped one as dead and runs `systemctl start` on it every 15 seconds (the compression auditor, 1,869 times on 2026-11-15); the start fails today only because the auditor runs as a user without the right, so the quiesce would hold by accident. The standby probe timer stays (it never touches the ohlcv tables; B5 review of 2026-11-15, `logs/massive_step7/b5_review_20261115/`). The service auditor's unit file is `disabled` while the process runs from a manual start; after `disable --now` D5 starts it by hand as before, and does not enable it.
After each 5m window and at the end of the window (the standby can stall without the primary noticing; `max_slot_wal_keep_size` is 100 GB, past which a slot is invalidated and ubuntu2 needs a new base backup): `SELECT slot_name, active, wal_status, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) FROM pg_replication_slots;` (both slots `active`, `wal_status` `reserved`, never `lost` or `unreserved`) and `ssh 192.168.68.65 df -h /` (free space; 590 GB on 2026-11-15, the rebuild adds about 40 GB of archive).
The compression auditor force-runs the compression job on an overdue chunk, which would compress a chunk the rebuild is still filling. Also stopped: any hand-run `ops_split_detect`, `ops_source_policy`, `ops_selection_gate`, the sweep driver and corpus or rerun services. The Alpaca nightly's 5m path selects into canonical through the load engine; stop it for the window. On restart its tail asks the missed sessions again; confirm the first run after Part D loads them.

A11. Identity witness and map amendment (design 8c, before step 7 and before Part F deletes IBKR raw). IBKR's stored raw is used once here as evidence, never as a source:

```bash
$PY -m scripts.ops.bars.ops_identity_witness --gap-list "$GAP" --out "$OUT/identity_witness"
```
The rule is the declared one (8c, commit 8d10bd030), applied as is by the recorded owner override. The run of 2026-11-13 placed 183 of 616 spans in scope (thin 223, predecessor_history 76, predecessor_marker 44, level_unexplained 42, returns_disagree 35, identity_evidence_missing 13); the placed spans recover 281,149 pre-2016 IBKR 1d slots and 13,572,205 5m. Amended 2026-11-14 (design 8c, post-observation): the default rule is now documentary identity with coverage-aware placement (`--rule legacy` keeps the run above), and it writes `documentary_placements.csv` instead of `identity_witness_spans.csv`; the map writer reads it through `--documentary` (below). The first measurement of the amended run is the 2026-11-14 scratch map `20261114_6195ae11abff` (48 placements, 16,024 sessions; 1d 15,565 of 20,059 and 5m 602,572 of 838,941 map_gap rows covered, reconciled by the writer to `coverage_summary.json`); it is not installed, and `$GAP` stays on the map above until the lead rules. The map writer builds the new version without touching the database or `data/ticker_entity_map`:

```bash
A=$OUT/a11_amend_20261114   # the amended witness output
$PY -m services.ticker_entity_map_writer --documentary $A/documentary_placements.csv --documentary-sha256 $(sha256sum $A/documentary_placements.csv | cut -d' ' -f1) \
  --regions $A/documentary_spans.csv --regions-sha256 $(sha256sum $A/documentary_spans.csv | cut -d' ' -f1) \
  --map-dir data/ticker_entity_map/20261113_595bb68f6772 --pinned-map-digest 595bb68f6772 --pinned-spans-sha256 04bfefc463e8271a29c79467b5a082f793a36995279ede1c701447034a8e5e45 \
  --out $OUT/map_scratch --version-date 20261114 \
  --lost-1d $OUT/unexplained_20261114/u1d_final_v2.csv --lost-5m $OUT/unexplained_20261114/lost5m_classified.csv \
  --coverage-summary $A/coverage_summary.json --hidden-1d CACI:2009-05-04:CACI --hidden-1d PAR:2011-01-03:PAR --hidden-1d Z:2015-08-17:Z
```
It prints `install_spans_sha256` (the manifest digest over all five files of the map, `map_diff.json` included; copy it for the install) and writes `<out>/<date>_<gap list digest12>/` with `spans.csv`, `gap_list.csv`, `pinned_spans.csv` (the live spans it read), `span_accounting.csv` (every old span, gap row and placement with its disposition) and `map_diff.json` (diff, the reconciliation to `coverage_summary.json`, and the sha256 of the `--lost-1d`, `--lost-5m` and `--coverage-summary` files and the sorted `--hidden-1d` values it was built from); a rerun is bit-identical, an `--out` under `data/ticker_entity_map` refuses, and a placements file pinned to another map digest refuses. Spans of unplaced witness decisions (RGA, USAU, BWXT, HWM, UHAL) are left as they are; sessions a cut removed and no placement re-covers (PIPR, SPXC, EXP) become `identity_unplaced` gap rows. Installing the map is the writer's `--install` step: it refuses a map whose coverage does not reconcile (the run recomputes it from `spans.csv` and the lost-slot files, never from the map's own record), refuses unless the live spans hash to the map's `pinned_spans.csv`, retires the old spans the map cut and inserts the new ones in one transaction under a table lock (retire first, then insert; rows carry the install id, map digest and reason, and the table is retire-only, so the rows are the history), checks the live rows that carry a composite FIGI equal the map's spans exactly before it commits (rows without one are outside the map and ride along; the rollback hash covers them), and copies the map directory into `data/ticker_entity_map` after the commit. It is a rolled-back rehearsal unless `--apply`; a second install of the same map is a no-op; names in `--untouched` refuse. No Massive load runs during an install or rollback: both refuse while a Python `ops_massive_load` process is visible on the host or `ohlcv_load` holds a `massive%` row written in the last 30 minutes. A map built before the input pins existed (the 2026-11-14 scratch map `20261114_6195ae11abff`) refuses at install; rebuild it with the `--documentary` command above (same inputs) and use the new directory, digest and `install_spans_sha256`. The 2026-11-13 witness amendment clipped each open-ended gap row to the archive end it read (2026-11-10), so eight placed spans (ACGL, AXS, DOX, NAD, RCL, RNR, SLM, WTM) stop there while the day files run on; `--witness-archive-end 2026-11-10` reopens them (origin `reopened`, retired and re-inserted by the install). Pass it on the rebuild; the live spans are then the post-install ones, so a map rebuilt after the first install takes its own `--map-dir` and an empty placements file. The reopen install is a retire of 8 and an insert of 8 (row balance 1745 - 8 + 8 = 1745); the 1,140 `ohlcv_load` rows per name that the rehearsal reports under `loaded_under_retired_spans` are expected and harmless. After the install, rerun the 2026-11 Massive month load for those 8 names (`ops_massive_load`, 1d and 5m, dry run first, then apply), because the 2026-11-10 to 2026-11-13 day-file rows were never written to raw while the spans stopped on 2026-11-10. Install and rollback:

```bash
IN="--install $OUT/map_scratch/<rebuilt dir> --install-digest <its digest12> --install-spans-sha256 <printed by the --documentary run> --untouched RGA,USAU,BWXT,HWM,UHAL \
  --lost-1d $OUT/unexplained_20261114/u1d_final_v2.csv --lost-5m $OUT/unexplained_20261114/lost5m_classified.csv \
  --coverage-summary $A/coverage_summary.json --hidden-1d CACI:2009-05-04:CACI --hidden-1d PAR:2011-01-03:PAR --hidden-1d Z:2015-08-17:Z"
$PY -m services.ticker_entity_map_writer $IN            # rehearsal: plan, row balance (1698 - 47 + 94 = 1745), loaded_under_retired_spans by name
$PY -m services.ticker_entity_map_writer $IN --apply    # install; prints the install_id
$PY -m services.ticker_entity_map_writer --rollback <install_id> --apply   # undo (omit --apply to rehearse); add --accept-loaded-rows only after the loads below are read
```
The install refuses unless `--install-spans-sha256` equals the digest of the map's files as they sit on disk (an edit to `spans.csv` together with its hash in `map_diff.json` moves it) and unless the three lost-slot files and the hidden values hash to what the map recorded. The rehearsal prints `loaded_under_retired_spans`: per name, the Massive load rows whose detail cites a span the install retires (SSB 2003 to 2006 other-issuer rows are expected there); the lead reads it before `--apply`. A rollback retires the rows the install inserted and inserts copies of the rows it retired (new row ids, same content); it refuses unless the live rows are exactly the install's result and checks their content hash (every live Massive row, composite FIGI or not) equals the pre-install hash recorded in the install's rows. It refuses while Massive load rows cite any span the install inserted, printing the count per name; `--accept-loaded-rows` proceeds past that, and the report records the count. The map directory moves to `data/ticker_entity_map_rolled_back`. Then, in order: the lead reads the placed list; the identity map takes the placed rows as a dated amendment through the map's own writer (never a hand edit), which writes the new map directory and its shrunken gap list; Massive raw is loaded for the placed names and spans (`ops_massive_load` under the new map, A1's gates for the touched years); `$GAP` is repointed to the new gap list. Gate: the map amendment's own validation, the load's row balance, and a re-run of the witness on the new gap list finding no `placed` span left.

## Part B: before the drop

B1. Summary card (derived data is dropped only after its card exists):

```bash
$PY -m scripts.ops.bars.ops_canonical_summary_card --card "$OUT/card_before"
sha256sum "$OUT"/card_before/* > "$OUT/card_before.sha256"
```
The card also writes `export_1d_red_lineage.csv.gz`, every column of the canonical 1d rows of each name whose latest 1d `lineage_missing` or `canonical_recompute` verdict is red (CTVA and SCCO on 2026-11-11). Gate: the card's totals per timeframe match the 2026-11-13 inventory to within what the nightlies added since (5m 415.7M, 1d 7.27M, 1m 9.78M, 4h 0). Abort: a timeframe missing or off by more than recent nightlies explain.

B2. Pre-image, mandatory: the red lineage export written by B1 (`card.json` `red_lineage.exported_symbols` covers every name in `red_lineage.verdicts`), and a disposition per red verdict in `$OUT/lineage_dispositions.json` before C3:

```json
{
  "CTVA|1d|lineage_missing": "expected D1 difference: canonical 1d rows with no raw lineage (todo 592 era); the rebuild serves what raw holds, the old rows survive in export_1d_red_lineage.csv.gz",
  "CTVA|1d|canonical_recompute": "expected D1 difference: canonical differs from d2 over raw; the rebuild makes it equal by construction",
  "SCCO|1d|lineage_missing": "expected D1 difference: as CTVA",
  "SCCO|1d|canonical_recompute": "expected D1 difference: as CTVA"
}
```
A new red name found by B1 gets its own written disposition before C3.

B3. Old canonical equals the selection of raw under the old policy:

```bash
$PY -m scripts.ops.bars.ops_selection_gate --compare --timeframes 5m 1m --out "$OUT/compare_before.json"
```
Gate: `real_differences == 0`, `n_months_digest_mismatch == 0`, `session_choices_unrecorded == 0`, `mixed_vendor_sessions == 0`; exit 0, or 3 with only the A7 flag count. This anchors the expected delta: the before side is exactly what raw and the old policy give.

B4. The expected delta, read-only, from the live selection BEFORE the drop and after A11's load:

```bash
$PY -m scripts.ops.bars.ops_massive_switch_delta --timeframes 1d 5m --gap-list "$GAP" --out "$OUT/delta"
$PSQL -At -c "SELECT count(*) FROM market_data_ohlcv WHERE timeframe = '1m'" > "$OUT/delta/1m_leaves.txt"
```
Per (timeframe, UTC month) it full-joins canonical with Massive's raw slots and writes `switch_delta.csv` (before by vendor, pre-2003, Massive slots, moved, gained, lost by vendor, gap-row Alpaca, after the archive end, `expected_after`), `switch_losses.csv` (every lost slot, one row per name-session, classified gap_list, after_listing_end, zero_volume, no_ticker_span, unexplained) and `switch_summary.json`. Measured on 2026-11-13 before A11 (1d; the 5m run predates the gap rows and is redone here): before 7,266,037, expected after 5,525,817; pre-2003 643,922; moved to Massive 5,429,562; gained 91,707; lost 1,188,005 (gap_list 1,142,419, no_ticker_span 41,803, unexplained 2,341, zero_volume 1,442). Gate (lead ruling 2026-11-15), three checks: (a) `load_hole` is 0: one presence check over the `unexplained` rows, a day file (1d) or minute file (5m) of the archive holds a trade under the row's map ticker that raw lacks; any hit stops step 7 until the load is repaired. (b) Every `no_ticker_span` name is `predecessor_history` (lost sessions before its first map span and before its list_date) or fixed in the map (the 2026-11-15 reopen fixed the eight witness spans). (c) Zero raw rows lost: `ohlcv_raw` counts per timeframe equal or exceed the counts before B4 (it writes only files). Everything else (`vendor_has_no_bar`, `outside_session`, `zero_volume`, map_gap residue, the problem names SSB, BWXT, HWM, UHAL, USAU, RGA, PIPR, EXP) is reported as one counted total per timeframe in the evidence README and disclosed, not classified. The 2026-11-15 rerun passes: `logs/massive_step7/b4_gate_20261115_rerun/` (load_hole 0 on 1d 3,427 and 5m 95,546; no_ticker_span 34 and 53 names, 0 exceptions; raw counts unchanged). Keep `$OUT/delta` unchanged: D1 verifies against it.

B5. Deletion list for review, built from live counts (not the card, whose `derived` flag counts stop at 2016-01-04): `logs/massive_step7/b5_list_20261115/` (`build_list.py` and its README; per-row dispositions in `flags_one_off_rows.csv`). 2026-11-15 headline: 12,572,897 flags, of them 589 before 2003-09-10, 882,470 to 2016-01-04, 10,725,059 from 2016-01-04 to the archive end outside Alpaca gap rows, 964,779 inside gap rows (stay), none from the archive end; 1,733 one-off and print-rule rows with dispositions keep 179, drop_obsolete 664, drop_with_lost_bar 308, recomputed_by_scrub 547, review_before_drop 35. Rebuild the list before C1 so it reads the counts of the day. Nothing in this runbook executes it:

| Item | Count source | Why it is on the list |
|---|---|---|
| `bar_quality_flag` rows before the archive end, per rule | card `derived` | flags key on (symbol, timeframe, timestamp): a flag set on an IBKR- or Alpaca-era bar would quarantine the Massive bar at the same stamp through the tradeable view. Rule-derived flags are recomputed by the scrub; human and one-off rules (`operator_bad_bar`, `legacy_price_sanity_status`, `vendor_disagreement`, `unconfirmed_split`, `pre_split_unrefetched`, `busted_trade_window`) need a per-row disposition (`busted_trade_window` 2010-05-06 is a market event and stays) |
| `market_regimes` | card `derived` | derived from canonical bars; rebuilt by its own stage after the data gate |
| `bar_session_choice`, `bar_content_digest` | card `derived` | nothing dropped: selection rewrites the choices of every session it selects; the digest history is append-only |

Ordering constraint: no flag on a bar from the archive end on, or inside an Alpaca gap row, may be dropped before D1, because the grid stage excludes quarantined 5m bars and a dropped flag would change 15m and 1h by itself.

## Part C: policy, drop, rebuild

C1. Build and review the plans:

```bash
for tf in 5m 1d 1m 4h; do
  $PY -m scripts.ops.bars.ops_massive_policy_plan --switch --timeframe $tf --gap-list "$GAP" --out "$OUT/plan_$tf.json"
done
```
Gate: each plan prints its defaults; 5m and 1d read `1990-01-01 massive, <archive end> alpaca`, 1m and 4h `1990-01-01 massive`; no row names IBKR (the builder refuses otherwise); `retire_default_ids` equals the live defaults; every live symbol row is retired (`replaced` when its name gets an Alpaca gap row, else `superseded_by_default`); the Alpaca gap rows equal the gap list's spans clipped to [2016-01-04, archive end), merged per name. A reviewer reads every defaults block.

C2. Preflight first, then dry run and apply, in one sitting, 5m first:

```bash
$PY -m scripts.ops.bars.ops_canonical_rebuild --preflight --state "$OUT/rebuild_state.json" \
  --card "$OUT/card_before" --dispositions "$OUT/lineage_dispositions.json"
```
Abort (nothing applied yet): any failure; fix it and rerun. If you stop here instead, run K.

K, the abort step: a clean preflight unschedules compression job 1078 so no chunk is compressed mid-fill; every abort path from here on ends with

```bash
$PY -m scripts.ops.bars.ops_canonical_rebuild --abort --state "$OUT/rebuild_state.json"
```
which reschedules it.

```bash
for tf in 5m 1d 1m 4h; do
  $PY -m scripts.ops.bars.ops_source_policy --plan "$OUT/plan_$tf.json"            # dry run, rolled back
  $PY -m scripts.ops.bars.ops_source_policy --plan "$OUT/plan_$tf.json" --apply
done
```
Abort after any apply: R, then K. Gate: each dry run prints counts equal to the plan. The 1d apply refuses if the raw fingerprint moved since the build (rebuild the plan) or the live default ids differ. After the four applies: `SELECT count(*) FROM bar_source_policy_current WHERE 'ibkr' IN (primary_source, coalesce(fallback_source, ''))` returns 0.

C3. Preflight, immediately before the TRUNCATE (hard abort, design amendment of F4):

```bash
$PY -m scripts.ops.bars.ops_canonical_rebuild --preflight --state "$OUT/rebuild_state.json" \
  --card "$OUT/card_before" --dispositions "$OUT/lineage_dispositions.json"
```
It checks the lineage gate, no foreign key on `market_data_ohlcv`, a raw source per canonical timeframe, the epoch-aligned 90-day chunk grid, no split row dated after today, one compression policy job, the quiet units and processes, disk headroom; it records the compression settings and pins the split horizon. Gate: `PREFLIGHT OK`.
Abort: any failure. R and K before anything else. Never improvise a row-level DELETE (the migration 312 incident class).

C4. TRUNCATE:

```bash
$PSQL -c "SET lock_timeout = '30s'; TRUNCATE market_data_ohlcv;"
$PSQL -c "SELECT count(*) FROM market_data_ohlcv;"   # 0
```
Abort: a lock timeout means something still reads or writes canonical; find it, stop it, rerun C3. If step 7 stops here instead: R, then K.

C5. Rebuild 5m, oldest window first, one horizon (1m is not rebuilt: its policy serves nothing, so it leaves):

```bash
$PY -m scripts.ops.bars.ops_canonical_rebuild --rebuild --state "$OUT/rebuild_state.json" --timeframes 5m --from 2003-09-01
```
Each 90-day chunk window: every instrument through `select_and_write` (one commit per symbol), then the chunk compressed if older than the policy's 30 days. One JSON line per window in `rebuild_state.jsonl`. Guards the driver enforces: it refuses to start on a non-empty table with no written window, when `--from` is after the first raw bar, or when the quiet list is not quiet; it stops when a selection replaced, found equal or retracted a stored row. Gate per window: `changed == unchanged == dropped == 0`. Projection rule: after the first three full-size windows, multiply their mean seconds by the windows left; past 12 hours, stop after the current window and decide. Abort: R, then K. Resume: rerun the same command.

C6. 1d, from raw under the new policy (d2-v6 serves Massive as `sip_flat_adj`), the whole universe:

```bash
$PY -m services.bar_derivation --stage daily --apply --report "$OUT/daily_rebuild.tsv"
```
Gate: zero failed symbols; `refused`, `unserved_primary` and `zero_volume` counts are read and explained. Abort: R, then K.

C7. 15m and 1h from the rebuilt 5m:

```bash
$PY -m services.bar_derivation --stage grid --apply
```
Gate: zero failed symbols. Abort: R, then K.

C8. Finish (reschedules and runs the compression policy job, ANALYZE, the storage shape against the preflight record):

```bash
$PY -m scripts.ops.bars.ops_canonical_rebuild --finish --state "$OUT/rebuild_state.json"
```
Gate: `FINISH OK`.

## Part D: checks

D1. The expected delta, exactly:

```bash
$PY -m scripts.ops.bars.ops_canonical_summary_card --card "$OUT/card_after"
$PY -m scripts.ops.bars.ops_massive_switch_delta --gap-list "$GAP" --out "$OUT/delta" \
  --verify "$OUT/card_before" "$OUT/card_after"
$PY -m scripts.ops.bars.ops_selection_gate --compare --timeframes 5m --out "$OUT/compare_after.json"
```
Gate: `--verify` exits 0 (the compare step passes `b3_gate.py`, the B3 reading in which exit 3 is accepted only when the report shows no residue other than `unreviewed_basis_flags`): every (timeframe, month) of 5m and 1d holds exactly B4's `expected_after` rows, 1m and 4h hold none, no row carries vendor ibkr, and every Alpaca group wholly inside a gap row is byte-identical to the before card; the selection gate meets the B3 criteria. A count failure is listed whole in `$OUT/delta/switch_verify.json`; each differing month is read against B4's rows (a Massive slot selection refused, a quarantine flag, a CTVA/SCCO lineage name) before anything else. 15m and 1h have no expected count: they follow 5m and are covered by D7 `canonical_recompute` and `digest_fresh`.
The gate's strength: verify is count-exact per (timeframe, month) plus byte-identity for Alpaca gap groups; Massive-era content correctness is owned by D3/D4/D7. Review-cosmetic defects accepted there, noted and not fixed: crash-window totals double-count, the `_running` pgrep wrapper can miss a process, and `Settings()` vs `get_settings()` is inconsistent across the scripts.
Abort and rollback: any unexplained difference. Raw is untouched, so rollback is R followed by C2's preflight and C3 to C8 again under a fresh state file; between the decision and that rerun, K.

D2. Seam witness at the archive end only (the one seam the policy has; before it Massive's own series runs through every date):

```bash
for tf in 1d 5m; do
  $PY -m scripts.ops.bars.ops_seam_witness --seam "$SEAM" --timeframe $tf --incoming raw:alpaca/sip_rth \
    --out "$OUT/seam_archive_end_$tf.csv"
done
```
After the archive end there is no Massive reference, so the witness reads Alpaca's level against Massive over the sessions before the seam: the series canonical continues with. Gate: zero `unexplained` among names with no split in the window; `reconciled_split` rows (an Alpaca capture-epoch seam) go to the disagreement ledger with the third witness named.

D3. Rescale canary on data:

```bash
# NVDA 2024-06-07 10:1: canonical (now Massive) against Massive divided by the split
$PY -m scripts.ops.bars.ops_seam_witness --seam 2024-06-10 --timeframe 5m --symbols NVDA --out "$OUT/canary_nvda_2024.csv"
# NVDA 2006-04-07 2:1, 2007-09-11 3:2, against IBKR's own adjusted series (still in raw until Part F), an independent arm
$PY -m scripts.ops.bars.ops_seam_witness --seam 2007-09-12 --timeframe 1d --symbols NVDA --incoming raw:ibkr/smart_trades --out "$OUT/canary_nvda_2007.csv"
```
Gate: `canonical_matches_massive` on the first; the second reads IBKR's level against the rescaled Massive over the span (an offset is an IBKR-side adjustment, informational). A `reconciled_split` on the first is a rescale defect: stop (R, K, the rescale fix and a full rerun).

D4. D7. The audit has no sample mode and no arguments: one run is the full-universe sweep (about 77 minutes on 2026-11-15) and writes `integrity_monitor`. Read the named names (NVDA, AAPL, SPY, BRK.B, A, AAL, CENT, RJF, OKE, WST, UHAL, SNEX) from its result rows afterwards, not from a separate run:

```bash
PYTHONPATH=. $PY services/bar_reconciliation_audit.py   # without PYTHONPATH the import of `scripts` fails
```
Gate: `split_horizon_fresh` green on every name; every other red verdict either existed before step 7 or is explained by the switch (a new red `split_continuity` or `canonical_recompute` stops step 7).

D4 disposition of the 198 other new red rows (read-only queries on 2026-11-16; run started 2026-11-16T21:56:56Z, `logs/massive_step7/partd4_new_red_all.tsv`). Every subject in all four classes was green at each earlier evaluation from 2026-11-06 on (the last pre-step-7 run was 2026-11-16 11:49Z), so none is a standing defect that the baseline file missed; each is new with the rebuild. Per class:

- `session_coverage` and `proven_start_1d`, 93 names each, the same 93. All 93 lack a canonical 1d bar for 2026-11-16 (canonical holds 66 bars for that session; Alpaca raw holds 1,516 names for it; `bar-derivation-daily` is next due 2026-11-17 00:20 EST). The metric is answered sessions over sessions against 0.999, so one unanswered session fails any name with under 1,000 sessions of history: 84 of the 93 miss only 2026-11-16 and all 84 have under 1,000 sessions, and the metric equals that ratio recomputed from canonical for all 93 (within 0.002). The 1,368 other names lack the same session and stay green on longer history. Expected to clear when 2026-11-16 is in canonical; confirm at the next audit.
- The other 9 of the 93 (SN, BELFA, NIQ, NESR, PMTS, LZM, QXO, OKLO, SEZL) also hold older canonical gaps (18 to 1,118 sessions before 2026-11-16; coverage was 1.0 or 0.999 before the rebuild and is now 0.59 to 0.98). Of the missing sessions, Alpaca raw holds a zero-volume row (never served) for all of SN (1,118), NESR (415), PMTS (392), LZM (91), QXO (73) and SEZL (18), for 28 of OKLO's 29, for 363 of BELFA's 794 and for 1 of NIQ's 521. IBKR `smart_trades` holds a row for all of NESR, PMTS, LZM, QXO, OKLO and SEZL, for 546 of BELFA, and for none of SN or NIQ; 520 of NIQ's and 248 of BELFA's have no raw row from any vendor. The six IBKR-covered names are consistent with the switch (IBKR no longer selects); NIQ and BELFA's 248 are raw holes. Why SN had coverage 1.0 with no IBKR rows for its sessions is not established.
- `slot_coverage`, 9 names (APMD, FDXF, GENB, HONA, MBGL, MFP, REA, SPCX, SUNB; all inside the 93): worst-year coverage 0.9868 to 0.9945 against 0.995, each 1.0 at the last pre-step-7 evaluation. Alpaca 5m raw holds slots that Massive raw lacks, and every such slot is absent from canonical (since 2025-01-01 and before 2026-11-14: APMD 278, FDXF 824, GENB 2,449, HONA 1,889, MBGL 555, MFP 418, REA 1,421, SPCX 12,842, SUNB 3,485). That is the Massive primary, no fallback, policy working as written; for 7 of the 9 canonical also has days shorter than SPY's. HONA and MBGL have no such days, so their shortfall is not resolved here.
- `alpaca_basis_run`, ITA, MTUM and QUAL (1d): the audit log reports the run 2026-10-07..2026-10-30 at ratio 0.3333 for ITA and 0.2500 for MTUM and QUAL, Alpaca raw on the pre-split scale against IBKR on the new one (ITA 2026-10-30: Alpaca 209.74, IBKR 69.91; both read 71.56 on 2026-11-02, the first scaled session). The recorded split rows are `nightly_overlap` effective 2026-11-03 (recorded 2026-11-06 08:07), superseded 2026-11-10 16:43 by `massive_reference` effective 2026-11-04 (factors 3, 4, 4); no later row exists, so the redate path of 9809e8084 has not been applied. The check explains a run only by a corporate action dated inside it or on the first common session after it (2026-11-02), and neither recorded date is. These three were red once at 2026-11-06 06:14Z (before any split row), green through the 2026-11-16 11:49Z run, and red in the D4 run. What the rebuild changed in the audit inputs to flip them is not established. The reselect of 5m and the daily and grid rerun after the fix do not touch this check (it reads raw vendor closes and the recorded split dates), so a rerun of the audit on today's rows is not expected to clear it; it clears only when a split row for each name is effective on or before 2026-11-02, or an IBKR symbol row covers the run. `alpaca_basis_run` is a required 1d check, so these three names stay unready on the verdict gate until then; the date decision is open.
  Todo 623 retired this check (IBKR removed; `split_continuity` and `unexplained_seam` cover its classes); the row above is the record of why it was red.

D5. Restart the quiet list (A10, reversed): `sudo systemctl enable --now` the timers and `indicagent-compression-auditor.service`, then start `indicagent-service-auditor.service` by hand (it was never enabled; do not enable it), the Alpaca nightly timer last; a rerun after a partial D5 skips units already in their target state; confirm its first run backfills the missed sessions.

D6. Docs (design section 9, the step 7a commit) land after D1 to D4 pass, with B4's accepted-loss lists in the evidence and the data adjacency register.

## Part F: IBKR raw delete; IBKR retired (after Part D passes)

Written, not executed. The order is the owner's: step 7's checks pass, then delete, then retire code, gateway and docs. Raw stays in the database until here as the rollback. IBKR raw held 365.4M rows on 2026-11-13 (5m 224.7M, 15m 94.0M, 1h 25.4M, 1m 9.78M, 1d 11.48M across smart_trades, smart_adjusted and five venue kinds), plus its `ohlcv_revision` rows (1d 4.51M, 5m 78k, 15m, 1h and 4h a few thousand).

F1, F2 (dropped). Owner ruling 2026-11-13: IBKR raw is not worth keeping, so there is no export, restore check or dump retention. The delete below is the only step, and it waits for Part D because the D1 card, the B4 expected counts, the A11 witness and the seam canaries read IBKR raw as evidence.

F3. Delete IBKR raw (no export), by `run_partf.sh`. Predicate (lead 2026-11-14): `vendor = 'ibkr' AND timestamp >= '2003-09-10'`; the 672,245 earlier 1d rows stay, the only history before Massive's first file. `ohlcv_raw` is a compressed hypertable (segmentby symbol, timeframe, vendor) and a row-level DELETE decompresses chunks, so the script goes chunk by chunk over the chunks that hold such rows: decompress if compressed, DELETE inside the chunk's range, recompress, and before each chunk require every replication slot `active` and not `unreserved` or `lost` (`extended`, WAL past `max_wal_size` but still kept, is normal under a big delete and is judged by the gap), the slot gap under 20 GB (it waits up to 30 minutes) and 150 GB free on ubuntu1 and ubuntu2 (`max_slot_wal_keep_size` is 100 GB; a lost slot costs a new base backup). The compression policy job (it must be exactly one, and the script checks the unschedule took) is unscheduled for the run and rescheduled on any exit; a `kill -9` skips that, so run `select alter_job(<job_id>, scheduled => true)` by hand after one. The plan and the done-chunk list sit in `logs/massive_step7/partf/`; a rerun resumes, checking the rows still to delete (plan rows of chunks not in the done list) against the live count. It is a script and not a migration (lead 2026-11-15): one transaction over 365M rows risks the slot limit. Then a bare `VACUUM ohlcv_raw;` (the CLAUDE.md rule from the migration 312 incident) and `DELETE FROM ohlcv_revision WHERE vendor = 'ibkr' AND timestamp >= '2003-09-10'`. The raw last-wins law (528) keeps every vendor answer; this deletion is the owner's one explicit exception, recorded as E22 in `docs/plans/methodology-change-ledger.md`. There is no dump, so there is no manifest. Gate: `ohlcv_raw` rows with `vendor = 'ibkr'` at or after the cutoff are 0 and the rows before it equal the count read at the start (672,245 on 2026-11-15), the same for `ohlcv_revision`; the card recomputed after the delete (`card_after_partf`) compares equal to `card_after` (canonical does not change); `ops_selection_gate --compare` still meets the B3 criteria (exit 0, or exit 3 with no residue other than `unreviewed_basis_flags`: `b3_gate.py` reads the report's B3 zeros and the tool's exit code, never the exit code alone; D1 and F3 both use it).

F4. Removal list. The code, gateway and key removals landed 2026-11-13: on 2026-11-15 none of `src/providers/ibkr.py`, `src/providers/ibkr_adapter.py`, `services/ibkr_provider.py`, the five scripts that called them, the fetcher lane, the units `indicagent-ibkr-history-fetcher.{service,timer}`, `indicagent-ibkr-provider.service` and `indicagent-gateway-auth-probe.{service,timer}`, or the gateway container exists on `main`, CLAUDE.md carries one IBKR line (the vendor-label logic and the `vendor = 'ibkr'` raw rows), and todo 544 is gone. What Part F still deletes is the data: the F3 rows and, after F3, the IBKR rows of the ask ledger `ohlcv_request` (read through `ohlcv_ask_current`; keep the table, Alpaca and Massive asks use it) except every ask, by `ask_id`, that a retained pre-2003-09-10 raw or revision row still cites (all 672,245 retained raw rows cite a request_id, so deleting every IBKR ask would orphan their lineage). The script ends with `VACUUM (ANALYZE)` of `ohlcv_revision`, `bar_quality_flag`, `bar_session_choice` and `ohlcv_request` (todo 616). Two code comments in `services/service_auditor.py` still name the IBKR fetcher; the next code commit that touches the file corrects them. Repo-wide grep for `ibkr` before F3 returns the vendor-label logic only (the dry run of `run_partf.sh` prints it).

## Part G: huge pages for shared_buffers (after step 7; written, not executed)

Scheduled by the lead inside the post-rebuild quiet window with the D5 restart list, never earlier. Today `huge_pages=try` falls back silently (`HugePages_Total` 0), so the 14 GB `shared_buffers` sits in swappable 4 kB pages. Huge pages cannot be swapped and cut page-table overhead.

G0. Precheck: the standby streams cleanly. On ubuntu1 `psql ... -c "select state, sync_state, pg_wal_lsn_diff(sent_lsn, replay_lsn) from pg_stat_replication"` shows `streaming` with a small lag, and ubuntu2's WAL archive is current. No fingerprinted run live.

G1. Size. `docker exec timescaledb postgres -C shared_memory_size_in_huge_pages -D /var/lib/postgresql/18/docker` prints the page count (about 7,200 at 14 GB, 2 MB pages); reserve that plus 2%.

G2. Reserve on the host: `echo "vm.nr_hugepages = <N>" | sudo tee -a /etc/sysctl.d/99-indicagent.conf && sudo sysctl -p /etc/sysctl.d/99-indicagent.conf`. Check `grep HugePages_Total /proc/meminfo` equals N (a fragmented host may reserve fewer; reserving right after the restart window starts, before the page cache refills, helps).

G3. Fail loud. Add `"-c", "huge_pages=on"` to the timescaledb `command` in `production/docker-compose.yml` (on makes startup fail instead of silently falling back), commit, then from `production/` run `docker compose up -d --no-deps --no-build timescaledb`, run `ALTER SYSTEM RESET effective_cache_size` (the compose flag now carries it), and run `scripts/ops/db/ops_pg_settings_baseline.py`; no drift entry.

G4. Verify. `HugePages_Free` has dropped by about N minus a few; `show huge_pages` is `on`; `indicagent` accepts connections; the standby reconnects (`pg_stat_replication` streaming); swap `used` has not grown.

Rollback: remove the `huge_pages=on` flag, recreate the container (back to `try`), set `vm.nr_hugepages = 0` in the sysctl file and apply it. Data is untouched; the restart is the only outage.

## Estimates

Measured inputs (2026-11-10 to 13): canonical 5m 415.7M rows, 1d 7.27M, 1m 9.78M; Massive 5m slots in span 370.2M (B4 before A11); card digest 0.75M rows/s; selection gate compare 83k rows/s; grid writer 16.7k rows/s; daily stage over every name 8.5 min with no writes. The expected-delta run took about 10 minutes for 1d and about 2 hours for 5m.

| Step | Wall time | Basis |
|---|---|---|
| A11 witness, map amendment and load of placed spans | 3 to 5 h | witness about 1 h measured; the load at the sweep's 33k rows/s for up to 14M 5m rows |
| B1 card | 15 min | measured rate |
| B3 compare | 1.5 h | measured rate |
| B4 delta | 2 to 2.5 h | measured |
| C3 preflight | 10 to 20 min | full-table counts, unmeasured |
| C5 5m | 4 to 8 h | about 380M rows at 20k to 40k rows/s plus the selection calls; projected after 3 windows |
| C6 daily | 20 to 40 min | estimate |
| C7 grid | 2.5 to 3.5 h | 140M to 180M rows at the measured 16.7k rows/s |
| C8 finish | 30 to 60 min | unmeasured |
| D card, verify, compare, witness, D7 | 2.5 to 3 h | measured compare rate; D7 unmeasured |

Step 7 end to end: about 14 to 20 hours of wall time, 10 to 14 of them with canonical empty or partial. Start it in a morning so the paused nightlies are the only scheduled losses. Disk: TRUNCATE frees about 21 GB; budget 80 GB of headroom for the rebuild and the F1 dump's own files (estimate 30 to 50 GB).

## Risk register

Each row: what can fail silently, how it is caught, and the abort or rollback. Raw is never touched before Part F, so every rollback before it is a policy change plus a rebuild.

| # | Silent failure | Caught by | Abort or rollback |
|---|---|---|---|
| 1 | A missing split leaves a step in canonical Massive history | A3 sweep; D4 `split_continuity`, D3 canary | record the split, reselect the name, re-derive its grid |
| 2 | A split recorded after the rebuild's horizon leaves earlier Massive 5m bars on the old scale | D7 `split_horizon_fresh` | reselect the name |
| 3 | The daily stage and 5m see different split horizons | quiet list stops split writers; D4 | rerun C6 for the name and reselect its 5m |
| 4 | Old-era quarantine flags quarantine the Massive bar at the same stamp | B5 deletion list; D1 count failure on that month | flag disposition per the reviewed list, then rescrub |
| 5 | A plan leaves an IBKR row live (a primary, a fallback, a kept row) | the builder refuses (`ibkr_rows`), unit test; C2's count query | rebuild the plan |
| 6 | Alpaca loses slots only the IBKR fallback filled | B4 counts them (lost_ibkr after the archive end and in gap rows) and names each class; accepted by ruling | none: missing stays missing |
| 7 | The expected delta does not match the rebuild | D1 `--verify` per (timeframe, month), whole lists | read the month against B4; R and rebuild if the cause is the rebuild |
| 8 | A selection or derivation path writes canonical during B4 or D1 | both are read-only sessions; A10 quiet list | rerun B4 after the stray writer is stopped |
| 9 | The gap list read is not the one the plan and the delta used | `$GAP` pinned; its sha256 in every plan's evidence | rebuild the plan and B4 from the right file |
| 10 | A reused ticker or predecessor history placed under today's security | 8c continuity gate (list_date, markers) and correlation; D4 | the mapping retract path (law 528 amendment) by load id, then rebuild the name |
| 11 | d2-v6 misreads the moved `alpaca_era_start` or a no-fallback gap row | A8 unit test | fix the rule before step 7 |
| 12 | The byte-exact gap-row check passes with the Massive code paths broken | D3 canary, A6 unit canaries, D7 `split_horizon_fresh` | stop; fix the rescale path, rerun C5 to D |
| 13 | An order-independent card digest collides | counts compared beside the digest; the selection gate compares 5m rows exactly | none practical |
| 15 | The 5m rebuild runs far longer than estimated | C5 projection rule | resume is safe; consumers stay stopped until D passes |
| 16 | A disk floor is crossed mid-rebuild | the driver's APR floor | stop, free space, resume |
| 17 | A split recorded before it executes divides Massive 1d at once under d2-v6 while 5m waits | C3 refuses while any such row exists | align d2-v6 with `splits_known_at` before any recapture applies future rows |
| 18 | The compression job compresses a chunk the rebuild is still filling | C3 unschedules job 1078; the driver compresses a window only after it is filled | C8 reschedules, and K on every abort path |

## Not built (named)

- A target-table parameter for `select_and_write` and both derivation stages (the new-table-and-swap fallback of C3).
- The reselect trigger on a split write (design section 5); `split_horizon_fresh` is the hold meanwhile. The operator route after a split row is `ops_source_policy --reselect-name SYMBOL --valid-from <first changed session> [--timeframes 5m 4h] --apply` (dry run without `--apply`; refused while a writer is live; the gate exit code is its own). 15m and 1h are derived from 5m and 1d has its own stage: run `services.bar_derivation --stage grid` and `--stage daily` for the name afterwards, or a counted read of those timeframes sees pre-split bars).
- A `--symbols` filter on D7.
- d2-v6's executed-by-horizon filter for Massive 1d (risk 17); the C3 guard holds until it exists.
- The F3 migration (the F4 code, gateway and key removals landed 2026-11-13).
