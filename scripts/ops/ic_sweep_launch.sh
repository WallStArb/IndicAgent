#!/usr/bin/env bash
# IC sweep launcher (todo 690): the heavy steps of the first counted 1d sweep (todo 671's checklist), guarded: the host
# gate (memory-fault signatures, DIMM temperature, one heavy job, the nightly window), the DIMM watchdog and RSS log, one
# user scope (run_resource gauges).
#   dry-run      services.ic_sweep_recorder --tf <tf> --dry-run <args>   (pilot gate b, the FILL numbers)
#   record       services.ic_sweep_recorder --tf <tf> <args>             (--horizons, --declared-n-looks)
#   stepm-check  scripts/research/stepm_sweep_scale_check.py <args>    (todo 670; reads no bars)
#   battery      scripts/research/stepm_null_battery.py <out.json> <args> --workers <APR>   (todo 698; synthetic, reads no
#                bars; the StepM null battery select_books requires at the APR block mean; workers from APR
#                infra.stepm_battery.workers, appended last so a caller's --workers cannot override the thermal limit).
#                A record already at <out.json> that select_books.battery_refusals accepts and that is the requested
#                run is reused: the job exits 0 without the battery, and needs no host gate (todo 772,
#                scripts/research/battery_reuse.py, judged on the sweep worktree's code). A refused record is moved
#                aside to <out>.refused.<time>.json before the run; this request's own FAILED run refuses the launch.
#   e17-battery  scripts/research/e17_null_battery.py <out.json> <args> --workers <APR>   (todo 442; the E17 certificate
#                battery of a fitted book, synthetic, reads no bars; pass --cell-dir <dir> so a kill resumes by cell;
#                workers from APR infra.e17_battery.workers, appended last; BLAS pinned to one thread in the parent and
#                the workers, a bare call loses a factor of five to seven to 199 x 199 solves oversubscribing; its own
#                MemAvailable floor infra.run_guarded.mem_floor_gib.e17_battery, set from the smoke's measured peak)
# The recorder reads the stored features and the bars: it runs inside the window the corpus stage holds, after
# feature_complete and before the release (lead ruling 2026-11-28; since lead e2 2026-12-04 the scope-all chain runs
# the IC measure first with KEEP_HOLD=1 and releases after the records), so the bars cannot move between the features
# and either reader. It therefore refuses unless the hold has been unbroken since the run's pin gate and every blocking
# timer is quiesced now (hold_continuity_gate, todo 713): the hold itself is judged, not the ic_measure step's status,
# which no longer implies a release. It never quiesces or releases them. The 670 check and the battery need no hold.
# The job runs in <sweep_worktree>, a detached worktree whose tracked files are clean and whose HEAD is an ancestor of
# origin/main (the commit its records cite), never a corpus run worktree. Run this script from the main checkout.
# Usage: setsid -f bash scripts/ops/ic_sweep_launch.sh [--tf <tf>] <mode> <sweep_worktree> <run_id|-> [job args...]
#        bash scripts/ops/ic_sweep_launch.sh --check [--tf <tf>] <mode> <sweep_worktree> <run_id|-> (every refusal, read-only)
# <run_id> is the corpus run whose features the recorder reads; `-` for stepm-check and battery.
# --tf (dry-run and record only; default 1d) is the recorder's timeframe: 1d on a run of data_gate_scope 1d or all,
# 1h, 15m or 5m only on scope all (sweep_preflight_judge). The launcher alone sets the recorder's --tf, so a --tf in the
# job args refuses (recorder_args_judge). An intraday job's stage and output file carry the timeframe.
# The MemAvailable floor is per mode (todo 719, floor_key_for_mode): the recorder modes build the IC measure's 1d panels,
# so they read infra.run_guarded.mem_floor_gib.ic_sweep_recorder (migration 639); the synthetic StepM modes need about
# 2 GB and read infra.run_guarded.mem_floor_gib.ic_sweep (migration 626); e17-battery reads its own (migration 661).
# The recorder floor is sized on the 1d panels only: an intraday sweep's peak RSS is unmeasured, so one intraday dry run's
# RSS is measured before any intraday record (runbook batch 723, Part C).
# docs/operations/guarded-run-runbook.md; commands in docs/research/draft-ledger-2026-11-27a-first-ic-sweep.md.
set -u
CHECK=""; unset COLLECT_REFUSALS   # set here on --check only: an inherited value would make every fail() return
if [ "${1:-}" = "--check" ]; then CHECK=1; COLLECT_REFUSALS=1; shift; fi   # before sourcing: collect mode reads it there
TF=""; TF_ARG=()   # TF_ARG: the explicit --tf, carried into the scope re-exec; empty on the default path
if [ "${1:-}" = "--tf" ]; then
  [ $# -ge 2 ] && [ -n "$2" ] || { echo "--tf needs a timeframe (1d, 1h, 15m or 5m)"; exit 3; }
  TF=$2; TF_ARG=(--tf "$TF"); shift 2
fi
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
FLOOR_KEY=""   # set from the mode by floor_key_for_mode
WORKERS_KEY=infra.stepm_battery.workers   # e17-battery: infra.e17_battery.workers (set from the mode below)
WORKERS=""   # set by the battery preflight from APR
REUSE=""; REFUSED_RECORD=""   # set by battery_reuse_gate
PSQL=(env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc)   # the password reaches psql only

# sweep_preflight_judge <mode> <scope> <feature_complete> <tf>
# Pure: prints the reason and returns 1 on the first refusal, returns 0 when the mode may run against the run's state.
# <tf> is the explicit --tf, empty when none was given: a synthetic mode refuses one (it would be ignored), a recorder
# mode reads empty as 1d. A 1d sweep reads a run of scope 1d or all; an intraday sweep only a run of scope all.
sweep_preflight_judge() {
  local mode=$1 scope=$2 fc=$3 tf=$4
  case "$mode" in
    stepm-check|battery|e17-battery) [ -z "$tf" ] || { echo "--tf applies to dry-run and record only; $mode reads no bars"; return 1; }
                         return 0;;
    dry-run|record) ;;
    *) echo "mode '$mode' is not dry-run, record, stepm-check, battery or e17-battery"; return 1;;
  esac
  case "${tf:-1d}" in
    1d) case "$scope" in 1d|all) ;; *) echo "run scope is '$scope', a 1d sweep reads a run of scope 1d or all"; return 1;; esac;;
    1h|15m|5m) [ "$scope" = all ] || { echo "run scope is '$scope', a $tf sweep reads a run of scope all"; return 1; };;
    *) echo "timeframe '$tf' is not 1d, 1h, 15m or 5m"; return 1;;
  esac
  [ "$fc" = "completed" ] || { echo "feature_complete step is '$fc', not completed"; return 1; }
}

# recorder_args_judge [job args...]: pure; refuses a job arg that would set the recorder's --tf (argparse also takes the
# prefix --t), since the launcher's --tf is the one the scope judge checked and argparse keeps the last value.
recorder_args_judge() {
  local a
  for a in "$@"; do
    case "$a" in --t|--tf|--t=*|--tf=*) echo "job arg '$a' sets the recorder's timeframe; use the launcher's --tf"; return 1;; esac
  done
}

# floor_key_for_mode <mode>: pure; prints the APR MemAvailable floor key of a mode (todo 719), returns 1 for an unknown mode.
floor_key_for_mode() {
  case "$1" in
    dry-run|record) echo infra.run_guarded.mem_floor_gib.ic_sweep_recorder;;
    stepm-check|battery) echo infra.run_guarded.mem_floor_gib.ic_sweep;;
    e17-battery) echo infra.run_guarded.mem_floor_gib.e17_battery;;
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

# battery_reuse_gate: is the battery this launch asks for already on disk (todo 772)? Sets REUSE=yes, or
# REFUSED_RECORD to a record the run must move aside first. A judge that cannot run refuses the launch.
battery_reuse_gate() {
  local verdict rc path why
  verdict=$(cd "$WT" 2>/dev/null && PYTHONPATH="$WT" "$PY" "$REPO/scripts/research/battery_reuse.py" "${JOB_ARGS[@]}"); rc=$?
  verdict=$(sed -n 's/^judge: //p' <<< "$verdict")   # apart from APR's log lines
  path=${verdict%%$'\n'*}; why=${verdict#*$'\n'}; why=${why//$'\n'/; }
  case "$rc" in
    0) REUSE=yes
       log "battery reuse: record $path sha256 $(sha256sum "$path" | cut -c1-16): $why${CHECK:+ (would reuse)}";;
    10) [ ! -e "$path" ] || REFUSED_RECORD=$path
        log "battery ${CHECK:+would }run: record $path: $why";;
    11) fail "battery: $path is this request's own run and it failed; a failure is recorded, not re-run (ledger 2026-11-28b): $why";;
    *) fail "battery reuse judge exit $rc (its error is above)";;
  esac
}

# set_aside <path>: renames a refused record or its partial beside itself, so the run never overwrites it.
set_aside() {
  local path=$1 base
  [ -e "$path" ] || return 0
  base=${path%.json}; [ "$base" != "$path" ] || base=${path%.jsonl}
  mv "$path" "$base.refused.$(date -u +%Y%m%dT%H%M%SZ).${path##*.}" || fail "cannot move the refused $path aside"
  log "battery: refused record file moved aside from $path"
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0     # sourced by a test: functions only

MODE=${1:?mode}; WT=${2:?sweep worktree}; RUN=${3:?run id or -}; shift 3
JOB_ARGS=("$@")   # read by the n_looks precheck
FLOOR_KEY=$(floor_key_for_mode "$MODE") || { echo "mode '$MODE' is not dry-run, record, stepm-check, battery or e17-battery"; exit 3; }
[ "$MODE" != e17-battery ] || WORKERS_KEY=infra.e17_battery.workers
WT=$(cd "$WT" 2>/dev/null && pwd || echo "$WT")
case "$RUN" in
  -) case "$MODE" in stepm-check|battery|e17-battery) ;; *) echo "mode $MODE needs a run id"; exit 3;; esac;;
  *) echo "$RUN" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || { echo "run id $RUN is not a uuid"; exit 3; }
     GUARDED_RUN_ID=$RUN;;   # a validated uuid labels the gauges
esac
[ -n "$CHECK" ] || { : >> "$STATUS"; exec 2>> "$STATUS"; run_resource_scope bash "$0" "${TF_ARG[@]}" "$MODE" "$WT" "$RUN" "$@"; }

# The two prechecks of todo 732 item 3, read-only, before any bar is read: the stored batches carry the key of the code
# that reads them, and the ledger's declared n_looks is the batch the tool derives. A refusal here costs seconds; the
# recorder's own refusals (data-dependent unmeasured cells, the n_looks backstop) stay after the measurement.
sweep_stored_batches_gate() {
  local run_key wt_key reason declared horizons derived features head pick subset=()
  run_key=$("${PSQL[@]}" "select code_key from corpus_run where run_id='$RUN'") || { fail "corpus_run code_key query"; return 0; }
  wt_key=$(cd "$WT" 2>/dev/null && "$PY" -c "import sys; sys.path.insert(0,'.'); from services.backfill_feature_factory import rebuild_code_key; print(rebuild_code_key())" 2>/dev/null)
  reason=$(sweep_key_judge "$run_key" "$wt_key") || { fail "stored batches: $reason"; return 0; }
  declared=$(job_arg_value --declared-n-looks "${JOB_ARGS[@]}")
  [ -n "$declared" ] || return 0   # no declaration: a dry run or a smoke; the recorder refuses a real run without one
  # A feature subset (todo 775): the batch is those columns' cells. A recorded cell is a second look the
  # recorder would count again, so it refuses, unless a block of this run, head and column list wrote it (a resume).
  features=$(job_arg_value --features "${JOB_ARGS[@]}")
  pick='print(d["n_looks"])'
  if [ -n "$features" ]; then
    head=$(git -C "$WT" rev-parse HEAD 2>/dev/null)
    [ -n "$head" ] || { fail "n_looks precheck: cannot read the sweep worktree's head"; return 0; }
    subset=(--exclude-recorded --features "$features" --resume-commit "$head" --resume-run "$RUN")
    pick='n,p=d["new_looks"],d["plan_n_looks"]; print(n if n==p else f"{p-n} of {p} cells already recorded outside this record")'
  fi
  horizons=$(job_arg_value --horizons "${JOB_ARGS[@]}")
  derived=$(cd "$WT" 2>/dev/null && "$PY" tools/sweep_nlooks.py --tf "${TF:-1d}" --json ${horizons:+--horizons ${horizons//,/ }} "${subset[@]}" 2>/dev/null \
    | "$PY" -c "import json,sys; d=json.load(sys.stdin)[0]; $pick" 2>/dev/null)
  case "$derived" in *"already recorded"*) fail "n_looks precheck: $derived"; return 0;; esac
  reason=$(sweep_nlooks_judge "$declared" "$derived") || fail "n_looks precheck: $reason"
}

sweep_preflight() {   # a launch exits at the first refusal; --check reports them all
  local scope="" fc="" reason is_run=no dirty published=no floor_kb workers
  if [ "$RUN" != - ]; then
    scope=$("${PSQL[@]}" "select measured->>'data_gate_scope' from corpus_run where run_id='$RUN'") || fail "corpus_run query"
    fc=$("${PSQL[@]}" "select status from corpus_run_step where run_id='$RUN' and step='feature_complete'")
  fi
  reason=$(sweep_preflight_judge "$MODE" "$scope" "$fc" "$TF") || fail "preflight: $reason"
  case "$MODE" in dry-run|record) reason=$(recorder_args_judge "$@") || fail "preflight: $reason";; esac
  case "$(basename "$WT")" in *-corpus-run-*) is_run=yes;; esac
  dirty=$(git -C "$WT" status --porcelain --untracked-files=no 2>&1 | tr '\n' ' ')
  git -C "$WT" merge-base --is-ancestor HEAD origin/main 2>/dev/null && published=yes
  reason=$(sweep_worktree_judge "$WT" "$is_run" "$dirty" "$published") || fail "worktree: $reason"
  case "$MODE" in dry-run|record) sweep_stored_batches_gate;; esac
  # A reused record starts no job: the floor, the workers and the host gate below guard a job.
  [ "$MODE" != battery ] || battery_reuse_gate
  [ -z "$REUSE" ] || return 0
  if floor_kb=$(apr_floor_kb "$FLOOR_KEY"); then MEM_FLOOR_KB=$floor_kb
  elif [ $? -eq 2 ]; then MEM_FLOOR_KB=0; fail "cannot read $FLOOR_KEY from APR (database unreachable)"
  else MEM_FLOOR_KB=0; fail "$FLOOR_KEY is not an integer from 8 to 512 in APR"; fi   # 0: no second, misleading memory refusal
  if [ "$MODE" = battery ] || [ "$MODE" = e17-battery ]; then
    if workers=$("${PSQL[@]}" "select config_value from config_state where config_key='$WORKERS_KEY'"); then
      WORKERS=$(battery_workers_judge "$workers") || fail "$WORKERS"
    else fail "cannot read $WORKERS_KEY from APR (database unreachable)"; fi   # one refusal, not a second misleading one
  fi
  case "$MODE" in stepm-check|battery|e17-battery) ;; *) hold_continuity_gate "$RUN";; esac   # the stage's hold, unbroken since the pin gate: never taken or released here
  host_gate
  [ -n "$CHECK" ] || log "ic_sweep $MODE${TF:+ --tf $TF} preflight ok: run $RUN worktree $WT head $(git -C "$WT" rev-parse --short=12 HEAD) floor $((MEM_FLOOR_KB / 1048576)) GiB${WORKERS:+ workers $WORKERS}"
}

sweep_preflight "$@"
if [ -n "$CHECK" ]; then scope_gate; refusals_report; exit $?; fi
if [ -n "$REUSE" ]; then log "ic_sweep battery exit=0 run=$RUN reused, no job started (timers untouched)"; exit 0; fi

TF=${TF:-1d}; LABEL=ic_sweep_${MODE//-/_}; OUT=ic_sweep_${MODE}
[ "$TF" = 1d ] || { LABEL=${LABEL}_$TF; OUT=${OUT}_$TF; }   # 1d keeps its names; an intraday job never overwrites them
case "$MODE" in
  dry-run) JOB=("$PY" -m services.ic_sweep_recorder --tf "$TF" --dry-run "$@");;
  record) JOB=("$PY" -m services.ic_sweep_recorder --tf "$TF" "$@");;
  stepm-check) JOB=("$PY" scripts/research/stepm_sweep_scale_check.py "$@");;
  battery) JOB=("$PY" scripts/research/stepm_null_battery.py "$@" --workers "$WORKERS");;
  e17-battery) JOB=("$PY" scripts/research/e17_null_battery.py "$@" --workers "$WORKERS")
    export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1;;   # exported by the launcher, not the caller
esac
cd "$WT" || fail "cd $WT"
[ -z "$REFUSED_RECORD" ] || { set_aside "$REFUSED_RECORD"; set_aside "${REFUSED_RECORD%.json}.partial.jsonl"; }
before=$(wc -l < "$TEMPLOG" 2>/dev/null || echo 0)
GUARDED_STAGE=$LABEL run_guarded "$SCRATCH/${OUT}_${GUARDED_RUN_ID}.out" "${JOB[@]}"
rc=$?
log "ic_sweep $MODE exit=$rc run=$RUN peak_rss_mb=$(peak_rss_mb_since "$TEMPLOG" "$before") output=$SCRATCH/${OUT}_${GUARDED_RUN_ID}.out (timers untouched)"
exit "$rc"
