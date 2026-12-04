#!/usr/bin/env bash
# Restore drill on the newest verified base backup, in a scratch container (port 5433), removed at
# the end (container and volume).
#   restore_drill.sh <target_lsn> <reference_counts_file>
#       base + archived WAL, recovered to the LSN; table counts compared with a reference file
#       taken on the primary at that LSN (lines "<table> <count>")
#   restore_drill.sh --self-contained <tables_file>
#       the base alone, with its own pg_wal and no archive (owner 2026-12-04: a base restores by
#       itself); passes when the server reaches consistency, promotes, and every table in the file
#       (one name a line, or "<table> <anything>") answers a count, which is printed
# Base tarballs are decompressed on this host (gzip or zstd), so the image needs neither.
set -euo pipefail
if [[ ${1:-} == --self-contained ]]; then SELF=1; LIST=$2; else SELF=0; LSN=$1; REF=$2; fi
ROOT=${BACKUP_ROOT:-/home/bg/backup}
IMAGE=${PG_IMAGE:-production-timescaledb:latest}
VOL=drill_pgdata
BASE=$(find "$ROOT/base" -mindepth 1 -maxdepth 1 -type d -not -name '*.partial' -not -name '*.walcheck' | sort | tail -n1)
PGD=/var/lib/postgresql/18/docker
# base.tar.zst and a plain pg_wal.tar with client-zstd; .tar.gz before 2026-12-04
tarball() { compgen -G "$BASE/$1.tar*" | head -n1; }
decompress() { case $1 in *.zst) zstd -dcq -- "$1" ;; *.gz) gzip -dc -- "$1" ;; *) cat -- "$1" ;; esac; }
cleanup() { docker rm -f restore-drill >/dev/null 2>&1 || true; docker volume rm "$VOL" >/dev/null 2>&1 || true; }
cleanup; trap cleanup EXIT
echo "base ${BASE##*/}$( ((SELF)) && echo ', self-contained: no archive')"
t0=$(date +%s)
docker volume create "$VOL" >/dev/null
decompress "$(tarball base)" | docker run --rm -i --user root -v "$VOL":/var/lib/postgresql "$IMAGE" \
  sh -c "mkdir -p $PGD && tar -xf - -C $PGD"
if ((SELF)); then
  wal=$(tarball pg_wal)
  [[ -n $wal ]] || { echo "base ${BASE##*/} has no pg_wal.tar.*: it is not self-contained" >&2; exit 1; }
  decompress "$wal" | docker run --rm -i --user root -v "$VOL":/var/lib/postgresql "$IMAGE" \
    sh -c "mkdir -p $PGD/pg_wal && tar -xf - -C $PGD/pg_wal"
  # no restore_command and no recovery.signal: crash recovery from the base's own WAL only
  docker run --rm --user root -v "$VOL":/var/lib/postgresql "$IMAGE" sh -c \
    "chown -R postgres:postgres /var/lib/postgresql && chmod 700 $PGD"
  WALMOUNT=()
else
  # pg_receivewal writes mode 600; the container runs as another uid
  chmod a+r "$ROOT"/wal/*
  docker run --rm --user root -v "$VOL":/var/lib/postgresql "$IMAGE" sh -c \
    "printf \"restore_command = 'test -f /wal/%%f.gz && gunzip -c /wal/%%f.gz > %%p'\nrecovery_target_lsn = '$LSN'\nrecovery_target_action = 'promote'\n\" >> $PGD/postgresql.auto.conf && \
     touch $PGD/recovery.signal && chown -R postgres:postgres /var/lib/postgresql && chmod 700 $PGD"
  WALMOUNT=(-v "$ROOT/wal":/wal:ro)
fi
t1=$(date +%s)
docker run -d --name restore-drill -p 127.0.0.1:5433:5432 --shm-size 4g \
  -v "$VOL":/var/lib/postgresql "${WALMOUNT[@]}" "$IMAGE" \
  postgres -c max_connections=200 -c max_locks_per_transaction=16384 -c wal_buffers=8192 -c shared_buffers=4GB >/dev/null
state=starting
for _ in $(seq 1 360); do
  state=$(docker exec restore-drill psql -U postgres -Atc "select pg_is_in_recovery()" 2>/dev/null || echo starting)
  [[ $state == f ]] && break
  [[ $(docker inspect -f '{{.State.Running}}' restore-drill) == true ]] || break
  sleep 10
done
[[ $state == f ]] || { docker logs --tail 20 restore-drill; echo "recovery did not finish" >&2; exit 1; }
t2=$(date +%s)
fail=0; compared=0
if ((SELF)); then
  while read -r table _rest; do
    [[ -z $table || $table == LSN_* || $table == \#* ]] && continue
    got=$(docker exec restore-drill psql -U postgres -d indicagent -Atc "select count(*) from $table") \
      || { echo "FAIL  $table"; fail=1; continue; }
    compared=$((compared+1)); echo "OK    $table $got"
  done < "$LIST"
else
  while read -r table expected; do
    [[ $table == LSN_* ]] && continue
    got=$(docker exec restore-drill psql -U postgres -d indicagent -Atc "select count(*) from $table")
    compared=$((compared+1))
    if [[ $got == "$expected" ]]; then echo "OK    $table $got"; else echo "DIFF  $table restored=$got reference=$expected"; fail=1; fi
  done < "$REF"
fi
(( compared > 0 )) || { echo "the table file compared no tables" >&2; exit 1; }
echo "extract $((t1-t0)) s, recovery $((t2-t1)) s, total $(( $(date +%s)-t0 )) s"
exit "$fail"
