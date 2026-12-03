#!/usr/bin/env bash
# D7 equivalence replay launcher (todo 702): scripts/ops/bars/ops_d7_refactor_equivalence.py under the guarded-run gates.
# The replay is read only (two repeatable-read read-only sessions, no write path) but it is a heavy job by the slot rule:
# database reads count, and `ops_d7_refactor_equivalence` is in scripts/ops/heavy_jobs.txt, so host_gate refuses a start
# beside another heavy job and any later guarded launch refuses beside this one. The full proof (--reports all) takes about
# 8 to 15 h (estimated; none completed), the 1d half about 40 min per run (measured 2026-11-30).
#   run     a new replay; refuses when <label>.json exists (a finished proof is never overwritten)
#   resume  the same command after a stop (--resume): keeps the finished runs in <label>.json and replays the rest from the
#           stored runs at or before the newest replayed window, so a D7 that ran since the stop does not shift the set
# It starts only when no counted corpus run is between its pin gate and its completed ic_measure (the sweep's window: the
# slot is the chain's until the IC measure exits, then the recorder's), unless D7_REPLAY_SLOT_ACK=<run id of each such run>
# names it as not live (an abandoned run stays 'started'); the ack is logged. The replay never quiesces or releases a timer,
# and is not run through `systemctl start indicagent-bar-reconciliation-audit`, which lapses a hold.
# The job runs in <worktree>, a detached worktree whose tracked files are clean and whose HEAD is an ancestor of origin/main:
# its services/bar_reconciliation_audit.py is the module under proof, the old one is read from git (--old-ref). Run this
# script from the main checkout. The output is logs/d7_replay/<label>.json, written after every run.
# Usage: setsid -f bash scripts/ops/d7_replay_launch.sh <run|resume> <worktree> <label> [replay args: --runs N --reports 1d|all --old-ref REF]
#        bash scripts/ops/d7_replay_launch.sh --check <run|resume> <worktree> <label> (every refusal, read-only)
# Stop: kill -TERM -<launcher pgid> (the launcher stops the job's group and logs it); resume with the same arguments.
# The MemAvailable floor is the sweep's synthetic floor (infra.run_guarded.mem_floor_gib.ic_sweep, migration 626): the replay
# holds both modules in one process, about 1.6 GB (estimated).
# Runbook: logs/lead/prep-702-replay.md; gates and stop procedure: docs/operations/guarded-run-runbook.md.
set -u
CHECK=""; unset COLLECT_REFUSALS   # set here on --check only: an inherited value would make every fail() return
if [ "${1:-}" = "--check" ]; then CHECK=1; COLLECT_REFUSALS=1; shift; fi   # before sourcing: collect mode reads it there
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
FLOOR_KEY=infra.run_guarded.mem_floor_gib.ic_sweep
OUT_DIR=$REPO/logs/d7_replay
PSQL=(env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc)   # the password reaches psql only

# replay_args_judge <mode> <label> <out_exists>: pure; prints the reason and returns 1 on a bad mode, label or output state.
replay_args_judge() {
  local mode=$1 label=$2 exists=$3
  case "$mode" in run|resume) ;; *) echo "mode '$mode' is not run or resume"; return 1;; esac
  [[ $label =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$ ]] || { echo "label '$label' is not 1 to 64 of letters, digits, _ and -"; return 1; }
  case "$mode:$exists" in
    run:yes) echo "logs/d7_replay/$label.json exists: a replay is never overwritten; resume it or pick a new label"; return 1;;
    resume:no) echo "logs/d7_replay/$label.json does not exist: nothing to resume"; return 1;;
  esac
}

# replay_slot_judge <open_runs> <ack>: pure. open_runs is the space-separated ids of corpus runs between a completed pin gate
# and a completed ic_measure; ack the ids the caller names as not live. Prints the reason and returns 1 for an unacknowledged one.
replay_slot_judge() {
  local open=$1 ack=$2 id
  for id in $open; do
    case " $ack " in *" $id "*) continue;; esac
    echo "corpus run $id is between its pin gate and its ic_measure: the heavy slot is its (set D7_REPLAY_SLOT_ACK=$id only if the run is abandoned)"
    return 1
  done
}

# replay_worktree_judge <worktree> <dirty_tracked> <published>: the job's checkout is a clean, published worktree.
replay_worktree_judge() {
  local wt=$1 dirty=$2 published=$3
  [ -n "$wt" ] && [ -d "$wt" ] || { echo "no worktree '$wt'"; return 1; }
  [ -z "$dirty" ] || { echo "$wt has uncommitted tracked changes: $dirty"; return 1; }
  [ "$published" = yes ] || { echo "$wt HEAD is not an ancestor of origin/main; run at a pushed commit"; return 1; }
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0     # sourced by a test: functions only

MODE=${1:?mode run|resume}; WT=${2:?worktree}; LABEL=${3:?label}; shift 3
WT=$(cd "$WT" 2>/dev/null && pwd || echo "$WT")
OUT=$OUT_DIR/$LABEL.json
exists=no; [ -e "$OUT" ] && exists=yes
reason=$(replay_args_judge "$MODE" "$LABEL" "$exists") || { echo "$reason"; exit 3; }
GUARDED_RUN_ID=d7replay_${LABEL}   # a validated label names the gauges
[ -n "$CHECK" ] || { mkdir -p "$OUT_DIR"; : >> "$STATUS"; exec 2>> "$STATUS"; run_resource_scope bash "$0" "$MODE" "$WT" "$LABEL" "$@"; }

replay_preflight() {   # a launch exits at the first refusal; --check reports them all
  local reason dirty published=no floor_kb open
  dirty=$(git -C "$WT" status --porcelain --untracked-files=no 2>&1 | tr '\n' ' ')
  git -C "$WT" merge-base --is-ancestor HEAD origin/main 2>/dev/null && published=yes
  reason=$(replay_worktree_judge "$WT" "$dirty" "$published") || fail "worktree: $reason"
  if floor_kb=$(apr_floor_kb "$FLOOR_KEY"); then MEM_FLOOR_KB=$floor_kb
  elif [ $? -eq 2 ]; then MEM_FLOOR_KB=0; fail "cannot read $FLOOR_KEY from APR (database unreachable)"
  else MEM_FLOOR_KB=0; fail "$FLOOR_KEY is not an integer from 8 to 512 in APR"; fi   # 0: no second, misleading memory refusal
  if open=$("${PSQL[@]}" "select coalesce(string_agg(r.run_id::text, ' '), '') from corpus_run r
      where exists (select 1 from corpus_run_step s where s.run_id = r.run_id and s.step = 'pin_gate' and s.status = 'completed')
        and not exists (select 1 from corpus_run_step s where s.run_id = r.run_id and s.step = 'ic_measure' and s.status = 'completed')
        and r.status = 'started'"); then
    reason=$(replay_slot_judge "$open" "${D7_REPLAY_SLOT_ACK:-}") || fail "slot: $reason"
    [ -z "$open" ] || [ -n "$CHECK" ] || log "d7_replay slot ack for: ${D7_REPLAY_SLOT_ACK:-} (open runs: $open)"
  else fail "cannot read the open corpus runs (database unreachable)"; fi
  host_gate
  [ -n "$CHECK" ] || log "d7_replay $MODE preflight ok: label $LABEL worktree $WT head $(git -C "$WT" rev-parse --short=12 HEAD) floor $((MEM_FLOOR_KB / 1048576)) GiB"
}

replay_preflight
if [ -n "$CHECK" ]; then scope_gate; refusals_report; exit $?; fi

JOB=("$PY" -m scripts.ops.bars.ops_d7_refactor_equivalence --report "$OUT" "$@")
[ "$MODE" != resume ] || JOB+=(--resume)
cd "$WT" || fail "cd $WT"
before=$(wc -l < "$TEMPLOG" 2>/dev/null || echo 0)
GUARDED_STAGE=d7_replay run_guarded "$SCRATCH/d7_replay_${LABEL}.out" "${JOB[@]}"
rc=$?
log "d7_replay $MODE exit=$rc label=$LABEL peak_rss_mb=$(peak_rss_mb_since "$TEMPLOG" "$before") output=$SCRATCH/d7_replay_${LABEL}.out report=$OUT (timers untouched)"
exit "$rc"
