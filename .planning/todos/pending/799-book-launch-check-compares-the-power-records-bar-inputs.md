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
