#!/usr/bin/env bash
# ExecCondition guard for a read-only nightly timer unit (lead e2, 2026-12-05): the unit must not start while a heavy
# job holds the host's one heavy slot, because the audit's 3 to 5 h run held a chain's tier load idle twice (2026-12-04
# 14:59Z, 2026-12-05 08:40Z). Usage: timer_defer_if_heavy.sh <unit-name> [<stamp-file>]
#
# Exit 0 starts the unit. Exit 1 makes systemd mark the run skipped, not failed (ExecCondition: 1 to 254 is "condition
# false"; 255, a signal or a failed exec is a failure and stays loud). Every path that cannot prove the slot is free
# exits 1, so the guard fails closed: an unreadable heavy_jobs.txt, a missing tools/proc.py, a failed regex build.
# A deferral appends one line to logs/lead/timer_defer.log (tools/harness_signals.py counts them in the snapshot).
# The timer carries several OnCalendar times. <stamp>.started holds the UTC date this guard let a run start; the unit's
# ExecStartPost copies it to <stamp>.ok on success and ExecStopPost to <stamp>.failed otherwise. Either file holding
# today's date makes the later retries no-ops (a run that crosses midnight stamps its start day, and a crashing audit
# is not retried all day), so a skipped 06:00Z run is retried until one runs.
# Guard only read-only audits: never the Alpaca nightly (04:40Z capture) and never the derivations.
set -u
REPO=${DEFER_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}
unit=${1:?usage: timer_defer_if_heavy.sh <unit-name> [<stamp-file>]}
stamp=${2:-}
LOG=${DEFER_LOG:-$REPO/logs/lead/timer_defer.log}
SLOT=${DEFER_SLOT_FILE:-$REPO/logs/heavy_slot.state}
SLOT_MAX_AGE_S=${DEFER_SLOT_MAX_AGE_S:-600}   # standby_probe rewrites it every 5 minutes
PY=${DEFER_PY:-$REPO/.venv/bin/python}

defer() {   # <reason>: log one line and skip the run; a failed log write never starts the unit
  mkdir -p "$(dirname "$LOG")" 2>/dev/null
  printf '%s DEFER %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$unit" "$1" >> "$LOG" 2>/dev/null
  exit 1
}

today=$(date -u +%F)
if [ -n "$stamp" ]; then
  for kind in ok failed; do
    if [ -r "$stamp.$kind" ] && [ "$(cat "$stamp.$kind" 2>/dev/null)" = "$today" ]; then
      exit 1   # a run already started today and ended (ok or failed): the retry times are no-ops, not a deferral
    fi
  done
fi

heavy_re=$(COLLECT_REFUSALS=1 REPO="$REPO" bash -c '. "$REPO/scripts/ops/guarded_run_common.sh" >/dev/null 2>&1; printf %s "$HEAVY_JOB_RE"') || heavy_re=""
[ -n "$heavy_re" ] || defer "unjudged: no heavy-job regex (heavy_jobs.txt unreadable?)"
# heavy_jobs.txt unreadable or empty makes the regex 'python.*(.)', which matches every interpreter: busy, as intended.

rc=0; jobs=$(timeout 60 "$PY" "$REPO/tools/proc.py" find "$heavy_re" --skip-launchers 2>&1) || rc=$?
case $rc in
  0) [ -n "$jobs" ] || defer "unjudged: proc.py find matched but listed no job"
     defer "heavy job live: pids $(awk -F'\t' '{print $1}' <<< "$jobs" | paste -sd, -)" ;;
  1) # exit 1 is also what an uncaught Python error returns: only the tool's own "no process matches" line is "none"
     grep -q '^proc: no process matches' <<< "$jobs" || defer "unjudged: proc.py find exit 1 without a no-match line" ;;
  *) defer "unjudged: proc.py find exit $rc" ;;
esac

# Database contention the process test cannot see: a fresh slot file (standby_probe, every 5 minutes) answers; a missing
# or stale one (the probe is down) falls back to the contention probe itself, and anything but a clear answer defers.
fresh=""
if [ -r "$SLOT" ]; then
  read -r epoch busy why < "$SLOT" 2>/dev/null || { epoch=""; busy=""; why=""; }
  if [[ $epoch =~ ^[0-9]+$ ]] && (( $(date +%s) - epoch <= SLOT_MAX_AGE_S )); then
    fresh=1
    [ "$busy" = "busy=1" ] && defer "heavy_slot.state busy: $why"
  fi
fi
if [ -z "$fresh" ]; then
  crc=0; (cd "$REPO" && timeout 60 "$PY" scripts/ops/db_contention.py >/dev/null 2>&1) || crc=$?
  [ "$crc" -eq 0 ] || defer "slot file stale or missing and db_contention exit $crc"
fi
[ -n "$stamp" ] && { printf '%s\n' "$today" > "$stamp.started" || defer "cannot write $stamp.started"; }
exit 0
