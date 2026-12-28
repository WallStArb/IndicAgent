---
objective: O4
status: pending
priority: P2
filed: 2026-12-23
source: owner to the lead, 2026-12-23 (the platform step is the next phase of the system's evolution and builds on earlier ideas)
claimable: true
---

# Consolidate architecture, idea and research documents into one source of truth

End state: one refined set of documents for the platform step (ideas, research, a phase plan outline) that extends the earlier concepts, with the replaced documents removed. Owner 2026-12-23: consolidate and refine the ideas, write new plan, idea and research docs that extend them, delete the old ones if not needed, and keep iterating. This is the first round; later rounds revise the same documents, never add a parallel copy.

The first draft of that document exists (lead, 2026-12-23): refine it, do not write a second design. Delete or stub a source only after the review confirms its ideas were carried over.

Widened by the owner 2026-12-23 (relayed by the chief, about 01:54Z): look for previous architecture, idea and research documents, surface and refine the good ideas, consolidate into the new documents, reduce clutter and ambiguity, one source of truth for ideas; use superpowers planning and opus workers as needed.

Owner ruling 2026-12-23 (relayed by the chief, about 02:03Z): "we can delete old ones if we stripped ideas and added to new doc and made it better". An old document is deleted once its good ideas are in the new document and improved there; a stub is optional. The opus review per area and the protected documents are unchanged.

Plan (lead):

1. Write the plan first (`superpowers:writing-plans`), in `docs/plans/`.
2. Inventory every document under `docs/ideas/`, `docs/research/`, `docs/plans/` and `.planning/research/` with one disposition each: keep as is (protected or canonical), merge, stub, delete. One batch per area, saved as it goes.
3. Source of truth: design and platform ideas in `docs/ideas/platform-blueprint.md`; alpha and signal ideas in the table of `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`. No third home.
4. Merge area by area, each area one commit: ideas first, then deletion, references repaired.
5. An independent opus review of each area before its deletion lands: no idea lost, no protected document touched (ledger, preregistrations, adopted designs, frozen records, anything a gate or look count reads).

Scope of the platform part, checkable:

- [x] Read: `docs/research/trade-construction-layer.md`, the AegisAgent, PrimeAgent and TradeAgent visions (done 2026-12-23: carried into the blueprint and deleted), `docs/foundation/business-requirements.md`, the unified design (sections 12 to 16), `docs/plans/2026-12-05-path-to-first-frozen-book.md`, ROADMAP phase 188 and phases 156 to 159, `docs/ideas/ranked-backlog-2026-11-15.md`; search git history for deleted ones.
- [x] Carry every idea worth keeping into the new documents with its source; say which an adopted design supersedes. An owner idea is never dropped on the worker's judgment: keep it, or list it for the owner.
- [x] Refine, not only collect: state where concepts conflict, what is missing, and the recommended shape (with 825 and `docs/ideas/platform-blueprint.md`).
- [x] Delete or stub replaced documents under `.claude/rules/doc-disposition.md` (protected documents stay); repair every reference.
- [x] End with a proposed phase outline (order of contracts, services and their first consumer). The roadmap and objectives change only with the owner's word.

Gates: docs only; one independent review checking that no idea was lost in a deleted document; every link resolves; nothing in the `research/` closure.

## State 2026-12-23 (lead)

First area done and landed: vision-01, -03, -05 and the canonical simulator design deleted, ideas in the platform
blueprint (opus review, fixes applied). Later areas open.

Second area, top-level `docs/research/`: 12 superseded documents deleted, ideas carried (opus review, fixes applied). `docs/research/archive/` and the remaining areas are open.

Third area, `docs/research/archive/`: landed. Also landed 2026-12-23: `docs/archive`, `architecture`, `agents`, `platform`, `data`, `concepts` and the rigor playbook removed; the path document is the single sequence; the priorities review's closes, merges and defers applied.

The idea inbox became an index on 2026-12-24 and was deleted with the seeds folder on 2026-12-26; its triggers are in the queue and the blueprint.

One home each, 2026-12-26 (`wip/lead-docs-design`, reviewed 2026-12-26 (Opus, four fixes applied at landing)): the hypothesis queue is its table, with the reasoning in `docs/ideas/idea-notes.md`; every row has a status word and a link; every deferred todo has a gate; ROADMAP's order moved to PRIORITIES; 56 archived plans deleted with their ideas mapped in the commit body (text: `git show 7c305cb52:docs/plans/archive/<file>`; one correction: the 06-27 ETF expansion note on funds that lose to roll decay lives in `docs/ideas/futures-in-the-research-universe-tabled.md`). `HELD` in `tests/unit/test_planning_one_home.py` lists what is left: 59 archived files that are not preregistrations, and the lean SOP draft (since: the draft was deleted on the owner's word 2026-12-27, d7fe2581e; the test holds the current count). After the 442 read: the seven run documents become stubs.

`docs/plans/` header-only batch 2026-12-24: the 11-27 H-B and 11-29 batched-capture drafts stubbed (ideas folded into the 12-18 draft and the Massive feed plan), the 11-17 status dated, action sheet item 11 closed. Waiting: the 12-02 G0 doc goes with `scripts/ops/bars/ops_alpaca_batch_probe.py` (a code delete, after the Part C launch); the 12-05 determinism doc waits on todo 746's ledger entry; the 11-15 membership amendment and the `CLAUDE.md` Alpaca lines are proposals for the lead and owner.

Open: the rows marked waiting or after the 442 read, and 10 doc paths named in `concept_registry` rows that are not on main (checked 2026-12-24, read-only; 5 completed todos, 3 plans dated 09-25, one 09-02 plan, one research note; all in git history, fixing them is a database write).

Archive round 2026-12-26 (`cleanup/826`, awaiting independent review): 10 archived plan stubs and 2 research stubs that only live docs cited are deleted, citations repaired, ideas in the platform blueprint (section 14), the futures idea doc and todo 527. `HELD` is 49. The 10 `concept_registry` paths are 11 with the deleted idea inbox; migration 710 repoints them and is not applied.

Platform part done 2026-12-24: `docs/ideas/platform-blueprint.md` is the one platform design input (phase outline in its section 10, conflicts and open questions in 12 and 14, sources in 13). Added from phases 156 to 159 and design section 18; nothing deleted; no independent review of these additions.

## Disposition of root `docs/plans/` (2026-12-24, from each file's header and its references, not a full read)

| Disposition | Files (date prefix and short name) | Why |
|---|---|---|
| Protected | ledger, OOS-EVAL-PROTOCOL, SHADOW-REVIEW | rule |
| Keep: adopted or canonical design, pre-registration, amendment or constants | 09-24 evidence framework; 09-26 unified design; 10-27 residual reversal; 11-13 stage-2 universe; 11-15 family 9, family 10, pit anchor, 5m tier, membership amendment, top-3 stub; 11-20 pit unplaced names; 11-21 dividend coverage; 11-23 reversal replication; 12-05 catalyst audit | cited by the ledger, a spec or code |
| Keep: built design that code cites | 10-12 raw bar table; 10-28 feature additions; 11-10 admission; 11-11 bulk load; 11-15 membership note | condensed already or cited from `src/`, `services/` |
| Keep: live plan or unapplied draft | 11-01 slippage; 11-09 conditional IC; 11-23 integration harness; 11-24 family order; 12-04 family 1; 12-04 post-IC sequence; 12-05 path; 12-05 family skeletons and special situations; 12-06 multi-clock; 12-10 ETF decay; 12-18 (four drafts); 12-19 (auction hold, CTF, data dictionary, earnings table); 12-22 (three); 12-23 feed plan | an open todo, queue row or owner question |
| Stub after the 442 read | 12-06 combined-feature plan, task 5 drafts, segment design and plan; 12-07 plan 2 | run record until the read; the 12-06 prereg stays |
| Waiting | 12-05 determinism comparison (todo 746 ledger entry) | |
| Changed 2026-12-26 | 12-02 G0 (stubbed, the probe script is gone); 12-25 slower 442 and price-only drafts (moved to archive, text intact) | parked or not to be filed |
| Changed this pass | 11-17 persistent statistic (dated note); 11-27 H-B and 11-29 batched capture (stubbed) | |

## Stripped and deleted 2026-12-24 (old idea documents)

Owner 2026-12-24, typed in the lead window: "if it came from an older doc we can get rid of the older doc if all the ideas/conepts are taken out and put into a new doc".

"Queue" in this table means `docs/ideas/idea-notes.md`, which holds those sections since 2026-12-26.

| Old file | Now | Where its content is |
|---|---|---|
| `docs/ideas/signal-published-prior-shortlist.md` | deleted | hypothesis queue: published-prior rules, detail, declined, sources; queue sections 2, 3 and 6 |
| `docs/ideas/ranked-backlog-2026-11-15.md` | deleted | queue: refresh checks and notes; survivorship panel in the blueprint, section 14 |
| `docs/ideas/2026-11-15-item5-realized-semivariance-readiness-note.md` | deleted | queue section 6 |
| `docs/ideas/holding-horizon-and-entry-exit-timing-study.md` | deleted | queue: holding horizon study |
| `docs/ideas/leveraged-etf-pair-decay.md` | deleted | queue: leveraged ETF pair decay |
| `docs/research/handoff-669-656-landing-2026-11-27.md` | deleted | todo 669 (Parts A and B run sheet, owner rulings), todo 656 (task 3 landing state); Part C is in ledger 2026-12-17c onward |
| `docs/research/wick-band-2.0-2.5-second-witness.md` | deleted | todo 597 |
| `docs/research/draft-ledger-2026-11-27a-first-ic-sweep.md` | condensed, kept | `scripts/ops/ic_sweep_launch.sh` points to it for commands |

Full texts: `git show 9bc8020be:<path>`. The voided or archived 2026-11-15 preregistration drafts (family 9, family 10, top 3) stay unedited as records; their citations are history. Completed todos stay as history. `concept_registry` names none of these eight files (queried 2026-12-24, read only), so this round adds no dead database path. Reviewed by an independent opus session 2026-12-24; findings fixed.

## Merged from todo 568 (2026-12-23): Docs cleanup: drop outdated thresholds, gates and v2.x content

frozen ledger sections 2 and 4, summary cards, FAMILY2 files; needs owner freeze lift

Full text: `git show 204020db2:.planning/todos/pending/568-docs-cleanup-outdated-thresholds-gates-and-v2x-content.md`.
