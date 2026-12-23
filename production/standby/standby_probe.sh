#!/usr/bin/env bash
# Runs on ubuntu1. Reads the state of the ubuntu2 backup jobs over key-based ssh and writes
# node-exporter textfile metrics, so a stale or failed backup shows in Prometheus and Grafana.
# Read-only on ubuntu2; it never changes what the backup scripts do. A missing fact becomes 0
# (an ancient timestamp), so an unreadable job turns red instead of silently absent.
set -euo pipefail
OUT=${TEXTFILE_DIR:-/var/lib/node-exporter-textfile}/standby.prom
tmp=$(mktemp "$OUT.XXXXXX")
trap 'rm -f "$tmp"' EXIT

# ubuntu1's heavy slot, published for ubuntu2's base backups (lead e2 2026-12-04: an off-cycle base
# is an hour of primary read, so it waits while a heavy job holds the slot). ubuntu2 sees neither
# this host's processes nor pg_stat_activity, and reads the file with its read-only mirror key.
# One line: "<epoch> busy=<0|1> <reason>". The heavy jobs come from scripts/ops/heavy_jobs.txt
# through tools/proc.py (never pgrep); db_contention.py exit 1 also counts as busy. A failure to
# judge, or a check timing out, writes busy=1, so ubuntu2 defers rather than guesses.
REPO=$(cd "$(dirname "$0")/../.." && pwd)
SLOT=$REPO/logs/heavy_slot.state
(
  cd "$REPO" || exit 1
  busy=1 why="unjudged"
  heavy_re=$(COLLECT_REFUSALS=1 bash -c '. scripts/ops/guarded_run_common.sh >/dev/null 2>&1; printf %s "$HEAVY_JOB_RE"') || heavy_re=""
  # each check is time-boxed: a wedged database must not hang the probe and stop the metrics
  rc=0; jobs=$(timeout 60 .venv/bin/python tools/proc.py find "${heavy_re:-^$}" --skip-launchers 2>/dev/null) || rc=$?
  # proc.py find: 0 with matches, 1 with none; anything else (or no regex) leaves it unjudged
  if [[ -n $heavy_re ]] && (( rc <= 1 )); then
    if (( rc == 0 )) && [[ -n $jobs ]]; then
      why="heavy job: $(awk -F'\t' '{print $1}' <<< "$jobs" | paste -sd, -)"
    elif timeout 60 .venv/bin/python scripts/ops/db_contention.py >/dev/null 2>&1; then
      busy=0 why="idle"
    else
      why="db_contention exit $? (124: timed out)"
    fi
  fi
  printf '%s busy=%s %s\n' "$(date +%s)" "$busy" "$why" > "$SLOT.tmp" && mv "$SLOT.tmp" "$SLOT"
) || true

STANDBY=${STANDBY_HOST:-$(sed -n 's/^STANDBY_HOST=//p' "$REPO/.env" 2>/dev/null || true)}
[[ -n $STANDBY ]] || { echo "standby_probe: STANDBY_HOST is not set and $REPO/.env has none" >&2; exit 1; }
# The remote side prints finished metric lines.
metrics=$(ssh -o BatchMode=yes -o ConnectTimeout=10 "$STANDBY" bash -s <<'REMOTE'
job() { echo "standby_job_last_success_timestamp_seconds{task=\"$1\"} ${2:-0}"; }
echo "# TYPE standby_job_last_success_timestamp_seconds gauge"
job base_backup "$(stat -c %Y ~/backup/base/*Z/backup_manifest 2>/dev/null | sort -n | tail -1)"
job data_mirror "$(journalctl -u indicagent-data-mirror.service -g 'mirror complete' -n1 -o short-unix --no-pager 2>/dev/null | grep -E '^[0-9]' | cut -d. -f1)"
log=~/backup/restore_drill.log
# a drill counts only if it compared tables and found no difference
if grep -q '^extract' "$log" 2>/dev/null && ! grep -q '^DIFF' "$log"; then drill=$(stat -c %Y "$log"); fi
job restore_drill "${drill:-}"
echo "# TYPE standby_wal_archive_newest_timestamp_seconds gauge"
# find, not a glob: `stat ~/backup/wal/*` overflowed the argument list at 82,584 segments and
# read 0 for the whole 2026-12-03 disk-full outage
echo "standby_wal_archive_newest_timestamp_seconds $(find ~/backup/wal -maxdepth 1 -type f -printf '%T@\n' 2>/dev/null | sort -n | tail -1 | cut -d. -f1 | grep . || echo 0)"
# free space where the backups live (ubuntu2 has no node exporter); one line per path, labelled
# with the mount it resolves to. A df failure prints nothing, and StandbyDiskSpaceUnknown fires.
# (each metric family is one contiguous group, as the text format requires)
fs=$(for path in / ~/backup; do
  df -B1 --output=target,avail,size "$path" 2>/dev/null | tail -n +2 | sed "s|^|$path |"
done)
echo "# TYPE standby_filesystem_avail_bytes gauge"
echo "$fs" | awk 'NF == 4 {printf "standby_filesystem_avail_bytes{path=\"%s\",mountpoint=\"%s\"} %s\n", $1, $2, $3}'
echo "# TYPE standby_filesystem_size_bytes gauge"
echo "$fs" | awk 'NF == 4 {printf "standby_filesystem_size_bytes{path=\"%s\",mountpoint=\"%s\"} %s\n", $1, $2, $4}'
echo "# TYPE standby_unit_active gauge"
echo "# TYPE standby_unit_failed gauge"
for unit in indicagent-pg-wal-archive.service indicagent-pg-base-backup.service indicagent-pg-wal-bound.service indicagent-data-mirror.service; do
  systemctl is-active --quiet "$unit" && a=1 || a=0
  systemctl is-failed --quiet "$unit" && f=1 || f=0
  echo "standby_unit_active{unit=\"$unit\"} $a"
  echo "standby_unit_failed{unit=\"$unit\"} $f"
done
REMOTE
) || metrics=""

{
  echo "# TYPE standby_probe_success gauge"
  echo "standby_probe_success $([[ -n $metrics ]] && echo 1 || echo 0)"
  echo "# TYPE standby_probe_timestamp_seconds gauge"
  echo "standby_probe_timestamp_seconds $(date +%s)"
  echo "$metrics"
} >"$tmp"
chmod 644 "$tmp"
mv "$tmp" "$OUT"
trap - EXIT
