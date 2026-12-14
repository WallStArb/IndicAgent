#!/usr/bin/env bash
# Corpus pilot launcher: quiesce -> new run (data-gate scope 1d or all) -> pilot under the DIMM watchdog and RSS log;
# once the run's pin gate has completed the timers stay held for the run on every exit (todo 718), and
# any earlier failure releases only a hold this launch took. See docs/operations/guarded-run-runbook.md.
# Usage: setsid -f bash corpus_pilot.sh [--scope 1d|all] [--horizon YYYY-MM-DD] <expected_rebuild_code_key_prefix> [commit_sha]
#        setsid -f bash corpus_pilot.sh --resume <run_id>   (same run, same pin; quiesces again, a repeat keeps the first record)
#        bash corpus_pilot.sh --check [--scope 1d|all] [--horizon YYYY-MM-DD] [--resume <run_id>]   (every refusal a launch would meet, read-only, at once)
# --scope is the new run's data-gate scope (`--data-gate-scope` of services.corpus_rerun --new-run), default 1d; `all`
# gates the 1d and the 5m term and adds the intraday pilot unit. A resumed run keeps the scope it recorded, so --scope
# with --resume refuses. The scope reaches the launcher's re-exec into its user scope through DATA_GATE_SCOPE.
# --horizon is the new run's exclusive data end (`--horizon` of --new-run), required at scope `all`: the runner's default
# moves with the launch month and would re-key the completed 1d units. A resumed run keeps the one it recorded. It
# reaches the re-exec through DATA_HORIZON.
# Preconditions: block 2 compare IDENTICAL in the status file; memtester_clean present; no heavy job live.
# infra.feature_factory.workers is an ops tunable (not in the run's apr_hash): any count inside its config_schema
# bounds launches or resumes, so a thermal step down needs no code change (todo 760).
set -u
CHECK=""; unset COLLECT_REFUSALS   # set here on --check only: an inherited value would make every fail() return
if [ "${1:-}" = "--check" ]; then CHECK=1; COLLECT_REFUSALS=1; shift; fi   # before sourcing: collect mode reads it there
# the argument is the only interface: a DATA_GATE_SCOPE inherited from the caller's shell is dropped, except on the
# launcher's own re-exec into its user scope (RUN_RESOURCE_REEXEC=1), which carries the value the first pass parsed
[ "${RUN_RESOURCE_REEXEC:-}" = 1 ] || unset DATA_GATE_SCOPE DATA_GATE_SCOPE_GIVEN DATA_HORIZON
while :; do
  case "${1:-}" in
    --scope)
      [ $# -ge 2 ] || { echo "--scope needs a value: 1d or all" >&2; exit 3; }
      DATA_GATE_SCOPE=$2; DATA_GATE_SCOPE_GIVEN=1; shift 2;;
    --horizon)
      [ $# -ge 2 ] && [ "$(date -u -d "$2" +%F 2>/dev/null)" = "$2" ] \
        || { echo "--horizon needs a date as YYYY-MM-DD, got '${2:-}'" >&2; exit 3; }
      DATA_HORIZON=$2; shift 2;;
    *) break;;
  esac
done
DATA_GATE_SCOPE=${DATA_GATE_SCOPE:-1d}
DATA_HORIZON=${DATA_HORIZON:-}
case "$DATA_GATE_SCOPE" in 1d|all) ;; *) echo "--scope must be 1d or all, got '$DATA_GATE_SCOPE'" >&2; exit 3;; esac
export DATA_GATE_SCOPE DATA_GATE_SCOPE_GIVEN DATA_HORIZON   # the re-executed launcher reads them, not its arguments
. "$(dirname "$0")/guarded_run_common.sh"
[ -n "$CHECK" ] || { : >> "$STATUS"; exec 2>> "$STATUS"; run_resource_scope bash "$0" "$@"; }   # a check writes nothing, not even the status file; the launcher then runs in one user scope (todo 681)
CR="$PY -m services.corpus_rerun"
cd "$REPO" || fail "cd repo"
# Once the run's pin gate has completed, the timers belong to the run on every exit (todo 718): the pin
# gate opens the hold that hold_continuity_gate judges, and a release would lapse it, so the sweep and
# the IC measure would refuse the run. The hold ends only at the IC measure's clean exit or an
# operator's --release when the run is abandoned. Before that (no run, or a data or pin gate refusal)
# no hold window exists, and release_own applies.
held_by_run() {
  local resume=""; [ "$1" -eq 0 ] || resume="; resume the pilot with: bash scripts/ops/corpus_pilot.sh --resume $RUN"
  log "timers held by run $RUN (pilot exit=$1): released by the run's IC measure (ic_measure_launch.sh), or by $CR --release if the run is abandoned$resume"
}
# A failure before the run's pin gate completes releases only a hold this launch took. A quiesce record
# that exists before this launch's own --quiesce belongs to an earlier window (an earlier run's, for a
# successor run inside it, 2026-11-30; or this run's own, held because its pin-gate status was unreadable): its timers are
# Persistent, so releasing them here would fire every missed run at once inside that window.
QUIESCE_RECORD="$REPO/logs/corpus_rerun_quiesce.json"
PRIOR_HOLD=""; [ -e "$QUIESCE_RECORD" ] && PRIOR_HOLD=1
release_own() {
  if [ -n "$PRIOR_HOLD" ]; then
    log "timers held: the hold predates this launch ($QUIESCE_RECORD existed before its quiesce), so this launcher does not release it"
  else
    if $CR --release >> "$STATUS" 2>&1; then log "timers released"; else log "timer release FAILED (above); release by hand: $CR --release"; fi
  fi
}
# After the pilot step exits (new run and resume alike): a data or pin gate refusal opened no hold
# window, so release a hold this launch took and let the nightly deliver what the gate wants; a
# completed pin gate, or an unreadable answer, holds (a wrong release lapses a run, a wrong hold only
# waits for an operator).
after_pilot() {
  local pinned
  pinned=$(pin_gate_completed "$RUN" 2>/dev/null) || pinned=""
  if [ "$pinned" = 0 ]; then
    log "run $RUN has no completed pin gate (pilot exit=$1), so no hold window opened; fix the cause, then: bash scripts/ops/corpus_pilot.sh --resume $RUN"
    release_own
  else
    [ -n "$pinned" ] || log "cannot read run $RUN's pin gate status; holding"
    held_by_run "$1"
  fi
}
RESUME=""
if [ "${1:-}" = "--resume" ]; then RESUME=${2:?run id}; elif [ -z "$CHECK" ]; then EXPECT=${1:?expected rebuild_code_key prefix}; COMMIT=${2:-}; fi
[ -z "$RESUME" ] || [ -z "${DATA_GATE_SCOPE_GIVEN:-}" ] || fail "--scope applies to a new run; run $RESUME keeps the scope it recorded"
[ -z "$RESUME" ] || [ -z "$DATA_HORIZON" ] || fail "--horizon applies to a new run; run $RESUME keeps the horizon it recorded"
# refused here, before any quiesce; the runner refuses it too
[ -n "$RESUME" ] || [ "$DATA_GATE_SCOPE" = 1d ] || [ -n "$DATA_HORIZON" ] \
  || fail "--scope $DATA_GATE_SCOPE needs --horizon YYYY-MM-DD: the default horizon moves with the launch month and re-keys every completed 1d unit (pass corpus_run.horizon of the run that built them)"

block2_gate
apr_int infra.feature_factory.workers ff_workers   # ops tunable: any count inside its schema bounds (todo 760)
# The run pins the IC block width in its apr_hash at --new-run and ic_measure_launch.sh refuses any other width (todo 471);
# a wrong value found there costs a repeat of stage_1d, so the pilot refuses at minute zero. Keep in step with WIDTH_RULED there.
apr_value_gate alpha.ic.feature_block_columns 16 "the run pins it; ic_measure_launch.sh refuses any other width"
FLOOR_KEY=infra.run_guarded.mem_floor_gib.pilot   # migration 631; the shared 40 GiB default was sized for 16-worker batteries
if floor_kb=$(apr_floor_kb "$FLOOR_KEY"); then MEM_FLOOR_KB=$floor_kb
elif [ $? -eq 2 ]; then MEM_FLOOR_KB=0; fail "cannot read $FLOOR_KEY from APR (database unreachable)"
else MEM_FLOOR_KB=0; fail "$FLOOR_KEY is not an integer from 8 to 512 in APR"; fi   # 0: no second, misleading memory refusal
host_gate
# host_gate also refuses inside the 01:00 to 05:00Z nightly window and while a blocking timer's service runs
if [ -n "$RESUME" ]; then run_preflight "$RESUME"; else verdict_preflight; fi   # todo 720
if [ -n "$CHECK" ]; then   # the run-side checks: the same gates the launch meets (services/corpus_rerun_check.py)
  scope_gate
  if [ -n "$RESUME" ]; then
    WT="$(dirname "$REPO")/$(basename "$REPO")-corpus-run-$RESUME"
    if [ -d "$WT" ]; then (cd "$WT" && $PY -m services.corpus_rerun --run-id "$RESUME" --check) || fail "services.corpus_rerun --check refused (above)"
    else fail "no worktree $WT for run $RESUME"; fi
  else
    # the check plans batch keys from the checked-out code while the launch pulls first: a stale checkout
    # would plan the old pin's keys, see the old run's units as adopted and pass (read-only: no fetch). It
# checks the default commit (origin/main); a launch given a commit_sha pins that commit instead.
    head=$(git rev-parse HEAD 2>/dev/null); remote=$(git ls-remote origin refs/heads/main 2>/dev/null | cut -f1)
    { [ -n "$remote" ] && [ "$head" = "$remote" ]; } || fail "main checkout HEAD ${head:-unknown} is not origin/main ${remote:-unreadable}: pull, then check"
    [ -z "$(git status --porcelain --untracked-files=no 2>/dev/null)" ] || fail "main checkout has uncommitted tracked edits: the check would plan keys from code the launch does not pin"
    $CR --new-run --check --data-gate-scope "$DATA_GATE_SCOPE" ${DATA_HORIZON:+--horizon "$DATA_HORIZON"} || fail "services.corpus_rerun --new-run --check refused (above)"
  fi
  refusals_report
  exit $?
fi
if [ -n "$RESUME" ]; then
  RUN=$RESUME; GUARDED_RUN_ID=$RUN   # the run id is validated as a uuid just below
  WT="$(dirname "$REPO")/$(basename "$REPO")-corpus-run-$RUN"
  [ -d "$WT" ] || fail "no worktree $WT for run $RUN"
  echo "$RUN" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || fail "run id $RUN is not a uuid"
  recorded=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc "select code_commit from corpus_run where run_id='$RUN'")
  [ -n "$recorded" ] || fail "no corpus_run row for $RUN"
  head_now=$(git -C "$WT" rev-parse HEAD)
  [ "$head_now" = "$recorded" ] || fail "worktree HEAD $head_now is not the run's recorded code_commit $recorded"
  log "pilot resume preflight ok: run $RUN"
  # a gate refusal may have released the timers: quiesce again (a repeat keeps the first record)
  log "quiesce"; $CR --quiesce >> "$STATUS" 2>&1 || { log "quiesce failed"; release_own; fail "quiesce failed"; }
  cd "$WT" || { release_own; fail "cd worktree"; }
  GUARDED_STAGE=pilot run_guarded "$REPO/logs/corpus_pilot_${RUN}_resume.out" "$PY" -m services.corpus_rerun --run-id "$RUN" --through pilot
  rc=$?; log "pilot resume exit=$rc run=$RUN (rss_mb per 20 s is in $TEMPLOG)"
  cd "$REPO" || exit 3
  after_pilot "$rc"
  exit "$rc"
fi
git fetch -q origin && git pull -q --ff-only || fail "main checkout not fast-forwardable"
SHA=${COMMIT:-$(git rev-parse HEAD)}
# The key is read from a checkout of the commit the run pins, not from the main checkout: with a commit_sha argument that
# is not main's HEAD the main checkout's key is another commit's. The throwaway worktree is removed before any exit path.
CHK=$(mktemp -u "$REPO-keychk.XXXXXX")
git worktree add -q --detach "$CHK" "$SHA" || fail "cannot check out $SHA to read its rebuild_code_key"
key=$(cd "$CHK" && $PY -c "import sys; sys.path.insert(0,'.'); from services.backfill_feature_factory import rebuild_code_key; print(rebuild_code_key())")
key_rc=$?
git worktree remove --force "$CHK" 2>/dev/null || rm -rf "$CHK"; git worktree prune
[ "$key_rc" = 0 ] || fail "rebuild_code_key failed at $SHA"
case "$key" in "$EXPECT"*) ;; *) fail "rebuild_code_key $key does not start with $EXPECT; the pin would not match the plan";; esac
log "pilot preflight ok: commit $SHA code key ${key:0:12} data-gate scope $DATA_GATE_SCOPE horizon ${DATA_HORIZON:-default}"


log "quiesce"; $CR --quiesce >> "$STATUS" 2>&1 || { log "quiesce failed"; release_own; fail "quiesce failed"; }
out=$($CR --new-run --data-gate-scope "$DATA_GATE_SCOPE" ${DATA_HORIZON:+--horizon "$DATA_HORIZON"} --commit "$SHA" 2>&1) || { echo "$out" >> "$STATUS"; release_own; fail "new-run failed"; }
echo "$out" >> "$STATUS"
RUN=$(echo "$out" | grep -oE '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}' | head -1)
[ -n "$RUN" ] || { release_own; fail "no run id in the new-run output"; }
GUARDED_RUN_ID=$RUN   # matched the uuid pattern above
WT="$(dirname "$REPO")/$(basename "$REPO")-corpus-run-$RUN"
log "run $RUN worktree $WT"

cd "$WT" || { release_own; fail "cd worktree"; }
GUARDED_STAGE=pilot run_guarded "$REPO/logs/corpus_pilot_$RUN.out" "$PY" -m services.corpus_rerun --run-id "$RUN" --through pilot
rc=$?; log "pilot exit=$rc run=$RUN (rss_mb per 20 s is in $TEMPLOG)"
cd "$REPO" || exit 3
after_pilot "$rc"
exit "$rc"
