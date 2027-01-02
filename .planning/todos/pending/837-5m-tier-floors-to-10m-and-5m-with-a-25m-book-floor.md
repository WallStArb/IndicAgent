---
objective: O2
status: pending
priority: P2
filed: 2026-12-23
source: ledger 2026-12-19a (owner's go relayed); draft in logs/lead/tier-floor-amendment-DRAFT-1219.md
claimable: false
---

# Universe per strategy, and 5m tier floors at $10M enter and $5M exit

Absorbs 809.

## What it gets us

Each spec states which names it trades by a dated predicate over stored facts, instead of one of seven fixed universe
names; the 5m tier widens to thinner names. A universe that is a survivor set says so.

The file name's "$25M book floor" is void: ledger 2026-12-26b removed the `book_eligible` column and the fixed $25M
promotion floor. A book's names are its own declared predicate, and a book under $25M needs its own cost and capacity to
clear (26b conditions).

## Order and gates

"After the replay" in older lines waited on 442, now parked: rule B (`PRIORITIES.md`) applies.

1. The spec predicate is built and on main (e489daf02; 442 declares its universe with it). Its open proofs are below.
2. Tier floors and the broad table: after the replay, inside the one rebuild ([846](846-dividend-data-fix.md) stage 2,
   which [851](851-identity-holes-before-a-names-first-span.md) spans also need), and after decisions 2 and 3.
3. The lead orders the floors against the intraday 5m pin and the intraday rerun
   ([584](584-corpus-rerun-fix-manifest.md)): the rebuild changes the `tier_5m` rows both read.

## Universe predicate

[Design](../../../docs/plans/2026-12-26-per-strategy-universe-design.md), predicate adopted 2026-12-26 (ledger 2026-12-26b).
It narrows the panel's member mask, as `_core` does. Walking the stored dollar volumes at $25M and $12.5M reproduces
`tier_5m` exactly, so a daily $25M universe ([847](847-next-tradeable-daily-book.md)) needs no rebuild; `spec.py` refuses a
tier universe on a daily panel today.

- [x] Decision 1 (names under $25M): owner yes 2026-12-26, ledger 2026-12-26b.
- [x] Decision 2 (broad table): yes. Every listed CS, ADR and ETF, no dollar or price floor, features only when a spec asks
      (owner 2026-12-26, load all names). Not before 857's loads, with the disk size stated first (2027-01-01, lead).
- [x] Decision 3 (later listings): yes. Listings after 2026-11-09 are admitted from the daily capture from their listing date,
      once our key serves the lists after the plan change; never into pinned candidate lists or digests, and disclosed
      (2027-01-01, lead).
- [x] The spec predicate (e489daf02, `spec.Eligibility`, `tests/unit/research/test_eligibility.py`). One optional `eligibility` block on `PanelSpec`, resolved where `_core` and
      the 5m tier are; the block joins `_OPTIONAL_PANEL_FIELDS` so recorded hashes stay (golden test over every file in
      `research/specs/`); the recipe and snapshot match check carry it; refusals and a hash test.
- [ ] Proof that the $25M walk equals `tier_5m`, as a test or a recorded check; no such test was found on 2026-12-31. Record where
      its `tools/gate.py` and Arm 1 reports are.
- [ ] A cross-section narrower than the certified ones needs battery cells that cover its name count, before its book runs.
- [ ] Broad table, inside the rebuild: the dollar and price floors leave the row condition and a `stage2_member` flag
      keeps today's rule. Every reader of "member" (corpus universe, data gate, flags writer, reports, every recorded spec)
      moves to the flag in the same landing. Proof: under today's inputs the flagged rows equal the current table row for
      row; only then do the spans of 851 and the new floors apply.

## Tier floors (ledger 2026-12-19a, declared, not built)

The ledger entry is the specification (declarations 1, 8, 9 and the order). `MembershipSpec.tier_entry_floor` and
`tier_exit_floor` in `src/intelligence/universe_membership.py` still read 25,000,000 and 12,500,000. They stay
preregistered dataclass constants, not APR keys. The migration, the rebuild and the backfill each need their own go.

- [ ] Floors to 10,000,000 enter and 5,000,000 exit, and both rule ids bumped (`RULE_ID` and `CLOSED_LIST_RULE_ID`;
      `rule_id_for`, the ledger-refusal check and `universe_membership_report` follow).
- [ ] Test pins updated (`tests/unit/test_universe_membership.py`, `tests/unit/research/test_membership_inputs.py`, and any
      other pinned rule id or manifest hash found by grep).
- [ ] Reset migration on the 605 pattern, applied under its own go, then the full membership rebuild (insert-only tables:
      triggers refuse update and delete).
- [ ] The widened tier is a new universe: no look, count or gate computed on the old tier is reused on it.
- [ ] Before the backfill: Massive minute-file presence for each added name, and the thin-trading slot-coverage sample
      (200 names across dollar-volume buckets).
- [ ] Heavy backfill of the added names.
- [ ] Data gate at scope B (`corpus_rerun_data_gate.py`) last.

## Done when

Every spec states its universe by the dated predicate, the tier floors are applied and gated, and each survivor-set
universe either states its bias or is refused.

Old text: `git show fe1ec86f3:.planning/todos/pending/837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md`.

## From 809: `us_session_equity` reads today's classification only (survivors)

`_US_SESSION_EQUITY_SQL` in `src/intelligence/research/snapshot.py` selects `instrument_classification` rows with
`valid_to IS NULL` and `path[1] = 'EQ'`, so the members universe is the names classified today (1,509 of 12,857 symbols
when filed). `daily_unseen` reads today's flags the same way. The basis note is on main, not on a branch as the old text
said: `snapshot.MEMBERS_UNIVERSE_BASIS` puts `members_universe_basis` in the panel manifest and both run records, with a
test in `tests/unit/research/test_runner_legs.py`. The rules stay (the preregistered B3 text is "current level-1 node EQ"
and family 2's spec hash is pinned). Gate: before any run of a spec that uses `us_session_equity`
(`research/specs/family2_overnight_intraday.yaml`).

- [ ] Refuse or disclose this lookahead bias before any run of that spec.
- [ ] Done when a spec using it either states the bias or is refused, with a test. (The record side is built; open: the
      UCR entry and any prereg text still say "current" without the basis line.)
- [ ] Record paths without the basis: subset-refit sub-runs, refused or errored rows, pod records. A book with members of
      mixed `members_universe` records the first family's identity only (books are not checked for a shared panel spec).
- [ ] A point-in-time rule waits for classification coverage ([858](858-macro-and-sector-regime-layer.md)); the predicate
      above is where it lands.

Old text: `git show fe1ec86f3:.planning/todos/deferred/809-us-session-equity-reads-current-classification-only.md`.
