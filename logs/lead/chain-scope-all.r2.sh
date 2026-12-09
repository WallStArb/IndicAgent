#!/bin/bash
# Unattended chain for the scope-all run (runbook Part C, after e2 lands batch 723 by hand): pin and pilot at scope all,
# the stage through feature_complete, the IC measure over every tf (timers kept held), the battery's selection and the
# intraday records, then the release and the nightly catch-up after it.
# indicagent-61 for lead e2, 2026-12-03. Not armed until e2 reads it; 68 reviews.
# r2 (indicagent-ef, 2026-12-09, for lead 3e; draft, nothing runs from it): D2 the DONE pattern matches the real line, D5 the migration
# gates cover 651's extension and 652-661, D6/D7 every recheck call passes --admitted-columns derived (1d from sweep-n-looks.txt, an
# intraday tf from its record report). Arm only a frozen copy, as the script itself does.
#
# Existing launchers only (owner freeze: no new launcher). It needs wip/launcher-scope-all (68: corpus_pilot.sh
# --scope, the stage and ic_measure judges accepting scope all, todo 722 widened to span steps) on main; step 0 refuses
# without it. State comes from the database and from exit codes (no pgrep); every stop is loud (logged, exit 1); the
# chain never kills a running job: deadlines bound the waits for a gate, not a job.
#
#   0. preconditions: ubuntu1; LANDED is on origin/main and holds the scope-all launchers and batch 723 (the basket-role
#      column screen); the shared checkout is clean and fast-forwarded to origin/main; no file the run executes changed
#      on main after LANDED (tools/pin_drift.py --commit); the rebuild key read at LANDED (a scratch worktree, never
#      hardcoded; EXPECT_KEY required and cross-checked); the 1d run RUN_1D closed by hand (completed, its ic_measure
#      completed, and chain-post-ic's DONE line with the recheck equal printed after it was armed for RUN_1D); no corpus
#      run started (except RUN itself on a resume); the B3 migrations live: 641 (the six basket tags, read back through
#      LANDED's read_macro_basket, because the screen resolves its self-regression rulings through it), 640 (feature.sr
#      keys), 648 (the per-tf time_chunk_rows sane: >0, whole sessions, intraday), 649, and 651 (the held data-gate
#      name-years, applied after A6 and before the pin); 642 and 650 are logged, not required. Order: this chain applies
#      no migration; it refuses to pin unless each is live, so no screen or gate runs on the landed code before 641 and 651
#   Resume: RUN=<the pinned scope-all run> skips steps 1 and 2 (the run must be started, at LANDED, scope all, pilot
#      completed); a step whose corpus_run_step is already completed is skipped, and a record resumes block by block
#   1. the plan, read-only: `services.corpus_rerun --new-run --plan-only --data-gate-scope all` (kept for the record)
#   2. pin and pilot: probe `corpus_pilot.sh --check --scope all` until it passes (waits out the 01:00-05:00Z window,
#      DIMM heat, memory, DB contention), then `corpus_pilot.sh --scope all <key prefix> <LANDED>`. The run id is read
#      from corpus_run (this commit, created after the launch). A refusal before any run row is re-probed (3 attempts);
#      a run whose pin gate did not complete, or a failed pilot, stops (a pilot resume is e2's call)
#   3. the stage: probe `corpus_stage_launch.sh --check`, then `corpus_stage_launch.sh <run> <prefix>`: one launch walks
#      stage_1d, then every span step span-major (s1.1h, s1.15m, s1.5m, s2.1h, ...: corpus_rerun.build_steps; a tf-major
#      order is not expressible in the DAG), through feature_complete. A watchdog kill (143) or a refusal before the job
#      (exit 3, no new "stage exit=" line) re-probes and resumes the same command (STAGE_ATTEMPTS); any other exit stops
#   4. the IC measure, right after feature_complete and inside the same hold (lead e2 2026-12-04: the all-timeframe IC is
#      the owner's named target; it reads no sweep record): the time_chunk_rows check again, then probe (host gate in
#      collect mode + PREFLIGHT_ONLY), then `KEEP_HOLD=1 ic_measure_launch.sh <run> <prefix>`: one services.ic_measure
#      process over every tf of alpha.ic_measure.horizons; a stopped launch resumes unit by unit. Same retry rule
#      (ICM_ATTEMPTS). KEEP_HOLD leaves the timers held on its clean exit: from here the chain owns the release, and every
#      stop names the held timers and the release command (HOLD_NOTE)
#   3b. (after 4, still inside the hold, as the 1d chain records inside its hold) the intraday records, per tf in
#      INTRADAY_TFS (1h, 15m, 5m): first the battery's interim 1d read must exist (ledger 2026-12-04b: that read at
#      1,624 is a diagnostic; the counted answer for every tf is the final select_books read over all 4,898 attempts
#      after 3b, and nothing is chosen from the interim read). 3b waits for chain-battery-698's DONE
#      selection line (lead e2, 2026-12-03): the battery's scope-all slot opens at this run's ic_measure completed and
#      selects while vintage_1 holds only the 1,624 1d attempts, so it prints "slot deferred: scope-all" by design and 3b
#      waits. A stop inside 3b keeps the hold (a re-arm with RUN= resumes the records on the same bars)
#      Per tf (lead e2 ruling 2026-12-03: declare from the registry derivation, no full-universe dry run; compute over
#      rehearsal): the launcher's --check, then a 50-name smoke dry run on the 5m tier (function and an RSS sample only,
#      the 1d pattern; its peak RSS is logged for the floor decision, never a stop); then the declaration: LEDGER_ENTRY
#      on origin/main must hold "<tf> n_looks = N" (waited for up to DECL_WAIT_H; N from
#      logs/lead/ledger-draft-intraday-nlooks.md); then `ic_sweep_launch.sh --tf <tf> record ... --declared-n-looks N`.
#      A declared != batch refusal writes nothing: the chain stops and logs the recorder's exact batch line, from which
#      the lead amends the entry (as 2026-12-03i). A tf whose vintage_1 sweep rows already equal N is skipped
#   3b.0 (lead 45 ruling 2026-12-05) before any intraday record, the determinism recheck of the recorded 1d sweep against the
#      rows this run's stage_1d recomputed at the landed key: A7 (chain-post-ic step 7) verified the record against the
#      pre-batch rows and nothing else compares the recomputed rows with the recorded cells. The A7 invocation (the sweep
#      worktree at the recorder's commit from logs/lead/sweep-n-looks.txt, 3 blocks), under this run's hold. A mismatch
#      stops with the hold kept: the final read is blocked until the lead re-rules the 1d record
#   3c. (lead e2 ruling 2026-12-04, todo 734) per tf, the determinism sample recheck of its record (ledger 2026-11-27a)
#      inside the hold, before 4r: `ic_sweep_recheck.py --tf <tf>` with the recorded code ($SWT at LANDED) on PYTHONPATH,
#      after host_gate at the recorder's memory floor (34 GiB: it builds the tf's whole panel) and the hold continuity
#      gate. Exit 0 goes on; 1 (a mismatch) or 2 (a refusal, e.g. a column unmeasured at every horizon, which e2 rules per
#      column) stops with the hold kept. A tf with a $ST/recheck_<tf>.pass marker (written on exit 0) is skipped on a resume
#   4r. the release, once every tf's records are complete: `services.corpus_rerun --release` from the main checkout,
#      read back (the quiesce record gone); a failed release stops loudly with the command. On a resume after it, the
#      release time is read from $ST/released_at
#   5. after the release (lead ruling 2026-12-03): wait until every blocking timer's service is inactive (the release
#      fires all six Persistent timers at once), then, when the hold outlived the nightly tail
#      (infra.alpaca.nightly_window_days), the catch-up `ops_bar_nightly --vendor alpaca --start <hold start UTC date>
#      --end <today UTC, exclusive> --skip-complete --apply` as one heavy job, outside 04:00-05:30Z (the 04:40Z nightly),
#      then (lead ruling 2026-12-03, from 68's release audit) the derivations and the audit the release burst ran before
#      the catch-up landed: `services.bar_derivation --stage daily --changed-only --apply`, `--stage grid ...`, then
#      `python services/bar_reconciliation_audit.py` (the units' own commands), one at a time, niced, each after a host_gate probe, stop on non-zero.
#      They run in both branches (68's F4: the release race does not depend on the hold's length). Expected after a hold, not a defect: D7's nightly_skipped and dividend_freshness.
# Before arming (runbook Part B, lead e2 2026-12-03): B2 pushed the landing head (f4e712fca unless main moved and it was
# rebased), and the KEEP_HOLD change (ic_measure_launch.sh, ic_sweep_launch.sh) is on main and in this checkout (step 0 checks) and B3 applied the migrations, 641 before any feature_complete screen on the landed code; then e2 sets RUN_1D to
# completed by hand, only after its IC measure and the A7 recheck pass (reason in STATE): nothing in the runner moves a run
# off 'started', and step 0 refuses while any run is started. Step 0 checks each of these; it sets nothing.
#
# Usage: EXPECT_KEY=7cd366e06267 LEDGER_ENTRY=<id declaring the intraday n_looks> LANDED=<the sha B2 pushed> setsid -f bash /home/bg/dev/indicagent/logs/lead/chain-scope-all.sh   (absolute path)
# Env:   LANDED (required: the sha B2 pushed, not a later main)   EXPECT_KEY (always pinned at arm time, lead e2 2026-12-03: 7cd366e06267 since B2 head 303b2a472, so a surprise key move stops the chain)
#        RUN_1D (default below: the 1d run whose IC measure and recheck precede this run)
#        LEDGER_ENTRY (required: the ledger id, e.g. 2026-12-0Xx, whose text declares "1h n_looks = N" and so on)
#        RUN (optional: resume this pinned scope-all run)   INTRADAY_TFS (default "1h 15m 5m")
#        DECL_WAIT_H (default 24: hours a tf's declaration may be awaited after its smoke)
#        BATTERY_WAIT_H (default 48: hours after the IC measure the counted 1d answer may be awaited before the first
#          intraday record; the battery plans 16 to 20 h)
#        PROBE_WAIT_H (default 12: hours one gate may refuse before the chain stops)
#        STAGE_ATTEMPTS (default 4)   ICM_ATTEMPTS (default 3)   SETTLE_WAIT_H (default 3)
cd /home/bg/dev/indicagent || exit 1
# bash reads a script while it runs: the chain freezes a copy of itself and re-executes it, which no later edit reaches
if [ -z "${CHAIN_FROZEN:-}" ]; then
  frozen=logs/lead/chain-scope-all.armed.$(date -u +%Y%m%dT%H%M%SZ).sh
  cp "$0" "$frozen" || { echo "cannot freeze $0 to $frozen" >&2; exit 2; }
  CHAIN_FROZEN=$frozen exec bash "$frozen"
fi
REPO=/home/bg/dev/indicagent
PY=$REPO/.venv/bin/python
OUT=logs/lead/chain-scope-all.out
ST=logs/lead/scope_all
STATUS=logs/family10_run_status.txt   # the guarded launchers' status file
PROBE_WAIT_H=${PROBE_WAIT_H:-12}
STAGE_ATTEMPTS=${STAGE_ATTEMPTS:-4}
ICM_ATTEMPTS=${ICM_ATTEMPTS:-3}
SETTLE_WAIT_H=${SETTLE_WAIT_H:-3}
RUN_1D=${RUN_1D:-0380ad27-d0d0-4119-aec9-3fdcc130d746}   # override with RUN_1D=<id> (lead e2, 2026-12-03: 0380ad27 replaced dd6898ae)
RUN=${RUN:-}   # a resume names the pinned scope-all run; empty: the chain pins a new one
INTRADAY_TFS=${INTRADAY_TFS:-1h 15m 5m}
DECL_WAIT_H=${DECL_WAIT_H:-24}
BATTERY_WAIT_H=${BATTERY_WAIT_H:-48}
LEDGER=docs/plans/methodology-change-ledger.md
mkdir -p "$ST" || exit 2
SQL() { env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -Atc "$1"; }
log() { echo "$(date -u +%FT%TZ) $*" >> "$OUT"; }
HOLD_NOTE=""   # set once the chain owns the hold (after the IC measure kept it), cleared by the chain's release
stop() { log "STOP: $*${HOLD_NOTE:+ | $HOLD_NOTE}"; exit 1; }
trap '[ -z "$HOLD_NOTE" ] || log "STOP: the chain was stopped by a signal | $HOLD_NOTE"; exit 143' TERM INT HUP
[ -n "${LANDED:-}" ] || { echo "LANDED (the landed main sha) is required" >&2; exit 2; }
[ -n "${EXPECT_KEY:-}" ] || { echo "EXPECT_KEY is required (lead e2 2026-12-03: pinned at arm time, 7cd366e06267 since B2 head 303b2a472)" >&2; exit 2; }
[ -n "${LEDGER_ENTRY:-}" ] || { echo "LEDGER_ENTRY (the entry declaring the intraday n_looks) is required" >&2; exit 2; }
log "armed: LANDED $LANDED EXPECT_KEY $EXPECT_KEY LEDGER_ENTRY $LEDGER_ENTRY${RUN:+ resume RUN $RUN} frozen $CHAIN_FROZEN"

# probe_until <name> <outfile> <cmd...>: run the read-only probe every 120 s until it exits 0; stop after PROBE_WAIT_H
probe_until() {
  local name=$1 file=$2 t0; shift 2; t0=$(date +%s)
  until "$@" > "$file" 2>&1; do
    log "$name not launchable yet: $(grep -m1 -E 'REFUSED|ABORT' "$file" | cut -c1-160)"
    [ $(( $(date +%s) - t0 )) -gt $(( PROBE_WAIT_H * 3600 )) ] && stop "$name still refused after ${PROBE_WAIT_H} h ($file)"
    sleep 120
  done
  log "$name probe passed"
}
status_lines() { grep -c "$1" "$STATUS" 2>/dev/null || echo 0; }
step() { SQL "select status from corpus_run_step where run_id='$RUN' and step='$1'"; }
steps_line() { SQL "select string_agg(step || '=' || status, ' ' order by started_at) from corpus_run_step where run_id='$RUN'"; }
# chunk_rows_ok: every intraday time_chunk_rows key > 0 and a whole number of sessions (the runtime guard refuses 0
# intraday too; this stops before a quiesce instead of inside the job)
chunk_rows_ok() {
  local tf per v
  for tf in 1h:7 15m:26 5m:78; do
    per=${tf#*:}; tf=${tf%:*}
    v=$(SQL "select config_value from config_state where config_key='infra.ic_measure.time_chunk_rows.$tf'")
    case "$v" in ""|*[!0-9]*) stop "infra.ic_measure.time_chunk_rows.$tf is '$v', not a positive integer";; esac
    { [ "$v" -gt 0 ] && [ $(( v % per )) -eq 0 ] && [ "$v" -ge $(( 2 * per )) ]; } \
      || stop "infra.ic_measure.time_chunk_rows.$tf = $v is not at least two whole sessions of $per bars"
    log "time_chunk_rows.$tf = $v ($(( v / per )) sessions)"
  done
}

# 0. preconditions
[ "$(hostname)" = ubuntu1 ] || stop "host is $(hostname), not ubuntu1"
git fetch -q origin || stop "git fetch failed"
LANDED=$(git rev-parse --verify "$LANDED^{commit}" 2>/dev/null) || stop "LANDED does not name a commit"   # corpus_run.code_commit is the full sha
git merge-base --is-ancestor "$LANDED" origin/main 2>/dev/null || stop "LANDED $LANDED is not on origin/main"
git show "$LANDED:scripts/ops/corpus_pilot.sh" | grep -q -- '--scope 1d|all' \
  || stop "corpus_pilot.sh at $LANDED takes no --scope: wip/launcher-scope-all is not landed"
git show "$LANDED:services/corpus_rerun.py" | grep -q 'hold_since_pin_gate' \
  || stop "services/corpus_rerun.py at $LANDED has no hold_since_pin_gate (todo 722 widened): a span step past 30 h would refuse"
git show "$LANDED:scripts/ops/ops_feature_column_screen.py" | grep -q 'read_macro_basket' \
  || stop "ops_feature_column_screen.py at $LANDED does not resolve basket roles: batch 723 is not landed at LANDED"
git show origin/main:scripts/research/determinism/ic_sweep_recheck.py | grep -q -- '"--tf"' \
  || stop "ic_sweep_recheck.py on origin/main has no --tf (todo 734 not landed): step 3c cannot recheck the intraday records"
[ -z "$(git status --porcelain --untracked-files=no)" ] || stop "the shared checkout has tracked edits"
git pull -q --ff-only origin main || stop "the shared checkout does not fast-forward to origin/main"
# the launchers run from this checkout (REPO), not the pin: the KEEP_HOLD switch and the recorder judged on the hold must be here
grep -q 'KEEP_HOLD' scripts/ops/ic_measure_launch.sh \
  || stop "scripts/ops/ic_measure_launch.sh on main has no KEEP_HOLD: the IC measure would release the hold before the records"
! grep -q "the recorder's window is closed" scripts/ops/ic_sweep_launch.sh \
  || stop "scripts/ops/ic_sweep_launch.sh on main still refuses a record after the IC measure: the records after a held measure would refuse"
# the run executes LANDED's files; a fix to one of them that landed after LANDED would never reach it (re-arm at the new head)
"$PY" tools/pin_drift.py --commit "$LANDED" --ref origin/main > "$ST/pin_drift.out" 2>&1 \
  || stop "tools/pin_drift.py --commit $LANDED exited non-zero: a file the run executes changed on main after LANDED ($ST/pin_drift.out)"
SCR=$(mktemp -d /tmp/claude-1000/chain-scope-all-key.XXXXXX) || stop "mktemp"
git worktree add -q --detach "$SCR/wt" "$LANDED" || stop "cannot add a scratch worktree at $LANDED"
KEY=$(cd "$SCR/wt" && "$PY" -c "import sys; sys.path.insert(0,'.'); from services.backfill_feature_factory import rebuild_code_key; print(rebuild_code_key())")
krc=$?
# 641 read back through LANDED's own reader (the screen's path): one active member per role
BASKET=$(cd "$SCR/wt" && "$PY" -c "
import sys; sys.path.insert(0, '.')
from datetime import UTC, datetime
import psycopg
from src.config.settings import get_settings
from src.intelligence.features.macro_basket import read_macro_basket
with psycopg.connect(get_settings().database_url) as conn:
    print(' '.join(f'{k}={v}' for k, v in read_macro_basket(conn, datetime.now(UTC), 0)._asdict().items()))" 2>"$ST/basket.err")
brc=$?
git worktree remove --force "$SCR/wt"; rmdir "$SCR" 2>/dev/null
[ "$krc" -eq 0 ] && [ -n "$KEY" ] || stop "cannot compute rebuild_code_key at $LANDED"
[ "$brc" -eq 0 ] && [ -n "$BASKET" ] || stop "read_macro_basket at $LANDED failed: migration 641 not applied? ($(tail -1 "$ST/basket.err" | cut -c1-200))"
log "macro basket (641) at ${LANDED:0:12}: $BASKET"
PREFIX=${KEY:0:12}
case "$KEY" in "${EXPECT_KEY:-}"*) ;; *) stop "rebuild_code_key at $LANDED is $PREFIX, EXPECT_KEY is $EXPECT_KEY";; esac
log "rebuild_code_key at ${LANDED:0:12}: $PREFIX${EXPECT_KEY:+ (matches EXPECT_KEY)}"
# the 1d run: closed by hand after its IC measure, and chain-post-ic's recheck passed for it (its DONE line after its armed line)
r1=$(SQL "select r.status || '|' || coalesce(s.status, 'none') from corpus_run r left join corpus_run_step s on s.run_id = r.run_id and s.step = 'ic_measure' where r.run_id = '$RUN_1D'")
[ "$r1" = "completed|completed" ] || stop "1d run $RUN_1D is '$r1' (run|ic_measure), not completed|completed: e2 closes it by hand after its IC measure and recheck"
awk -v run="$RUN_1D" '/ armed: run /{ok = index($0, "armed: run " run) > 0} /DONE[^:]*:.*recheck equal/{if (ok) found = 1} END {exit !found}' logs/lead/chain-post-ic.out 2>/dev/null \
  || stop "logs/lead/chain-post-ic.out has no 'DONE...: ... recheck equal' line for run $RUN_1D"
log "1d run $RUN_1D completed, its ic_measure completed, recheck equal"
live=$(SQL "select string_agg(run_id::text, ' ') from corpus_run where status = 'started' and run_id::text <> '${RUN:-none}'")
[ -z "$live" ] || stop "corpus run(s) still started: $live (finish or abandon them first)"
[ "$(SQL "select count(*) from config_state where config_key in ('feature.sr.default_lookback', 'feature.sr.strength_cap')")" = 2 ] || stop "migration 640 is not applied"
chunk_rows_ok
[ -n "$(SQL "select 1 from config_state where config_key='alpha.ic_sweep.min_bar_fraction'")" ] || stop "migration 649 is not applied"
# 651 and its extension (the 196 identity-gap and the isolated-session name-years): at least one history row written by a 651 migration and the list
# holds the 23 older entries plus the 196 (the extension only adds), so a second row or another changed_by cannot false-stop it
[ "$(SQL "select count(*) from config_history where config_key='infra.corpus_rerun.data_gate.held_name_years' and changed_by like 'migration_651%'")" -ge 1 ] \
  && [ "$(SQL "select jsonb_array_length(config_value::jsonb) from config_state where config_key='infra.corpus_rerun.data_gate.held_name_years'")" -ge 219 ] \
  || stop "migration 651 (the held data-gate name-years, after A6) is not applied or holds fewer than 219 entries: the scope-all data gate would refuse"
# the rest of the window's migrations: APR seeds read back by their config_history author, structures by name
for m in 654 655 658 659 661; do
  [ "$(SQL "select count(*) from config_history where changed_by like 'migration_$m%'")" -ge 1 ] || stop "migration $m is not applied (no config_history row by migration_$m)"
done
[ -n "$(SQL "select 1 from information_schema.columns where table_name='feature_vectors' and column_name='flight_quality_trailing'")" ] || stop "migration 656 is not applied (feature_vectors has no flight_quality_trailing)"
[ -n "$(SQL "select to_regclass('ohlcv_load_file')")" ] || stop "migration 652 is not applied (no ohlcv_load_file)"
[ "$(SQL "select count(*) from concept_evaluation where evidence_kind = 'feature_ic' and evaluated_at < '2026-12-01'")" = 0 ] \
  || stop "migration 653 is not applied (pre-rebuild feature_ic evaluations remain in concept_evaluation)"
log "migrations: 641, 640, 648, 649, 651 live; 642 system_events $(SQL "select coalesce(to_regclass('system_events')::text, 'dropped')"); 650 pre605 copies $(SQL "select coalesce(to_regclass('universe_membership_pre605')::text, 'dropped')")"

if [ -z "$RUN" ]; then
# 1. the plan (read-only; the runbook expects no adoptable units and the data gate term at scope all)
$PY -m services.corpus_rerun --new-run --plan-only --data-gate-scope all > "$ST/plan.out" 2>&1 \
  || stop "plan-only at scope all exited non-zero ($ST/plan.out)"
log "plan-only at scope all exit 0 ($ST/plan.out)"

# 2. pin and pilot
T_LAUNCH=""
for attempt in 1 2 3; do
  probe_until "pilot" "$ST/pilot-check.out" bash scripts/ops/corpus_pilot.sh --check --scope all
  T_LAUNCH=$(SQL "select now()")
  bash scripts/ops/corpus_pilot.sh --scope all "$PREFIX" "$LANDED" > "$ST/pilot.out" 2>&1
  rc=$?
  RUN=$(SQL "select run_id from corpus_run where code_commit = '$LANDED' and created_at >= '$T_LAUNCH' order by created_at desc limit 1")
  [ "$rc" -eq 0 ] && break
  if [ -z "$RUN" ] && [ "$rc" -eq 3 ] && [ "$attempt" -lt 3 ]; then log "pilot launcher refused before a run existed (exit 3); probing again"; sleep 120; continue; fi
  [ -n "$RUN" ] || stop "pilot launcher exited $rc and created no run ($ST/pilot.out)"
  stop "pilot launcher exited $rc for run $RUN: $(steps_line). A data or pin gate refusal released its own hold; a pilot failure holds the timers (resume: bash scripts/ops/corpus_pilot.sh --resume $RUN)"
done
[ -n "$RUN" ] || stop "pilot exit 0 but no corpus_run row for $LANDED since $T_LAUNCH"
[ "$(step pilot)" = completed ] || stop "pilot launcher exit 0 but run $RUN's pilot step is '$(step pilot)'"
[ "$(SQL "select measured->>'data_gate_scope' from corpus_run where run_id='$RUN'")" = all ] || stop "run $RUN did not record scope all"
echo "$RUN" > "$ST/run_id.txt"
log "run $RUN pinned at ${LANDED:0:12} key $PREFIX, scope all, pilot completed: $(steps_line)"
else
  r=$(SQL "select status || '|' || code_commit || '|' || coalesce(measured->>'data_gate_scope', '') from corpus_run where run_id::text = '$RUN'")
  [ "$r" = "started|$LANDED|all" ] || stop "resume run $RUN is '$r' (status|commit|scope), not started|$LANDED|all"
  [ "$(step pilot)" = completed ] || stop "resume run $RUN's pilot step is '$(step pilot)', not completed"
  echo "$RUN" > "$ST/run_id.txt"
  log "resume run $RUN at ${LANDED:0:12}: $(steps_line)"
fi

# 3. the stage through feature_complete (days; span-major)
[ "$(step feature_complete)" = completed ] && { log "feature_complete already completed: stage skipped"; STAGE_ATTEMPTS=0; }
for attempt in $(seq 1 "$STAGE_ATTEMPTS"); do
  rs=$(SQL "select status from corpus_run where run_id='$RUN'")
  [ "$rs" = started ] || stop "run $RUN status is '$rs', not started"
  probe_until "stage" "$ST/stage-check.out" bash scripts/ops/corpus_stage_launch.sh --check "$RUN" "$PREFIX"
  ran0=$(status_lines "stage exit=.* run=$RUN")
  bash scripts/ops/corpus_stage_launch.sh "$RUN" "$PREFIX" > "$ST/stage.out" 2>&1
  rc=$?
  ran1=$(status_lines "stage exit=.* run=$RUN")
  log "stage attempt $attempt exit $rc: $(steps_line)"
  [ "$rc" -eq 0 ] && break
  if [ "$attempt" -lt "$STAGE_ATTEMPTS" ]; then
    [ "$rc" -eq 143 ] && { log "stage stopped by the watchdog (143); re-probing, then resuming the same command"; sleep 600; continue; }
    [ "$rc" -eq 3 ] && [ "$ran1" = "$ran0" ] && { log "stage launcher refused before the job (exit 3); probing again"; sleep 120; continue; }
  fi
  failed=$(SQL "select step || ': ' || left(coalesce(summary->>'error', summary::text), 600) from corpus_run_step where run_id='$RUN' and status = 'failed' order by finished_at desc nulls last limit 1")
  stop "stage exited $rc on attempt $attempt ($ST/stage.out); failed step ${failed:-none recorded}; timers held; resume: setsid -f bash $REPO/scripts/ops/corpus_stage_launch.sh $RUN $PREFIX"
done
[ "$(step feature_complete)" = completed ] || stop "stage exit 0 but feature_complete is '$(step feature_complete)'"
log "feature_complete for $RUN"

# 4. the IC measure over every tf, inside the hold: KEEP_HOLD=1 leaves the timers held on its clean exit (lead e2 2026-12-04)
chunk_rows_ok
icm_probe() {
  ( COLLECT_REFUSALS=1
    . scripts/ops/guarded_run_common.sh
    MEM_FLOOR_KB=$(apr_floor_kb infra.run_guarded.mem_floor_gib.ic_measure) || { echo "REFUSED: cannot read the ic_measure floor"; exit 1; }
    host_gate
    refusals_report ) || return 1
  PREFLIGHT_ONLY=1 bash scripts/ops/ic_measure_launch.sh "$RUN" "$PREFIX"
}
QREC=logs/corpus_rerun_quiesce.json   # the quiesce record: present while the timers are held, removed by --release
RELEASE_CMD="cd $REPO && $PY -m services.corpus_rerun --release"
if [ "$(step ic_measure)" = completed ]; then
  log "ic_measure already completed: step 4 skipped"; ICM_ATTEMPTS=0
fi
for attempt in $(seq 1 "$ICM_ATTEMPTS"); do
  probe_until "ic_measure" "$ST/icm-probe.out" icm_probe
  ran0=$(status_lines "ic_measure exit=.* run=$RUN")
  KEEP_HOLD=1 bash scripts/ops/ic_measure_launch.sh "$RUN" "$PREFIX" > "$ST/icm.out" 2>&1
  rc=$?; ICM_RAN=1
  ran1=$(status_lines "ic_measure exit=.* run=$RUN")
  log "ic_measure attempt $attempt exit $rc: ic_measure step '$(step ic_measure)'"
  [ "$rc" -eq 0 ] && break
  if [ "$attempt" -lt "$ICM_ATTEMPTS" ]; then
    [ "$rc" -eq 143 ] && { log "ic_measure stopped by the watchdog (143); re-probing, then resuming (completed units are skipped)"; sleep 600; continue; }
    [ "$rc" -eq 3 ] && [ "$ran1" = "$ran0" ] && { log "ic_measure launcher refused before the job (exit 3); probing again"; sleep 120; continue; }
  fi
  stop "ic_measure exited $rc on attempt $attempt ($ST/icm.out); timers held; resume: KEEP_HOLD=1 bash $REPO/scripts/ops/ic_measure_launch.sh $RUN $PREFIX (KEEP_HOLD, or the records lose their hold)"
done
[ "$(step ic_measure)" = completed ] || stop "ic_measure launcher exit 0 but the step is '$(step ic_measure)'"
RELEASED=""
[ -e "$QREC" ] || [ -z "${ICM_RAN:-}" ] \
  || stop "the IC measure ran with KEEP_HOLD=1 and exited 0 but the quiesce record $QREC is gone: the timers were released before the battery and the records ($ST/icm.out)"
if [ -e "$QREC" ]; then
  HOLD_NOTE="timers HELD by chain-scope-all since the IC measure (KEEP_HOLD) for the battery and the intraday records of run $RUN: re-arm with RUN=$RUN to resume, or release only when abandoning them: $RELEASE_CMD"
  log "ic_measure completed for $RUN, timers kept held for the battery and the intraday records"
else
  RELEASED=1   # a resume after the chain's own release; 3b then only confirms every tf is recorded
  log "ic_measure completed for $RUN and the timers are already released (a resume after the release)"
fi

# 3b. the intraday records, each declared on origin/main before it runs (ledger rule E21 6; 2026-12-03i's lesson)
SWT=$(dirname "$REPO")/indicagent-wt-sweep-all
if [ ! -d "$SWT" ]; then git worktree add -q --detach "$SWT" "$LANDED" || stop "cannot add the sweep worktree $SWT"; fi
[ "$(git -C "$SWT" rev-parse HEAD)" = "$LANDED" ] || stop "sweep worktree $SWT is not at LANDED $LANDED"
[ -z "$(git -C "$SWT" status --porcelain --untracked-files=no)" ] || stop "sweep worktree $SWT has tracked changes"
# the counted 1d answer is read before any intraday record (lead e2, 2026-12-03): intraday attempts join vintage_1
BAT=logs/lead/chain-battery-698.out; TB=$(date +%s)
# only the lines after the battery chain's last " armed: " line count: a re-arm appends to the same file
bat_now() { awk '/ armed: /{b=""} {b=b $0 "\n"} END{printf "%s", b}' "$BAT" 2>/dev/null; }
if [ -n "$RELEASED" ]; then
  log "timers already released: no record can run, so the battery wait is skipped; each tf must already be recorded"
else
until bat_now | grep -q "DONE: selection"; do
  f=$(bat_now | grep -m1 "STOP:"); [ -z "$f" ] || stop "the 698 battery chain stopped ($f): no counted 1d answer, so no intraday record"
  [ $(( $(date +%s) - TB )) -gt $(( BATTERY_WAIT_H * 3600 )) ] && stop "no counted 1d answer after ${BATTERY_WAIT_H} h ($BAT)"
  sleep 600
done
log "counted 1d answer present: $(bat_now | grep -m1 'DONE: selection' | cut -c1-160)"
fi

# 3b.0 (lead 45 ruling 2026-12-05): the determinism recheck of the recorded 1d sweep against the rows this run's stage_1d
#     recomputed at the landed key. A7 (chain-post-ic step 7) verified the record against the pre-batch rows; nothing else
#     compares the recomputed rows with the recorded cells, and the final read cites a 1d verdict, so it must describe the
#     rows the scope-all run stores. The A7 invocation: the sweep worktree at the recorder's commit, on PYTHONPATH; the
#     script itself runs from this checkout (its default tf is 1d). Exit 0 equal, 1 a mismatch (the final read is blocked
#     until the lead re-rules the 1d record), 2 a refusal before compute, anything else an error. A stop keeps the hold.
#     RECHECK, RFLOOR_KB and recheck_probe are shared with 3c.
RECHECK=$REPO/scripts/research/determinism/ic_sweep_recheck.py
[ -f "$RECHECK" ] || stop "recheck: $RECHECK is not on this checkout (todo 734 not landed)"
RFLOOR_KB=$( . scripts/ops/guarded_run_common.sh; apr_floor_kb infra.run_guarded.mem_floor_gib.ic_sweep_recorder ) \
  || stop "recheck: cannot read infra.run_guarded.mem_floor_gib.ic_sweep_recorder as a floor"
recheck_probe() { ( COLLECT_REFUSALS=1; . scripts/ops/guarded_run_common.sh; MEM_FLOOR_KB=$RFLOOR_KB; host_gate; hold_continuity_gate "$RUN"; refusals_report ); }
if [ -s "$ST/recheck_1d.pass" ]; then
  log "1d recheck already PASS: skipped ($(cut -c1-160 "$ST/recheck_1d.pass"))"
else
  [ -z "$RELEASED" ] || stop "1d recheck not done and the timers were released: the bars may have moved since the record; the lead rules"
  SW1D=$(dirname "$REPO")/indicagent-wt-sweep
  C1D=$(sed -n 's/^sweep_commit=//p' logs/lead/sweep-n-looks.txt)
  [ -n "$C1D" ] || stop "1d recheck: no sweep_commit in logs/lead/sweep-n-looks.txt"
  if [ ! -d "$SW1D" ]; then git worktree add -q --detach "$SW1D" "$C1D" || stop "1d recheck: cannot add the sweep worktree $SW1D at $C1D"; fi
  [ "$(git -C "$SW1D" rev-parse HEAD)" = "$C1D" ] || stop "1d recheck: $SW1D is not at the recorder's commit $C1D"
  [ -z "$(git -C "$SW1D" status --porcelain --untracked-files=no)" ] || stop "1d recheck: $SW1D has tracked changes"
  ADM1D=$(sed -n 's/^admitted_columns=\([0-9]*\) .*/\1/p' logs/lead/sweep-n-looks.txt)
  case "$ADM1D" in ""|*[!0-9]*) stop "1d recheck: no admitted_columns in logs/lead/sweep-n-looks.txt";; esac
  probe_until "1d recheck" "$ST/recheck_1d-gate.out" recheck_probe
  PYTHONPATH="$SW1D" PGOPTIONS='-c idle_session_timeout=0' nice -n 10 "$PY" "$RECHECK" --worktree "$SW1D" \
    --code-commit "$C1D" --blocks 3 --admitted-columns "$ADM1D" --out "$REPO/$ST/recheck_1d.json" > "$ST/recheck_1d.out" 2>&1
  rc=$?
  case $rc in
    0) tail -1 "$ST/recheck_1d.out" > "$ST/recheck_1d.pass"; log "1d recheck PASS: $(cut -c1-200 "$ST/recheck_1d.pass")";;
    1) stop "1d recheck MISMATCH, the final read is blocked: the recomputed stage_1d rows do not reproduce the recorded 1d cells. $(tail -1 "$ST/recheck_1d.out" | cut -c1-200) ($ST/recheck_1d.json). The lead re-rules the 1d record before it is read with the intraday attempts";;
    2) stop "1d recheck REFUSED before compute: $(grep -m1 REFUSED "$ST/recheck_1d.out" | cut -c1-200) ($ST/recheck_1d.out)";;
    *) stop "1d recheck exited $rc ($ST/recheck_1d.out)";;
  esac
fi
FLOOR_GIB=$(SQL "select config_value from config_state where config_key='infra.run_guarded.mem_floor_gib.ic_sweep_recorder'")
# the smoke's 50 names: the prep-recorder-200 spread (rank floor((i+0.5)*N/200), i mod 4 = 3) over the 5m tier names
mapfile -t N50 < <(SQL "with s as (select symbol, row_number() over (order by symbol collate \"C\") - 1 as r, count(*) over () as n from (select distinct symbol from universe_membership where tier_5m) d),
     pick as (select i, floor((i + 0.5) * (select max(n) from s) / 200)::int as r from generate_series(0,199) i)
     select s.symbol from pick p join s on s.r = p.r where p.i % 4 = 3 order by s.symbol collate \"C\"")
[ "${#N50[@]}" -eq 50 ] || stop "the intraday 50-name set has ${#N50[@]} names"
declared_for() {   # <tf>: the N of "<tf> n_looks = N" in LEDGER_ENTRY on origin/main, empty when absent
  git fetch -q origin || return 1
  git show origin/main:"$LEDGER" 2>/dev/null \
    | awk -v id="## $LEDGER_ENTRY:" 'index($0, id) == 1 {on=1; print; next} on && /^## /{exit} on{print}' \
    | grep -oE "(^|[^0-9a-z])$1 n_looks = [0-9,]+" | head -1 | grep -oE '[0-9,]+$' | tr -d ,
}
for TF in $INTRADAY_TFS; do
  N=$(declared_for "$TF")
  done_rows=$(SQL "select count(*) from research_run where vintage = 'vintage_1' and kind = 'evidence' and spec_path like 'research/sweeps/${TF}_h%'")
  if [ -n "$N" ] && [ "$done_rows" = "$N" ]; then log "$TF: $done_rows of $N declared attempts already recorded: skipped"; continue; fi
  [ -z "$RELEASED" ] || stop "$TF: $done_rows of ${N:-undeclared} attempts recorded, but the timers were released before the records completed: the bars may have moved; the lead rules (no record on a broken hold)"
  H=$(SQL "select (config_value::jsonb -> '$TF')::text from config_state where config_key = 'alpha.ic_measure.horizons'")
  [ -n "$H" ] && [ "$H" != null ] || stop "$TF: no alpha.ic_measure.horizons entry"
  probe_until "$TF smoke" "$ST/smoke_${TF}-check.out" bash scripts/ops/ic_sweep_launch.sh --check --tf "$TF" dry-run "$SWT" "$RUN" --symbols "${N50[@]}"
  REP=$REPO/$ST/smoke_${TF}.json; rm -f "$REP"; T_DRY=$(date -u +%FT%TZ)
  PGOPTIONS='-c idle_session_timeout=0' bash scripts/ops/ic_sweep_launch.sh --tf "$TF" dry-run "$SWT" "$RUN" \
    --symbols "${N50[@]}" --report "$REP" > "$ST/smoke_${TF}.out" 2>&1
  rc=$?
  [ "$rc" -eq 0 ] || stop "$TF 50-name smoke exited $rc ($ST/smoke_${TF}.out)"
  batch50=$("$PY" - "$REP" "$H" 2>&1 <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
if d.get("horizons") != json.loads(sys.argv[2]):
    raise SystemExit(f"report horizons {d.get('horizons')} != APR {sys.argv[2]}")
if not d.get("batch_attempts"):
    raise SystemExit(f"batch_attempts {d.get('batch_attempts')}: the smoke measured nothing")
print(d["batch_attempts"])
PY
) || stop "$TF smoke report is unusable: $batch50"
  peak=$("$PY" tools/ic_build_share.py --since "$T_DRY" 2>/dev/null | "$PY" -c "
import json, sys
p = [json.loads(l).get('peak_rss_mb') or 0 for l in sys.stdin if l.startswith('{') and json.loads(l).get('tf') == sys.argv[1]]
print(max(p) if p else 'unread')" "$TF")
  log "$TF smoke: 50-name batch $batch50 (a lower bound), horizons $H, peak RSS ${peak} MB at 50 names (floor ${FLOOR_GIB:-unread} GiB; logged for the floor decision, not a gate)"
  TD=$(date +%s)
  until N=$(declared_for "$TF") && [ -n "$N" ]; do
    [ $(( $(date +%s) - TD )) -gt $(( DECL_WAIT_H * 3600 )) ] && stop "$TF: no '$TF n_looks = N' in ledger $LEDGER_ENTRY on origin/main after ${DECL_WAIT_H} h"
    sleep 600
  done
  [ "$batch50" -le "$N" ] || stop "$TF: the 50-name smoke measured $batch50 attempts, above the declared $N: the declaration is short; nothing recorded"
  log "$TF: ledger $LEDGER_ENTRY declares n_looks = $N on origin/main $(git rev-parse --short=12 origin/main) (smoke batch $batch50)"
  probe_until "$TF record" "$ST/record_${TF}-check.out" bash scripts/ops/ic_sweep_launch.sh --check --tf "$TF" record "$SWT" "$RUN"
  RLOG=logs/ic_sweep_recorder.log; L0=$(wc -l < "$RLOG" 2>/dev/null || echo 0)   # the recorder logs its refusal here, not to stdout
  PGOPTIONS='-c idle_session_timeout=0' bash scripts/ops/ic_sweep_launch.sh --tf "$TF" record "$SWT" "$RUN" \
    --declared-n-looks "$N" --report "$REPO/$ST/record_${TF}.json" > "$ST/record_${TF}.out" 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then
    refusal=$( { tail -n +"$((L0 + 1))" "$RLOG" 2>/dev/null; cat "$ST/record_${TF}.out"; } \
      | grep -oE "declared n_looks [0-9]+ != the batch of [0-9]+ attempts[^\"]*" | tail -1)
    [ -z "$refusal" ] || stop "$TF record refused before any write: $refusal. The lead amends ledger $LEDGER_ENTRY from this batch (as 2026-12-03i), then re-arm with RUN=$RUN"
    stop "$TF record exited $rc ($ST/record_${TF}.out): rerun resumes block by block"
  fi
  done_rows=$(SQL "select count(*) from research_run where vintage = 'vintage_1' and kind = 'evidence' and spec_path like 'research/sweeps/${TF}_h%'")
  [ "$done_rows" = "$N" ] || stop "$TF record exit 0 but vintage_1 holds $done_rows ${TF} sweep attempts, not $N"
  log "$TF record complete: $N attempts"
done

# 3c. the determinism recheck of each intraday record (ledger 2026-11-27a, todo 734; lead e2 ruling 2026-12-04), inside the
#     hold, before 4r. The recorded code is $SWT at $LANDED (research_run.code_commit), on PYTHONPATH; the script runs from
#     this checkout. Exit 0 equal, 1 a mismatch, 2 a refusal before compute, anything else an error.
grep -q -- '"--tf"' "$RECHECK" || stop "recheck: $RECHECK has no --tf (todo 734 not on this checkout)"
for TF in $INTRADAY_TFS; do
  if [ -s "$ST/recheck_${TF}.pass" ]; then log "$TF recheck already PASS: skipped ($(cut -c1-160 "$ST/recheck_${TF}.pass"))"; continue; fi
  [ -z "$RELEASED" ] || stop "$TF recheck not done and the timers were released: the bars may have moved since the record; the lead rules"
  ADM=$("$PY" - "$REPO/$ST/record_${TF}.json" <<'PY' 2>&1
import json, sys
d = json.load(open(sys.argv[1]))
h = len(d["horizons"])
total = d["batch_attempts"] + 2 * sum(len(v) for v in d["unmeasured"].values())
if total % (2 * h):
    raise SystemExit(f"admitted count is not whole: batch {d['batch_attempts']} + unmeasured over {h} horizons")
print(total // (2 * h))
PY
  ) || stop "$TF recheck: cannot derive the admitted-column count from $ST/record_${TF}.json ($ADM)"
  log "$TF recheck: recorded admitted columns $ADM (derived from the record report)"
  probe_until "$TF recheck" "$ST/recheck_${TF}-gate.out" recheck_probe
  PYTHONPATH="$SWT" PGOPTIONS='-c idle_session_timeout=0' nice -n 10 "$PY" "$RECHECK" --tf "$TF" --worktree "$SWT" \
    --code-commit "$LANDED" --blocks 3 --admitted-columns "$ADM" --out "$REPO/$ST/recheck_${TF}.json" > "$ST/recheck_${TF}.out" 2>&1
  rc=$?
  case $rc in
    0) tail -1 "$ST/recheck_${TF}.out" > "$ST/recheck_${TF}.pass"; log "$TF recheck PASS: $(cut -c1-200 "$ST/recheck_${TF}.pass")";;
    1) stop "$TF recheck MISMATCH, the final read is blocked: $(tail -1 "$ST/recheck_${TF}.out" | cut -c1-200) ($ST/recheck_${TF}.json)";;
    2) stop "$TF recheck REFUSED before compute (e2 rules; an unmeasured column is ruled per column): $(grep -m1 REFUSED "$ST/recheck_${TF}.out" | cut -c1-200)";;
    *) stop "$TF recheck exited $rc ($ST/recheck_${TF}.out)";;
  esac
done

# 4r. the release, now that every tf's records are complete (the chain owns it since step 4's KEEP_HOLD)
if [ -z "$RELEASED" ]; then
  [ -e "$QREC" ] || stop "the quiesce record $QREC vanished before the chain's release: something else released the timers during the records; read the status file and the journal"
  log "releasing the timers: every intraday record is complete"
  ( cd "$REPO" && $PY -m services.corpus_rerun --release >> "$STATUS" 2>&1 ) \
    || stop "the release after the records failed: the timers are still off; release now: $RELEASE_CMD (status file $STATUS)"
  [ ! -e "$QREC" ] || stop "--release exited 0 but the quiesce record $QREC is still present: the release did not complete; $RELEASE_CMD"
  T_REL=$(date +%s); echo "$T_REL" > "$ST/released_at"; HOLD_NOTE=""
  log "timers released for $RUN after the IC measure and the records"
else
  T_REL=$(cat "$ST/released_at" 2>/dev/null)
  case "$T_REL" in ""|*[!0-9]*) stop "the timers are released but $ST/released_at holds '$T_REL': the release time step 5 needs is unknown";; esac
  log "release already done at $(date -u -d "@$T_REL" +%FT%TZ): step 4r skipped"
fi


# 5. after the release: let the six Persistent firings finish, then the nightly catch-up when the hold outlived the tail
mapfile -t TIMERS < <(SQL "select jsonb_array_elements_text(config_value::jsonb) from config_state where config_key='infra.corpus_rerun.blocking_timers'")
mapfile -t SERVICES < <(for t in "${TIMERS[@]}"; do systemctl show -p Unit --value "$t"; done | grep .)
[ "${#TIMERS[@]}" -gt 0 ] && [ "${#SERVICES[@]}" -eq "${#TIMERS[@]}" ] \
  || stop "the ${#TIMERS[@]} blocking timers in APR map to ${#SERVICES[@]} services"
T3=$(date +%s); CAUGHT_UP=""
# host_probe: the guarded launchers' host gate in collect mode (heavy job, DIMM heat, DB contention, the 01:00-05:00Z window,
# timers, memory); read-only. The floor is 12 GiB as in chain-post-ic.sh: the common default (40 GiB, sized for 16-worker
# batteries) is above this host's usual MemAvailable (about 39 GiB) and would never pass for these single-process jobs
host_probe() { ( COLLECT_REFUSALS=1; . scripts/ops/guarded_run_common.sh; MEM_FLOOR_KB=$((12 * 1024 * 1024)); host_gate; refusals_report ); }
busy() { local s; for s in "${SERVICES[@]}"; do case "$(systemctl is-active "$s")" in active|activating|reloading) echo "$s";; esac; done; }
sleep 60   # the release starts the timers; their catch-up firings start just after
while b=$(busy) && [ -n "$b" ]; do
  [ $(( $(date +%s) - T3 )) -gt $(( SETTLE_WAIT_H * 3600 )) ] && stop "services still running ${SETTLE_WAIT_H} h after the release: $(echo $b); the catch-up is not run"
  sleep 120
done
# the release's own Persistent nightly firing waits out RandomizedDelaySec (up to 300 s), so "nothing busy" can come before it
# starts. It fires only if the hold missed a 04:40Z elapse (68's E1): when the pin gate started before the last 04:40Z
# before the release, wait until the nightly service has exited after the release (a few minutes' margin back); otherwise
# nothing fires and the wait is skipped. A failed firing forces the catch-up below (68's E2).
PIN_AT=$(SQL "select floor(extract(epoch from started_at))::bigint from corpus_run_step where run_id='$RUN' and step='pin_gate'")
case "$PIN_AT" in ""|*[!0-9]*) stop "cannot read run $RUN's pin_gate start";; esac
LAST_ELAPSE=$(date -u -d "$(date -u -d "@$T_REL" +%F) 04:40" +%s)
[ "$LAST_ELAPSE" -le "$T_REL" ] || LAST_ELAPSE=$(( LAST_ELAPSE - 86400 ))
NIGHTLY_FAILED=""
if [ "$PIN_AT" -lt "$LAST_ELAPSE" ]; then
  NIGHTLY=$(systemctl show -p Unit --value indicagent-alpaca-nightly.timer)
  [ -n "$NIGHTLY" ] || stop "cannot read the alpaca nightly timer's service"
  until x=$(systemctl show -p ExecMainExitTimestamp --value "$NIGHTLY") && [ -n "$x" ] \
        && [ "$(date -u -d "$x" +%s 2>/dev/null || echo 0)" -ge $(( T_REL - 900 )) ] && [ -z "$(busy)" ]; do
    [ $(( $(date +%s) - T3 )) -gt $(( SETTLE_WAIT_H * 3600 )) ] && stop "the released nightly ($NIGHTLY) has not run and exited ${SETTLE_WAIT_H} h after the release (last exit '${x:-none}')"
    sleep 120
  done
  xs=$(systemctl show -p ExecMainStatus --value "$NIGHTLY")
  [ "$xs" = 0 ] || NIGHTLY_FAILED=1
  log "every blocking timer's service is inactive after the release; the released nightly exited at $x with status ${xs:-unknown}${NIGHTLY_FAILED:+: the catch-up is forced}"
else
  log "every blocking timer's service is inactive after the release; the hold crossed no 04:40Z (pin gate $(date -u -d "@$PIN_AT" +%FT%TZ), last elapse $(date -u -d "@$LAST_ELAPSE" +%FT%TZ)), so the release fired no nightly"
fi
HOLD_FROM=$(SQL "select (started_at at time zone 'UTC')::date from corpus_run_step where run_id='$RUN' and step='pin_gate'")
TAIL=$(SQL "select config_value from config_state where config_key='infra.alpaca.nightly_window_days'")
TODAY=$(date -u +%F)
gap_days=$(( ( $(date -u -d "$TODAY" +%s) - $(date -u -d "$HOLD_FROM" +%s) ) / 86400 ))
if [ -z "$NIGHTLY_FAILED" ] && [ "$gap_days" -lt "$(( ${TAIL:-0} - 1 ))" ]; then
  log "hold from $HOLD_FROM to $TODAY ($gap_days days) is inside the nightly tail of $TAIL days: the release's own firing covered it; no catch-up"
else
  while h=$(date -u +%H%M) && [ "$h" -ge 0400 ] && [ "$h" -lt 0530 ]; do sleep 300; done   # around the 04:40Z nightly
  while b=$(busy) && [ -n "$b" ]; do sleep 120; done
  probe_until "catch-up" "$ST/catchup-probe.out" host_probe
  log "catch-up: ops_bar_nightly --vendor alpaca --start $HOLD_FROM --end $TODAY --skip-complete --apply"
  nice -n 10 "$PY" -m scripts.ops.bars.ops_bar_nightly --vendor alpaca --start "$HOLD_FROM" --end "$TODAY" --skip-complete --apply > "$ST/catchup.out" 2>&1
  rc=$?
  [ "$rc" -eq 0 ] || stop "catch-up exited $rc ($ST/catchup.out): the held span's Alpaca capture is incomplete; rerun the same command (--skip-complete resumes)"
  log "catch-up exit 0 ($ST/catchup.out)"; CAUGHT_UP=1
fi
# the release fires both derivations and the audit at once while the nightly waits out its RandomizedDelaySec (68's audit),
# so they can run on pre-release raw whatever the hold's length: run them again after the settle (and after the catch-up
# when one ran), in unit order, with the units' own commands (the audit is a script). --changed-only and idempotent.
for name in bar_derivation_daily bar_derivation_grid bar_reconciliation_audit; do
  case $name in
    bar_derivation_daily) cmd=(-m services.bar_derivation --stage daily --changed-only --apply);;
    bar_derivation_grid)  cmd=(-m services.bar_derivation --stage grid --changed-only --apply);;
    *)                    cmd=(-m services.bar_reconciliation_audit);;   # module form: by path it imports no repo package (no PYTHONPATH here)
  esac
  while h=$(date -u +%H%M) && [ "$h" -ge 0400 ] && [ "$h" -lt 0530 ]; do sleep 300; done   # around the 04:40Z nightly
  while b=$(busy) && [ -n "$b" ]; do sleep 120; done
  probe_until "$name" "$ST/$name-probe.out" host_probe
  log "after the settle${CAUGHT_UP:+ and the catch-up}: python ${cmd[*]}"
  nice -n 10 "$PY" "${cmd[@]}" > "$ST/$name.out" 2>&1
  rc=$?
  [ "$rc" -eq 0 ] || stop "python ${cmd[*]} exited $rc ($ST/$name.out); rerun it, then the ones after it"
  log "$name exit 0"
done
log "DONE: run $RUN pilot, stage, ic_measure completed; timers released; capture caught up"
exit 0
