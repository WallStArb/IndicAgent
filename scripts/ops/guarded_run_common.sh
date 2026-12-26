# Guarded heavy runs: host gate (memory-fault signatures, DIMM temperature) and a process-group
# watchdog, and the run's true memory peak from its cgroup (tools/run_resource.sh, todo 681). Shared by
# family10_launch.sh, family10_block2_rerun.sh, ic_measure_launch.sh and corpus_pilot.sh; sourced, not executed.
# Each launcher calls `run_resource_scope bash "$0" "$@"` right after sourcing, so the whole launcher (and every
# job it starts) runs in one transient user scope; run_guarded emits the gauges after each job.
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
. "$REPO/tools/run_resource.sh"
PY=$REPO/.venv/bin/python
SCRATCH=${GUARDED_RUN_DIR:-$REPO/logs/guarded_run}   # memtester_clean, worktrees and outputs
STATUS=$REPO/logs/family10_run_status.txt
TEMPLOG=$REPO/logs/family10_dimm_temp.log
WORKERS=${WORKERS:-4}         # family 10 and block 2 default; battery workers come from APR
[ -n "${COLLECT_REFUSALS:-}" ] || mkdir -p "$SCRATCH"   # a check writes nothing
GATE_C=75                     # start only if both DIMM sensors read this or less (owner 2026-12-23; the sensors are critical at 85)
STOP_C=92; RESUME_C=80; KILL_C=100; MAX_PAUSE_S=1200
HWMON_ROOT=${DIMM_HWMON_ROOT:-/sys/class/hwmon}   # a test points this at a fake tree
POLL_S=${POLL_S:-20}                              # watchdog poll interval (seconds)
DB_PROBE_S=${DB_PROBE_S:-300}                     # seconds between the database contention watcher's probes (todo 706)
MAX_SENSOR_MISSES=3           # consecutive polls without two readable DIMM sensors before the run is killed
KILL_GRACE_S=30               # seconds between TERM and KILL when the group will not exit
MEM_FLOOR_KB=$((40 * 1024 * 1024))   # 40 GiB of MemAvailable, compared in kB (exact GiB in the message)
WINDOW_START_H=1; WINDOW_END_H=5     # UTC hours [start, end) refused for a start: the 04:40Z Alpaca nightly's lead-in
# The one-heavy-job list lives in scripts/ops/heavy_jobs.txt (todo 721), which the drift test also reads. An unreadable
# or empty registry makes every Python interpreter count as heavy: every launch refuses, loudly, never silently passes.
_heavy_patterns=""   # read in pure bash: the exit-line tests source this file with no sed, paste, python or git on PATH
if [ -r "$REPO/scripts/ops/heavy_jobs.txt" ]; then
  while IFS= read -r _l || [ -n "$_l" ]; do
    _l=${_l%%#*}; _l=${_l%"${_l##*[![:space:]]}"}; _l=${_l#"${_l%%[![:space:]]*}"}
    if [ -n "$_l" ]; then _heavy_patterns+="${_heavy_patterns:+|}$_l"; fi
  done < "$REPO/scripts/ops/heavy_jobs.txt"
fi
if [ -n "$_heavy_patterns" ]; then HEAVY_JOB_RE="python.*($_heavy_patterns)"
else echo "heavy_jobs.txt unreadable or empty: every Python process counts as a heavy job" >&2; HEAVY_JOB_RE='python.*(.)'; fi
unset _heavy_patterns _l

# Check mode (corpus_pilot.sh --check): COLLECT_REFUSALS=1 makes fail() record the refusal and return 1 instead of
# exiting, so every gate runs and every refusal is reported at once, and log() prints instead of appending to the
# status file: a check writes nothing.
REFUSALS=()
# log never fails its caller: a status line lost to a full disk must not turn errexit into an abort (todo 704 review).
log()  { if [ -n "${COLLECT_REFUSALS:-}" ]; then echo "$*"; else echo "$(date -u +%FT%TZ) $*" >> "$STATUS"; fi || true; }
fail() { if [ -n "${COLLECT_REFUSALS:-}" ]; then REFUSALS+=("$*"); return 1; fi; log "ABORT $*"; exit 3; }
# scope_gate: refuse (or, in collect mode, report) when the run could not get its user scope: no user manager, no readable
# memory counters, or an unwritable textfile directory (tools/run_resource.sh, todo 681). Read-only, writes nothing. The one
# probe every launcher's --check or PREFLIGHT_ONLY form calls, so the message and its cause cannot drift apart.
scope_gate() {
  local err; err=$(run_resource_scope_check 2>&1) \
    || fail "no user scope with memory accounting and a writable textfile directory (todo 681; user manager, linger, ${TEXTFILE_DIR:-/var/lib/node-exporter-textfile}): $err"
}
refusals_report() { local r; for r in "${REFUSALS[@]}"; do echo "REFUSED: $r"; done; [ "${#REFUSALS[@]}" -eq 0 ]; }
# apr_int <key> <var>: sets var to the integer value of an APR key inside its config_schema bounds, or records a
# refusal and returns 1 (never a default). Not called in $(...): a refusal recorded in a subshell would be lost.
apr_int() {
  local row value lo hi
  row=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAF'|' -c "select s.config_value, c.min_value, c.max_value from config_state s join config_schema c using (config_key) where s.config_key = '$1'" 9>&-) \
    || { fail "cannot read APR $1"; return 1; }
  IFS='|' read -r value lo hi <<< "$row"
  [[ $value =~ ^[0-9]{1,4}$ && $lo =~ ^[0-9]+(\.0+)?$ && $hi =~ ^[0-9]+(\.0+)?$ ]] \
    || { fail "APR $1 is missing or not an integer with schema bounds"; return 1; }
  ((10#$value >= ${lo%%.*} && 10#$value <= ${hi%%.*})) || { fail "APR $1 = $value is outside [$lo, $hi]"; return 1; }
  printf -v "$2" '%d' $((10#$value))
}

apr_value_gate() {   # key, expected value, why (the reason the launch needs it); refuses on any other value
  local now; now=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc "select config_value from config_state where config_key='$1'")
  [ "$now" = "$2" ] || fail "$1 is $now, expected $2${3:+ ($3)}"
}

dimm_temps() {   # millidegrees of every readable spd5118 sensor, one per line; an empty or non-numeric read is dropped
  local h f
  for h in "$HWMON_ROOT"/hwmon*/; do
    [ "$(cat "$h/name" 2>/dev/null)" = spd5118 ] || continue
    for f in "$h"temp*_input; do cat "$f" 2>/dev/null; done
  done | grep -E '^[0-9]+$'
}
# Hottest DIMM in whole degrees C. Prints nothing and returns 1 unless both sensors give a number, so a lost
# sensor can never read as "cool" (an empty string would make every `[ "$t" -ge N ]` test false).
dimm_max_c() {
  local temps; temps=$(dimm_temps)
  [ "$(printf '%s\n' "$temps" | grep -c .)" -ge 2 ] || return 1
  printf '%s\n' "$temps" | sort -n | tail -1 | awk '{printf "%d", $1/1000}'
}

# block2_gate: the status file must hold, as the LAST `block2 compare:` line for this pin, an IDENTICAL or an ACCEPTED one.
# The pin is the battery commit the block 2 rerun runs on (BLOCK2_COMMIT, the one constant family10_block2_rerun.sh also
# builds from) and every comparison line carries `commit=<sha>`; a line without it, or for another commit, never satisfies
# the gate, and a later DIFFERENT for the same commit withdraws an earlier pass. The status file is shared and append-only,
# so a bare IDENTICAL line proves nothing about the code the counted runs use. An ACCEPTED line is the lead's ruling
# (ledger 2026-11-24g), written by hand in the same form: `block2 compare: ACCEPTED commit=<sha> (<ledger entry>)`.
BLOCK2_COMMIT=48a65742d44e5357b181a042d495c4d38a6d946f
block2_gate() {
  local last
  # the line itself, optionally behind a timestamp (log() prefixes one); the refusal below quotes only the verdict word,
  # because fail() appends to this same file and must not leave a line the next read could match
  last=$(grep -E '^([0-9TZ:-]+ )?block2 compare:' "$STATUS" 2>/dev/null | grep -F "commit=$BLOCK2_COMMIT" | tail -1)
  case "$last" in
    "block2 compare: IDENTICAL "*|"block2 compare: ACCEPTED "*) ;;
    *"Z block2 compare: IDENTICAL "*|*"Z block2 compare: ACCEPTED "*) ;;
    *) local verdict; verdict=$(sed -n 's/^\([0-9TZ:-]* \)\{0,1\}block2 compare: \([A-Z]*\).*/\2/p' <<< "$last")
       fail "no IDENTICAL or ACCEPTED block 2 comparison for commit ${BLOCK2_COMMIT:0:9} in the status file (this pin's last verdict: ${verdict:-none}); a hand-written ACCEPTED line needs commit=$BLOCK2_COMMIT";;
  esac
}

# apr_floor_kb <key>: the MemAvailable floor in kB from an APR key holding GiB; prints nothing and returns 1 unless it is an
# integer inside the schema bounds (8 to 512 GiB, the config_schema rows of migrations 622, 623, 626 and 639), so a value written
# around ConfigService cannot switch the gate off. Returns 1 for an unusable value and 2 when the database cannot be read.
# The caller sets MEM_FLOOR_KB from it before host_gate.
apr_floor_kb() {
  local gib; gib=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc "select config_value from config_state where config_key='$1'") || return 2   # 2: APR unreachable, not a bad value
  case "$gib" in ""|*[!0-9]*) return 1;; esac
  gib=${gib#"${gib%%[!0]*}"}   # leading zeros off (08 is decimal); more than three digits is out of range before any arithmetic wraps
  [ -n "$gib" ] && [ "${#gib}" -le 3 ] || return 1
  { [ "$gib" -ge 8 ] && [ "$gib" -le 512 ]; } || return 1
  echo $((gib * 1024 * 1024))
}

mem_available_kb() { awk '/^MemAvailable:/{print $2}' "${MEMINFO:-/proc/meminfo}"; }

mem_gate() {     # MemAvailable in kB against the floor in kB; the message gives the exact GiB
  local kb; kb=$(mem_available_kb)
  [ "${kb:-0}" -ge "$MEM_FLOOR_KB" ] || fail "only $(awk -v k="${kb:-0}" 'BEGIN{printf "%.2f", k/1048576}') GiB available, need $((MEM_FLOOR_KB / 1048576)) GiB"
}

# window_gate: refuse a start inside the nightly window, UTC hours [WINDOW_START_H, WINDOW_END_H); NOW_H injects the hour.
# The timer cluster after it (grid derivation 05:45Z, dividends 06:30Z, daily derivation 12:30Z, audit 12:35Z) is held off by hold_timers, which
# every counted launcher calls, so one window serves them all.
window_gate() {
  local h=${NOW_H:-$(date -u +%H)}; h=$((10#$h))
  { [ "$h" -lt "$WINDOW_START_H" ] || [ "$h" -ge "$WINDOW_END_H" ]; } || fail "inside the nightly window (${WINDOW_START_H}:00 to ${WINDOW_END_H}:00Z)"
}

blocking_timer_units() {   # the timers a corpus run quiesces (APR infra.corpus_rerun.blocking_timers), one per line
  PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc "select config_value from config_state where config_key='infra.corpus_rerun.blocking_timers'" \
    | "$PY" -c 'import json,sys; print("\n".join(json.load(sys.stdin)))'
}

# timer_service <timer>: the one service the timer triggers, read from systemd (Triggers), never guessed from the timer's
# name: the dividend timer starts the template instance indicagent-dividend-event-writer@yahoo.service, and `is-active` on
# a name that does not exist prints "inactive". Prints the reason and returns 1 for an unloaded timer or any other trigger
# set (the shell twin of services.corpus_rerun_quiesce.service_of).
timer_service() {
  local svc
  [ "$(systemctl show -p LoadState --value "$1" 2>/dev/null)" = loaded ] || { echo "$1 is not loaded"; return 1; }
  svc=$(systemctl show -p Triggers --value "$1" 2>/dev/null)
  case "$svc" in ""|*" "*) echo "$1 triggers '${svc:-no unit}', expected exactly one service"; return 1;; esac
  echo "$svc"
}

# timers_gate: refuse while the service of any blocking timer is running (a timer firing now rewrites the bars under the run).
timers_gate() {
  local units u svc n=0
  units=$(blocking_timer_units) || { fail "cannot read the blocking timers from APR"; return 1; }
  while read -r u; do
    [ -n "$u" ] || continue
    n=$((n + 1))
    svc=$(timer_service "$u") || { fail "$svc"; continue; }
    case "$(systemctl is-active "$svc" 2>/dev/null)" in
      active|activating|reloading) fail "$svc is running (a blocking timer is firing)";;
    esac
  done <<< "$units"
  [ "$n" -gt 0 ] || fail "no blocking timers listed in APR"
}
# timers_quiesced_gate: every blocking timer is disabled (what --quiesce leaves) and inactive. Masked is not accepted: the
# host gate's timers_gate refuses a unit that is not loaded. Any other enablement state, an unreadable one included, can fire.
timers_quiesced_gate() {
  local units u
  units=$(blocking_timer_units) || { fail "cannot read the blocking timers from APR"; return 1; }
  while read -r u; do
    [ -n "$u" ] || continue
    case "$(systemctl is-enabled "$u" 2>/dev/null)" in
      disabled) ;;
      *) fail "$u is not disabled: quiesce first (python -m services.corpus_rerun --quiesce)";;
    esac
    [ "$(systemctl is-active "$u" 2>/dev/null)" != active ] || fail "$u is active: quiesce first (python -m services.corpus_rerun --quiesce)"
  done <<< "$units"
}

# hold_continuity_gate <run_id>: the bars a held-window step reads (the IC measure, the sweep recorder) are the bars the run's
# features were built from. Judged on the run's own record, never on wall-clock freshness: the start of the run's completed
# pin_gate step (which found every blocking timer quiet before the first feature was computed), and since then
# (1) no journal entry in the system journal for any timer the run pinned (`infra.corpus_rerun.blocking_timers` in its
# apr_values, which must still equal APR) or the service it triggers: a release, a manual start or a firing each log one, and
# the journal must reach back past the start, or an empty read proves nothing; (2) no bar_derivation_batch started or
# finished, and no ohlcv_load row other than a raw-only load (every canonical write logs one, a hand-run's alike; a raw load
# alone moves no canonical bar); (3) every blocking timer disabled and inactive now. A lapse refuses: the bars may have moved
# under the features, and only a new run repairs that. Read-only (todo 713).
hold_continuity_gate() {
  local run=$1 row since batches loads at pinned units u svc args=() events lapse refused
  [[ $run =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] || { fail "hold continuity: run id '$run' is not a uuid"; return 1; }   # it is quoted into SQL
  row=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAF' ' -c "
    SELECT floor(extract(epoch FROM s.started_at))::bigint,   -- floor: the window starts at or before the pin gate
           (SELECT count(*) FROM bar_derivation_batch b WHERE b.started_at >= s.started_at OR b.finished_at >= s.started_at),
           (SELECT count(*) FROM ohlcv_load l WHERE l.loaded_at >= s.started_at AND l.destination <> 'raw')
    FROM corpus_run_step s WHERE s.run_id = '$run' AND s.step = 'pin_gate' AND s.status = 'completed'") \
    || { fail "hold continuity: the pin_gate query failed"; return 1; }
  read -r since batches loads <<< "$row"
  [[ ${since:-} =~ ^[0-9]+$ && ${batches:-} =~ ^[0-9]+$ && ${loads:-} =~ ^[0-9]+$ ]] \
    || { fail "hold continuity: run $run has no completed pin_gate step"; return 1; }
  at=$(date -u -d "@$since" +%FT%TZ)
  lapse="the bars may have moved under run $run's features since its pin gate ($at): start a new run"
  [ "$batches" -eq 0 ] && [ "$loads" -eq 0 ] \
    || { fail "hold continuity: $batches bar_derivation_batch rows and $loads canonical ohlcv_load rows since the pin gate; $lapse"; return 1; }
  pinned=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc "
    SELECT jsonb_array_elements_text((measured->'apr_values'->>'infra.corpus_rerun.blocking_timers')::jsonb)
    FROM corpus_run WHERE run_id = '$run'") || { fail "hold continuity: the run's pinned blocking timers cannot be read"; return 1; }
  units=$(blocking_timer_units) || { fail "cannot read the blocking timers from APR"; return 1; }
  [ -n "$pinned" ] || { fail "hold continuity: run $run pinned no blocking timers"; return 1; }
  [ "$(sort <<< "$pinned")" = "$(sort <<< "$units")" ] \
    || { fail "hold continuity: the blocking timers in APR differ from the ones run $run pinned"; return 1; }
  while read -r u; do
    [ -n "$u" ] || continue
    svc=$(timer_service "$u") || { fail "$svc"; return 1; }
    args+=(-u "$u" -u "$svc")
  done <<< "$pinned"
  [ -n "$(journalctl --system -q --no-pager -o short-unix --until "@$since" -n 1 2>/dev/null)" ] \
    || { fail "hold continuity: the system journal holds nothing before the pin gate ($at) or cannot be read, so the hold cannot be proven"; return 1; }
  events=$(journalctl --system -q --no-pager --utc -o short-iso --since "@$since" "${args[@]}" 2>&1) \
    || { fail "hold continuity: the journal cannot be read: $events"; return 1; }
  [ -z "$events" ] || { fail "hold continuity: $(grep -c . <<< "$events") journal entries for the blocking units, first: $(head -1 <<< "$events"); $lapse"; return 1; }
  refused=${#REFUSALS[@]}
  timers_quiesced_gate; [ "${#REFUSALS[@]}" -eq "$refused" ] || return 1   # collect mode records and returns
  log "hold continuity ok: run $run held since its pin gate ($at): no journal entry for the $((${#args[@]} / 4)) blocking timers or their services, no derivation batch or canonical load"
}

# peak_rss_mb_since <file> <line_count_before>: the largest rss_mb the watchdog logged after that line.
peak_rss_mb_since() {
  local peak
  peak=$(tail -n +"$(($2 + 1))" "$1" 2>/dev/null | sed -n 's/.* rss_mb=\([0-9]*\) .*/\1/p' | sort -n | tail -1)
  echo "${peak:-unknown}"
}

# A heavy job is a Python interpreter running a matching command. A shell whose command line quotes the pattern (a
# wait loop) and a pytest run naming a matching test file are not; both refused real launches on 2026-11-28.
# heavy_job_live [regex]: HEAVY_JOB_RE by default. pgrep exit 1 is "no match"; any other failure counts as live.
heavy_job_live() {
  local re=${1:-$HEAVY_JOB_RE} pids pid args rc
  pids=$(pgrep -f "$re"); rc=$?
  [ "$rc" -eq 1 ] && return 1
  [ "$rc" -eq 0 ] && [ -n "$pids" ] || return 0   # an error, or a match that lists no pid, counts as live (fails safe)
  for pid in $pids; do
    args=$(ps -o args= -p "$pid" 2>/dev/null) || continue   # exited since pgrep listed it
    grep -Eq '(^|[ /])pytest( |$)' <<< "$args" && continue
    grep -Eq '^([^ ]*/)?python[0-9.]*( |$)' <<< "$args" && return 0
  done
  return 1
}

# db_contention [pgid]: the database probe of todo 706 (scripts/ops/db_contention.py). Another session's sustained load in
# Postgres (one long query or a stream of short ones) counts against the heavy slot, which the process-name test above
# cannot see. With a pgid the job's own backends are bounded out by its sockets to the database port. It samples for the
# APR window (at most 60 s, inside the 90 s timeout) and prints the window settings and every backend active in a sample,
# with its share, on one line; exit 0 clear, 1 over the APR count, 2 (or timeout's 124) when it cannot judge. Run from
# $REPO, read only. --foreground keeps the probe in its caller's process group, so stopping the watcher's group stops a probe
# in flight (GNU timeout otherwise moves it to a group of its own).
db_contention() {
  ( cd "$REPO" && timeout --foreground 90 "$PY" -m scripts.ops.db_contention ${1:+--own-pgid "$1"} ) 2>&1 | tr '\n' ';'
  return "${PIPESTATUS[0]}"
}
db_contention_gate() {   # any nonzero refuses: a probe that cannot judge fails safe
  local out rc=0; out=$(db_contention) || rc=$?
  [ "$rc" -eq 0 ] || fail "database contention (todo 706, exit $rc): $out"
}
# The contention watcher beside a guarded job: every DB_PROBE_S seconds while the job lives, one probe with the job's pgid
# and one status line (a WARN when it trips), every candidate's share logged for the threshold's calibration. It runs in
# its own process group, which run_guarded stops with one kill and never waits on: the DIMM watchdog does not depend on
# the database, and the probe can hang (the 90 s timeout) without delaying a pause or a kill.
db_watch() {   # <pgid> <pid>
  local out rc
  while sleep "$DB_PROBE_S" && kill -0 "$2" 2>/dev/null; do
    rc=0; out=$(db_contention "$1") || rc=$?
    log "$([ "$rc" -eq 0 ] || echo "WARN ")db_contention beside pgid $1 (exit $rc): $out"
  done
}
start_db_watch() {   # <pgid> <pid>; prints the watcher's pid, its own group leader
  export -f db_watch db_contention log
  STATUS=$STATUS REPO=$REPO PY=$PY DB_PROBE_S=$DB_PROBE_S COLLECT_REFUSALS= \
    setsid bash -c 'db_watch "$@"' db_watch "$1" "$2" < /dev/null > /dev/null 2>&1 &
  echo $!
}
stop_db_watch() { [ -z "${1:-}" ] || kill -TERM -- "-$1" 2>/dev/null || kill -TERM "$1" 2>/dev/null || true; }

# Memory-fault signatures in this boot's kernel log. Bad page, Bad swap and general protection always refuse.
# A segfault refuses unless it is a stack overflow: error 6 (a user-mode write to a page not present) at an
# address in the same 4 KiB page as the stack pointer (compared as numbers; sp is zero-padded). The page holding
# sp being unmapped means sp ran past the stack's guard, a runaway recursion (bash, 2026-11-26 15:15Z at sp itself;
# 2026-11-28 18:15Z at sp+0x60), not corrupted memory. That line is disclosed in the status file, never hidden.
# The kernel prints the error code in hex; a code other than 6, a line without one, or any other or unparsable
# segfault refuses (fails safe).
kernel_fault_gate() {
  local klog line addr sp code
  klog=$(journalctl -k -b --no-pager 2>/dev/null)
  [ -n "$klog" ] || { fail "kernel log unreadable (journalctl -k -b returned nothing)"; return 1; }
  if grep -q -E 'Bad page|Bad swap|general protection' <<< "$klog"; then
    fail "kernel log shows memory-fault signatures this boot"; return 1
  fi
  while IFS= read -r line; do
    read -r addr sp code < <(sed -n 's/.*segfault at \([0-9a-f]\{1,16\}\) ip [0-9a-f]\+ sp \([0-9a-f]\{1,16\}\) error \([0-9]\+\) .*/\1 \2 \3/p' <<< "$line")
    if [ -n "$addr" ] && [ -n "$sp" ] && [ "$code" = 6 ] && [ $((16#$addr >> 12)) -eq $((16#$sp >> 12)) ]; then
      log "ignored stack-overflow segfault: $line"
    else
      fail "kernel log shows memory-fault signatures this boot"
    fi
  done < <(grep 'segfault' <<< "$klog")
}

host_gate() {    # refuse to start on a host that is not demonstrably healthy
  [ -f "$SCRATCH/memtester_clean" ] || fail "no memtester_clean file (operator records a clean pass)"
  pgrep -x memtester >/dev/null && fail "memtester still running"
  heavy_job_live && fail "another heavy job is live"
  db_contention_gate
  window_gate
  timers_gate
  [ "$(cat /proc/sys/kernel/tainted)" = "0" ] || fail "kernel tainted: $(cat /proc/sys/kernel/tainted)"
  kernel_fault_gate
  local n; n=$(dimm_temps | wc -l); [ "$n" -ge 2 ] || fail "expected 2 spd5118 sensors, found $n"
  local t; t=$(dimm_max_c); { [ -n "$t" ] && [ "$t" -le "$GATE_C" ]; } || fail "DIMM at ${t:-no reading}C, gate ${GATE_C}C"
  mem_gate
}

# guarded_emit <rc> <start_epoch> <templog_lines_before>: write the run_resource gauges for the job that just ended and
# log one status line: the cgroup peak, swap peak, oom_kill and leftovers plus the hottest DIMM the watchdog read
# during the job. Labels: workload = the launcher (GUARDED_WORKLOAD), stage = GUARDED_STAGE, run_id = GUARDED_RUN_ID (the
# launcher's start stamp unless it sets the run id). The scope spans the launcher, so memory_peak_bytes is launcher-cumulative (the running maximum of the scope):
# exact for a one-job launcher, an upper bound for a later stage of a multi-job one. One file per stage keeps them all.
# A failed emit is logged and never changes the job's exit code.
run_resource_label_ok "${GUARDED_RUN_ID:-}" || GUARDED_RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)   # a caller may inject a safe id; a launcher with a validated run id overwrites it; the ambient RUN is never used
guarded_emit() {
  local rc=$1 start=$2 skip=$3 line max_c
  [ -n "${RUN_RESOURCE_SCOPED:-}" ] || return 0   # a cgroup the launcher did not make (a test, a sourced shell) is not the run's
  max_c=$(tail -n "+$((skip + 1))" "$TEMPLOG" 2>/dev/null | sed -n 's/.* max_c=\([0-9]\+\) .*/\1/p' | sort -n | tail -1) || max_c=""   # pipefail-safe
  if line=$(RUN_RESOURCE_START=$start run_resource_emit "${GUARDED_WORKLOAD:-$(basename "${0%.sh}")}" "${GUARDED_STAGE:-run}" "$GUARDED_RUN_ID" "$rc"); then
    log "$line max_c=${max_c:-none}"
  else
    log "WARN run_resource_emit failed for stage ${GUARDED_STAGE:-run} (exit $?); the job's own exit code stands"
  fi
}

# Run-exit watcher (todo 704): every guarded job appends one JSON line to <primary checkout>/logs/harness/run_exits.jsonl
# (GUARDED_RUN_EXITS overrides the file; tests set it) on every way out of run_guarded: a normal exit, a watchdog kill, a
# launcher TERM, INT or HUP, and an unreadable pgid (a SIGKILL or OOM kill of the launcher itself leaves no line). A dry run
# lost at 09:45Z on 2026-11-29 went unseen for 4.5 h; this line is what shows such a loss. The declared report is the job's
# `--report <path>` or `--report=<path>` argument (the last one wins, as argparse reads it), resolved against the job's
# working directory; a job without one records null and is never judged on it. The watcher records and never gates: it
# adds no preflight, needs no python, jq or git (git only locates the primary checkout, falling back to this checkout), and
# a failed write is logged as WARN and leaves the exit code alone. The one exit-code change: a job that exits 0 while its
# declared report is missing, empty or older than the job's start (left by an earlier run) is logged as ERROR and returned
# as REPORT_MISSING_RC (73, sysexits EX_CANTCREAT; no launcher uses it for anything else).
REPORT_MISSING_RC=73

# json_str <s>: s as a JSON string literal, in pure bash (quote, backslash and control characters escaped).
json_str() {
  local LC_ALL=C s=$1 out="" c n i   # byte-wise: a byte at or above 0x80 becomes \u00XX, so the line is always valid UTF-8
  if [[ $s != *[\"\\[:cntrl:]$'\x80'-$'\xff']* ]]; then printf '"%s"' "$s"; return 0; fi
  for ((i = 0; i < ${#s}; i++)); do
    c=${s:i:1}
    case $c in
      '"') out+='\"';;
      '\') out+='\\';;
      *) printf -v n '%d' "'$c" 2>/dev/null || n=32
         if [ "$n" -lt 0 ]; then n=$((n + 256)); fi
         if [ "$n" -lt 32 ] || [ "$n" -ge 127 ]; then printf -v c '\\u%04x' "$n"; fi
         out+=$c;;
    esac
  done
  printf '"%s"' "$out"
}

# declared_report <cmd...>: the absolute path the job's --report names, or nothing.
declared_report() {
  local path="" want="" a
  for a in "$@"; do
    if [ -n "$want" ]; then path=$a; want=""; continue; fi
    case $a in --report) want=1;; --report=*) path=${a#--report=};; esac
  done
  [ -n "$path" ] || return 0
  case $path in /*) ;; *) path=$PWD/$path;; esac
  printf '%s' "$path"
}

# report_ok <path> <start_epoch>: a regular, non-empty file written since the job started. An unreadable mtime (no stat)
# is not held against the job: the watcher never gates on its own missing tools.
report_ok() {
  local mtime
  [ -f "$1" ] && [ -s "$1" ] || return 1
  mtime=$(stat -c %Y "$1" 2>/dev/null) || return 0
  case $mtime in ""|*[!0-9]*) return 0;; esac
  [ "$mtime" -ge "$2" ]
}

run_exits_file() {   # GUARDED_RUN_EXITS, else logs/harness/run_exits.jsonl under the primary checkout (gate.py main_checkout)
  [ -z "${GUARDED_RUN_EXITS:-}" ] || { printf '%s' "$GUARDED_RUN_EXITS"; return 0; }
  local primary common
  primary=$REPO
  # an inherited GIT_DIR or GIT_COMMON_DIR would point git at another repo
  if common=$(env -u GIT_DIR -u GIT_COMMON_DIR -u GIT_WORK_TREE git -C "$REPO" rev-parse --git-common-dir 2>/dev/null) \
     && [ -n "$common" ]; then
    case $common in /*) ;; *) common=$REPO/$common;; esac
    primary=$(cd "$common/.." 2>/dev/null && pwd) || primary=$REPO
  fi
  printf '%s' "$primary/logs/harness/run_exits.jsonl"
}

# run_exit_line <how> <job_rc> <rc> <start_epoch> <out> <report>: append the exit line (run in a subshell by run_exit_record).
run_exit_line() {
  local how=$1 job_rc=$2 rc=$3 start=$4 out=$5 report=$6 file end_s start_s rep="null" exists="null" ok="null" line
  file=$(run_exits_file)
  mkdir -p "$(dirname "$file")" || return 1
  start_s=$(date -u -d "@$start" +%FT%TZ) || return 1
  end_s=$(date -u +%FT%TZ) || return 1
  if [ -n "$report" ]; then
    rep=$(json_str "$report"); exists=false; ok=false
    [ -e "$report" ] && exists=true
    report_ok "$report" "$start" && ok=true
  fi
  line="{\"stage\":$(json_str "${GUARDED_STAGE:-run}"),\"workload\":$(json_str "${GUARDED_WORKLOAD:-$(basename "${0%.sh}")}")"
  line+=",\"run_id\":$(json_str "${GUARDED_RUN_ID:-}"),\"host\":$(json_str "${HOSTNAME:-}"),\"end\":$(json_str "$how")"
  line+=",\"job_exit_code\":$job_rc,\"exit_code\":$rc,\"started_at\":\"$start_s\",\"ended_at\":\"$end_s\""
  line+=",\"output\":$(json_str "$out"),\"report\":$rep,\"report_exists\":$exists,\"report_ok\":$ok}"
  printf '%s\n' "$line" >> "$file"
}

# run_exit_record <how> <job_rc> <start_epoch> <out> <report>: judge the declared report, write the line and set
# RUN_EXIT_RC, the code run_guarded returns. Only a job exit 0 without a fresh, non-empty declared report changes it.
run_exit_record() {
  local how=$1 job_rc=$2 start=$3 out=$4 report=$5 err
  RUN_EXIT_RC=$job_rc
  if [ "$job_rc" = 0 ] && [ -n "$report" ] && ! report_ok "$report" "$start"; then
    RUN_EXIT_RC=$REPORT_MISSING_RC
    log "ERROR stage ${GUARDED_STAGE:-run} exited 0 but its declared report $report is missing, empty or older than the job; returning $RUN_EXIT_RC"
  fi
  err=$( (set +e; run_exit_line "$how" "$job_rc" "$RUN_EXIT_RC" "$start" "$out" "$report") 2>&1 ) \
    || log "WARN run-exit line not written for stage ${GUARDED_STAGE:-run}: ${err:-no message}; the exit code stands"
  return 0
}

# group_alive <pgid>: true while the process group has a member that is not a zombie.
group_alive() { ps -eo pgid=,stat= | awk -v p="$1" '$1 == p && $2 !~ /^Z/ {f = 1} END {exit !f}'; }

# stop_group <pgid>: CONT then TERM, KILL after KILL_GRACE_S, then check that nothing is left.
stop_group() {
  local pgid=$1 i
  kill -CONT -- "-$pgid" 2>/dev/null || true; kill -TERM -- "-$pgid" 2>/dev/null || true   # errexit-safe: the group may be gone
  for ((i = 0; i < KILL_GRACE_S; i++)); do group_alive "$pgid" || return 0; sleep 1; done
  kill -KILL -- "-$pgid" 2>/dev/null || true; log "watchdog escalated to KILL for pgid $pgid"; sleep 1
  ! group_alive "$pgid" || log "ABORT pgid $pgid still has live members after KILL"
}

# run_guarded <outfile> <cmd...>: runs cmd in its own process group with the temperature
# watchdog; returns cmd's exit code, or 143 when the watchdog killed it (ABORT already logged).
# Fail closed: a poll without two readable DIMM sensors stops the group, and MAX_SENSOR_MISSES in a row kill it.
run_guarded() {
  local out=$1; shift
  local started temp_lines report; started=$(date +%s); temp_lines=$({ wc -l < "$TEMPLOG"; } 2>/dev/null || echo 0)
  report=$(declared_report "$@")
  setsid "$@" > "$out" 2>&1 &
  local pid=$!; local pgid=""; local i
  for i in 1 2 3 4 5; do
    pgid=$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ') || pgid=""; [ -n "$pgid" ] && break   # errexit-safe
    kill -0 "$pid" 2>/dev/null || break   # gone: no point waiting out the retries
    sleep 0.2
  done
  # A job that already exited (bash reaps it before ps can read it) is not a failure to read: setsid made it its own
  # group leader, so its pgid is its pid, and with the group empty there is nothing to watch and `wait` below returns
  # its own exit code. A job still alive, or one that left members in its group, and cannot be read fails closed.
  if [ -z "$pgid" ]; then
    if kill -0 "$pid" 2>/dev/null || group_alive "$pid"; then
      log "ABORT cannot read pgid of $pid"; stop_group "$pid"; kill "$pid" 2>/dev/null || true
      run_exit_record pgid_unreadable 1 "$started" "$out" "$report"; return 1
    fi
    log "job $pid exited before its first watchdog poll (no DIMM reading taken)"
    pgid=$pid
  fi
  local paused_at=0 killed=0 misses=0 t now why watch
  watch=$(start_db_watch "$pgid" "$pid")
  # A launcher that dies (TERM, INT, HUP) must not leave a run unprotected or a group stopped for good.
  trap 'log "ABORT launcher signalled: stopping pgid $pgid"; stop_db_watch "$watch"; stop_group "$pgid"; guarded_emit 143 "$started" "$temp_lines"; run_exit_record signalled 143 "$started" "$out" "$report"; exit 143' TERM INT HUP
  while kill -0 "$pid" 2>/dev/null; do
    now=$(date +%s)
    if t=$(dimm_max_c); then misses=0; else t=""; misses=$((misses + 1)); fi
    rss_mb=$(ps -eo pgid=,rss= | awk -v p="$pgid" '$1==p{s+=$2} END{printf "%d", s/1024}')
    echo "$(date -u +%FT%TZ) pid=$pid max_c=${t:-none} rss_mb=$rss_mb paused=$([ $paused_at -gt 0 ] && echo 1 || echo 0)" >> "$TEMPLOG"
    if [ -n "$t" ] && [ "$t" -ge "$KILL_C" ]; then
      why="DIMM at ${t}C"; killed=1; break
    elif [ $paused_at -gt 0 ] && [ $((now - paused_at)) -gt $MAX_PAUSE_S ]; then
      why="paused more than ${MAX_PAUSE_S}s"; killed=1; break
    elif [ -z "$t" ]; then
      [ "$misses" -lt "$MAX_SENSOR_MISSES" ] || { why="DIMM sensors unreadable for $misses polls"; killed=1; break; }
      [ $paused_at -gt 0 ] || { kill -STOP -- "-$pgid" || true; paused_at=$now; log "watchdog STOP: DIMM sensors unreadable"; }
    elif [ "$t" -ge "$STOP_C" ] && [ $paused_at -eq 0 ]; then
      kill -STOP -- "-$pgid" || true; paused_at=$now; log "watchdog STOP at ${t}C"
    elif [ "$t" -le "$RESUME_C" ] && [ $paused_at -gt 0 ]; then
      kill -CONT -- "-$pgid" || true; paused_at=0; log "watchdog CONT at ${t}C"
    fi
    sleep "$POLL_S"
  done
  stop_db_watch "$watch"   # a kill, never a wait: nothing on the way out waits on the database
  if [ $killed -eq 1 ]; then
    log "ABORT watchdog killed pgid $pgid: $why (paused_at=$paused_at)"
    trap - TERM INT HUP
    stop_group "$pgid"; wait "$pid" 2>/dev/null || true
    guarded_emit 143 "$started" "$temp_lines"
    run_exit_record watchdog_kill 143 "$started" "$out" "$report"; return 143
  fi
  local rc=0; wait "$pid" || rc=$?   # errexit-safe
  trap - TERM INT HUP
  guarded_emit "$rc" "$started" "$temp_lines"
  run_exit_record exited "$rc" "$started" "$out" "$report"
  return "$RUN_EXIT_RC"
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

# hold_timers: quiesce the blocking timers for the life of this launcher and release them on ANY exit (the exit trap), so a
# failed launch never leaves the nightly capture off. For launchers whose run is not resumable (counted runs, batteries); the
# corpus pilot holds them for the run once its pin gate has completed (todo 718) and the IC measure on failure, because
# a resumed or later step needs the bars unchanged.
# The command runs from $REPO: a launcher may be sitting in a pinned worktree whose services are older.
release_timers() { log "timers released (exit trap)"; ( cd "$REPO" && $PY -m services.corpus_rerun --release >> "$STATUS" 2>&1 ); }
hold_timers() {
  log "quiesce"
  ( cd "$REPO" && $PY -m services.corpus_rerun --quiesce >> "$STATUS" 2>&1 ) || { release_timers; fail "quiesce failed"; }
  trap release_timers EXIT
}

# verdict_preflight: refuse when member 1d verdicts are older than the d2_landed freshness window
# (the steps that compute features: corpus_pilot.sh and corpus_stage_launch.sh; the held-window steps use hold_continuity_gate)
# (APR threshold.bar_integrity.report_max_age_hours, read by verdict_gate.load_report_max_age_hours).
# Read-only; refuses first while the last completed session's bars are not captured (ops_capture_delivered.py).
# The producer of dead members' verdicts is ops_member_verdicts_1d.py (no timer; the
# 12:35Z bar-reconciliation audit judges the capture set only), so a pause of more than the window
# between its last run and a pin gate refuses the run (pilot 7c5612f0, 2026-11-24: 11,350 of 12,857).
verdict_preflight() {
  local out limit stale total delivered
  # A verdict taken before the nightly capture delivers the last completed session judges it
  # missing for every name (todo 675; pilot run 0e020c5a), so check that first.
  delivered=$($PY "$REPO/scripts/ops/ops_capture_delivered.py") || { fail "${delivered:-ops_capture_delivered.py failed, see its stderr}"; return 1; }
  out=$(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAF' ' -c "
    WITH m AS (SELECT DISTINCT symbol || '|1d' AS subject FROM universe_membership),
         v AS (SELECT subject, max(evaluated_at) AS at FROM integrity_monitor
               WHERE monitor_type = 'bar_integrity' AND metric_name = 'proven_start_1d'
                 AND subject IN (SELECT subject FROM m) GROUP BY subject),
         l AS (SELECT config_value::float AS h FROM config_state
               WHERE config_key = 'threshold.bar_integrity.report_max_age_hours')
    SELECT (SELECT h FROM l),
           count(*) FILTER (WHERE v.at IS NULL OR v.at < now() - (SELECT h FROM l) * interval '1 hour'),
           count(*)
    FROM m LEFT JOIN v USING (subject)") || { fail "verdict preflight query failed"; return 1; }
  read -r limit stale total <<< "$out"
  [ -n "${stale:-}" ] || { fail "verdict preflight read nothing"; return 1; }
  [ "$stale" -eq 0 ] || fail "$stale of $total member 1d verdicts are older than ${limit} h; refresh: cd $REPO && setsid -f $PY scripts/ops/bars/ops_member_verdicts_1d.py --apply > logs/member_verdicts_1d_\$(date -u +%F).out 2>&1 (about 1.8 h measured 2026-11-25; the report logs progress and an ETA), then relaunch"
}

# pin_gate_completed <run_id>: 1 when the run's pin_gate step completed, 0 when it did not, nothing when the database cannot
# say. The caller validates the id (it is quoted into SQL). The alias is what the launcher tests' psql stub matches on.
pin_gate_completed() {
  PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc \
    "select count(*) as pin_gate_completed from corpus_run_step where run_id='$1' and step='pin_gate' and status='completed'"
}

# run_preflight <run_id>: the data preflight of a step on an existing run (todo 720: corpus_stage_launch.sh and corpus_pilot.sh
# --resume). Once the run's pin gate has completed, the run's hold is open (todo 718) and no nightly can capture inside it, so
# the wall-clock capture and verdict freshness checks of verdict_preflight would refuse every launch after the next session
# close; the verdicts were judged at the run's data and pin gates, and an unbroken hold proves the bars have not moved since,
# which is hold_continuity_gate (todo 713, the rule the sweep recorder and the IC measure already use). Before the pin gate
# no hold window exists and the pin gate will judge the verdicts again, so verdict_preflight still applies. An unreadable
# pin-gate status refuses: a wrong pass here starts a stage on bars that may have moved.
run_preflight() {
  local run=$1 completed
  [[ $run =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] || { fail "run preflight: run id '$run' is not a uuid"; return 1; }   # quoted into SQL
  completed=$(pin_gate_completed "$run") || { fail "run preflight: the pin_gate status of run $run cannot be read"; return 1; }
  case "$completed" in
    1) hold_continuity_gate "$run";;
    0) verdict_preflight;;
    *) fail "run preflight: the pin_gate status of run $run is '$completed', not 0 or 1"; return 1;;
  esac
}
