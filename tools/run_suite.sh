#!/usr/bin/env bash
# The unit suite, one at a time on this host: tools/run_suite.sh <label> [workers] [pytest args...]
# Every worktree takes the same lock, in the main checkout, so two sessions cannot overlap (they
# did three times between 2026-12-18 and 12-25). Writes the start and exit lines to summary.log
# (UTC) and exits with pytest's code. Start it in the background: a suite outlasts a foreground
# command's limit under load.
set -uo pipefail

label=${1:?usage: run_suite.sh <label> [workers] [pytest args...]}
workers=${2:-auto}
shift $(($# > 1 ? 2 : 1))

main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)") || exit 2
dir=${SUITE_DIR:-$main/logs/lead/suites}
python=${PYTHON:-$main/.venv/bin/python}
mkdir -p "$dir" || exit 2

exec 9>>"$dir/suite.lock" || exit 2
if ! flock -n 9; then
    echo "run_suite: waiting for the running suite ($(cat "$dir/suite.holder" 2>/dev/null))" >&2
    flock 9 || exit 2
fi

now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
head=$(git rev-parse --short HEAD)
[ -n "$(git status --porcelain --untracked-files=no)" ] && head="$head+dirty"
echo "$label since $(now)" >"$dir/suite.holder"
echo "$label start $(now) head=$head (-n $workers)" >>"$dir/summary.log"
"$python" -m pytest tests/unit/ -n "$workers" -p no:cacheprovider "$@" 9>&-   # a leftover child must not keep the lock
rc=$?
echo "$label suite exit=$rc $(now)" >>"$dir/summary.log"
exit "$rc"
