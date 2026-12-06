#!/usr/bin/env bash
# IC sweep launcher (todo 690): the heavy steps of the first counted 1d sweep (todo 671's checklist), guarded: the host
# gate (memory-fault signatures, DIMM temperature, one heavy job, the nightly window), the DIMM watchdog and RSS log, one
# user scope (run_resource gauges).
#   dry-run      services.ic_sweep_recorder --tf 1d --dry-run <args>   (pilot gate b, the FILL numbers)
#   record       services.ic_sweep_recorder --tf 1d <args>             (--horizons, --declared-n-looks)
#   stepm-check  scripts/research/stepm_sweep_scale_check.py <args>    (todo 670; reads no bars)
#   battery      scripts/research/stepm_null_battery.py <out.json> <args> --workers <APR>   (todo 698; synthetic, reads no
#                bars; the StepM null battery select_books requires at the APR block mean; workers from APR
#                infra.stepm_battery.workers, appended last so a caller's --workers cannot override the thermal limit)
# The recorder reads the stored features and the bars: it runs inside the window the corpus stage holds, after
# feature_complete and before the IC measure (lead ruling 2026-11-28), so the bars cannot move between the features
# and either reader. It therefore refuses unless the hold has been unbroken since the run's pin gate and every blocking
# timer is quiesced now (hold_continuity_gate, todo 713), and it never quiesces or releases them: only
# ic_measure_launch.sh releases, on its own clean exit. The 670 check and the battery need no hold.
# The job runs in <sweep_worktree>, a detached worktree whose tracked files are clean and whose HEAD is an ancestor of
# origin/main (the commit its records cite), never a corpus run worktree. Run this script from the main checkout.
# Usage: setsid -f bash scripts/ops/ic_sweep_launch.sh <mode> <sweep_worktree> <run_id|-> [job args...]
#        bash scripts/ops/ic_sweep_launch.sh --check <mode> <sweep_worktree> <run_id|-> (every refusal, read-only)
# <run_id> is the corpus run whose features the recorder reads; `-` for stepm-check and battery.
# The MemAvailable floor is per mode (todo 719, floor_key_for_mode): the recorder modes build the IC measure's 1d panels,
# so they read infra.run_guarded.mem_floor_gib.ic_sweep_recorder (migration 639); the synthetic StepM modes need about
# 2 GB and read infra.run_guarded.mem_floor_gib.ic_sweep (migration 626).
# docs/operations/guarded-run-runbook.md; commands in docs/research/draft-ledger-2026-11-27a-first-ic-sweep.md.
set -u
CHECK=""; unset COLLECT_REFUSALS   # set here on --check only: an inherited value would make every fail() return
if [ "${1:-}" = "--check" ]; then CHECK=1; COLLECT_REFUSALS=1; shift; fi   # before sourcing: collect mode reads it there
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
FLOOR_KEY=""   # set from the mode by floor_key_for_mode
WORKERS_KEY=infra.stepm_battery.workers
WORKERS=""   # set by the battery preflight from APR
PSQL=(env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc)   # the password reaches psql only

# sweep_preflight_judge <mode> <scope> <feature_complete> <ic_measure>
# Pure: prints the reason and returns 1 on the first refusal, returns 0 when the mode may run against the run's state.
sweep_preflight_judge() {
  local mode=$1 scope=$2 fc=$3 icm=$4
  case "$mode" in
    stepm-check|battery) return 0;;
    dry-run|record) ;;
    *) echo "mode '$mode' is not dry-run, record, stepm-check or battery"; return 1;;
  esac
  [ "$scope" = "1d" ] || { echo "run scope is '$scope', a level 1 sweep reads a scope-1d run"; return 1; }
  [ "$fc" = "completed" ] || { echo "feature_complete step is '$fc', not completed"; return 1; }
  [ "$icm" != "completed" ] || { echo "ic_measure already completed: the timers are released, so the recorder's window is closed (lead ruling 2026-11-28)"; return 1; }
}

# floor_key_for_mode <mode>: pure; prints the APR MemAvailable floor key of a mode (todo 719), returns 1 for an unknown mode.
floor_key_for_mode() {
  case "$1" in
    dry-run|record) echo infra.run_guarded.mem_floor_gib.ic_sweep_recorder;;
    stepm-check|battery) echo infra.run_guarded.mem_floor_gib.ic_sweep;;
    *) return 1;;
  esac
}

# sweep_worktree_judge <worktree> <is_run_worktree> <dirty_tracked> <published>
# Pure: the job's checkout is a clean, published, non-run worktree.
sweep_worktree_judge() {
  local wt=$1 is_run=$2 dirty=$3 published=$4
  [ -n "$wt" ] && [ -d "$wt" ] || { echo "no sweep worktree '$wt'"; return 1; }
  [ "$is_run" = no ] || { echo "$wt is a corpus run worktree; use a detached sweep worktree"; return 1; }
  [ -z "$dirty" ] || { echo "$wt has uncommitted tracked changes: $dirty"; return 1; }
  [ "$published" = yes ] || { echo "$wt HEAD is not an ancestor of origin/main; run at a pushed commit"; return 1; }
}

# battery_workers_judge <value>: pure; prints the worker count when it is an integer from 1 to 24 (the bounds of
# config_schema in migration 630: change together), else the reason, returning 1.
battery_workers_judge() {
  local n=$1
  case "$n" in ""|*[!0-9]*) echo "$WORKERS_KEY '$n' is not an integer from 1 to 24"; return 1;; esac
  n=${n#"${n%%[!0]*}"}
  { [ -n "$n" ] && [ "${#n}" -le 2 ] && [ "$n" -ge 1 ] && [ "$n" -le 24 ]; } || { echo "$WORKERS_KEY '$1' is not an integer from 1 to 24"; return 1; }
  echo "$n"
}

# sweep_key_judge <run_code_key> <worktree_rebuild_key>
# Pure (todo 732 item 3, lead ruling 2026-12-06): the recorder reads the stored features as the run's rebuild wrote them,
# so the sweep worktree's own rebuild_code_key must be the one the run recorded. A sweep on batches written under other
# code (a re-pinned column masks, a changed definition) counts rows the reading code does not describe, silently.
sweep_key_judge() {
  local run=$1 wt=$2
  [ -n "$run" ] || { echo "the run records no code_key"; return 1; }
  [ -n "$wt" ] || { echo "cannot compute rebuild_code_key in the sweep worktree"; return 1; }
  [ "$run" = "$wt" ] || {
    echo "the sweep worktree's rebuild_code_key ${wt:0:12} is not the run's recorded ${run:0:12}: the stored batches were not written under the code that reads them (rebuild before any sweep)"
    return 1
  }
}

# sweep_nlooks_judge <declared> <derived>
# Pure: the ledger's declared n_looks must equal what tools/sweep_nlooks.py derives at the sweep worktree's head
# (E21 rule 6 refuses after the measurement, a 3 h 19 min loss on 2026-12-03; this refuses before it).
sweep_nlooks_judge() {
  local declared=$1 derived=$2
  case "$declared" in ""|*[!0-9]*) echo "--declared-n-looks '$declared' is not an integer"; return 1;; esac
  case "$derived" in ""|*[!0-9]*) echo "cannot derive n_looks in the sweep worktree (got '$derived')"; return 1;; esac
  [ "$declared" = "$derived" ] || { echo "declared n_looks $declared != $derived derived by tools/sweep_nlooks.py at the sweep worktree's head"; return 1; }
}

# job_arg_value <flag> [args...]: the value after <flag> in the job arguments, empty when absent.
job_arg_value() {
  local flag=$1 found="" prev=""; shift
  local arg
  for arg in "$@"; do   # the last occurrence wins, as argparse keeps it; --flag=value is read too
    case "$arg" in "$flag="*) found=${arg#"$flag="};; *) [ "$prev" != "$flag" ] || found=$arg;; esac
    prev=$arg
  done
  echo "$found"
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0     # sourced by a test: functions only

MODE=${1:?mode}; WT=${2:?sweep worktree}; RUN=${3:?run id or -}; shift 3
JOB_ARGS=("$@")   # read by the n_looks precheck
FLOOR_KEY=$(floor_key_for_mode "$MODE") || { echo "mode '$MODE' is not dry-run, record, stepm-check or battery"; exit 3; }
WT=$(cd "$WT" 2>/dev/null && pwd || echo "$WT")
case "$RUN" in
  -) case "$MODE" in stepm-check|battery) ;; *) echo "mode $MODE needs a run id"; exit 3;; esac;;
  *) echo "$RUN" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || { echo "run id $RUN is not a uuid"; exit 3; }
     GUARDED_RUN_ID=$RUN;;   # a validated uuid labels the gauges
esac
[ -n "$CHECK" ] || { : >> "$STATUS"; exec 2>> "$STATUS"; run_resource_scope bash "$0" "$MODE" "$WT" "$RUN" "$@"; }

# The two prechecks of todo 732 item 3, read-only, before any bar is read: the stored batches carry the key of the code
# that reads them, and the ledger's declared n_looks is the batch the tool derives. A refusal here costs seconds; the
# recorder's own refusals (data-dependent unmeasured cells, the n_looks backstop) stay after the measurement.
sweep_stored_batches_gate() {
  local run_key wt_key reason declared horizons derived
  run_key=$("${PSQL[@]}" "select code_key from corpus_run where run_id='$RUN'") || { fail "corpus_run code_key query"; return 0; }
  wt_key=$(cd "$WT" 2>/dev/null && "$PY" -c "import sys; sys.path.insert(0,'.'); from services.backfill_feature_factory import rebuild_code_key; print(rebuild_code_key())" 2>/dev/null)
  reason=$(sweep_key_judge "$run_key" "$wt_key") || { fail "stored batches: $reason"; return 0; }
  declared=$(job_arg_value --declared-n-looks "${JOB_ARGS[@]}")
  [ -n "$declared" ] || return 0   # no declaration: a dry run or a smoke; the recorder refuses a real run without one
  [ -z "$(job_arg_value --features "${JOB_ARGS[@]}")" ] || return 0   # a feature subset: the tool derives the full batch only
  horizons=$(job_arg_value --horizons "${JOB_ARGS[@]}")
  derived=$(cd "$WT" 2>/dev/null && "$PY" tools/sweep_nlooks.py --tf "${TF:-1d}" --json ${horizons:+--horizons ${horizons//,/ }} 2>/dev/null \
    | "$PY" -c 'import json,sys; print(json.load(sys.stdin)[0]["n_looks"])' 2>/dev/null)
  reason=$(sweep_nlooks_judge "$declared" "$derived") || fail "n_looks precheck: $reason"
}

sweep_preflight() {   # a launch exits at the first refusal; --check reports them all
  local scope="" fc="" icm="" reason is_run=no dirty published=no floor_kb workers
  if [ "$RUN" != - ]; then
    scope=$("${PSQL[@]}" "select measured->>'data_gate_scope' from corpus_run where run_id='$RUN'") || fail "corpus_run query"
    fc=$("${PSQL[@]}" "select status from corpus_run_step where run_id='$RUN' and step='feature_complete'")
    icm=$("${PSQL[@]}" "select status from corpus_run_step where run_id='$RUN' and step='ic_measure'")
  fi
  reason=$(sweep_preflight_judge "$MODE" "$scope" "$fc" "$icm") || fail "preflight: $reason"
  case "$(basename "$WT")" in *-corpus-run-*) is_run=yes;; esac
  dirty=$(git -C "$WT" status --porcelain --untracked-files=no 2>&1 | tr '\n' ' ')
  git -C "$WT" merge-base --is-ancestor HEAD origin/main 2>/dev/null && published=yes
  reason=$(sweep_worktree_judge "$WT" "$is_run" "$dirty" "$published") || fail "worktree: $reason"
  case "$MODE" in dry-run|record) sweep_stored_batches_gate;; esac
  if floor_kb=$(apr_floor_kb "$FLOOR_KEY"); then MEM_FLOOR_KB=$floor_kb
  elif [ $? -eq 2 ]; then MEM_FLOOR_KB=0; fail "cannot read $FLOOR_KEY from APR (database unreachable)"
  else MEM_FLOOR_KB=0; fail "$FLOOR_KEY is not an integer from 8 to 512 in APR"; fi   # 0: no second, misleading memory refusal
  if [ "$MODE" = battery ]; then
    if workers=$("${PSQL[@]}" "select config_value from config_state where config_key='$WORKERS_KEY'"); then
      WORKERS=$(battery_workers_judge "$workers") || fail "$WORKERS"
    else fail "cannot read $WORKERS_KEY from APR (database unreachable)"; fi   # one refusal, not a second misleading one
  fi
  case "$MODE" in stepm-check|battery) ;; *) hold_continuity_gate "$RUN";; esac   # the stage's hold, unbroken since the pin gate: never taken or released here
  host_gate
  [ -n "$CHECK" ] || log "ic_sweep $MODE preflight ok: run $RUN worktree $WT head $(git -C "$WT" rev-parse --short=12 HEAD) floor $((MEM_FLOOR_KB / 1048576)) GiB${WORKERS:+ workers $WORKERS}"
}

sweep_preflight
if [ -n "$CHECK" ]; then scope_gate; refusals_report; exit $?; fi

case "$MODE" in
  dry-run) JOB=("$PY" -m services.ic_sweep_recorder --tf 1d --dry-run "$@");;
  record) JOB=("$PY" -m services.ic_sweep_recorder --tf 1d "$@");;
  stepm-check) JOB=("$PY" scripts/research/stepm_sweep_scale_check.py "$@");;
  battery) JOB=("$PY" scripts/research/stepm_null_battery.py "$@" --workers "$WORKERS");;
esac
cd "$WT" || fail "cd $WT"
before=$(wc -l < "$TEMPLOG" 2>/dev/null || echo 0)
GUARDED_STAGE=ic_sweep_${MODE//-/_} run_guarded "$SCRATCH/ic_sweep_${MODE}_${GUARDED_RUN_ID}.out" "${JOB[@]}"
rc=$?
log "ic_sweep $MODE exit=$rc run=$RUN peak_rss_mb=$(peak_rss_mb_since "$TEMPLOG" "$before") output=$SCRATCH/ic_sweep_${MODE}_${GUARDED_RUN_ID}.out (timers untouched)"
exit "$rc"
