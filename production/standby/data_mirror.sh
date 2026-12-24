#!/usr/bin/env bash
# Second copy of the files on ubuntu1 that nothing else holds (owner 2026-12-04: ubuntu2 keeps the
# DB protection and the irreplaceable files only). An include-list, everything else excluded:
#   - indicagent/data, without the cost-calibration tape slices (data/massive/tapes, 425 GB,
#     ubuntu1 only) and the pilot copies (data/massive/pilot): the Massive archive
#     (data/massive/files, reference, manifest) and the small hand-built data sets;
#   - every project's untracked secrets and config: .env and .env.local at a project's top,
#     indicagent/production/.env, and each project's .claude/settings*.json;
#   - the .git of projects with commits not yet pushed (MIRROR_GIT), so those commits survive;
#   - whole projects with no git remote at all (MIRROR_WHOLE).
# Logs, worktrees and pushed projects are not copied: git or the live services rebuild them.
# Pull only: the key on ubuntu1 is restricted to read-only rsync of /home/bg/dev (rrsync -ro), so
# this host cannot modify it. No --delete: a name removed on ubuntu1 stays in the mirror. A live
# .git can be momentarily inconsistent mid-copy; the next run repairs it.
#   data_mirror.sh             pull, then check that data/massive/files matches the source
#   data_mirror.sh --dry-run   print what a pull would copy, and what in the mirror is no longer
#                              included; changes nothing
#   data_mirror.sh --prune-excluded
#                              delete from the mirror exactly the files the filter no longer
#                              includes, only within 26 h of a successful pull (never the source)
set -euo pipefail
SRC=${MIRROR_SRC:-bg@${PG_HOST:?set PG_HOST in ~/standby/hosts.env (the primary; see README)}}
KEY=${MIRROR_KEY:-/home/bg/.ssh/mirror_ed25519}
DST=${MIRROR_ROOT:-/home/bg/mirror/dev}
read -r -a GIT_REPOS <<< "${MIRROR_GIT:-indicagent crd-agents}"
read -r -a WHOLE <<< "${MIRROR_WHOLE:-backups crd-agents-share}"
MODE=${1:-run}
case $MODE in
  run | --dry-run | --prune-excluded) ;;
  *) echo "usage: $0 [--dry-run | --prune-excluded]" >&2; exit 2 ;;
esac
SSH="ssh -i $KEY -o BatchMode=yes"

# Hold (2026-12-24): tapes_windows_46 grows to about 325 GB while its pull runs. It stays out until a base backup dated
# HOLD_UNTIL_BASE or later exists, so the 12-27 base has headroom; then the next run copies it. No edit ends the hold.
HOLD_UNTIL_BASE=20261227
newest_base=$(find "${MIRROR_BASE_DIR:-/home/bg/backup/base}" -mindepth 1 -maxdepth 1 -name '????????T??????Z' -printf '%f\n' \
  2>/dev/null | sort | tail -n1) || newest_base=
HOLD=()
if [[ $newest_base < $HOLD_UNTIL_BASE ]]; then
  HOLD=(--exclude=/indicagent/data/massive/tapes_windows_46/)
  echo "holding tapes_windows_46: newest base '${newest_base}' is older than $HOLD_UNTIL_BASE" >&2
fi

# first match wins: the tape and pilot excludes sit above the data include
FILTER=(
  "${HOLD[@]}"
  --exclude=.venv/ --exclude=node_modules/ --exclude=__pycache__/ --exclude=.pytest_cache/
  --exclude=/indicagent/data/massive/tapes/ --exclude=/indicagent/data/massive/pilot/
  --include=/indicagent/ --include=/indicagent/data/*** --include=/indicagent/production/
  --include=/indicagent/production/.env
)
for repo in "${GIT_REPOS[@]}"; do FILTER+=("--include=/$repo/" "--include=/$repo/.git/***"); done
for dir in "${WHOLE[@]}"; do FILTER+=("--include=/$dir/***"); done
FILTER+=(--include=/*/ --include=/*/.env --include=/*/.env.local
  --include=/*/.claude/ --include=/*/.claude/settings*.json --exclude=*)

# excluded_list FILE: writes, NUL-separated and relative to DST, every file or link in the mirror
# the filter no longer includes. rsync applies the same FILTER to the mirror itself, so the list
# cannot drift from what a pull copies (a project's .env stays, the rest of that project goes).
# Fails closed: a listing error, an empty kept set, a name rsync had to escape, or a protected
# path (the Massive files, a .env) on the list each return 1 and nothing is written for deletion.
excluded_list() {
  local out=$1 kept all rc=0
  kept=$(mktemp) all=$(mktemp)
  (cd "$DST" && find . \( -type f -o -type l \) ! -path ./.mirror_complete -printf '%P\0' | sort -z) > "$all"
  # -8: names as raw bytes, so a UTF-8 name lists as itself, not as \#ooo escapes
  rsync -a -m -8 --list-only "${FILTER[@]}" "$DST/" > "$kept.raw" || rc=$?
  if (( rc != 0 )); then echo "listing failed (rsync exit $rc); nothing pruned" >&2; rm -f "$kept" "$kept.raw" "$all"; return 1; fi
  awk '$1 !~ /^d/ { l = ($1 ~ /^l/); sub(/^([^ ]+ +){4}/, ""); if (l) sub(/ -> .*$/, "");
                    printf "%s%c", $0, 0 }' "$kept.raw" | sort -z > "$kept"
  rm -f "$kept.raw"
  if [[ ! -s $kept ]] || ! grep -qz '^indicagent/data/massive/files/' "$kept"; then
    echo "the kept set is empty or lacks data/massive/files; nothing pruned" >&2; rm -f "$kept" "$all"; return 1
  fi
  if grep -qzF '\#' "$kept"; then
    echo "rsync escaped a name in the listing; nothing pruned" >&2; rm -f "$kept" "$all"; return 1
  fi
  comm -z -23 "$all" "$kept" > "$out"
  rm -f "$kept" "$all"
  if grep -qzE '^indicagent/data/massive/files/|(^|/)\.env(\.local)?$' "$out"; then
    echo "a protected path (data/massive/files or a .env) is on the delete list; nothing pruned" >&2; return 1
  fi
}
summary() {   # bytes and files per top-level entry (two levels under indicagent), from a list file
  (cd "$DST" && xargs -0 -r stat --printf '%s %n\n' -- < "$1") \
    | awk '{ n = split($2, p, "/"); k = (p[1] == "indicagent" && n > 2) ? p[1] "/" p[2] : p[1];
             b[k] += $1; c[k]++ } END { for (k in b) printf "  %-60s %8.2f GB %8d files\n", k, b[k] / 1e9, c[k] }' \
    | sort
}
MARKER=$DST/.mirror_complete

if [[ $MODE == --dry-run ]]; then
  rsync -a -n -m --stats -e "$SSH" "${FILTER[@]}" "$SRC:." "$DST/" \
    | grep -E '^(Number of (regular )?files|Total (transferred )?file size)'
  echo "in the mirror and no longer included (--prune-excluded removes these after a successful run):"
  list=$(mktemp); trap 'rm -f "$list"' EXIT
  excluded_list "$list"
  summary "$list"
  echo "  total $(tr -cd '\0' < "$list" | wc -c) files"
  echo "dry run: nothing copied, nothing deleted"
  exit 0
fi

if [[ $MODE == --prune-excluded ]]; then
  # a held directory is not excluded for good: pruning would delete its copy
  (( ${#HOLD[@]} == 0 )) || { echo "prune REFUSED: a hold is active (HOLD_UNTIL_BASE=$HOLD_UNTIL_BASE)" >&2; exit 5; }
  # only after a pull that ended with its Massive check passed, within the last 26 hours
  [[ -n $(find "$MARKER" -mmin -1560 2>/dev/null) ]] \
    || { echo "prune REFUSED: no successful pull in the last 26 h ($MARKER)" >&2; exit 5; }
  [[ -d $DST/indicagent/data/massive/files ]] || { echo "prune REFUSED: data/massive/files is missing" >&2; exit 5; }
  before=$(du -s -BG "$DST" | cut -f1)
  list=$(mktemp); trap 'rm -f "$list"' EXIT
  excluded_list "$list"
  removed=$(tr -cd '\0' < "$list" | wc -c)
  (cd "$DST" && xargs -0 -r rm -f -- < "$list")
  find "$DST" -mindepth 1 -type d -empty -delete
  [[ -d $DST/indicagent/data/massive/files ]] || { echo "prune left no data/massive/files" >&2; exit 6; }
  echo "pruned $removed excluded files; mirror $before -> $(du -s -BG "$DST" | cut -f1)"
  exit 0
fi

mkdir -p "$DST"
# Fail loudly before pulling when the mirror disk is nearly full (a full disk mid-pull leaves a
# torn copy); the floor is spare space in GB that must remain before the pull starts.
MIN_FREE_GB=${MIRROR_MIN_FREE_GB:-40}
avail_gb=$(( $(df -B1 --output=avail "$DST" | tail -1) / 1073741824 ))
if (( avail_gb < MIN_FREE_GB )); then
  echo "mirror REFUSED: ${avail_gb} GB free on $DST, floor ${MIN_FREE_GB} GB" >&2
  exit 3
fi
rc=0
rsync -a -m --partial -e "$SSH" "${FILTER[@]}" "$SRC:." "$DST/" || rc=$?
# 24 = source files vanished mid-transfer (rotating logs); not an error for a mirror
(( rc == 0 || rc == 24 )) || exit "$rc"
# the Massive archive is the reason this mirror exists: it must be present and match the source
[[ -d $DST/indicagent/data/massive/files ]] \
  || { echo "mirror INCOMPLETE: indicagent/data/massive/files is missing" >&2; exit 4; }
stale=$(rsync -a -n --out-format='%n' -e "$SSH" "$SRC:indicagent/data/massive/files/" \
  "$DST/indicagent/data/massive/files/" | grep -cv '/$' || true)
(( stale == 0 )) || { echo "mirror INCOMPLETE: $stale files of data/massive/files differ from the source" >&2; exit 4; }
touch "$MARKER"
echo "mirror complete $(date -u +%FT%TZ)"
