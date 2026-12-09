#!/bin/bash
# DRAFT, NOT ARMED (indicagent-68 for lead e2, 2026-12-03). The 698 StepM null battery at block 126, then the counted 1d
# sweep's selection read (logs/lead/prep-sweep-result-read.md): record -> IC measure -> this battery -> select_books.
# The battery is a heavy job (16 to 20 h planned, 40 h reserved; logs/lead/prep-698-battery.md), so it takes the one
# slot at a named point, never "whenever host_gate passes": a gap between two tier-load years would pass the gate.
# Slot rule (lead e2, 2026-12-03): when chain-post-ic.sh prints its DONE line (tier load, gate rerun and recheck done),
# the battery takes that slot, before Part B and Part C, if now <= POST_IC_CUTOFF. That cutoff is the owner's intraday
# start deadline (2026-12-08 12:00Z) less the 40 h battery reserve and about 12 h for the B2 landing and the scope-all
# pilot. Later than the cutoff, the slot is deferred to the scope-all run after its ic_measure completes (before its intraday records;
# logs/lead/scope_all/run_id.txt). The decision and its inputs are one log line.
# Main at DONE time is enough: the batch stack (B2) touches no StepM, battery, select_books, launcher or ledger file.
# State comes from files, the database and exit codes; no pgrep; every stop is loud (logged, exit 1); it self-freezes.
# Usage: setsid -f bash /home/bg/dev/indicagent/logs/lead/chain-battery-698.sh
REPO=/home/bg/dev/indicagent
cd "$REPO" || exit 1
if [ -z "${CHAIN_FROZEN:-}" ]; then
  frozen=logs/lead/chain-battery-698.armed.$(date -u +%Y%m%dT%H%M%SZ).sh
  cp "$0" "$frozen" || { echo "cannot freeze $0 to $frozen" >&2; exit 2; }
  CHAIN_FROZEN=$frozen exec bash "$frozen"
fi
PY=$REPO/.venv/bin/python
OUT=logs/lead/chain-battery-698.out
WT=$(dirname "$REPO")/indicagent-wt-battery126
RECORD=$REPO/logs/lead/stepm_null_battery_s4000_block126.json
POST_IC_CUTOFF=${POST_IC_CUTOFF:-2026-12-06T08:00:00Z}   # lead ruling 2026-12-03; 23:59Z re-arm sets it in the past: all-timeframe recompute first (owner), the battery takes the scope-all slot
N_LOOKS=${N_LOOKS:-1624}   # the declared batch, ledger 2026-12-03i
WAIT_H=${WAIT_H:-720}   # hours the slot may be awaited (the scope-all stage can take 14 days at worst)
SQL() { env PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -Atc "$1"; }
log() { echo "$(date -u +%FT%TZ) $*" >> "$OUT"; }
stop() { log "STOP: $*"; exit 1; }
T0=$(date +%s)
late() { [ $(( $(date +%s) - T0 )) -gt $(( WAIT_H * 3600 )) ]; }
CUTOFF_S=$(date -u -d "$POST_IC_CUTOFF" +%s) || exit 2
log "armed: slot auto (post-ic cutoff $POST_IC_CUTOFF), frozen $CHAIN_FROZEN"

# 1. the slot: the post-ic DONE line first, then the cutoff decides
# Only the lines after chain-post-ic's last " armed: " line count: a resumed post-ic appends to the same file, and a stale
# STOP or DONE from an earlier arming must not decide this chain (48's review of chain-post-ic, 2026-12-04).
post_ic_now() { awk '/ armed: /{buf=""} {buf=buf $0 "\n"} END{printf "%s", buf}' logs/lead/chain-post-ic.out 2>/dev/null; }
post_ic_done() { post_ic_now | grep -q "DONE[^:]*:.*recheck equal"; }
# The scope-all slot is after that run's ic_measure and before its intraday records (lead e2, 2026-12-04: chain-scope-all
# runs the IC measure first with the timers kept held, then this battery, then the records; 48's F1: select_books reads
# every counted attempt of the vintage, so the battery and selection run while the vintage holds only the 1,624 1d attempts).
scope_all_icm_done() {
  local run; run=$(cat logs/lead/scope_all/run_id.txt 2>/dev/null) || return 1
  [ -n "$run" ] && [ "$(SQL "select status from corpus_run_step where run_id='$run' and step='ic_measure'")" = completed ]
}
until post_ic_done; do
  failed=$(post_ic_now | grep -m1 "STOP:")
  [ -z "$failed" ] || stop "chain-post-ic stopped: $failed"
  late && stop "chain-post-ic printed no DONE line after $WAIT_H h"
  sleep 600
done
DONE_AT=$(post_ic_now | grep -m1 "DONE[^:]*:.*recheck equal" | cut -d' ' -f1)
NOW=$(date +%s)
if [ "$NOW" -le "$CUTOFF_S" ]; then
  SLOT=post-ic
  log "slot decision: post-ic (chain-post-ic DONE at $DONE_AT, now $(date -u +%FT%TZ) <= cutoff $POST_IC_CUTOFF)"
else
  SLOT=scope-all
  log "slot deferred: scope-all (chain-post-ic DONE at $DONE_AT, now $(date -u +%FT%TZ) > cutoff $POST_IC_CUTOFF); waiting for the scope-all run's ic_measure"
  until scope_all_icm_done; do
    run=$(cat logs/lead/scope_all/run_id.txt 2>/dev/null)
    [ -z "$run" ] || [ "$(SQL "select status from corpus_run_step where run_id='$run' and step='ic_measure'")" != failed ] \
      || stop "scope-all ic_measure failed (run $run)"
    late && stop "the scope-all ic_measure did not complete within $WAIT_H h"
    sleep 600
  done
  log "slot scope-all reached: run $(cat logs/lead/scope_all/run_id.txt) ic_measure completed"
fi

# 2. the battery worktree at a published commit, then the launcher's own read-only check, retried
git fetch -q origin || stop "git fetch failed"
if [ ! -d "$WT" ]; then git worktree add -q --detach "$WT" origin/main || stop "cannot add $WT"; fi
COMMIT=$(git -C "$WT" rev-parse HEAD)
git merge-base --is-ancestor "$COMMIT" origin/main || stop "$WT HEAD $COMMIT is not published"
[ -z "$(git -C "$WT" status --porcelain --untracked-files=no)" ] || stop "$WT has tracked changes"
ARGS=(--sims 1000 --reps 500 --fwer 0.05 --studentize draw --seed-base 0)   # ledger 2026-11-28b and 2026-11-28c
until bash scripts/ops/ic_sweep_launch.sh --check battery "$WT" - "$RECORD" > logs/lead/battery126_check.out 2>&1; do
  log "battery check refused: $(grep -m1 REFUSED logs/lead/battery126_check.out | cut -c1-160)"
  late && stop "battery still refused at the deadline (logs/lead/battery126_check.out)"
  sleep 300
done
# the vintage holds only the declared 1d sweep: an intraday (or any other) evidence row stops here, before 18 h of battery,
# because select_books prices every counted attempt of the vintage (48's F1; review of the KEEP_HOLD order, 2026-12-04)
total=$(SQL "select count(*) from research_run where vintage = 'vintage_1' and kind in ('evidence', 'book_test', 'pod_book', 'subset_refit')")   # the kinds select_books prices (48's nit)
[ "$total" = "$N_LOOKS" ] || stop "vintage_1 holds $total evidence rows, not the declared $N_LOOKS: rows beyond the 1d sweep are in the vintage, so the 1d battery cannot attest the selection"
log "battery launch at $COMMIT, record $RECORD"
bash scripts/ops/ic_sweep_launch.sh battery "$WT" - "$RECORD" "${ARGS[@]}" > logs/lead/battery126_launch.out 2>&1 < /dev/null
rc=$?
[ "$rc" -eq 0 ] || stop "battery exited $rc (logs/lead/battery126_launch.out). A failure is recorded, not tuned (2026-11-28b): the owner rules on the next step"
"$PY" -c "import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if d.get('complete') and float(d.get('block_mean',0))==126 else 1)" "$RECORD" \
  || stop "battery exit 0 but $RECORD is not complete at block 126"
log "battery complete: $(sha256sum "$RECORD" | cut -c1-16)"

# 3. the counted selection read (select_books refuses a failing battery cell itself)
SEL=logs/lead/sweep_selection_$(date -u +%Y%m%dT%H%M%SZ).json
"$PY" scripts/research/select_books.py --battery "$RECORD" > "$SEL" 2> "${SEL%.json}.err"
rc=$?
[ "$rc" -eq 0 ] || stop "select_books exited $rc: $(tail -1 "${SEL%.json}.err" | cut -c1-200) (not a result; --diagnostic is never the counted answer)"
# 4. the read-only checks of prep-sweep-result-read.md
n=$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['attempts'])" "$SEL")
[ "$n" = "$N_LOOKS" ] || stop "the selection universe holds $n attempts, not the declared $N_LOOKS"
counts=$(SQL "select count(*) || '|' || count(distinct spec_hash) from research_run where vintage = 'vintage_1' and kind = 'evidence' and spec_path like 'research/sweeps/1d_h%'")
[ "$counts" = "$N_LOOKS|8" ] || stop "vintage_1 sweep rows are $counts, not $N_LOOKS|8"
total=$(SQL "select count(*) from research_run where vintage = 'vintage_1' and kind in ('evidence', 'book_test', 'pod_book', 'subset_refit')")   # the kinds select_books prices (48's nit)
[ "$total" = "$N_LOOKS" ] || stop "vintage_1 holds $total evidence rows after the selection, not the declared $N_LOOKS"
last=$(SQL "select max(s) from research_run_series rs join research_run r using (run_id), unnest(rs.sessions) s where r.vintage = 'vintage_1'")
[[ "$last" < "2025-12-24" ]] || stop "a stored series reaches $last, at or after oos_start"
log "DONE: selection $SEL (attempts $N_LOOKS, 8 blocks, last session $last). Next: the report from the template, then e2's ledger entry"
exit 0
