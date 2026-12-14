#!/usr/bin/env bash
# The counted order after feature_complete (todo 774): the sweep record, then (with --select) the select_books read, then
# the IC measure, which releases the timers on its own clean exit. It sequences ic_sweep_launch.sh and
# ic_measure_launch.sh, which keep every gate of their own; it quiesces and releases nothing itself.
# Ledger before read: the entry named by --ledger-entry must be on origin/main and declare "<tf> n_looks = N", with N
# the vintage's recorded rows of the timeframe, this run's own at the sweep head apart, plus --declared-n-looks. Checked
# before the record.
# A record that does not exit 0 stops here with the hold in place and the measure never starts. A record this launcher
# already finished with the same arguments at the same sweep head is not measured again (a rerun after a failed measure);
# any other arguments run it, and the recorder skips recorded blocks.
# --select <battery_worktree> <record.json>: an accepted battery record already exists, so the selection is read right
# after the record and does not wait for the measure (select_books reads no bars and judges the record itself). It needs
# --last-sessions 1=YYYY-MM-DD,... (the ledger's last stored session of each horizon), which select_books gets with the
# entry's n_looks as --declared-n-looks. A refused
# or failed selection is logged, the measure still runs, and the launcher exits 5. Without --select the battery and
# select_books follow the release by hand.
# Run from the main checkout. docs/foundation/counted-answer-runbook.md.
# Usage: setsid -f bash scripts/ops/record_then_measure_launch.sh <run_id> <key_prefix> <sweep_worktree> [--tf <tf>]
#          --ledger-entry <id> [--select <battery_worktree> <record.json> --last-sessions <h=date,...>]
#          --declared-n-looks <INC> [record job args...]
#        with --check first: the ledger check and both launchers' read-only forms
set -u
unset COLLECT_REFUSALS
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
CHECK=""; if [ "${1:-}" = "--check" ]; then CHECK=1; shift; fi
usage() { echo "usage: record_then_measure_launch.sh [--check] <run_id> <key_prefix> <sweep_worktree> [--tf <tf>] --ledger-entry <id> [--select <battery_worktree> <record.json> --last-sessions <h=date,...>] --declared-n-looks <INC> [record job args...]"; exit 3; }
[ $# -ge 4 ] || usage
RUN=$1; PREFIX=$2; WT=$3; shift 3
echo "$RUN" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || { echo "run id $RUN is not a uuid"; exit 3; }
TF=1d; TF_ARG=(); ENTRY=""; BWT=""; RECORD=""; LAST=""
while [ $# -gt 0 ]; do
  case "$1" in
    --tf) [ $# -ge 2 ] || usage; TF=$2; TF_ARG=(--tf "$TF"); shift 2;;
    --ledger-entry) [ $# -ge 2 ] || usage; ENTRY=$2; shift 2;;
    --select) [ $# -ge 3 ] || usage; BWT=$2; RECORD=$3; shift 3;;
    --last-sessions) [ $# -ge 2 ] || usage; LAST=$2; shift 2;;
    *) break;;
  esac
done
echo "$ENTRY" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}[a-z]*$' || { echo "--ledger-entry <id> is required (the dated entry that declares the look count, e.g. 2026-12-12b)"; exit 3; }
echo "$TF" | grep -qE '^(1d|1h|15m|5m)$' || { echo "timeframe '$TF' is not 1d, 1h, 15m or 5m"; exit 3; }
[ $# -ge 1 ] || usage
SWEEP=$REPO/scripts/ops/ic_sweep_launch.sh
MEASURE=$REPO/scripts/ops/ic_measure_launch.sh
LEDGER=docs/plans/methodology-change-ledger.md
PSQL=(env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc)
VINTAGE_SQL="vintage = (select config_value from config_state where config_key = 'alpha.research.vintage_id')"
COUNTED_SQL="$VINTAGE_SQL and kind in ('evidence', 'book_test', 'pod_book', 'subset_refit')"
TF_SQL="$COUNTED_SQL and spec_path like 'research/sweeps/${TF}_h%'"

[ -n "$CHECK" ] || { : >> "$STATUS"; exec 2>> "$STATUS"; }
refuse() { [ -z "$CHECK" ] || { echo "REFUSED: $*"; exit 3; }; fail "record_then_measure: $*"; }
head=$(git -C "$WT" rev-parse HEAD 2>/dev/null) || refuse "cannot read the head of the sweep worktree $WT"

# ledger_total: the N of "<tf> n_looks = N" in entry $ENTRY on origin/main, empty when absent.
ledger_total() {
  git -C "$REPO" show "origin/main:$LEDGER" \
    | awk -v id="## $ENTRY:" 'index($0, id) == 1 {on=1; print; next} on && /^## /{exit} on {print}' \
    | grep -oE "(^|[^0-9a-z])$TF n_looks = [0-9,]+" | head -1 | grep -oE '[0-9,]+$' | tr -d ,
}
inc=$(job_arg_value --declared-n-looks "$@")
echo "$inc" | grep -qE '^[0-9]+$' || refuse "--declared-n-looks '$inc' is not an integer"
git -C "$REPO" fetch -q origin || refuse "git fetch failed, the ledger on origin/main cannot be read"
total=$(ledger_total)
[ -n "$total" ] || refuse "ledger entry $ENTRY on origin/main declares no '$TF n_looks = N': declare and push it before the record"
# this run's rows at the sweep head are this record's own (a resume), not the base it adds to; an earlier run's at the
# same head are (the same bound as sweep_nlooks --resume-run)
own="code_commit = '$head' and coalesce(started_at >= (select created_at from corpus_run where run_id = '$RUN'), false)"
base=$("${PSQL[@]}" "select count(*) from research_run where $TF_SQL and not ($own)") || refuse "research_run query failed"
[ "$total" = "$((base + inc))" ] || refuse "ledger entry $ENTRY declares $TF n_looks = $total, but $base recorded rows plus --declared-n-looks $inc is $((base + inc))"

if [ -n "$RECORD" ]; then   # everything the selection needs from disk, before the hours of the record
  [ -s "$RECORD" ] || refuse "--select: no battery record at $RECORD"
  echo "$LAST" | grep -qE '^[1-9][0-9]*=[0-9]{4}-[0-9]{2}-[0-9]{2}(,[1-9][0-9]*=[0-9]{4}-[0-9]{2}-[0-9]{2})*$' \
    || refuse "--select needs --last-sessions 1=YYYY-MM-DD,... from the ledger, got '$LAST'"
  RECORD=$(cd "$(dirname "$RECORD")" && pwd)/$(basename "$RECORD")
  dirty=$(git -C "$BWT" status --porcelain --untracked-files=no 2>&1) || refuse "--select: $BWT is not a git checkout"
  [ -z "$dirty" ] && git -C "$BWT" merge-base --is-ancestor HEAD origin/main \
    || refuse "--select: the battery worktree $BWT must be clean and at a commit on origin/main"
fi

if [ -n "$CHECK" ]; then   # NO_RECORD: before the record, the measure's preflight can judge everything but the record
  echo "ledger ok: entry $ENTRY declares $TF n_looks = $total ($base recorded + $inc)"
  rc=0
  bash "$SWEEP" --check "${TF_ARG[@]}" record "$WT" "$RUN" "$@" || rc=$?
  NO_RECORD=1 PREFLIGHT_ONLY=1 bash "$MEASURE" "$RUN" "$PREFIX" || rc=$?
  exit "$rc"
fi

log "record_then_measure: run $RUN ledger $ENTRY declares $TF n_looks = $total ($base recorded + $inc)"
sha=$(printf '%s\0' "$head" "${TF_ARG[@]}" "$@" | sha256sum | cut -c1-16)
DONE="record_then_measure record done run=$RUN args=$sha"
if grep -qF "$DONE" "$STATUS"; then
  log "record_then_measure: run $RUN record with these arguments already done, not measured again"
else
  # the record's own connection workaround (todo 704); the measure runs without it
  PGOPTIONS='-c idle_session_timeout=0' bash "$SWEEP" "${TF_ARG[@]}" record "$WT" "$RUN" "$@"; rc=$?
  [ "$rc" -eq 0 ] || { log "record_then_measure: record exit=$rc run=$RUN; the measure does not start and the timers stay held; fix and run the same command"; exit "$rc"; }
  log "$DONE"
fi
after=$("${PSQL[@]}" "select count(*) from research_run where $TF_SQL") || refuse "research_run query failed; the measure has not started"
[ "$after" = "$total" ] || refuse "after the record the vintage holds $after $TF rows, not the declared $total; the measure has not started and the timers stay held"

# select_read: the counted selection from the battery worktree, read once. A result holds exactly the attempts the ledger
# declares (which the vintage also counts: a stray row would widen the universe and the two still agree with each other)
# and no stored session at or after oos_start. A rerun of this launcher does not read again: it repeats the verdict.
select_read() {
  local out attempts counted last oos key prior
  key="record_then_measure select read run=$RUN record=$(sha256sum "$RECORD" | cut -c1-16)"
  prior=$(grep -F "$key " "$STATUS" | tail -1)
  if [ -n "$prior" ]; then
    log "record_then_measure: the selection was already read, not read again: ${prior#*"$key "}"
    case "$prior" in *" verdict=ok "*) return 0;; *) return 1;; esac
  fi
  # no read at all on a vintage that does not hold the declared count
  counted=$("${PSQL[@]}" "select count(*) from research_run where $COUNTED_SQL")
  [ "$counted" = "$total" ] \
    || { log "record_then_measure: the vintage counts '$counted' attempts, the ledger declares $total: the selection is not read"; return 1; }
  out=$REPO/logs/lead/sweep_selection_${TF}_$(date -u +%Y%m%dT%H%M%SZ).json
  mkdir -p "${out%/*}"
  ( cd "$BWT" && PYTHONPATH="$BWT" "$PY" scripts/research/select_books.py --battery "$RECORD" \
      --declared-n-looks "$total" --last-sessions "$LAST" ) > "$out" 2> "${out%.json}.err" \
    || { log "record_then_measure: select_books refused or failed: $(tail -1 "${out%.json}.err" | cut -c1-200)"; return 1; }
  attempts=$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['attempts'])" "$out")
  last=$("${PSQL[@]}" "select max(s) from research_run_series rs join research_run r using (run_id), unnest(rs.sessions) s where r.$VINTAGE_SQL")
  oos=$("${PSQL[@]}" "select config_value from config_state where config_key = 'alpha.validation.oos_start'"); oos=${oos%%T*}
  if [ "$attempts" != "$total" ]; then
    log "$key verdict=bad out=$out"
    log "record_then_measure: $out holds '$attempts' attempts, the ledger declares $total: not the counted answer"; return 1
  fi
  if [ -z "$last" ] || [ -z "$oos" ] || ! [[ "$last" < "$oos" ]]; then
    log "$key verdict=bad out=$out"
    log "record_then_measure: the last stored session '$last' is not before oos_start '$oos': not the counted answer"; return 1
  fi
  log "$key verdict=ok out=$out commit=$(git -C "$BWT" rev-parse --short=12 HEAD) attempts=$attempts last_session=$last"
}
selected=0
if [ -n "$RECORD" ]; then select_read || selected=5
else log "record_then_measure: no --select: the battery and select_books follow the release"; fi

env -u PGOPTIONS bash "$MEASURE" "$RUN" "$PREFIX"; rc=$?
log "record_then_measure: measure exit=$rc run=$RUN selection_exit=$selected"
[ "$rc" -ne 0 ] || rc=$selected
exit "$rc"
