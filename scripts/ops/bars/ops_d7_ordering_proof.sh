#!/usr/bin/env bash
# ops_d7_ordering_proof.sh - the systemd ordering of todo 707, shown on transient user units (no unit file, no
# daemon-reload, nothing of the real units touched). Four stand-ins carry the real ordering: the two derivations
# After= the nightly, D7 After= all three. Each records when it starts and ends. Durations are the 2026-11-28
# catch-up's, scaled 1:600 (nightly 16 min -> 1.6 s, 1d derivation 18 min -> 1.8 s; the 2 h grid derivation is cut
# to 4 s). Three scenarios:
#   catchup     all four queued in the same second, D7 second, as the Persistent=true catch-up did at 04:20:17Z
#   unordered   the same with D7 carrying no After= (the unit as it was): D7 starts at once, the 2026-11-28 race
#   timer       the grid derivation already running when D7's 06:00 timer queues it
# The Massive nightly and the dividend writer are not modelled: they are oneshots under the same After= mechanism
# (tests/unit/test_systemd_d7_after_its_inputs.py checks both). Prints each scenario's start and end offsets and PASS or FAIL: D7 must start after every writer has ended
# (and in unordered must not, or the stand-ins do not reproduce the race). Exit 0 only when all three hold.
set -u
tag="t707-$$"; out=$(mktemp -d); rc=0
stand_in() {   # <name> <seconds> [After= units...]
  local name=$1 secs=$2; shift 2; local after=()
  for u in "$@"; do after+=(-p "After=$tag-$u.service"); done
  systemd-run --user --quiet --no-block --unit="$tag-$name" -p Type=oneshot "${after[@]}" \
    bash -c "echo start \$(date +%s.%N) >> $out/$name; sleep $secs; echo end \$(date +%s.%N) >> $out/$name"
}
t() { awk -v k="$2" '$1 == k {print $2}' "$out/$1"; }
wait_all() {   # every stand-in has ended, within 60 s (a failed systemd-run fails the proof, never hangs it)
  local n i
  for n in "$@"; do
    for ((i = 0; i < 300; i++)); do [ -n "$(t "$n" end 2>/dev/null)" ] && continue 2; sleep 0.2; done
    echo "FAIL: stand-in $n never ended"; rm -rf "$out"; exit 1
  done
}
scenario() {   # <label> <d7 ordered: 1|0> <grid first: 1|0>
  local label=$1 ordered=$2 grid_first=$3 t0 last d7 ok
  rm -f "$out"/*; t0=$(date +%s.%N)
  if [ "$grid_first" = 1 ]; then
    stand_in grid 4; sleep 1
    if [ "$ordered" = 1 ]; then stand_in d7 0.5 nightly daily grid; else stand_in d7 0.5; fi
    wait_all grid d7; last=$(t grid end)
  else
    stand_in nightly 1.6
    if [ "$ordered" = 1 ]; then stand_in d7 0.5 nightly daily grid; else stand_in d7 0.5; fi
    stand_in daily 1.8 nightly; stand_in grid 4 nightly
    wait_all nightly daily grid d7
    last=$(printf '%s\n' "$(t nightly end)" "$(t daily end)" "$(t grid end)" | sort -n | tail -1)
  fi
  d7=$(t d7 start)
  for n in nightly daily grid d7; do [ -f "$out/$n" ] && printf '  %-8s start +%5.2fs  end +%5.2fs\n' "$n" \
    "$(echo "$(t $n start) - $t0" | bc)" "$(echo "$(t $n end) - $t0" | bc)"; done
  if [ "$(echo "$d7 >= $last" | bc)" = "$ordered" ]; then ok=PASS; else ok=FAIL; rc=1; fi
  echo "$label: D7 starts +$(echo "$d7 - $t0" | bc)s, last writer ends +$(echo "$last - $t0" | bc)s: $ok"
}
scenario catchup 1 0
scenario unordered 0 0
scenario timer 1 1
rm -rf "$out"
exit $rc
