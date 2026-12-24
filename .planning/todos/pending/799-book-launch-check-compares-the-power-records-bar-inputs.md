---
objective: O1
status: pending
priority: P2
filed: 2026-12-18
source: opus re-evaluation of the 442 power study (logs/lead/power-study-opus-reeval-1217.md), lead ruling 2026-12-18
claimable: false
---

# book_launch_check: compare the power record's bar inputs, not only the share and the IC

Check gap and a ledger-amendment candidate. Not claimable until the closure freeze lifts: `book_launch_check` is in the e17 key, so an edit moves it. Flag it in the key-move batch plan.

`scripts/ops/book_launch_check.py` (`power_refusals`, about lines 247 to 257) compares only `power.signal_share` and `power.planted_rank_ic` between the book and T18's committed power record. The record also carries `screen_alpha`, `budget_m`, `power_code_key` and the mask manifest hash. If APR `alpha.research.screen_alpha` or the budget changes before the counted run, the bar (alpha / M) the study used is no longer the bar the counted run uses, and the check still passes: the record silently describes a different test.

Done when: the check also refuses a record whose bar inputs (`screen_alpha`, `budget_m`) differ from the run's, and `power_code_key` differs from the key at the run commit, each with its own refusal line and test. Before editing, rule in the ledger whether a changed bar voids the record (the likely answer: yes, rerun the study) and whether `power_code_key` is a refusal or a disclosure, since a power-path edit after the study also moves the persistent hash and so is already caught by the battery key. A ledger entry carries the amendment; the owner relay rule applies if it loosens a gate (this one tightens).

## At the 442 bind, by hand (checked 2026-12-23)

The check does not compare these, so compare them before the bind commit:

- `budget_m` and `screen_alpha`: APR reads 30 and 0.05, matching the record's bar.
- `power_code_key`: they do NOT match. The record holds `e20b144f0cc0` (its commit `3c528414a`); the
  key at battery head `cd838941f` and at main is `d76f24d5e586`. Changed files in `power.py`'s import
  closure between the two: `runner`, `snapshot`, `evidence`, `contribution`, `battery_pass` and
  `bars/{selection,sources,split_rescale,vendor_kind}`. Whether any of them changes what the study
  computes is not checked. Lead ruling
  2026-12-23: this does not block 442 and needs no rerun, so the key is expected to differ at the bind.
  The power, evaluation, study, mask, generator, family and battery modules are unchanged between the
  two commits, `run_spec` reads the same APR keys, and the counted run re-estimates power and refuses
  below 0.5.

## Launch path checks (added 2026-12-23, rehearsal at cd838941f)

The same class of gap, from `logs/lead/442-writeside-rehearsal-1223.md`:

- Nothing on the `book-run` path reads the Part C record, the registration entry or the owner's hold, so a counted run would launch without them.
- `ic_sweep_launch.sh --check book-run` runs `book_launch_check` but neither the APR guard audit that `run_spec` runs at launch nor the memory gate, so a clean check can still be refused.

Done when also: the launch check refuses on each of the first three and `--check book-run` runs the guard audit and the
memory gate. The 442 run is covered by the manual checklist in todo 442; this is for later books.

## Merged from todo 487 (2026-12-23): run_spec synthetic defaults cannot express the spec's gates

unrelated subject to 799: keep its two checks, the refusal-reason print, and the working invocation (233, 1500)

Full text: `git show 204020db2:.planning/todos/pending/487-run-spec-synthetic-defaults-cannot-express-spec-gates.md`.

## Merged from todo 681 (2026-12-23): Per-run memory peak from the run's cgroup, and a host memory budget

remove the literal (APR key or refuse); fill missing budget rows; MemoryMax ruling (drop or IDEAS line)

- [ ] `guarded_run_common.sh` still carries a 40 GiB floor in code. Proposal (`logs/lead/memory-floor-proposal-1222.md`):

Full text: `git show 204020db2:.planning/todos/pending/681-per-run-memory-peak-from-the-run-cgroup-and-a-host-memory-budget.md`.

## Added 2026-12-24: the rehearsal gate (design part 4, after the 442 bind)

`rehearsal_refusals` in `book_launch_check.py`, checked at the battery head and at the book run: refuse without a
`research/rehearsals/<book>_<key>.json` record that passed at the closure key being run (ledger 2026-12-24e;
`docs/plans/2026-12-24-rehearse-before-certify-design.md`). Until it lands the lead checks the record by hand.
