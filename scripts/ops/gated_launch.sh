#!/usr/bin/env bash
# Tracked gated launcher for a released heavy job (todo 819; harness retro 2026-12-20, shape e). A session that must
# start a heavy command once an event has happened and the lead has said go arms this, not a hand-written waiter.
#
#   gated_launch.sh --name NAME --log FILE [--wait-file FILE] [--wait-log FILE REGEX] [--pin PATH=SHA256]...
#                   [--mem-floor-gib N] [--window-start HHMM] [--window-end HHMM] [--poll-s N] [--max-polls N]
#                   [--registered-as FRAGMENT | --not-registered] -- CMD...
#
# Waits (polling) until every named event holds: --wait-file exists and --wait-log FILE has a line matching REGEX that
# was written after the launcher armed (earlier lines never count). Relative wait files and pins resolve against the
# repo root; --log resolves against the cwd. Then each poll checks the launch window (not window-start to window-end
# UTC, default 0100 to 0500; start must be below end, a wrap past midnight is refused), MemAvailable against the floor
# (default 12 GiB), the shared slot lock and scripts/ops/timer_defer_if_heavy.sh NAME (exit 0 = slot free; its defers go
# to FILE.defers). A closed window, low memory or exit 1 from the guard waits; a gate that cannot be judged refuses: exit 2
# with the reason in the log (an unreadable or malformed meminfo or clock, a guard that is missing or exits other than
# 0 or 1, a bad option or an option missing its value, a CMD that does not match the heavy-job registry unless
# --not-registered is given: the guard of a later launcher sees only registered commands).
# The heavy slot is claimed, not only checked, with two flocks in the repo's git common dir (one path for every
# worktree): heavy_launch.lock.check is held only while a launcher runs the guard (a launcher that finds it busy waits
# up to 60 s, logged, then exits 5); heavy_launch.lock is taken under it, held through the run (the job inherits the
# descriptor) and never waited on: a launcher that finds it busy exits 5 at once because a job holds the slot. A
# launcher that waits for its events holds no lock.
# Pins: each --pin's sha256 must match at arm time and again just before the command runs (exit 3 on a mismatch or an
# unreadable file). A pin list should be the job's import closure; an unpinned module can change unseen. The command
# then runs once under nice -n 19: FILE.ran is created exclusively first, so a second arming of the same log refuses
# (exit 5; a retry after a failed command needs a new --log). The job runs in its own session (a terminal Ctrl-C
# never reaches it) under a small runner that writes "exit=N wall=Ss" to the log itself, so the result is logged even
# when the launcher was killed. --max-polls gives up
# with exit 4. The launcher arms from a frozen copy of itself (GL_FROZEN_DIR, default logs/lead/frozen-launchers; the
# copies are not cleaned), so an edit never reaches a running one.
# Signals: TERM, INT and HUP to the launcher never kill the job. The launcher logs "exit=128+n launcher killed by
# SIG, job pid N still running", removes FILE.ran and exits; the job keeps the slot lock, so no second job can start
# until it ends, and its own exit= line follows when it ends. SIGKILL cannot be trapped: no line is written, and .ran stays (remove it by hand once the job is gone).
# Registry: a CMD that starts with a python interpreter must match the heavy-job regex the guard uses (so the guard will
# see it); any other CMD (a wrapper script) needs --registered-as FRAGMENT, a line of scripts/ops/heavy_jobs.txt naming
# the registered job it runs, or --not-registered.
# --wait-log follows a truncated or rotated source log (inode or size change resets the offset).
# Test hooks (GL_NOW_HHMM, GL_MEMINFO, GL_GUARD, GL_REPO, GL_FROZEN_DIR, GL_HEAVY_RE, GL_HEAVY_JOBS, GL_LOCK,
# GL_LOCK_WAIT_S) are honoured only with
# GL_TEST=1 and are refused otherwise; the armed line lists any in use. The job does not inherit them.
set -u
usage="usage: gated_launch.sh --name NAME --log FILE [--wait-file FILE] [--wait-log FILE REGEX] [--pin PATH=SHA256]... [--mem-floor-gib N] [--window-start HHMM] [--window-end HHMM] [--poll-s N] [--max-polls N] [--registered-as FRAGMENT | --not-registered] -- CMD..."
if [ "${1:-}" != "--gl-frozen-stage" ]; then
  hooks=""
  for v in GL_NOW_HHMM GL_MEMINFO GL_GUARD GL_REPO GL_FROZEN_DIR GL_HEAVY_RE GL_HEAVY_JOBS GL_LOCK GL_LOCK_WAIT_S; do
    [ -z "${!v:-}" ] || hooks="$hooks $v"
  done
  if [ -n "$hooks" ] && [ "${GL_TEST:-}" != "1" ]; then
    echo "gated_launch: refused: test hooks set outside tests:$hooks" >&2; exit 2
  fi
  REPO=${GL_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}
  dir=${GL_FROZEN_DIR:-$REPO/logs/lead/frozen-launchers}
  mkdir -p "$dir" || { echo "gated_launch: cannot create $dir" >&2; exit 2; }
  sum=$(sha256sum "$0" | cut -c1-12)
  copy="$dir/gated_launch-$sum-$$.sh"
  cp "$0" "$copy" && chmod +x "$copy" || { echo "gated_launch: cannot freeze a copy" >&2; exit 2; }
  exec bash "$copy" --gl-frozen-stage "$REPO" "${hooks# }" "$@"
fi
shift; REPO=$1; hooks=$2; shift 2

name=""; LOG=""; wait_file=""; wait_log=""; wait_re=""; floor=12; w_start=0100; w_end=0500; poll=120; max_polls=""
not_registered=""; registered_as=""
pins=()
refuse() { echo "$(date -u +%FT%TZ) REFUSE $1" >> "${LOG:-/dev/stderr}" 2>/dev/null; echo "gated_launch: refused: $1" >&2; exit "${2:-2}"; }
need() { [ "$1" -ge "$2" ] || refuse "$3 needs $(( $2 - 1 )) value(s); $usage"; }   # <args left> <args needed> <option>
while [ $# -gt 0 ]; do
  case $1 in
    --name) need $# 2 "$1"; name=$2; shift 2 ;;
    --log) need $# 2 "$1"; LOG=$2; shift 2 ;;
    --wait-file) need $# 2 "$1"; wait_file=$2; shift 2 ;;
    --wait-log) need $# 3 "$1"; wait_log=$2; wait_re=$3; shift 3 ;;
    --pin) need $# 2 "$1"; pins+=("$2"); shift 2 ;;
    --mem-floor-gib) need $# 2 "$1"; floor=$2; shift 2 ;;
    --window-start) need $# 2 "$1"; w_start=$2; shift 2 ;;
    --window-end) need $# 2 "$1"; w_end=$2; shift 2 ;;
    --poll-s) need $# 2 "$1"; poll=$2; shift 2 ;;
    --max-polls) need $# 2 "$1"; max_polls=$2; shift 2 ;;
    --registered-as) need $# 2 "$1"; registered_as=$2; shift 2 ;;
    --not-registered) not_registered=1; shift ;;
    --) shift; break ;;
    *) refuse "unknown option $1; $usage" ;;
  esac
done
[ -n "$name" ] && [ -n "$LOG" ] && [ $# -gt 0 ] || refuse "need --name, --log and a command after --; $usage"
[[ $floor =~ ^[0-9]+$ && $poll =~ ^[0-9]+$ ]] || refuse "--mem-floor-gib and --poll-s must be whole numbers"
[[ $w_start =~ ^[0-9]{4}$ && $w_end =~ ^[0-9]{4}$ ]] || refuse "window times must be HHMM"
[ "$((10#$w_start))" -lt "$((10#$w_end))" ] || refuse "--window-start must be below --window-end (a wrap past midnight is not supported)"
[ -z "$max_polls" ] || [[ $max_polls =~ ^[0-9]+$ ]] || refuse "--max-polls must be a whole number"
[ -z "$wait_log" ] || [ -n "$wait_re" ] || refuse "--wait-log needs a file and a pattern"
for p in "${pins[@]+"${pins[@]}"}"; do [[ $p == *=* ]] || refuse "--pin needs PATH=SHA256"; done
[ -z "$wait_file" ] || [[ $wait_file == /* ]] || wait_file=$REPO/$wait_file
[ -z "$wait_log" ] || [[ $wait_log == /* ]] || wait_log=$REPO/$wait_log
GUARD=${GL_GUARD:-$REPO/scripts/ops/timer_defer_if_heavy.sh}
[ -r "$GUARD" ] || refuse "guard $GUARD is not readable"
mkdir -p "$(dirname "$LOG")" || refuse "cannot create the log directory"

heavy_re=${GL_HEAVY_RE:-$(COLLECT_REFUSALS=1 REPO="$REPO" bash -c '. "$REPO/scripts/ops/guarded_run_common.sh" >/dev/null 2>&1; printf %s "$HEAVY_JOB_RE"')}
if [ -z "$not_registered" ]; then
  first=${1##*/}
  if [[ $first == python* ]]; then
    [ -n "$heavy_re" ] || refuse "no heavy-job regex (heavy_jobs.txt unreadable?)"
    grep -Eq -- "$heavy_re" <<< "$*" || refuse "the python command matches no line of scripts/ops/heavy_jobs.txt, so the heavy guard could not see it: register it, or pass --not-registered"
  else
    [ -n "$registered_as" ] || refuse "a wrapper command needs --registered-as FRAGMENT (a line of scripts/ops/heavy_jobs.txt it runs), or --not-registered"
    jobs_file=${GL_HEAVY_JOBS:-$REPO/scripts/ops/heavy_jobs.txt}
    found=""
    while IFS= read -r l || [ -n "$l" ]; do
      l=${l%%#*}; l=${l%"${l##*[![:space:]]}"}; l=${l#"${l%%[![:space:]]*}"}
      [ "$l" != "$registered_as" ] || found=1
    done < "$jobs_file" 2>/dev/null
    [ -n "$found" ] || refuse "--registered-as $registered_as is not a line of $jobs_file"
  fi
fi

check_pins() {
  local p f want got
  for p in "${pins[@]+"${pins[@]}"}"; do
    f=${p%%=*}; want=${p#*=}
    got=$(sha256sum "$REPO/$f" 2>/dev/null | cut -d' ' -f1)
    [ -n "$got" ] && [ "$got" = "$want" ] || refuse "pinned file $f is unreadable or its sha256 changed: stop and re-plan" 3
  done
}
check_pins
wait_base=0; wait_ino=""
[ -z "$wait_log" ] || read -r wait_ino wait_base < <(stat -c '%i %s' "$wait_log" 2>/dev/null || echo "0 0")
echo "$(date -u +%FT%TZ) armed name=$name frozen=$0 pid=$$${hooks:+ test_hooks=$hooks}${not_registered:+ not_registered=1}${registered_as:+ registered_as=$registered_as}" >> "$LOG" || refuse "cannot write the log"

if [ -n "${GL_LOCK:-}" ]; then LOCK=$GL_LOCK
else
  gdir=$(cd "$REPO" && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P) || refuse "cannot find the git common dir of $REPO for the slot lock"
  LOCK=$gdir/heavy_launch.lock
fi
mkdir -p "$(dirname "$LOCK")" || refuse "cannot create the lock directory"
lock_wait=${GL_LOCK_WAIT_S:-60}
polls=0
while :; do
  polls=$((polls + 1))
  why=""
  [ -z "$wait_file" ] || [ -e "$wait_file" ] || why="waiting for file $wait_file"
  if [ -z "$why" ] && [ -n "$wait_log" ]; then
    read -r cur_ino cur_size < <(stat -c '%i %s' "$wait_log" 2>/dev/null || echo "0 0")
    if [ "$cur_ino" != "$wait_ino" ] || [ "$cur_size" -lt "$wait_base" ]; then wait_base=0; wait_ino=$cur_ino; fi
    tail -c +$((wait_base + 1)) "$wait_log" 2>/dev/null | grep -Eq -- "$wait_re" ||
      why="waiting for a new line matching $wait_re in $wait_log"
  fi
  if [ -z "$why" ]; then
    hm=${GL_NOW_HHMM:-$(date -u +%H%M)}
    [[ $hm =~ ^[0-9]{4}$ ]] || refuse "the clock reads '$hm', not HHMM"
    if [ "$((10#$hm))" -ge "$((10#$w_start))" ] && [ "$((10#$hm))" -lt "$((10#$w_end))" ]; then
      why="launch window closed ($hm in $w_start to $w_end)"
    fi
  fi
  if [ -z "$why" ]; then
    kb=$(awk '/^MemAvailable:/{print $2}' "${GL_MEMINFO:-/proc/meminfo}" 2>/dev/null)
    [[ $kb =~ ^[0-9]+$ ]] || refuse "MemAvailable cannot be read"
    [ "$((kb / 1048576))" -ge "$floor" ] || why="MemAvailable $((kb / 1048576)) GiB under the $floor GiB floor"
  fi
  if [ -z "$why" ]; then
    exec 9>"$LOCK.check" || refuse "cannot open the slot check lock $LOCK.check"
    if ! flock -n 9; then
      echo "$(date -u +%FT%TZ) slot check lock held by another launcher; waiting up to ${lock_wait}s" >> "$LOG"
      flock -w "$lock_wait" 9 || refuse "the slot check lock $LOCK.check stayed held for ${lock_wait}s" 5
    fi
    exec 8>"$LOCK" || refuse "cannot open the slot lock $LOCK"
    flock -n 8 || refuse "the heavy slot lock $LOCK is held by a running job or a launcher about to start one" 5
    grc=0; DEFER_REPO="$REPO" DEFER_LOG="$LOG.defers" bash "$GUARD" "$name" >/dev/null 2>&1 8>&- 9>&- || grc=$?
    case $grc in
      0) exec 9>&-; break ;;
      1) why="heavy guard says defer (see $LOG.defers)"; exec 8>&- 9>&- ;;
      *) refuse "heavy guard exit $grc" ;;
    esac
  fi
  echo "$(date -u +%FT%TZ) wait $why" >> "$LOG"
  if [ -n "$max_polls" ] && [ "$polls" -ge "$max_polls" ]; then
    echo "$(date -u +%FT%TZ) gave up after $polls polls: $why" >> "$LOG"; exit 4
  fi
  sleep "$poll"
done

check_pins
( set -C; date -u +%FT%TZ > "$LOG.ran" ) 2>/dev/null || refuse "$LOG.ran exists: this launch already ran or is running" 5
job=""
on_signal() {   # <SIG> <number>: the job keeps running and keeps the slot lock; say so and free the one-run marker
  echo "$(date -u +%FT%TZ) exit=$((128 + $2)) launcher killed by $1, job pid ${job:-none} still running" >> "$LOG"
  rm -f "$LOG.ran"; exit $((128 + $2))
}
trap 'on_signal TERM 15' TERM; trap 'on_signal INT 2' INT; trap 'on_signal HUP 1' HUP
start=$(date +%s)
echo "$(date -u +%FT%TZ) start: $*" >> "$LOG"
runner='unset GL_TEST GL_NOW_HHMM GL_MEMINFO GL_GUARD GL_REPO GL_FROZEN_DIR GL_HEAVY_RE GL_HEAVY_JOBS GL_LOCK GL_LOCK_WAIT_S
log=$1; start=$2; dir=$3; shift 3
cd "$dir" && nice -n 19 "$@"; rc=$?
echo "$(date -u +%FT%TZ) exit=$rc wall=$(( $(date +%s) - start ))s" >> "$log"; exit "$rc"'
setsid bash -c "$runner" gl "$LOG" "$start" "$REPO" "$@" > "$LOG.run" 2>&1 &
job=$!
wait "$job"
exit $?
