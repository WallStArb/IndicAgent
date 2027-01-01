#!/usr/bin/env bash
# Run the CI lint and plugin-invariant steps in CI's own environment: a Python 3.13 venv holding only
# ruff, black, vulture, mypy and mypy-baseline. CI's mypy baseline is built there, and the project
# .venv (full requirements, other versions) gives different mypy results, so a green local mypy is
# no promise of a green CI. Run before a push; read the result after with tools/ci_status.py.
#
#   tools/lint_env_check.sh            # all steps, from the repo or worktree you are in
#
# The venv is cached in $LINT_ENV (default ~/.cache/indicagent/lint-env) and re-synced to the newest
# allowed versions on each run, as CI installs fresh with the same specifiers; the uv cache makes
# the sync a no-op when nothing moved. Every step runs even after a failure, then the summary names
# each failed step. Exit 0 only when all pass. The ratchets step runs tests/unit/test_code_health_ratchets.py
# with the project venv (CI failed on it twice after a green lint_env_check; signal check date 2027-01-18).
set -u
cd "$(git rev-parse --show-toplevel)"

ENV_DIR="${LINT_ENV:-$HOME/.cache/indicagent/lint-env}"
SPECS=('ruff>=0.15.0' 'black>=26.1.0' 'vulture>=2.11' 'mypy>=2.5,<2.6' 'mypy-baseline>=0.7.4')  # keep equal to .github/workflows/ci.yml

[ -x "$ENV_DIR/bin/python" ] || uv venv --quiet --python 3.13 "$ENV_DIR" || exit 2
uv pip install --quiet --upgrade --python "$ENV_DIR/bin/python" "${SPECS[@]}" || exit 2
export PATH="$ENV_DIR/bin:$PATH"

failed=()
step() {
  local name=$1; shift
  echo "[lint_env_check] $name"
  "$@" || failed+=("$name")
}

mypy_filter() { set +o pipefail; mypy src/ --ignore-missing-imports | mypy-baseline filter; }
plugins() {
  find src/intelligence/ -name "*.py" | tools/check_plugin_invariants.sh class-naming &&
  find src/intelligence/ -name "*.py" | tools/check_plugin_invariants.sh file-naming &&
  tools/check_plugin_invariants.sh ring0-boundary
}
counterfactual() {
  git diff --name-only --diff-filter=ACM origin/main...HEAD -- '*.sql' | grep -E '(migrations?)/' |
    tools/check_counterfactual_ledger.sh
}

# CI's Unit Tests job runs the shrink-only baseline ratchets; the lint venv has no pytest, so use the
# project venv (full path; a worktree has none, so resolve the primary checkout). Only that file runs
# (a few seconds). Below the 4 GiB memory floor the step fails rather than skips: nothing was checked.
# The test needs well under 1 GiB; a higher floor would block every lint during a heavy job.
ratchets() {
  local root py avail_kb
  root=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
  py="$root/.venv/bin/python"
  [ -x "$py" ] || { echo "ratchets: $py missing"; return 1; }
  avail_kb=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
  [ "${avail_kb:-0}" -ge 4194304 ] || { echo "ratchets: MemAvailable under 4 GiB; rerun when free"; return 1; }
  "$py" -m pytest -n 0 -p no:cacheprovider tests/unit/test_code_health_ratchets.py
}

# The doc-push tests CI runs in its Unit Tests job (none needs a database), so a doc or planning push
# is checked before it leaves: dangling references, todo priorities links, STATE schema numbers and
# the rebuild preconditions. Same memory floor and project venv as the ratchets step.
doc_tests() {
  local root py avail_kb
  root=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
  py="$root/.venv/bin/python"
  [ -x "$py" ] || { echo "doc-tests: $py missing"; return 1; }
  avail_kb=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
  [ "${avail_kb:-0}" -ge 4194304 ] || { echo "doc-tests: MemAvailable under 4 GiB; rerun when free"; return 1; }
  "$py" -m pytest -n 0 -p no:cacheprovider tests/unit/test_no_dangling_references.py \
    tests/unit/test_todo_priorities_link_integrity.py tests/unit/test_doc_schema_numbers.py \
    tests/unit/test_rebuild_preconditions.py
}

# git's ref list reaches a pre-push hook once, on stdin; three steps read it.
refs=
[ -p /dev/stdin ] && refs=$(cat)
on_refs() { printf '%s\n' "$refs" | "$@"; }

step secrets on_refs python tools/check_secrets.py
step simplify-line on_refs python tools/check_simplify.py
step attribution on_refs python tools/check_attribution.py
step ruff ruff check .
step black black --check .
step vulture vulture
step mypy bash -c "$(declare -f mypy_filter); mypy_filter"
step duplicate-tests python tools/check_duplicate_tests.py
step glossary python tools/check_glossary.py --all --baseline tools/glossary_baseline.json
step plugin-invariants plugins
step counterfactual-ledger counterfactual
step ratchets ratchets
step doc-tests doc_tests

if [ ${#failed[@]} -gt 0 ]; then
  echo "[lint_env_check] FAILED: ${failed[*]}"
  exit 1
fi
echo "[lint_env_check] all steps passed"
