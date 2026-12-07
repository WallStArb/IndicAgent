#!/usr/bin/env bash
# The combined-feature book's member-set resolver in the heavy slot (todo 442, plan 2 section 4.4 step 3.1). The resolver
# probes the feature table once per candidate column for a stored 1d row (presence only, no value: not a look), a
# full-table scan each, so it runs like every other heavy read: host_gate (one heavy job, database contention, the
# nightly window, the DIMM and memory gates), then run_guarded (watchdog, RSS log, run-exit line), in one user scope.
# scripts/ops/heavy_jobs.txt lists it, so no other guarded launch starts beside it; the resolver refuses its database
# reads unless run_guarded started it with this launcher's stage label (GUARDED_STAGE=member_set).
# It runs in the plan 2 batch worktree before the batch lands, so the worktree need not be on origin/main (the file it
# writes is committed into the batch and reviewed there); its tracked files must be clean.
# Usage: setsid -f bash scripts/ops/member_set_launch.sh <batch_worktree> <capture.json>
#   <capture.json> is scripts/research/capture_member_memory.py's output (the resolver reads its member_memory_sessions).
# The member-set file lands at <batch_worktree>/research/certificates/e17_member_set_ridge_multi.json.
set -u
unset COLLECT_REFUSALS   # an inherited value would make every fail() return
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"

# member_set_worktree_judge <worktree> <dirty_tracked> <capture>: pure; the job's checkout exists with clean tracked files
# and the capture file exists.
member_set_worktree_judge() {
  [ -n "$1" ] && [ -d "$1" ] || { echo "no batch worktree '$1'"; return 1; }
  [ -z "$2" ] || { echo "$1 has uncommitted tracked changes: $2"; return 1; }
  [ -f "$3" ] || { echo "no capture file '$3'"; return 1; }
}

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0     # sourced by a test: functions only

WT=${1:?batch worktree}; CAPTURE=${2:?capture json}
WT=$(cd "$WT" 2>/dev/null && pwd || echo "$WT")
CAPTURE=$(realpath -m "$CAPTURE")
: >> "$STATUS"; exec 2>> "$STATUS"
run_resource_scope bash "$0" "$WT" "$CAPTURE"   # the whole launcher in one user scope (todo 681)

dirty=$(git -C "$WT" status --porcelain --untracked-files=no 2>&1 | tr '\n' ' ')
reason=$(member_set_worktree_judge "$WT" "$dirty" "$CAPTURE") || fail "worktree: $reason"
host_gate
log "member_set preflight ok: worktree $WT head $(git -C "$WT" rev-parse --short=12 HEAD) capture $CAPTURE"
cd "$WT" || fail "cd $WT"
OUT=$SCRATCH/member_set_${GUARDED_RUN_ID}.out
GUARDED_STAGE=member_set run_guarded "$OUT" "$PY" scripts/research/resolve_combined_member_set.py "$CAPTURE"
rc=$?
log "member_set exit=$rc output=$OUT"
exit "$rc"
