# Owner action sheet

**Status:** open items only, checked against live state 2026-12-05. Each item is the owner's to run or decide; strike it here when done and record the outcome in the todo or ledger entry it names. The Massive dates live in `docs/plans/archive/2026-11-15-massive-plan-lapse-deadlines.md` and are not repeated; this sheet adds the commands and the other owner items. Decisions waiting on the owner stay listed in `.planning/STATE.md`.
**Author:** Claude (indicagent-3c) on the lead's brief; recommendations marked "lead" are the lead's, the rest are drafted for the lead to confirm. Sections 11 and 12 added by indicagent-3b on 2026-12-05. Section 16 by indicagent-3b on 2026-12-06.

| # | Item | Deadline | Kind |
|---|---|---|---|
| 1 | Done 2026-11-26: split feed auditor timer installed (todo 649) | - | sudo steps |
| 2 | Done: Massive plan settled (lapse); nothing for the owner (todo 600) | - | spend decision |
| 3 | Closed 2026-12-05 (owner): no alert receiver; one person who checks the Claude Code CLI often, so the temperature guards and the sessions' status lines are the channel | - | none |
| 4 | Cooling and the move from 4 to 8 workers | none; gates the worker count | hardware |
| 5 | Ledger 2026-11-23b veto, todos 547 and 586 | moot since 2026-12-03 (ledger 2026-12-03b) | rulings |
| 6 | Open owner questions in one list (addendum 2026-11-25, updated 2026-11-28) | 6.1 moot since 2026-12-03; 6.4 done | rulings |
| 7 | Done 2026-11-28: the two auditor units run as bg (todo 479) | - | sudo steps |
| 8 | Todo 383 upstream feedback and todo 509 `shadow_registry` | none | rulings |
| 10 | Install the forward-span read guard hook (todo 536) | before the first book's forward span is read | settings edit |
| 11 | Rule on the Alpaca batched-ask probe (todo 650, gate G0) | before the scope-all hold releases (about 2026-12-17) | ruling, an outward request |
| 12 | Done 2026-12-05: O5 withdrawn by the owner (find edge first; capital is a future state behind the OMS, PMS and portfolio arm); O1's revised done-criterion stands as the 12-03 order | - | objectives |
| 13 | Done 2026-12-05: the owner ruled a rewrite of the design, not an amendment (todo 749) | - | ruling |
| 14 | Done 2026-12-05: rule 1 (the frozen-verdict check) refined and applied; rule 2 (independent review) stays as written | - | ruling |
| 15 | Rule on the generated_family grammar's five design questions (todo 440; section 15 below) | before the grammar's registration entry is filed | rulings |
| 16 | Rule on four design questions from todos 442 and 747 (section 16 below) | before the combined-feature book's certificate battery is queued (after the counted answer) | rulings |
| 17 | Rule on the scouting ladder's five design questions (todo 603; section 17 below) | before the ladder's first measured pass is registered | rulings |
| 18 | Rule on the multi-clock book certificates' five design questions (todo 748; section 18 below) | before the certificate blocks run in the heavy slot | rulings |
| 19 | Rule on retiring the trend HMM and dropping twelve of the thirteen HMM columns (section 19 below) | before the next re-pin that moves the rebuild key | rulings |

## 1. Split feed auditor timer (todo 649)

Why: after the plan lapses, `massive_reference` stops supplying split rows for active names (about 3 a month), so the nightly restatement flag and a human would be the only alarm. The auditor reads the Alpaca corporate-actions feed daily, compares it with `corporate_action_current`, and writes candidate row files to `logs/split_candidates/`. It never writes `corporate_action`; apply and review stay manual.

Done 2026-11-26 (lead, with the owner's standing sudo permission): unit and timer installed and enabled (next fire 07:45 UTC daily), one run made now: exit 0, 74 feed splits, 2 recorded, 72 inactive ignored, 0 candidates, 0 unseen, 0 overdue. Nothing further here; the commands below are kept for a reinstall.

```bash
cd /home/bg/dev/indicagent
sudo cp production/systemd/indicagent-split-feed-auditor.service production/systemd/indicagent-split-feed-auditor.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now indicagent-split-feed-auditor.timer
sudo systemctl start indicagent-split-feed-auditor.service   # one run now, do not wait for 07:45 UTC
```

Verify: `systemctl list-timers --all | grep split-feed` shows the next 07:45 UTC; `systemctl status indicagent-split-feed-auditor.service` reads `status=0/SUCCESS`; `tail logs/split_feed_auditor.log` shows the run; a flagged split leaves a CSV in `logs/split_candidates/`. Tell the lead when the first scheduled run is clean, which closes todo 649. Rollback: `sudo systemctl disable --now indicagent-split-feed-auditor.timer`.

Recommendation: install now. It is read-only against the database and the only cost is one API call a day.

## 2. Massive plan (todo 600)

Settled by the owner (2026-11-26 and 2026-11-27): lapse, the HX370 copy is dropped, and nothing here needs you. The lead runs the final pass on 2026-12-01 or 12-02, once the 2026-11-30 month-end list is served (the final pass is done; vendor facts: `docs/reference/massive-plan-entitlements.md`).

Verify: the lead records the lapse date, the final manifest key count and the two `--verify` exit codes in todo 600.

## 3. Alert credentials

State: Alertmanager's only receiver is a no-op (`production/alertmanager.yml`, since 2026-08-15), so every alert, including the loaded DIMM rules (`DimmTemperatureHigh` above 90 C for 2 minutes, `DimmTemperatureCritical` above 100 C for 1 minute, `DimmSensorMissing`), fires in Prometheus and reaches nobody. DiskSpaceCritical was lost this way on 2026-08-13.

Steps (the file's own comment has them): create a Telegram bot with @BotFather, send it a message, read the integer `chat_id` from `https://api.telegram.org/bot<token>/getUpdates`, then restore the `telegram_configs` block in `production/alertmanager.yml` with those values. Give the lead the token and chat id through the channel you trust, or put the token in a file the config reads with `bot_token_file`; do not commit either, and note that `production/` has no ignore rule for a token file, so name it in `.gitignore` in the same commit. Then `cd production && docker compose up -d alertmanager`.

Verify: `docker logs indicagent-alertmanager` shows no config error (a zero `chat_id` crash-loops it). Send one test alert and confirm the message arrives: `curl -XPOST -H 'Content-Type: application/json' http://localhost:9093/api/v2/alerts -d '[{"labels":{"alertname":"OwnerTest","severity":"warning"}}]'`.

Recommendation: do this before the next unattended heavy run. The software cap and the 60 C start gate cannot page you.

Closed 2026-12-05 (owner): nothing receives Telegram and nobody else reads the alerts; the owner checks the Claude Code CLI often. The receiver is not created. The software guards stay (the thermal cap, a pause at 92 C, a kill at 100 C), and the DIMM temperature and any watchdog action reach the owner through the sessions' status lines.

## 4. Cooling

State: on 2026-11-23 a 16-worker run took the DIMMs to 114 to 118 C against a critical 85 C and corrupted memory (ledger 2026-11-24b; `docs/operations/operations-infrastructure.md`, host thermal cap). Software is in place: boost off, `balance_performance` (`indicagent-host-thermal-cap.service`), a 20-second DIMM watchdog, a 60 C start gate (`GATE_C` in `scripts/ops/guarded_run_common.sh`) and 4 workers. The last sample in `logs/family10_dimm_temp.log` (2026-11-25 12:47Z, a live run) read 44 C.

Order of work (lead): clean the unit and the fan path; add airflow over the SODIMMs; then lower the BIOS power limit; then repaste the CPU. Change one thing at a time so a reading can be attributed. Keep the software cap, the 4 workers and the 60 C gate through all of it.

Verify: run a counted or battery job at 4 workers and read `max_c` in `logs/family10_dimm_temp.log` for its whole duration. Only when both DIMM sensors stay under 85 C for a full run is the move to 8 workers allowed (`WORKERS=8`, the launcher default is 4). Never 16.

Recommendation: no deadline, but until a run holds under 85 C the throughput stays at 4 workers.

## 5. Rulings

Ledger 2026-11-23b (veto reserved, nothing for you to do unless you object): the phrase "reversal_21 pooled replication" is retired because no document defined it. R-1 is a non-gating, non-independent sub-period disclosure (read once, ledger 2026-11-23c, no look charged). R-2 is the one confirmation on the book's own unsearched forward span from 2025-12-24 after a book containing `reversal_21` is frozen; none exists yet. R-3 (a disjoint-name panel) is rejected for now. Veto means telling the lead which of R-1 and R-2 you reject. Recommendation: no veto; it is the honest accounting of what was counted.

Todo 547 (S1 drift on the momentum members): the standing PM ruling of 2026-10-31 is option (b), hold the whole family until the rebuilt S1 vintage and a fresh preregistration; you retain a veto. The open call in STATE is whether instead to certify the reversal members and book now and hold `reversal_5_skip1` and the two momentum members. The horizon-tied lag fix moves to todo 669 with 586, one statistic change and one rebind. Recommendation: keep (b); a book certified on a drifted target risks a false verdict in the ledger, and the family waits on 669 anyway.

Todo 586 (persistent battery cells): not a separate owner ruling. Its ten failing gating cells close when 669's statistic fix passes them. The branch `wip/586-persistence-statistic` is an unpushed older attempt; recommendation: leave it unlanded, and after 669 lands archive-tag it and delete it, as was done for the 674 option-c branch.

## 6. Open owner questions in one list (addendum 2026-11-25)

Each row is a decision or veto that stays with the owner; the recommendation is the lead's (indicagent-46) as stated in the cited record, and a veto means telling the lead. Nothing here blocks a running job.

| # | Question | Lead recommendation | Evidence |
|---|---|---|---|
| 6.1 | Moot since 2026-12-03 (ledger 2026-12-03b deleted the counted looks it asked about). Todo 547: certify the reversal members and book now, or hold the S1-dependent set. The S1 drift reaches family 10 as well as the daily residual family: both read S1 vintage_1 (`factor_spec: vintage_1` in `research/specs/family10_volume_shock_h5.yaml`), so the choice covers both. | Hold both until the rebuilt S1 vintage and a fresh preregistration (option b, the 2026-10-31 PM decision recorded in todo 547). Nothing is certified or promoted meanwhile. | `.planning/todos/pending/547-*`; ledger 2026-11-25b (StepM read: `reversal_21` adjusted p 0.0150 and 0.0050, `volume_shock_1_50` primary 0.0325); `docs/research/draft-ledger-2026-11-25d-lane-g-cuts.md` (both cuts) |
| 6.2 | Todo 586: persistent-predictor battery cells. | No ruling needed: it closes when todo 669's statistic fix passes the ten cells; leave `wip/586-persistence-statistic` unlanded and archive it after 669. | `.planning/todos/pending/586-*`; item 5 above |
| 6.3 | Void since 2026-12-03 with the looks it described (ledger 2026-12-03b). Ledger 2026-11-23b: R-1 (non-gating sub-period disclosure) and R-2 (single forward confirmation from 2025-12-24 after a book is frozen), the retired phrase "pooled replication", R-3 rejected. | No veto. The R-1 reads are in (ledger 2026-11-23c for `reversal_21`; `volume_shock_1_50` in ledger 2026-11-25f and 2026-11-25g: primary last sub-period mean about zero, core last sub-period negative). | ledger 2026-11-23b, 2026-11-23c, 2026-11-25f |
| 6.4 | Done 2026-11-28: the owner confirmed 2026-11-25c in the lead's session; the IC sweep recorder leaves regime-origin columns out of the sweep (testable through S0 with the batch check). | Confirmed. | `docs/plans/methodology-change-ledger.md` (2026-11-25c) |
| 6.5 | Ledger 2026-11-25e: `session_coverage` is judged up to the last delivered 1d session, not the last completed one (todo 675; landed 2026-12-02, 645f8cbb8). | No veto: it removes a wall-clock dependence from the data gate (pilot run 0e020c5a stopped on it), changes no stored value or counted result, and lands after the pilot passes its data gate, with a rebuild-pin check before and after. | ledger 2026-11-25e; `.planning/todos/completed/675-*` |
| 6.6 | Ledger 2026-11-22 left the 27 `compute_eligible_1d = false` names and the entity classes outside the E21 lift, waiting on the owner; 2026-11-28a extended the lift to feature-vector families without naming them. | Keep them excluded until the lead measures the set: on 2026-11-28 the database had 33,886 instruments with `compute_eligible_1d = false`, so the ledger's 27 is a narrower set that needs naming first. | ledger 2026-11-22, 2026-11-28a |

## 7. Auditor units as bg (todo 479)

Done 2026-11-28 (indicagent-91, owner's sudo permission): both units installed with `User=bg`, the log chowned, daemon-reload; `systemctl show -p User` prints `User=bg` and the import exits 0. The commands below are kept for a reinstall.

Why: `indicagent-regime-coverage-auditor.service` and the feature parity auditor unit ran as root and left a root-owned `logs/regime_coverage_auditor.log`, which breaks a user-run import of the service module and its unit test with a `PermissionError`. Commit 2b0f849de added `User=bg` to both units in the repo. The feature parity auditor was deleted on 2026-11-28 (todo 693, section 9), so only the regime coverage auditor is reinstalled below.

```bash
cd /home/bg/dev/indicagent
sudo cp production/systemd/indicagent-regime-coverage-auditor.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo chown bg:bg logs/regime_coverage_auditor.log
```

Verify: `systemctl show -p User indicagent-regime-coverage-auditor.service` prints `User=bg`; `ls -l logs/regime_coverage_auditor.log` shows bg as owner; `.venv/bin/python -c "import services.regime_coverage_auditor"` exits 0.

## 8. Two small rulings (2026-11-26)

- Todo 383 (GSD `state.planned-phase` no-op, gap-checker's bare CONTEXT.md, `phase.add` reusing a number): the upstream feedback is outward-facing and yours to send. Recommendation: close the todo without sending; it is tooling outside the research machine.
- Todo 509: `shadow_registry` has 36 rows and no code reader. Recommendation: keep the table until the first book freeze (no cost, and the sealed shadow runner may want its shape), then drop it with a tombstone if still unread.

## 9. Service auditor start and parity auditor removal (todo 693, 2026-11-28)

Both need sudo; run them in this order, from the main checkout after `git pull`.

1. Install and start the report-only service auditor (127955ee6). It is the only exporter of `indicagent_service_up`, so `ServiceDown` cannot fire until it runs; the new `ServiceUpAbsent` rule is loaded only after this step.

```bash
cd /home/bg/dev/indicagent
sudo cp production/systemd/indicagent-service-auditor.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now indicagent-service-auditor
```

Verify: `systemctl is-active indicagent-service-auditor` prints `active`, and within a minute `curl -s 'localhost:9090/api/v1/query?query=indicagent_service_up'` lists the enabled daemons.

2. Remove the deleted feature parity auditor's installed unit and timer (the repo files are gone; the timer was never enabled). The commands are in todo 693, section "Owner sudo step", kept there because live docs may not name a deleted unit; the todo stays open until this step is done, because its "Done when" requires it.

## 10. Forward-span read guard hook (todo 536, 2026-11-29)

No session edits its own hooks or settings, so this one is yours. It installs `tools/forward_span_guard.py` as a PreToolUse hook on Bash for every Claude Code session in this project: a tripwire against careless reads: a command naming a signal-side table is refused unless its reads are bounded below `alpha.validation.oos_start`, and a declared look (`-- forward_look: <reason>`) runs and leaves a row in `forward_span_look`. Run it after migration 635 is applied (the lead confirms).

`.claude/settings.json` is tracked in git, and a session started in a worktree reads its own commit's copy, so an uncommitted edit leaves those sessions unguarded. Add this object to the `"PreToolUse"` array in `/home/bg/dev/indicagent/.claude/settings.json`, then commit and push that one file (`git commit -m "settings: forward-span read guard hook (todo 536)" -- .claude/settings.json && git push origin HEAD:main`). Absolute paths let a worktree session with no `.venv` use the main checkout's interpreter and tool:

```json
{
  "matcher": "Bash",
  "hooks": [
    {
      "type": "command",
      "command": "/home/bg/dev/indicagent/.venv/bin/python /home/bg/dev/indicagent/tools/forward_span_guard.py",
      "timeout": 15
    }
  ]
}
```

Verify in a new session (a declared look is written `# -- forward_look: <reason, ledger id>` at the end of the command, or `-- forward_look: ...` inside the SQL): `PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c "select count(*) from feature_vectors"` is refused with a message that starts `forward-span guard (todo 536)`, and the same query with `where bar_ts < '2025-01-01'` runs. Undo: delete the object and start a new session.

Cost, measured: a command that cannot reach the database adds about 50 ms (interpreter start) and never touches the database, so an outage never blocks Bash; a command that can reach it refreshes the cached table list about once per ten minutes (about 0.8 s), and with the database down it is judged on the last cached list. Replayed against 15,542 distinct recorded Bash commands of this project, 1.31 percent would be refused, 56 of them genuinely unbounded reads of a signal-side table; every refusal message names its fix in one line.


## 11. Rule on the Alpaca batched-ask probe (todo 650, gate G0, 2026-12-05)

Why: the forward feed is the first thing a frozen book needs. Since the 2026-11-16 seam the nightly asks for the 1,529 active names only, while a 1d book can hold about 6,000 members. The month-end membership build refuses until the catch-up lands, and a forward book cannot run past the last built month-end. The catch-up for 11,439 names at 1d and 6,146 at 5m is affordable only batched (about 230 requests a night against 17,395), and the probe measures the vendor's batch behaviour before the batched ask is built (`docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md`).

The probe: read-only GET requests, 1,000 names at 1d and 100 at 5m, answers kept as files, nothing written to the database. Alpaca requests are outward steps, so the plan needs your ruling once before it runs.

Ruling: approve the probe as designed, approve it with changes, or refuse it. On approval the lead runs it outside the nightly window when no run holds the heavy slot; the build (P2-2 and P2-3) follows after the scope-all hold releases.

Recommendation: approve. Without the forward feed the first frozen book has no span to accrue.

## 12. Objectives (2026-12-05)

`.planning/OBJECTIVES.md` carries two proposed changes for you to accept or reword. O1's done-criterion now reads "the counted answer for every timeframe is read" (your order of 2026-12-03). O5 (draft) bridges O1 to O4: a selected book is frozen as soon as the counted answer is read and accrues its forward span under the forward runner (`docs/plans/2026-12-05-path-to-first-frozen-book.md`). Set a row's Status to `active` to accept it, or edit the row; the lead turns it into todos (todo 745 is filed under O4 until O5 is active).

## 13. Amendment to the unified design, section 16 (2026-12-05)

Why: `docs/plans/2026-09-26-unified-research-to-production-design.md` is the adopted design and STATE says its section 16 owns the sequence. Section 16 was last amended by you on 2026-10-27 and describes a world that no longer exists: the alpha track's attempts 1a to 1c and "family 2" as the critical path, IBKR as an ingest source and its commission in the cost model (sections 3, 7 and 9 as well), and "the 931 names" as the universe. Everything since (the stage 2 universe, the IBKR removal, the reset of the counted looks) is recorded only in the methodology ledger.

Proposal: one dated amendment paragraph at the head of section 16, in the form of your 2026-10-27 amendment. The table and the two paragraphs above it stay as the record of that decision. Draft:

> Amendment 2026-12-05 (owner): the table below and the two paragraphs above describe the 2026-10-27 state and stay as the record of that decision. Since then the counted looks were reset to zero (ledger 2026-12-03b); the attempts of the alpha track and the earlier family runs are void, and the old families are refined and refreshed on the rebuilt corpus. IBKR is removed and is never a source, a witness or a fallback (ledger E22). The universe is the stage 2 membership (`docs/plans/2026-11-13-stage2-universe-preregistration.md`). Costs are Alpaca's (commission zero; todo 437). The sequence is no longer this table's; it is, in order: `.planning/STATE.md` (the lead's current order), `docs/plans/2026-11-03-path-to-first-counted-test.md`, `docs/plans/2026-12-04-post-alltf-ic-sequence.md`, `docs/plans/2026-12-05-path-to-first-frozen-book.md` and `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`. Tracks A and B are landed but for their close-out steps (186-27 and 186-28), which follow the scope-all run; C's selection core is landed; D is in flight as the scope-all corpus run; E and F are future state, opened when the owner starts the capital phase (todo 745).

Ruling: adopt as drafted, reword it, or rule that section 16 is superseded by a pointer instead. On adoption the lead applies it in one commit and the frozen sections of the design stay verbatim.

Recommendation: adopt as drafted. It keeps the canonical document true without rewriting it, and it removes the only place where STATE and a canonical design disagree about what governs.

## 14. CLAUDE.md: lines in tension with the 2026-12-05 rulings

Why: no session edits this file on its own judgment, so they are proposals here. Line numbers move; the current text identifies each.

| Current text | Tension | Proposed wording |
|---|---|---|
| "research and statistics edits keep `repro_frozen` bit-identical (or a recorded methodology-change entry)" (the standing licence) and "live-run and `repro_frozen` inputs stay" (the cleanup rule) | The frozen artifacts were deleted under your ruling; the gate is unsatisfiable until todo 746 | append "that gate is vacuous until the todo 746 re-baseline"; and "live-run inputs and any re-baselined frozen capture stay" |
| "(5) Verify every landing with an independent review and the suite exit code", and the Independent /review rule of the Done-Coding SOP | With every model alias resolving to one model, an in-harness review is a same-model review | "an independent review (cross-model when a second vendor is available; an in-harness reviewer is same-model)" |
| "so an independent review passes `model` explicitly (a strong model)" | Passing a model no longer selects a different one | "passes `model` explicitly; while every alias resolves to one model an in-harness review is same-model, and the cross-model channel is Codex or AGY" |
| "run `scripts/research/determinism/repro_frozen.py` ...; it must report bit-identical" (the Frozen verdicts rule), the gate.py line and the Done-Coding step that adds it | The same vacuous gate | append to each: "vacuous until the todo 746 re-baseline; until then the proof carries by content identity where the research and statistics bytes are unchanged" |

Ruling: approve the wording, or hold it until you rule on todo 746 and name the replacement proof in the same edit.

Recommendation: approve now. The lines mislead today, and the 746 edit can replace "vacuous until" with the named mechanism later.

Resolved 2026-12-05 (owner): O5 is not adopted. The present goal is to find real edge, with several strategies aimed at it; capital is a future state that needs the order, portfolio and execution arms first. O5 stays in the table as a withdrawn draft (an id is never reused), todo 745 is deferred to the capital phase, and O1's revised done-criterion stands as the owner's 12-03 order written down.

Resolved 2026-12-05 (owner): rewrite the design to the current truth and remove what no longer applies, rather than add an amendment; the draft above is superseded. Todo 749 holds the rewrite; section numbers and decision codes that the ledger and the pre-registrations cite do not move.

Resolved 2026-12-05 (owner): the frozen-verdict rule is refined and applied (CLAUDE.md 5.64.7: research and statistics edits carry a determinism proof; the frozen replay is vacuous until todo 746's replacement is ruled). The independent-review rule stays exactly as written: the single-vendor period (z.ai, GLM models) is temporary, and the rule applies as before when Anthropic models return. The table's first and last rows quote the frozen-verdict rule as it stood before CLAUDE.md 5.64.7; the second and third rows (the independent review) still quote current text.

## 15. The generated_family grammar's five design questions (todo 440, 2026-12-06)

The design and preregistration draft (`docs/plans/2026-12-06-generated-family-grammar-prereg-draft.md`, on `wip/440-grammar-design`, reviewed by indicagent-68) fixes everything except five questions that are the owner's. Recommendations are the lane's; none is resolved by any session. Decide before the grammar's registration entry is filed (the re-pin window after the scope-all compute).

1. Hard cap or count-and-price for emitted proposals. E18 and migration 516 removed the refusal past `alpha.research.budget_m` = 30: M is now the book-version power bar divisor and a disclosure count, and StepM prices every attempt. Should the machine's emitted families face the hard budget instead? Lead lane recommendation: current law; a cap on generated families while named families pass unpriced treats evidence asymmetrically.
2. Intraday terminals in grammar v1. The design scopes v1 to daily OHLCV; intraday terminals would arrive as grammar v2 behind todo 748's book certificates. Recommendation: daily only in v1.
3. SCH sector aggregate terminals. SCH holds 1,551 symbols; sector coverage of the panel names and the point-in-time rule need a check before sector terminals register. Recommendation: exclude from v1 if coverage is under 95 percent.
4. Corpus terminals. May the grammar use scope-all computed columns as terminals, or only raw primitives? Recommendation: raw primitives only; reuse couples the grammar's multiplicity to another run's output.
5. Emission authority. Who names a generated candidate into a family pre-registration? Recommendation: the standing rule of design 6.1.6 (a selected member with lasting contribution earns the emission), the owner's veto per family as everywhere.

## 16. Four design questions from the combined-feature book and segment disclosure (todos 442 and 747, 2026-12-06)

The combined-feature book's design draft (`docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`, on `wip/442-ridge-book-design`) and the segment disclosure draft (`docs/plans/2026-12-06-segment-disclosure-design.md`, on `wip/747-segment-disclosure`) fix everything except these. Each has a default that applies unless you say otherwise, so nothing waits on this sheet. Decide before the book's certificate battery is queued (after the counted answer).

1. The memory standard for the combined-feature book. The timing statistic gives a book the memory of its longest member. 74 of the book's 199 members declare more than two years of memory because recursive smoothers declare at float precision (40 e-folds; `rsi_slow` declares 1,120 sessions for a period of 28). The design's own reach standard elsewhere is a thousandth of the weight, about 7 e-folds: under it the longest member is 396 sessions and none exceeds two years, with no stored value changed. Consequence: today's rule puts the book's first testable session near 2014 and admits no name before its sixth year of listing; the reach standard puts it near 2008 and under three years. Default: adopt the reach standard for warmup masking, the test's memory and the certificates, by a ledger entry with battery evidence in the re-pin window; exact memory stays for the recompute audit.
2. Missing members in the combined-feature book. With 199 members of uneven coverage, a member absent on a name-day enters the fold's moments at its standardized mean and adds no term to that forecast; a cell with fewer than 100 members present has no forecast. The alternative, complete cases only, leaves the fold nothing to fit. Default: accept, and record per-cell coverage.
3. The books from the selection set. The path to the first frozen book specifies them as equal weight with in-fold signs. You said on 2026-12-06 that equal weights are arbitrary. Default: once the fitted combiner is certified, those books use it over the selected cells, and the equal-weight form stays a reported comparison.
4. The size segment. You ruled three segments: liquidity, size and idiosyncratic volatility. There is no point-in-time market capitalization in the project, and the one size-like column is a smoothed log dollar volume, so a size tercile would restate the liquidity tercile under another name. Default: report liquidity and idiosyncratic volatility now, both point in time from data the runner already holds; open the size segment when a point-in-time shares history exists (a data source to acquire). The alternative is reporting the dollar-volume column as size with an overlap matrix beside it.

## 17. The scouting ladder's five design questions (todo 603, 2026-12-06)

The design and preregistration draft (`docs/plans/2026-12-06-scouting-ladder-design-prereg-draft.md`, on `wip/603-ladder-design`) fixes the walk, the nine admission gates, the counting composition with the grammar's design, and the one-owner-per-step boundary. Five questions are the owner's; recommendations are the lane's. Decide before the first measured pass is registered (the re-pin window).

1. The dated ticker overview sweep: shares outstanding and market cap as of past dates, about 362,010 requests and about 50 minutes at the measured 122 requests per second, against a plan lapsing about 2026-12-10. Recommendation: run it before the lapse; it is the only dated shares source in sight (the biotech charter's market-cap gap).
2. The ladder's v1 clocks: daily only for symmetry with grammar v1, 60-minute and 15-minute walks behind todo 748's certificates. Recommendation: daily only in v1.
3. The blind model proposer (allowed by the 2026-11-09 ruling): design now, open after the first mechanical pass proves the pipeline. Recommendation: open in v2.
4. Extended-hours summary features: bars stay raw per the 2026-11-09 ruling; the summaries need a kernel over raw. Recommendation: behind todo 748, like the grammar's intraday terminals.
5. Composition ownership: the grammar enumerates products exhaustively, the ladder proposes motivated depth-1 pairs, and the shared canonical hash space makes the overlap harmless. Recommendation: keep the split.

## 18. The multi-clock book certificates' five design questions (todo 748, 2026-12-06)

The design and preregistration draft (`docs/plans/2026-12-06-multiclock-book-certificates-prereg-draft.md`, on `wip/748-clock-certificates`) fixes the three new route blocks (15m book, 5m book, the 5m-to-daily slow route) under the shared battery rule, the counting rule of one attempt per route, and the sizing with its basis named. Five questions are the owner's; recommendations are the lane's. Decide before the blocks run in the heavy slot (after the counted answer).

1. The horizon sets: 15m at 2, 5 and 10 bars, 5m at 6, 12 and 39 (the sweep's declared per-clock horizons). Recommendation: certify exactly these; extensions are new declared blocks, never silent.
2. The 5m-to-daily daily bar: the aggregation defining the route's target at session edges and at the Massive-to-Alpaca seam. Recommendation: pin to the canonical daily session grid; the seam handling is stated in the block declarations before it runs.
3. The sizing basis: the 1d admission ratio 0.86 applied to the per-clock measurable columns (about 176 members per intraday clock) until the intraday records land. Recommendation: accept, with the named re-derivation trigger; the certificate grids do not depend on the estimate.
4. One attempt per route: a family on two clocks is two attempts, both counted, StepM prices the correlation, and net expectation decides promotion. Recommendation: confirm; it is the multi-clock ruling's text applied to counting.
5. Seed-base binding: the certificate records and their seed bases bound in the same commit. Recommendation: confirm; it matches the battery's ledger-disclosure pattern.


## 19. The two HMM models: retire the trend HMM and drop twelve columns (todos 747 and 583, 2026-12-06)

An independent opus design review of the per-symbol HMM as a state definition (return-free; 1d, about 380 names from 2012; no feature-versus-return test was run) found that the trend HMM is a volatility partition with direction names, and that the volatility HMM is the usable state. The lead agrees and the retirement is the owner's to rule, because it retires a feature family. Recommendations are the lead's.

1. Retire the trend HMM (`regime`, `hmm_prob_trending_up`, `hmm_prob_trending_down`, `hmm_prob_ranging`, `hmm_regime_prob`, `hmm_entropy`, `hmm_duration`, `hmm_churn`) at the next re-pin. Evidence: its states separate on realized volatility (a within-name gap of 0.91 sd against 0.37 sd for a shifted null) and vol-of-vol (0.96 against 0.35), barely on same-day return (0.19 against 0.16); the up and down labels match the sign of the day's return on 51 percent of days; momentum ranks the states down, ranging, up in only 29 percent of name-years; the median run is 9 days and about 14.5 switches a year (2.5 for the volatility state); Phase 171 reached the same verdict (trend margin -0.02, volatility +0.62). Recommendation: retire; a direction state, if wanted, is built from a deterministic long-horizon trend measure (for example the sign of 120-day vol-scaled momentum) and passes the same null first.
2. Drop as lifecycle candidates (through `ConceptRegistryService`, never an ad hoc delete): `hmm_vol_prob_calm`, `hmm_vol_regime_prob` and `hmm_vol_entropy` (exact functions of `hmm_vol_prob_turbulent` at K=2), and `hmm_vol_churn` (mean 0.009, nothing beyond duration). Keep `hmm_vol_prob_turbulent` (or the `regime_volatility` label) and `hmm_vol_duration`. Together with item 1 that is twelve of the thirteen HMM columns.
3. The state is a conditioner, not a swept feature: ledger 2026-11-25c keeps regime-origin columns out of the sweep, and the volatility state enters segment reporting (todo 747, Task 6) through S0. Recommendation: confirm that no HMM column enters the sweep.
4. Number of states: K=2 on every timeframe for the volatility HMM (K=3 refuses 34 to 57 percent of intraday segments against 0 to 1.5 percent at K=2; the likelihood keeps rising to K=6, which is fat tails and not regimes). (Here a `family` is not meant in the glossary sense: these are the two runs of the same per-symbol HMM, trend and volatility, which the code names `FAMILY_TREND` and `FAMILY_VOLATILITY`.) The component count is one APR key for every timeframe today. Recommendation: per-timeframe keys at the next re-pin.
5. A simpler arm: a per-name causal expanding percentile of log 60-day realized volatility, held for a minimum number of bars, agrees with the volatility HMM on 76 percent of days and equalizes the per-name turbulent share (9 to 69 percent today). Recommendation: test the HMM against it on return-free criteria (median dwell at least twice the longest forward horizon, at least 20 percent occupancy per state per name, a stable state meaning across refits, the Phase 171 null-arm block reliability); if the HMM does not beat it, the simpler state wins.

Nothing here touches the pin: retiring columns, per-timeframe keys and a new kernel move the rebuild and `ic_measure` keys, so they ride a later re-pin. The todo drafts are with the lead.
