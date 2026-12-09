#!/usr/bin/env bash
# IC measure of a corpus run (todo 471; scope 1d or all), guarded: quiesce -> ic_measure step of the corpus run under the
# DIMM watchdog and RSS log -> release timers. The timers stay held on every failure path (restated bars between
# feature_complete and the IC measure would split the IC inputs from the features, lead ruling 2026-11-27) and are
# released only by a clean exit. The MemAvailable floor is APR infra.run_guarded.mem_floor_gib.ic_measure.
# docs/operations/guarded-run-runbook.md.
# Usage: setsid -f bash ic_measure_launch.sh <run_id> <expected_rebuild_code_key_prefix>
# Env:   PREFLIGHT_ONLY=1   read-only checks, print the verdict on the terminal, exit; no host gate, no timers touched.
#        RSS_CHECK=1        first run `ic_measure --tf 1d --dry-run` on the 25 names in $RSS_SYMBOLS_FILE (one per line)
#                           under the watchdog, record the peak rss_mb in the status file, then stop (the lead reads it).
#        KEEP_HOLD=1        on a clean exit, leave the timers held instead of releasing them, for a caller whose later
#                           readers need the same bars (the scope-all chain: battery and intraday records after the measure;
#                           lead e2 2026-12-04). The caller then owns the release. Unset is the default: release on a clean
#                           exit. Any other value refuses before anything is touched.
# The block width is never a flag: `alpha.ic.feature_block_columns` is read from APR and must be 16 (todo 471 ruling
# 2026-11-24); the run pins it in its apr_hash. The timeframes are the run's recorded scope's: 1d at scope 1d; at scope
# all, every tf of alpha.ic_measure.horizons in one services.ic_measure process (the runner's ic_measure step), which a
# stopped launch resumes unit by unit (a unit completed under the run is skipped). RSS_CHECK stays a 1d probe.
# Preconditions: pilot and feature_complete completed for the run at this pin, memtester_clean present, no heavy job live,
# and the timer hold unbroken since the run's pin gate (hold_continuity_gate; never wall-clock capture or verdict freshness,
# which a hold spanning a session close could not meet, todo 713).
set -u
unset COLLECT_REFUSALS   # collect mode is corpus_pilot.sh --check only: an inherited value would make every fail() return
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
WIDTH_KEY=alpha.ic.feature_block_columns
WIDTH_RULED=16

# ic_preflight_judge <scope> <width> <pilot> <feature_complete> <ic_measure> <worktree_head> <recorded_commit> <key> <expect> <run_status>
# Pure: prints the reason and returns 1 on the first refusal, returns 0 when the run may be measured.
ic_preflight_judge() {
  local scope=$1 width=$2 pilot=$3 fc=$4 icm=$5 head=$6 recorded=$7 key=$8 expect=$9 status=${10}
  # a closed run is refused here, before the quiesce, so a relaunch never leaves the timers held
  [ "$status" = "started" ] || { echo "run status is '$status', not started (corpus_rerun --close is final)"; return 1; }
  case "$scope" in 1d|all) ;; *) echo "run scope is '$scope', not 1d or all (create the run with --data-gate-scope)"; return 1;; esac
  [ "$width" = "$WIDTH_RULED" ] || { echo "$WIDTH_KEY is '$width', ruled $WIDTH_RULED for the pin (set before --new-run; the run pins it)"; return 1; }
  [ "$pilot" = "completed" ] || { echo "pilot step is '$pilot', not completed"; return 1; }
  [ "$fc" = "completed" ] || { echo "feature_complete step is '$fc', not completed"; return 1; }
  [ "$icm" != "completed" ] || { echo "ic_measure already completed for this run"; return 1; }
  [ -n "$recorded" ] && [ "$head" = "$recorded" ] || { echo "worktree HEAD '$head' is not the run's code_commit '$recorded'"; return 1; }
  case "$key" in "$expect"?*) ;; *) echo "rebuild_code_key '$key' does not start with '$expect'"; return 1;; esac
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0     # sourced by the test: functions only

RUN=${1:?run id}; EXPECT=${2:?expected rebuild_code_key prefix}
echo "$RUN" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || { echo "run id $RUN is not a uuid"; exit 3; }
GUARDED_RUN_ID=$RUN   # a uuid, checked above
[ -z "${PREFLIGHT_ONLY:-}" ] || STATUS=/dev/stdout   # preflight talks to the terminal, never the run's status file
: >> "$STATUS"; exec 2>> "$STATUS"
case "${KEEP_HOLD:-}" in ""|1) ;; *) fail "KEEP_HOLD is '${KEEP_HOLD}', not 1 or unset (a typo must not release the timers)";; esac
[ -n "${PREFLIGHT_ONLY:-}" ] || run_resource_scope bash "$0" "$@"   # the whole launcher in one user scope (todo 681)
CR="$PY -m services.corpus_rerun"
PSQL=(psql -U postgres -h localhost -d indicagent -tAc)
export PGPASSWORD=postgres
cd "$REPO" || fail "cd repo"
WT="$(dirname "$REPO")/$(basename "$REPO")-corpus-run-$RUN"
[ -d "$WT" ] || fail "no worktree $WT for run $RUN"

# One live heavy job at a time, also under PREFLIGHT_ONLY, which skips host_gate (whose list now holds these too).
heavy_job_live 'python.*(services\.corpus_rerun|services\.ic_measure|ic_sweep_recorder|backfill_feature_factory)' && fail "a corpus run, ic_measure or rebuild process is live"
window_gate

scope=$("${PSQL[@]}" "select measured->>'data_gate_scope' from corpus_run where run_id='$RUN'") || fail "corpus_run query"
recorded=$("${PSQL[@]}" "select code_commit from corpus_run where run_id='$RUN'")
run_status=$("${PSQL[@]}" "select status from corpus_run where run_id='$RUN'")
width=$("${PSQL[@]}" "select config_value from config_state where config_key='$WIDTH_KEY'")
step() { "${PSQL[@]}" "select status from corpus_run_step where run_id='$RUN' and step='$1'"; }
head_now=$(git -C "$WT" rev-parse HEAD)
key=$(cd "$WT" && "$PY" -c "import sys; sys.path.insert(0,'.'); from services.backfill_feature_factory import rebuild_code_key; print(rebuild_code_key())") \
  || fail "cannot compute rebuild_code_key in $WT"
reason=$(ic_preflight_judge "$scope" "$width" "$(step pilot)" "$(step feature_complete)" "$(step ic_measure)" "$head_now" "$recorded" "$key" "$EXPECT" "$run_status") \
  || fail "preflight: $reason"
FLOOR_KEY=infra.run_guarded.mem_floor_gib.ic_measure   # read before the preflight exit: an unseeded or unusable key shows there
if floor_kb=$(apr_floor_kb "$FLOOR_KEY"); then MEM_FLOOR_KB=$floor_kb
elif [ $? -eq 2 ]; then fail "cannot read $FLOOR_KEY from APR (database unreachable)"
else fail "$FLOOR_KEY is not an integer from 8 to 512 in APR"; fi
[ -z "${PREFLIGHT_ONLY:-}" ] || scope_gate   # the read-only form probes the user scope too
[ -z "${PREFLIGHT_ONLY:-}" ] || db_contention_gate   # and the database load host_gate would judge (todo 706)
hold_continuity_gate "$RUN"   # read-only: the bars are the ones the run's features were built from (todo 713)
log "ic_measure ${PREFLIGHT_ONLY:+preflight}${PREFLIGHT_ONLY:-run-state checks} ok: run $RUN scope $scope width $width code key ${key:0:12} floor $((MEM_FLOOR_KB / 1048576)) GiB${PREFLIGHT_ONLY:+ (read-only form: database, worktree, floor, window, live-process, database-contention, hold-continuity and user-scope checks only; the block 2 line, DIMM, kernel and timer gates are not run)}"
[ -z "${PREFLIGHT_ONLY:-}" ] || exit 0

block2_gate
host_gate

if [ -n "${RSS_CHECK:-}" ]; then
  [ -s "${RSS_SYMBOLS_FILE:-}" ] || fail "RSS_CHECK needs RSS_SYMBOLS_FILE (25 names, one per line)"
  [ "$(wc -l < "$RSS_SYMBOLS_FILE")" -eq 25 ] || fail "RSS_SYMBOLS_FILE must hold exactly 25 names"
  mapfile -t names < "$RSS_SYMBOLS_FILE"
  before=$(wc -l < "$TEMPLOG" 2>/dev/null || echo 0)
  cd "$WT" || fail "cd worktree"
  GUARDED_STAGE=ic_measure_rss run_guarded "$SCRATCH/ic_measure_rss_$RUN.out" "$PY" -m services.ic_measure --tf 1d --dry-run --symbols "${names[@]}"
  rc=$?; log "ic_measure rss check exit=$rc width=$width peak_rss_mb=$(peak_rss_mb_since "$TEMPLOG" "$before") symbols=25 (record in todo 471)"
  exit "$rc"
fi

HELD="resume with: ${KEEP_HOLD:+KEEP_HOLD=1 }bash $REPO/scripts/ops/ic_measure_launch.sh $RUN $EXPECT; release with: cd $REPO && $CR --release (only after the run is abandoned)"
trap 'log "timers held: run $RUN (the launcher was stopped or exited early); $HELD"' EXIT   # armed before the quiesce: a TERM, INT or HUP at any later point leaves the resume command
log "quiesce"
$CR --quiesce >> "$STATUS" 2>&1 || { trap - EXIT; log "quiesce failed: the timer set may be only partly quiesced, nothing was released; run $CR --quiesce again or check systemctl list-timers; $HELD"; fail "quiesce failed"; }   # never release on a failure
cd "$WT" || { trap - EXIT; log "timers held: run $RUN; $HELD"; fail "cd worktree"; }
before=$(wc -l < "$TEMPLOG" 2>/dev/null || echo 0)
GUARDED_STAGE=ic_measure run_guarded "$SCRATCH/ic_measure_$RUN.out" "$PY" -m services.corpus_rerun --run-id "$RUN" --through ic_measure
rc=$?; log "ic_measure exit=$rc run=$RUN width=$width peak_rss_mb=$(peak_rss_mb_since "$TEMPLOG" "$before")"
trap - EXIT
cd "$REPO" || { log "timers held: run $RUN (ic_measure exit=$rc); $HELD"; exit 3; }
if [ "$rc" -eq 0 ] && [ -n "${KEEP_HOLD:-}" ]; then
  log "timers kept held (KEEP_HOLD=1): run $RUN ic_measure complete; the caller releases them with: cd $REPO && $CR --release"
elif [ "$rc" -eq 0 ]; then
  if $CR --release >> "$STATUS" 2>&1; then log "timers released"
  else log "WARN the IC measure is complete but --release failed and the timers are still off: release them now with: cd $REPO && $CR --release"; exit 4; fi
else
  log "timers held: run $RUN (ic_measure exit=$rc); $HELD"
fi
exit "$rc"
