#!/usr/bin/env bash
# Base backup of the primary: self-contained, verified, then prune (owner 2026-12-04, lead e2
# revision 3: ubuntu2's 914 GB holds base backups, the WAL archive and the irreplaceable files;
# the streaming standby is retired; WAL growth is bounded).
#
# Each base carries the WAL it needs (--wal-method=stream: base.tar.* plus pg_wal.tar.*), so it
# restores alone, with no archive. The newest KEEP verified bases are kept (default 2). The
# pg_receivewal archive (indicagent-pg-wal-archive) keeps WAL from the OLDEST kept base's start,
# so point-in-time restore spans both bases (about two weeks).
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
# Order is strict: the new base lands and passes pg_verifybackup (its own WAL included) before
# any old base or archive file is deleted, so a verified base always exists and a failed backup
# leaves the old ones in place. Compression runs on this host (client-zstd), so the primary only
# serves reads; the log line records the size and wall time of every base. The primary caps slot
# retention with max_slot_wal_keep_size (100GB), so a dead archive cannot fill it.
set -euo pipefail
export LC_ALL=C
HOST=${PG_HOST:-192.168.68.60}
ROOT=${BACKUP_ROOT:-/home/bg/backup}
KEEP=${KEEP_BASE_BACKUPS:-2}
BOUND_GB=${WAL_BOUND_GB:-100}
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
WALDUMP=$(command -v pg_waldump || printf '%s\n' /usr/lib/postgresql/*/bin/pg_waldump | sort -V | tail -n1)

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
if [[ $MODE == --if-wal-over ]]; then
  size=$(since_newest)
  (( size > BOUND_GB )) || { echo "${size} GB archived since the newest base, bound ${BOUND_GB} GB: no base needed"; exit 0; }
  echo "${size} GB archived since the newest base is over the ${BOUND_GB} GB bound: off-cycle base"
fi
systemctl is-active --quiet indicagent-pg-wal-archive \
  || { echo "WAL archive is not running; the archive could not be pruned to this base" >&2; exit 1; }

stamp=$(date -u +%Y%m%dT%H%M%SZ)
tmp="$ROOT/base/$stamp.partial"
rm -rf -- "$ROOT"/base/*.partial "$ROOT"/base/*.walcheck   # leftovers of failed runs; the lock means none is live
trap 'rm -rf -- "$tmp" "$tmp.walcheck"' EXIT   # a no-op for $tmp after the rename below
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
"$WALDUMP" -q -p "$tmp.walcheck" -t "$tli" -s "$from" -e "$to" \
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
