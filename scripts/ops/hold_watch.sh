#!/usr/bin/env bash
# Hold watcher: judges a corpus run's timer hold every 10 minutes with the same gate the launchers use (hold_continuity_gate,
# todo 713), so a break in the middle of a long step (a hand canonical write, a timer fire, a derivation batch) shows within
# minutes, not when the sweep recorder or the IC measure refuses. Read-only: it never releases, starts or edits anything.
# Usage: setsid -f bash scripts/ops/hold_watch.sh <run_id> >/dev/null 2>&1 < /dev/null   (arm at the run's pin gate)
#        bash scripts/ops/hold_watch.sh --dry <run_id>    one pass to stdout, no file written; exit 0 ok or ended,
#                                                          1 lapsed, 2 not judgeable (no pin gate yet, or unreadable)
# Each pass logs one line to logs/lead/hold-watch-<run8>.log: OK, LAPSED (a proven lapse: the gate's exact refusal plus the first evidence row:
# the journal entry, the bar_derivation_batch or the ohlcv_load row), WAITING (no completed pin gate yet), UNREADABLE (the
# database or journal could not be read: not a proven lapse, so no marker), AT_RISK (any other refusal, such as a systemctl read
# that failed: no marker) or ENDED. The first LAPSED also writes
# logs/lead/HOLD_LAPSED-<run8>; logging continues. The watcher exits on its own when the run's ic_measure has completed or the
# run is marked failed or completed, or after HOLD_WATCH_MAX_H hours (default 96; the run is then abandoned or the watcher stale: it logs
# ENDED with that reason), or the quiesce record is gone and the gate finds the hold intact (a release before the ic_measure ends is a lapse, so it is judged). HOLD_WATCH_DIR, HOLD_WATCH_INTERVAL_S and QUIESCE_RECORD are test seams.
set -u
DRY=""; [ "${1:-}" = "--dry" ] && { DRY=1; shift; }
RUN=${1:-}
[[ $RUN =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] || { echo "hold_watch: '$RUN' is not a run uuid" >&2; exit 2; }
export COLLECT_REFUSALS=1   # the gate records its refusal and returns; log() prints; nothing is written to the status file
. "$(dirname "${BASH_SOURCE[0]}")/guarded_run_common.sh"
RUN8=${RUN:0:8}
DIR=${HOLD_WATCH_DIR:-$REPO/logs/lead}
LOGFILE=$DIR/hold-watch-$RUN8.log; MARKER=$DIR/HOLD_LAPSED-$RUN8
QUIESCE_RECORD=${QUIESCE_RECORD:-$REPO/logs/corpus_rerun_quiesce.json}
INTERVAL_S=${HOLD_WATCH_INTERVAL_S:-600}
MAX_S=$(( ${HOLD_WATCH_MAX_H:-96} * 3600 )); STARTED_S=$SECONDS   # a watcher never outlives an abandoned run
psqlc() { PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAF' ' -c "$1"; }

# The first row that proves the lapse the gate counted, from the same windows the gate uses (the pin gate's start).
lapse_evidence() {
  local reason=$1 ev="" nb=0 nl=0
  # the gate's message counts both kinds ("N bar_derivation_batch rows and M canonical ohlcv_load rows"): name only the nonzero
  [[ $reason =~ ([0-9]+)\ bar_derivation_batch\ rows\ and\ ([0-9]+)\ canonical ]] && { nb=${BASH_REMATCH[1]}; nl=${BASH_REMATCH[2]}; }
  case $reason in
    *bar_derivation_batch*) [ "$nb" -gt 0 ] && ev=$(psqlc "SELECT 'bar_derivation_batch ' || b.batch_id || ' stage=' || b.stage || ' started=' || b.started_at, 0 AS evidence_batch
      FROM bar_derivation_batch b, corpus_run_step s WHERE s.run_id = '$RUN' AND s.step = 'pin_gate' AND s.status = 'completed'
      AND (b.started_at >= s.started_at OR b.finished_at >= s.started_at) ORDER BY b.started_at LIMIT 1" 2>/dev/null | sed 's/ 0$//');;
  esac
  case $reason in
    *ohlcv_load*) [ "$nl" -gt 0 ] && ev+="${ev:+; }$(psqlc "SELECT 'ohlcv_load ' || l.load_id || ' ' || l.symbol || ' caller=' || l.caller || ' at=' || l.loaded_at, 0 AS evidence_load
      FROM ohlcv_load l, corpus_run_step s WHERE s.run_id = '$RUN' AND s.step = 'pin_gate' AND s.status = 'completed'
      AND l.loaded_at >= s.started_at AND l.destination <> 'raw' ORDER BY l.loaded_at LIMIT 1" 2>/dev/null | sed 's/ 0$//')";;
  esac
  # a journal lapse already carries its first entry in the gate's message
  echo "${ev:-see the refusal}"
}

# One judgement. Sets STATE (OK WAITING LAPSED UNREADABLE ENDED) and BODY (the line's text), in this shell.
hold_watch_pass() {
  local done_n rc reason gone
  REFUSALS=()
  if done_n=$(psqlc "SELECT count(*) AS ic_measure_completed FROM corpus_run_step WHERE run_id = '$RUN' AND step = 'ic_measure' AND status = 'completed'" 2>/dev/null) \
      && [ "${done_n:-0}" -gt 0 ] 2>/dev/null; then STATE=ENDED; BODY="the run's ic_measure has completed"; return; fi
  run_status=$(psqlc "SELECT status AS run_status FROM corpus_run WHERE run_id = '$RUN'" 2>/dev/null)
  case $run_status in failed|completed) STATE=ENDED; BODY="the run is $run_status"; return;; esac
  if [ $((SECONDS - STARTED_S)) -ge "$MAX_S" ]; then
    STATE=ENDED; BODY="the watcher reached its lifetime of ${HOLD_WATCH_MAX_H:-96} h with the run still started (abandoned?): re-arm it if the run is live"; return; fi
  # A release before the ic_measure completed is a lapse (it starts the timers, then deletes the record last), so a missing
  # record is judged by the gate too; only a gate that finds nothing wrong makes it an end.
  gone=""; [ -e "$QUIESCE_RECORD" ] || gone=1
  hold_continuity_gate "$RUN" > /dev/null; rc=$?
  if [ "$rc" -eq 0 ] && [ "${#REFUSALS[@]}" -eq 0 ] && [ -n "$gone" ]; then
    STATE=ENDED; BODY="no quiesce record ($QUIESCE_RECORD): the timers were released"; return; fi
  if [ "$rc" -eq 0 ] && [ "${#REFUSALS[@]}" -eq 0 ]; then STATE=OK; BODY="held since the pin gate: no journal entry, derivation batch or canonical load"; return; fi
  reason=${REFUSALS[0]:-the gate returned $rc without a reason}
  case $reason in
    *"has no completed pin_gate step"*) STATE=WAITING; BODY=$reason;;
    *"query failed"*|*"cannot be read"*|*"cannot read"*|*"holds nothing before"*|*"not a uuid"*) STATE=UNREADABLE; BODY=$reason;;
    # only the gate's proven lapses end "start a new run"; any other refusal (a systemctl read that failed, a pinned-timer
    # mismatch) is AT_RISK: logged, no marker, never a proven lapse
    *"start a new run"*) STATE=LAPSED; BODY="$reason | evidence: $(lapse_evidence "$reason")";;
    *) STATE=AT_RISK; BODY=$reason;;
  esac
}

emit() {   # one line to the log (stdout only in a dry run); the marker on a first lapse
  local line; line="$(date -u +%FT%TZ) hold-watch $RUN8: $STATE $1"
  if [ -n "$DRY" ]; then echo "$line"; return; fi
  mkdir -p "$DIR"; echo "$line" | tee -a "$LOGFILE"
  [ "$STATE" != LAPSED ] || [ -e "$MARKER" ] || echo "$line" > "$MARKER"
}

hold_watch_main() {
  while :; do
    hold_watch_pass
    emit "$BODY"
    [ "$STATE" != ENDED ] || exit 0
    if [ -n "$DRY" ]; then case $STATE in OK) exit 0;; LAPSED|AT_RISK) exit 1;; *) exit 2;; esac; fi
    sleep "$INTERVAL_S"
  done
}
[ "${BASH_SOURCE[0]}" != "$0" ] || hold_watch_main
