---
objective: O1
gate: "before any run of a spec that uses `us_session_equity` (family 2); the edit to `snapshot.py` waits for the 442 read"
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# us_session_equity members universe reads current classification only (survivors)

**2026-12-23:** `research/specs/family2_overnight_intraday.yaml` uses `us_session_equity`, which reads today's classification only (survivors). Refuse or disclose this lookahead bias before any run of that spec.

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

`src/intelligence/research/snapshot.py` `_US_SESSION_EQUITY_SQL` selects `instrument_classification` rows with `valid_to IS NULL` and `path[1] = 'EQ'`, so the `us_session_equity` members universe is the names classified today, not a point-in-time set (a survivor set, and today only 1,509 of the universe's 12,857 symbols). Change: retire the rule or guard it (state the survivor bias in the spec validator and the registration, or read the point-in-time classification once 807 and 808 are done). The file is in the pinned closure, so the edit waits for the key-move batch. Done when a spec using it either states the bias or is refused, with a test.

## Built (4b7f1e, 2026-12-20, branch `wip/keymove-1-snapshot`, not landed)

Both members rules read today's state, so both are survivor sets: `us_session_equity` (current classification) and `daily_unseen` (today's `compute_eligible_1d` and `is_active` flags). The rules stay (the preregistered B3 text is "current level-1 node EQ"; family 2's spec hash is pinned and a spec field would move it). The panel manifest carries `members_universe_basis` (`current_classification`, `current_flags`; `snapshot.MEMBERS_UNIVERSE_BASIS`, written by `runner._prepare_panel`) and both run records copy it with `members_universe` and `members_universe_hash` into `hashes` (family records and `run_book` evidence, through `runner._panel_identity`). A test pins that every `members_universe` rule has a basis.

Record paths without it: subset-refit sub-runs (they carry `research_run.universe_hash` only), refused or errored rows (their evidence carries no `hashes` block, only `research_run.universe_hash`), and pod records (`pod.py`, they refer to member book run_ids and carry no universe identity). A book with members of mixed `members_universe` records the first family's identity only (pre-existing: books are not checked for a shared family panel spec). Not done: the UCR and the registration side (the rule's registry entry and any prereg text still say "current" without the basis line), and a point-in-time rule, which waits for 808 coverage. Lands with the key-move batch (`snapshot.py` and `runner.py` are in the persistent and job closures).
