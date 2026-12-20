---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# us_session_equity members universe reads current classification only (survivors)

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

`src/intelligence/research/snapshot.py` `_US_SESSION_EQUITY_SQL` selects `instrument_classification` rows with `valid_to IS NULL` and `path[1] = 'EQ'`, so the `us_session_equity` members universe is the names classified today, not a point-in-time set (a survivor set, and today only 1,509 of the universe's 12,857 symbols). Change: retire the rule or guard it (state the survivor bias in the spec validator and the registration, or read the point-in-time classification once 807 and 808 are done). The file is in the pinned closure, so the edit waits for the key-move batch. Done when a spec using it either states the bias or is refused, with a test.

## Built (4b7f1e, 2026-12-20, branch `wip/keymove-1-snapshot`, not landed)

The rule stays (the preregistered B3 text is "current level-1 node EQ"; family 2's spec hash is pinned and a spec field would move it). The panel manifest now carries `members_universe_basis: current_classification` for `us_session_equity` (`snapshot.MEMBERS_UNIVERSE_BASIS`, written by `runner._prepare_panel`), so a record states the survivor basis (the run record's hashes copy it). A point-in-time rule waits for 808 coverage. Lands with the key-move batch (`snapshot.py` is in the persistent and job closures).
