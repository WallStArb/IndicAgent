#!/usr/bin/env bash
# Base backup of the primary: self-contained, verified, then prune (owner 2026-12-04, lead e2
# revision 3: ubuntu2's 914 GB holds base backups, the WAL archive and the irreplaceable files;
# the streaming standby is retired; WAL growth is bounded).
#
# Each base carries the WAL it needs (--wal-method=stream: base.tar.* plus pg_wal.tar.*), so it
# restores alone, with no archive. The newest KEEP verified bases are kept (default 1 since
# 2026-12-31, owner: old backups go; the README says when it returns to 2). The pg_receivewal
# archive (indicagent-pg-wal-archive) keeps WAL from the OLDEST kept base's start, so point-in-time
# restore reaches back to that base only (up to a week with one, one to two weeks with two).
#
# Free space (2026-12-31). The new base lands before the old one goes, so a due base needs the newest
# base's size plus 10 GB, at least BASE_MIN_FREE_GB (100); with less it is skipped with exit 1, busy
# slot or not, and the unit fails with the numbers in its log. A long load must not carry the disk
# under that line, where no base fits and nothing is pruned: under BASE_LOW_FREE_GB (180) free with
# BASE_LOW_MIN_WAL_GB (40) of WAL to prune, --if-wal-over takes a base at once, over a busy slot.
#
#   pg_base_backup.sh                  take a base, verify, prune          (weekly timer)
#   pg_base_backup.sh --if-wal-over    the same, only when the WAL archived since the NEWEST
#                                      base's start passes WAL_BOUND_GB (indicagent-pg-wal-bound
#                                      timer). Measured from the newest base, not the whole
#                                      archive: the whole archive also holds the WAL since the
#                                      older base, which a new base cannot shrink below one bound,
#                                      so a whole-archive trigger would fire at every check. The
#                                      archive therefore holds at most about 2 x WAL_BOUND_GB.
#   pg_base_backup.sh --dry-run        print what a run would keep and prune; changes nothing
#
# The heavy slot (lead e2 2026-12-04): a base is about an hour of primary read, so both the weekly
# run and --if-wal-over defer (exit 0, logged) while ubuntu1 runs a heavy job or db_contention
# trips. ubuntu1's standby probe publishes that state (logs/heavy_slot.state, every 5 minutes);
# this host reads it with the read-only mirror key, and an unreadable or stale state counts as
# busy. Overrides: the WAL since the newest base passes WAL_CEILING_GB (200), or the newest base
# is older than BASE_FORCE_AGE_H (180, before the 8-day stale alert). --if-wal-over also takes
# the base a busy Sunday deferred, once the newest base is BASE_DUE_AGE_H (168) old and the slot
# is free.
#
# Order is strict: the new base lands and passes pg_verifybackup (its own WAL included) before
# any old base or archive file is deleted, so a verified base always exists and a failed backup
# leaves the old ones in place. Compression runs on this host (client-zstd), so the primary only
# serves reads; the log line records the size and wall time of every base. The primary caps slot
# retention with max_slot_wal_keep_size (100GB), so a dead archive cannot fill it.
set -euo pipefail
export LC_ALL=C
HOST=${PG_HOST:?set PG_HOST in ~/standby/hosts.env (the primary; see README)}
ROOT=${BACKUP_ROOT:-/home/bg/backup}
KEEP=${KEEP_BASE_BACKUPS:-1}
MIN_FREE_GB=${BASE_MIN_FREE_GB:-100}
LOW_FREE_GB=${BASE_LOW_FREE_GB:-180}
LOW_MIN_WAL_GB=${BASE_LOW_MIN_WAL_GB:-40}
BOUND_GB=${WAL_BOUND_GB:-100}
CEILING_GB=${WAL_CEILING_GB:-200}
DUE_AGE_H=${BASE_DUE_AGE_H:-168}
FORCE_AGE_H=${BASE_FORCE_AGE_H:-180}
SLOT_SRC=${SLOT_SRC:-bg@$HOST:indicagent/logs/heavy_slot.state}
SLOT_KEY=${MIRROR_KEY:-/home/bg/.ssh/mirror_ed25519}
SLOT_MAX_AGE_S=${SLOT_MAX_AGE_S:-900}
COMPRESS=${BASE_COMPRESS:-client-zstd:level=3,workers=8}
MODE=${1:-run}
case $MODE in
  run | --if-wal-over | --dry-run) ;;
  *) echo "usage: $0 [--if-wal-over | --dry-run]" >&2; exit 2 ;;
esac
if [[ ! $KEEP =~ ^[0-9]+$ ]] || (( KEEP < 1 )); then
  echo "KEEP_BASE_BACKUPS='$KEEP': a whole number, at least 1" >&2; exit 2
fi
mkdir -p "$ROOT/base" "$ROOT/wal"
VERIFY=$(command -v pg_verifybackup || printf '%s\n' /usr/lib/postgresql/*/bin/pg_verifybackup | sort -V | tail -n1)
# pg_waldump ships with the server package, which ubuntu2 lacks (client tools only): fall back to
# the Postgres image restore_drill.sh already uses
WALDUMP=$(command -v pg_waldump || compgen -G '/usr/lib/postgresql/*/bin/pg_waldump' | sort -V | tail -n1 || true)
IMAGE=${PG_IMAGE:-production-timescaledb:latest}
waldump() {   # waldump DIR ARGS...: pg_waldump over a WAL directory
  local dir=$1; shift
  if [[ -n $WALDUMP ]]; then "$WALDUMP" -p "$dir" "$@"
  else docker run --rm --user "$(id -u):$(id -g)" -v "$dir:$dir:ro" --entrypoint pg_waldump "$IMAGE" -p "$dir" "$@"; fi
}

# the tarball of a base, whatever its compression: gzip before 2026-12-04; with client-zstd,
# base.tar.zst and a plain pg_wal.tar (pg_basebackup compresses pg_wal.tar for client gzip only)
tarball() { compgen -G "$1/$2.tar*" | head -n1; }
# START WAL segment name of a base backup directory (GNU tar detects the compression on read)
start_wal() {
  tar -xOf "$(tarball "$1" base)" --occurrence=1 backup_label \
    | sed -n 's/^START WAL LOCATION: .*(file \([0-9A-F]\{24\}\))$/\1/p'
}
# the segment may still be the archive's open .partial one
in_archive() { compgen -G "$ROOT/wal/$1.gz*" >/dev/null; }
self_contained() { [[ -n $(tarball "$1" pg_wal) ]]; }
wal_gb() { du -s -BG "$ROOT/wal" | cut -f1 | tr -d G; }
# GB of archive files at or after a segment (log+segment only, as wal_before)
wal_since_gb() {
  find "$ROOT/wal" -maxdepth 1 -type f ! -name '*.history*' -printf '%s %f\n' \
    | awk -v from="${1:8}" 'substr($2, 9, 16) >= from { b += $1 } END { printf "%d", b / 1073741824 }'
}
bases() { find "$ROOT/base" -mindepth 1 -maxdepth 1 -type d -not -name '*.partial' -not -name '*.walcheck' | sort; }
# archive files before a segment (log+segment only: a kept base may sit on an older timeline)
wal_before() {
  local f name segment
  for f in "$ROOT"/wal/*; do
    name=${f##*/}
    segment=${name%%.*}
    [[ $segment =~ ^[0-9A-F]{24}$ ]] || continue   # WAL segments only: .history and foreign files stay
    [[ ${segment:8} < ${1:8} ]] && printf '%s\n' "$f"
  done
  return 0
}

# newest_age_h: hours since the newest base's stamp (a large number when there is none)
newest_age_h() {
  local n
  n=$(bases | tail -n1); n=${n##*/}
  [[ $n =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || { echo 100000; return; }
  echo $(( ( $(date -u +%s) - $(date -u -d "${n:0:8} ${n:9:2}:${n:11:2}:${n:13:2}" +%s) ) / 3600 ))
}
# slot_busy: true (0) with SLOT_WHY set while ubuntu1's heavy slot is held, or its state cannot be
# read or is stale; SLOT_FILE names a local state file instead (fixtures)
slot_busy() {
  local f=${SLOT_FILE:-} line ts busy
  if [[ -z $f ]]; then
    f=$(mktemp)
    rsync -q -e "ssh -i $SLOT_KEY -o BatchMode=yes -o ConnectTimeout=10" "$SLOT_SRC" "$f" 2>/dev/null \
      || { SLOT_WHY="slot state unreadable"; rm -f "$f"; return 0; }
  fi
  line=$(head -n1 "$f"); [[ -z ${SLOT_FILE:-} ]] && rm -f "$f"
  read -r ts busy SLOT_WHY <<< "$line"
  [[ $ts =~ ^[0-9]+$ ]] || { SLOT_WHY="slot state malformed: $line"; return 0; }
  (( $(date +%s) - ts <= SLOT_MAX_AGE_S )) || { SLOT_WHY="slot state $(( $(date +%s) - ts )) s old"; return 0; }
  (( ts - $(date +%s) <= 300 )) || { SLOT_WHY="slot state dated in the future (clock skew)"; return 0; }
  [[ $busy == busy=0 ]] && return 1
  return 0
}

# plan_prune: sets DROP (bases to delete), KEPT (bases kept) and PRUNE_AT (the oldest kept base's
# start: every kept base, and point-in-time restore from it, needs the archive from there)
plan_prune() {
  local all excess
  mapfile -t all < <(bases)
  excess=$(( ${#all[@]} - KEEP ))
  (( excess > 0 )) || excess=0
  DROP=("${all[@]:0:excess}")
  KEPT=("${all[@]:excess}")
  (( ${#KEPT[@]} > 0 )) || { echo "no verified base; nothing pruned" >&2; return 1; }
  PRUNE_AT=$(start_wal "${KEPT[0]}")
  if [[ -z $PRUNE_AT ]] || ! in_archive "$PRUNE_AT"; then
    echo "prune segment '$PRUNE_AT' is not in the WAL archive; nothing pruned" >&2; return 1
  fi
}
# since_newest: GB archived since the newest base's start (what --if-wal-over judges)
since_newest() {
  local newest
  newest=$(bases | tail -n1)
  [[ -n $newest ]] || { wal_gb; return; }
  wal_since_gb "$(start_wal "$newest")"
}

if [[ $MODE == --dry-run ]]; then
  size=$(since_newest)
  echo "archive $(wal_gb) GB in all, ${size} GB since the newest base; bound ${BOUND_GB} GB: --if-wal-over would $( (( size > BOUND_GB )) && echo "take a base" || echo "do nothing")"
  echo "a run first takes a new self-contained base ($COMPRESS); only if it verifies does the plan below apply, with the new base as the newest kept. On today's bases alone:"
  plan_prune
  for b in "${KEPT[@]}"; do echo "  keep  ${b##*/} ($(du -s -BG "$b" | cut -f1), $(self_contained "$b" && echo self-contained || echo needs the archive))"; done
  for b in "${DROP[@]}"; do echo "  drop  ${b##*/} ($(du -s -BG "$b" | cut -f1))"; done
  mapfile -t gone < <(wal_before "$PRUNE_AT")
  bytes=0
  (( ${#gone[@]} == 0 )) || bytes=$(printf '%s\0' "${gone[@]}" | du -cb --files0-from=- | tail -1 | cut -f1)
  echo "  archive: prune ${#gone[@]} files ($(( bytes / 1073741824 )) GB) before $PRUNE_AT"
  echo "dry run: nothing taken, nothing deleted"
  exit 0
fi

exec 9>"$ROOT/.base_backup.lock"
if ! flock -n 9; then
  # the bound check meeting the weekly run is routine (exit 0, no failed unit); a second weekly run is not
  [[ $MODE == --if-wal-over ]] && { echo "a base backup is running; the bound is checked next time"; exit 0; }
  echo "another base backup is running" >&2; exit 1
fi
rm -rf -- "$ROOT"/base/*.partial "$ROOT"/base/*.walcheck   # leftovers of failed runs; the lock means none is live
size=$(since_newest) age=$(newest_age_h)
free=$(df -BG --output=avail "$ROOT" | tail -n1 | tr -dc 0-9) || free=""
newest=$(bases | tail -n1)
need=0
if [[ -n $newest ]]; then
  need=$(du -s -BG --apparent-size "$newest" | cut -f1 | tr -d G) || { echo "cannot read the size of $newest; no base taken" >&2; exit 1; }
fi
need=$(( need + 10 ))
(( need >= MIN_FREE_GB )) || need=$MIN_FREE_GB
low=""
if [[ -n $free ]] && (( free < LOW_FREE_GB && size >= LOW_MIN_WAL_GB )); then low=1; fi
if [[ $MODE == --if-wal-over ]]; then
  if (( size > BOUND_GB )); then why="${size} GB archived since the newest base is over the ${BOUND_GB} GB bound"
  elif [[ -n $low ]]; then why="${free} GB free is under ${LOW_FREE_GB} GB and a new base prunes ${size} GB"
  elif (( age >= DUE_AGE_H )); then why="the newest base is ${age} h old (due at ${DUE_AGE_H} h)"
  else echo "${size} GB since the newest base (bound ${BOUND_GB} GB), newest base ${age} h old: no base needed"; exit 0; fi
else
  why="weekly base"
fi
if [[ -z $free ]] || (( free < need )); then
  echo "$why; SKIPPED: '$free' GB free under $ROOT, a base needs ${need} GB; newest base ${age} h old, ${size} GB of WAL since it" >&2
  exit 1
fi
if slot_busy; then
  if (( size > CEILING_GB )); then echo "$why; heavy slot busy ($SLOT_WHY) but ${size} GB is over the ${CEILING_GB} GB ceiling: taking the base"
  elif [[ -n $low ]]; then echo "$why; heavy slot busy ($SLOT_WHY) but ${free} GB is under the ${LOW_FREE_GB} GB low mark: taking the base"
  elif (( age >= FORCE_AGE_H )); then echo "$why; heavy slot busy ($SLOT_WHY) but the newest base is ${age} h old (force at ${FORCE_AGE_H} h): taking the base"
  else echo "$why; DEFERRED: heavy slot busy ($SLOT_WHY); ${size} GB since the newest base, ceiling ${CEILING_GB} GB"; exit 0; fi
else
  echo "$why; heavy slot free: taking the base"
fi
systemctl is-active --quiet indicagent-pg-wal-archive \
  || { echo "WAL archive is not running; the archive could not be pruned to this base" >&2; exit 1; }

stamp=$(date -u +%Y%m%dT%H%M%SZ)
tmp="$ROOT/base/$stamp.partial"
trap 'rm -rf -- "$tmp" "$tmp.walcheck"' EXIT   # a no-op for $tmp after the rename below
# the WAL check must be possible before an hour's copy is spent on a base it would refuse
[[ -n $WALDUMP ]] || docker image inspect "$IMAGE" >/dev/null 2>&1 \
  || { echo "no pg_waldump and no image $IMAGE to run it from; no base taken" >&2; exit 1; }
t0=$(date +%s)
# stream: the base carries its own WAL; the default temporary slot holds it during the copy
pg_basebackup -h "$HOST" -U replicator -D "$tmp" -Ft --compress="$COMPRESS" \
  --wal-method=stream --checkpoint=fast --manifest-checksums=sha256 \
  --label="ubuntu2-$stamp" --no-password
t1=$(date +%s)
[[ -n $(tarball "$tmp" base) && -n $(tarball "$tmp" pg_wal) ]] \
  || { echo "base $stamp lacks base.tar.* or pg_wal.tar.*; not kept" >&2; exit 1; }
mkdir "$tmp.walcheck"
tar -xf "$(tarball "$tmp" pg_wal)" -C "$tmp.walcheck"
# files against the manifest (PG 18 cannot parse WAL inside a tar), then the base's own WAL read
# through by pg_waldump over the manifest's WAL range: the base restores with nothing else
"$VERIFY" -F tar -n "$tmp"
range=$(tr -d ' \n' < "$tmp/backup_manifest" | grep -o '"WAL-Ranges":\[[^]]*\]')
tli=$(sed -n 's/.*"Timeline":\([0-9]*\).*/\1/p' <<< "$range")
from=$(sed -n 's/.*"Start-LSN":"\([0-9A-F/]*\)".*/\1/p' <<< "$range")
to=$(sed -n 's/.*"End-LSN":"\([0-9A-F/]*\)".*/\1/p' <<< "$range")
[[ -n $tli && -n $from && -n $to ]] || { echo "base $stamp: no WAL range in its manifest; not kept" >&2; exit 1; }
waldump "$tmp.walcheck" -q -t "$tli" -s "$from" -e "$to" \
  || { echo "base $stamp: its own WAL does not read through $from..$to; not kept" >&2; exit 1; }
rm -rf -- "$tmp.walcheck"
new_start=$(start_wal "$tmp")
if [[ -z $new_start ]] || ! in_archive "$new_start"; then
  echo "new base's start segment '$new_start' is not in the WAL archive; not kept" >&2; exit 1
fi
mv "$tmp" "${tmp%.partial}"
echo "base backup $stamp verified, self-contained: $(du -s -BG "${tmp%.partial}" | cut -f1), copy $(( t1 - t0 )) s, total $(( $(date +%s) - t0 )) s ($COMPRESS)"

plan_prune
[[ ${KEPT[-1]} == "${tmp%.partial}" ]] \
  || { echo "the newest kept base is ${KEPT[-1]##*/}, not $stamp; nothing pruned" >&2; exit 1; }
for old in "${DROP[@]}"; do rm -rf -- "$old"; done
mapfile -t gone < <(wal_before "$PRUNE_AT")
# through stdin: an argument list overflows at tens of thousands of segments
(( ${#gone[@]} == 0 )) || printf '%s\0' "${gone[@]}" | xargs -0 rm -f --
echo "kept ${#KEPT[@]} base(s); pruned ${#DROP[@]} bases and ${#gone[@]} WAL files before $PRUNE_AT; archive now $(wal_gb) GB"
