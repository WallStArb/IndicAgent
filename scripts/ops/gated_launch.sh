#!/usr/bin/env bash
# Tracked gated launcher for a released heavy job (todo 819; harness retro 2026-12-20, shape e). A session that must
# start a heavy command once an event has happened and the lead has said go arms this, not a hand-written waiter.
#
#   gated_launch.sh --name NAME --log FILE [--wait-file FILE] [--wait-log FILE REGEX] [--pin PATH=SHA256]...
#                   [--mem-floor-gib N] [--window-start HHMM] [--window-end HHMM] [--poll-s N] [--max-polls N] -- CMD...
#
# Waits (polling) until every named event holds: --wait-file exists and --wait-log FILE has a line matching REGEX.
# Then each poll checks the launch window (not window-start to window-end UTC, default 0100 to 0500), MemAvailable
# against the floor (default 12 GiB) and scripts/ops/timer_defer_if_heavy.sh NAME (exit 0 = slot free; its defers go to
# FILE.defers). A closed window, low memory or exit 1 from the guard waits; a gate that cannot be judged refuses: exit 2
# with the reason in the log (an unreadable or malformed meminfo or clock, a guard that is missing or exits other than
# 0 or 1, a bad option). Before the command runs, each --pin's sha256 must match (exit 3 on a mismatch or an unreadable
# file). The command then runs once under nice -n 19: FILE.ran is created exclusively first, so a second arming of the
# same log refuses (exit 5), and the log gets "exit=N wall=Ss". --max-polls gives up with exit 4. The launcher arms from
# a frozen copy of itself (GL_FROZEN_DIR, default logs/lead/frozen-launchers), so an edit never reaches a running one.
# Test hooks: GL_NOW_HHMM, GL_MEMINFO, GL_GUARD, GL_REPO.
set -u
REPO=${GL_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}
if [ -z "${GL_FROZEN:-}" ]; then
  dir=${GL_FROZEN_DIR:-$REPO/logs/lead/frozen-launchers}
  mkdir -p "$dir" || { echo "gated_launch: cannot create $dir" >&2; exit 2; }
  sum=$(sha256sum "$0" | cut -c1-12)
  copy="$dir/gated_launch-$sum-$$.sh"
  cp "$0" "$copy" && chmod +x "$copy" || { echo "gated_launch: cannot freeze a copy" >&2; exit 2; }
  GL_FROZEN=1 GL_REPO="$REPO" exec bash "$copy" "$@"
fi

name=""; LOG=""; wait_file=""; wait_log=""; wait_re=""; floor=12; w_start=0100; w_end=0500; poll=120; max_polls=""
pins=()
refuse() { echo "$(date -u +%FT%TZ) REFUSE $1" >> "${LOG:-/dev/stderr}" 2>/dev/null; echo "gated_launch: refused: $1" >&2; exit "${2:-2}"; }
while [ $# -gt 0 ]; do
  case $1 in
    --name) name=${2:-}; shift 2 ;;
    --log) LOG=${2:-}; shift 2 ;;
    --wait-file) wait_file=${2:-}; shift 2 ;;
    --wait-log) wait_log=${2:-}; wait_re=${3:-}; shift 3 ;;
    --pin) pins+=("${2:-}"); shift 2 ;;
    --mem-floor-gib) floor=${2:-}; shift 2 ;;
    --window-start) w_start=${2:-}; shift 2 ;;
    --window-end) w_end=${2:-}; shift 2 ;;
    --poll-s) poll=${2:-}; shift 2 ;;
    --max-polls) max_polls=${2:-}; shift 2 ;;
    --) shift; break ;;
    *) refuse "unknown option $1" ;;
  esac
done
[ -n "$name" ] && [ -n "$LOG" ] && [ $# -gt 0 ] || refuse "need --name, --log and a command after --"
[[ $floor =~ ^[0-9]+$ && $poll =~ ^[0-9]+$ ]] || refuse "--mem-floor-gib and --poll-s must be whole numbers"
[[ $w_start =~ ^[0-9]{4}$ && $w_end =~ ^[0-9]{4}$ ]] || refuse "window times must be HHMM"
[ -z "$max_polls" ] || [[ $max_polls =~ ^[0-9]+$ ]] || refuse "--max-polls must be a whole number"
[ -z "$wait_log" ] || [ -n "$wait_re" ] || refuse "--wait-log needs a file and a pattern"
for p in "${pins[@]+"${pins[@]}"}"; do [[ $p == *=* ]] || refuse "--pin needs PATH=SHA256"; done
GUARD=${GL_GUARD:-$REPO/scripts/ops/timer_defer_if_heavy.sh}
[ -r "$GUARD" ] || refuse "guard $GUARD is not readable"
mkdir -p "$(dirname "$LOG")" || refuse "cannot create the log directory"
echo "$(date -u +%FT%TZ) armed name=$name frozen=$0 pid=$$" >> "$LOG" || refuse "cannot write the log"

polls=0
while :; do
  polls=$((polls + 1))
  why=""
  [ -z "$wait_file" ] || [ -e "$wait_file" ] || why="waiting for file $wait_file"
  if [ -z "$why" ] && [ -n "$wait_log" ]; then
    grep -Eq -- "$wait_re" "$wait_log" 2>/dev/null || why="waiting for a line matching $wait_re in $wait_log"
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
    grc=0; DEFER_REPO="$REPO" DEFER_LOG="$LOG.defers" bash "$GUARD" "$name" >/dev/null 2>&1 || grc=$?
    case $grc in
      0) break ;;
      1) why="heavy guard says defer (see $LOG.defers)" ;;
      *) refuse "heavy guard exit $grc" ;;
    esac
  fi
  echo "$(date -u +%FT%TZ) wait $why" >> "$LOG"
  if [ -n "$max_polls" ] && [ "$polls" -ge "$max_polls" ]; then
    echo "$(date -u +%FT%TZ) gave up after $polls polls: $why" >> "$LOG"; exit 4
  fi
  sleep "$poll"
done

for p in "${pins[@]+"${pins[@]}"}"; do
  f=${p%%=*}; want=${p#*=}
  got=$(sha256sum "$REPO/$f" 2>/dev/null | cut -d' ' -f1)
  [ -n "$got" ] && [ "$got" = "$want" ] || refuse "pinned file $f is unreadable or its sha256 changed: stop and re-plan" 3
done
( set -C; date -u +%FT%TZ > "$LOG.ran" ) 2>/dev/null || refuse "$LOG.ran exists: this launch already ran or is running" 5
start=$(date +%s)
echo "$(date -u +%FT%TZ) start: $*" >> "$LOG"
(cd "$REPO" && nice -n 19 "$@") > "$LOG.run" 2>&1
rc=$?
echo "$(date -u +%FT%TZ) exit=$rc wall=$(( $(date +%s) - start ))s" >> "$LOG"
exit "$rc"
