#!/usr/bin/env bash
# Corpus stage launcher: the run's stages through feature_complete, guarded: refuse unless the pilot
# completed at the run's pin and the blocking timers are quiesced -> stage under the DIMM watchdog and RSS log in one
# user scope (run_resource gauges) -> hold the timers on every exit.
# docs/operations/guarded-run-runbook.md.
# Usage: setsid -f bash corpus_stage_launch.sh <run_id> <expected_rebuild_code_key_prefix>
#        bash corpus_stage_launch.sh --check <run_id> <expected_rebuild_code_key_prefix>
#                                  (every refusal a launch would meet, read-only, at once)
# The run walks `--through feature_complete` and no further until todos 670 and 671 exist (ledger 2026-11-24f). The
# scope is the run's own (corpus_run.measured data_gate_scope, 1d or all; no flag): at 1d that is stage_1d, at all it is
# stage_1d then every span step, span-major (s1.1h, s1.15m, s1.5m, s2.1h, ...; corpus_rerun.build_steps), so 1h, 15m and
# 5m keep their order inside each span. The memory floor below is the stage_1d key for the span units too.
# Preconditions: pilot completed for the run at its recorded code_commit; the blocking timers quiesced
# (`python -m services.corpus_rerun --quiesce`, so the bars stay unchanged under the run); block 2 compare IDENTICAL in
# the status file; memtester_clean present; no heavy job live. The timers stay held on every exit: a stage that stops
# resumes with the same command, and a complete one is followed by record_then_measure_launch.sh (the counted record,
# then ic_measure, which releases on its own clean exit; restated bars between feature_complete and either reader would
# split its inputs from the features, lead ruling 2026-11-27). Release by hand with `python -m services.corpus_rerun --release` if the run is abandoned.
# The MemAvailable floor is APR infra.run_guarded.mem_floor_gib.stage_1d (seed 40, sized for 16-worker batteries):
# the pilot at 4 workers peaked at 1.90 GiB in its cgroup.
# Workers (infra.feature_factory.workers) are an ops tunable, not in the run's apr_hash: any count inside its
# config_schema bounds resumes the run, so a thermal step down needs no code change (todo 760).
set -u
CHECK=""; unset COLLECT_REFUSALS   # set here on --check only: an inherited value would make every fail() return
if [ "${1:-}" = "--check" ]; then CHECK=1; COLLECT_REFUSALS=1; shift; fi   # before sourcing: collect mode reads it there
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
THROUGH=feature_complete
FLOOR_KEY=infra.run_guarded.mem_floor_gib.stage_1d
PSQL=(env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc)   # the password reaches psql only, never the run

# stage_preflight_judge <scope> <pilot> <feature_complete> <worktree_head> <recorded_commit> <key> <expect>
# Pure: prints the reason and returns 1 on the first refusal, returns 0 when the run may be staged.
stage_preflight_judge() {
  local scope=$1 pilot=$2 fc=$3 head=$4 recorded=$5 key=$6 expect=$7
  case "$scope" in 1d|all) ;; *) echo "run scope is '$scope', not 1d or all (create the run with --data-gate-scope)"; return 1;; esac
  [ "$pilot" = "completed" ] || { echo "pilot step is '$pilot', not completed"; return 1; }
  [ "$fc" != "completed" ] || { echo "feature_complete already completed for this run"; return 1; }
  [ -n "$recorded" ] && [ "$head" = "$recorded" ] || { echo "worktree HEAD '$head' is not the run's code_commit '$recorded'"; return 1; }
  case "$key" in "$expect"?*) ;; *) echo "rebuild_code_key '$key' does not start with '$expect'"; return 1;; esac
}

# stage_floor_kb: the MemAvailable floor in kB from APR; prints nothing and returns 1 unless it is an integer inside the
# schema bounds (migration 622: 8 to 512 GiB), so a value written around ConfigService cannot switch the gate off.
stage_floor_kb() {
  local gib; gib=$("${PSQL[@]}" "select config_value from config_state where config_key='$FLOOR_KEY'") || return 1
  case "$gib" in ""|*[!0-9]*) return 1;; esac
  gib=$((10#$gib))
  { [ "$gib" -ge 8 ] && [ "$gib" -le 512 ]; } || return 1   # the bounds of config_schema in migration 622: change together
  echo $((gib * 1024 * 1024))
}

# stage_verdict_deadline_judge <oldest_verdict_epoch> <max_age_hours> <now_epoch>
# Pure: the runner (services/corpus_rerun.py pin_checks, todo 722) refuses a stage_1d start or resume once the oldest member
# 1d verdict is older than the APR window, even inside an unbroken hold; the hold gate above does not see it. Prints the
# deadline on success, the reason on refusal (return 1).
stage_verdict_deadline_judge() {
  local oldest=$1 hours=$2 now=$3 deadline
  [ "$oldest" != none ] || { echo "a member has no verdict (or the universe is empty): a verdict refresh or a new run is needed"; return 1; }
  case "$oldest" in ""|*[!0-9]*) echo "member verdict age unreadable (oldest '$oldest', now '$now')"; return 1;; esac
  case "$now" in ""|*[!0-9]*) echo "member verdict age unreadable (oldest '$oldest', now '$now')"; return 1;; esac
  deadline=$(awk -v o="$oldest" -v h="$hours" 'BEGIN{ if (h !~ /^[0-9.]+$/ || h <= 0) exit 1; printf "%d", o + h * 3600 }') \
    || { echo "report_max_age_hours '$hours' is not a positive number"; return 1; }
  if [ "$now" -ge "$deadline" ]; then
    echo "the oldest member 1d verdict passed its ${hours} h window at $(date -u -d "@$deadline" +%FT%TZ): the runner refuses a stage_1d start or resume (todo 722); a verdict refresh inside the hold judges the uncaptured session missing (todo 675), so start a new run"
    return 1
  fi
  echo "$([ $((deadline - now)) -ge 900 ] || echo "WARNING: under 15 min left: ")stage_1d must start by $(date -u -d "@$deadline" +%FT%TZ) ($(( (deadline - now) / 60 )) min left; the runner judges verdict age at the start only)"
}

# stage_verdict_deadline_gate: the oldest latest-verdict time over the member universe (the CTE of verdict_preflight, which a test
# pins) against the APR window. A conservative proxy for the runner's judgment (it reads corpus_universe less ETF contracts and
# also judges newer loads and the held list): it never says more than the runner does about age, and it does not rebuild the rest.
# The first field is 'none' when any member has no verdict (or there are no members).
stage_verdict_deadline_gate() {
  local row oldest hours msg
  row=$("${PSQL[@]}" "
    WITH m AS (SELECT DISTINCT symbol || '|1d' AS subject FROM universe_membership),
         v AS (SELECT subject, max(evaluated_at) AS at FROM integrity_monitor
               WHERE monitor_type = 'bar_integrity' AND metric_name = 'proven_start_1d'
                 AND subject IN (SELECT subject FROM m) GROUP BY subject)
    SELECT coalesce(floor(extract(epoch FROM CASE WHEN count(*) FILTER (WHERE v.at IS NULL) > 0 THEN NULL ELSE min(v.at) END))::bigint::text, 'none'),
           (SELECT config_value FROM config_state WHERE config_key = 'threshold.bar_integrity.report_max_age_hours') AS stage_verdict_deadline
    FROM m LEFT JOIN v USING (subject)") || { fail "stage verdict deadline: the verdict query failed"; return 1; }
  IFS='|' read -r oldest hours <<< "$row"
  if msg=$(stage_verdict_deadline_judge "${oldest:-}" "${hours:-}" "$(date +%s)"); then log "$msg"; else fail "stage verdict deadline: $msg"; fi
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0     # sourced by a test: functions only

RUN=${1:?run id}; EXPECT=${2:?expected rebuild_code_key prefix}
[ -n "$CHECK" ] || { : >> "$STATUS"; exec 2>> "$STATUS"; run_resource_scope bash "$0" "$@"; }   # a check writes nothing; the launcher then runs in one user scope
CR="$PY -m services.corpus_rerun"
WT="$(dirname "$REPO")/$(basename "$REPO")-corpus-run-$RUN"

stage_preflight() {   # a launch exits at the first refusal; --check goes on and reports all (it returns early only on a bad run id or a missing worktree, where no run-side gate can be read)
  echo "$RUN" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || { fail "run id $RUN is not a uuid"; return 1; }
  [ -d "$WT" ] || { fail "no worktree $WT for run $RUN"; return 1; }
  local scope recorded head_now key reason floor_kb
  scope=$("${PSQL[@]}" "select measured->>'data_gate_scope' from corpus_run where run_id='$RUN'")
  recorded=$("${PSQL[@]}" "select code_commit from corpus_run where run_id='$RUN'")
  head_now=$(git -C "$WT" rev-parse HEAD 2>/dev/null)
  key=$(cd "$WT" && "$PY" -c "import sys; sys.path.insert(0,'.'); from services.backfill_feature_factory import rebuild_code_key; print(rebuild_code_key())") \
    || { fail "cannot compute rebuild_code_key in $WT"; return 1; }
  reason=$(stage_preflight_judge "$scope" "$(step_status pilot)" "$(step_status feature_complete)" "$head_now" "$recorded" "$key" "$EXPECT") \
    || fail "preflight: $reason"   # a check goes on: the gates below are independent of the run's state
  block2_gate
  apr_int infra.feature_factory.workers ff_workers   # ops tunable: any count inside its schema bounds (todo 760)
  apr_value_gate alpha.ic.feature_block_columns 16 "the run pins it; ic_measure_launch.sh refuses any other width"
  if floor_kb=$(stage_floor_kb); then MEM_FLOOR_KB=$floor_kb; else MEM_FLOOR_KB=0; fail "$FLOOR_KEY is not an integer from 8 to 512 in APR"; fi   # 0: a check does not add a second, misleading memory refusal
  timers_quiesced_gate
  host_gate
  run_preflight "$RUN"   # todo 720: the hold since the pin gate, not capture and verdict freshness
  # todo 722: verdict age matters only until stage_1d completes; a resume after it (the span steps of a scope-all run,
  # days long) is judged by the hold (run_preflight above), never by an audit the quiesced timers cannot refresh
  [ "$(step_status stage_1d)" = completed ] || stage_verdict_deadline_gate
  [ -n "$CHECK" ] || log "stage preflight ok: run $RUN code key ${key:0:12} mem floor $((MEM_FLOOR_KB / 1048576)) GiB"
}
step_status() { "${PSQL[@]}" "select status from corpus_run_step where run_id='$RUN' and step='$1'"; }

stage_preflight
if [ -n "$CHECK" ]; then
  scope_gate
  if [ -d "$WT" ]; then (cd "$WT" && $CR --run-id "$RUN" --check --step stage_1d) || fail "services.corpus_rerun --check refused (above)"; fi
  refusals_report
  exit $?
fi

GUARDED_RUN_ID=$RUN   # the validated run id labels the run_resource gauges
cd "$WT" || fail "cd worktree"
GUARDED_STAGE=stage_1d run_guarded "$REPO/logs/corpus_stage_$RUN.out" "$PY" -m services.corpus_rerun --run-id "$RUN" --through "$THROUGH"
rc=$?; log "stage exit=$rc run=$RUN (rss_mb per 20 s is in $TEMPLOG)"
cd "$REPO" || exit 3
if [ "$rc" -eq 0 ]; then
  log "stage_1d complete, timers held for the record and then ic_measure (record_then_measure_launch.sh; ic_measure releases on its own clean exit)"
else
  log "timers held: run $RUN (stage exit=$rc); resume with: setsid -f bash $REPO/scripts/ops/corpus_stage_launch.sh $RUN $EXPECT; release with --release after the run is abandoned"
fi
exit "$rc"
