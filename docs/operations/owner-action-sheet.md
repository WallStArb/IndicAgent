# Owner action sheet

**Status:** open items; closed items keep one line under their number, which other documents cite. Checked 2026-12-12. Each open item is the owner's to run or decide; record the outcome in the todo or ledger entry it names. The Massive dates live in `docs/plans/archive/2026-11-15-massive-plan-lapse-deadlines.md` and are not repeated; this sheet adds the commands and the other owner items. Decisions waiting on the owner stay listed in `.planning/STATE.md`.
**Author:** Claude (indicagent-3c) on the lead's brief; recommendations marked "lead" are the lead's, the rest are drafted for the lead to confirm. Sections 11 and 12 added by indicagent-3b on 2026-12-05. Section 16 by indicagent-3b on 2026-12-06.

| # | Item | Deadline | Kind |
|---|---|---|---|
| 1 | Done 2026-11-26: split feed auditor timer installed (todo 650, was 649) | - | sudo steps |
| 2 | Done: Massive plan settled (live to 2027-01-09); nothing for the owner (todo 600) | - | spend decision |
| 3 | Closed 2026-12-05 (owner): no alert receiver; one person who checks the Claude Code CLI often, so the temperature guards and the sessions' status lines are the channel | - | none |
| 4 | Cooling and the move from 4 to 8 workers | none; gates the worker count | hardware |
| 5 | Ledger 2026-11-23b veto, todos 547 and 586 | moot since 2026-12-03 (ledger 2026-12-03b) | rulings |
| 6 | Open owner questions in one list (addendum 2026-11-25, updated 2026-11-28) | 6.1 moot since 2026-12-03; 6.4 done | rulings |
| 7 | Done 2026-11-28: the two auditor units run as bg (todo 479) | - | sudo steps |
| 8 | Todo 383 upstream feedback and todo 509 `shadow_registry` | none | rulings |
| 10 | Install the forward-span read guard hook (todo 536) | before the first book's forward span is read | settings edit |
| 11 | Closed 2026-12-23: the owner dropped the Alpaca feed, so the batched-ask probe is not run | - | - |
| 12 | Done 2026-12-05: O5 withdrawn by the owner (find edge first; capital is a future state behind the OMS, PMS and portfolio arm); O1's revised done-criterion stands as the 12-03 order | - | objectives |
| 13 | Done 2026-12-05: the owner ruled a rewrite of the design, not an amendment (todo 749) | - | ruling |
| 14 | Done 2026-12-05: rule 1 (the frozen-verdict check) refined and applied; rule 2 (independent review) stays as written | - | ruling |
| 15 | Rule on the generated_family grammar's five design questions (todo 440; section 15 below) | before the grammar's registration entry is filed | rulings |
| 16 | Rule on four design questions from todos 442 and 747 (section 16 below) | before the combined-feature book's certificate battery is queued (after the counted answer) | rulings |
| 17 | Rule on the scouting ladder's five design questions (todo 603; section 17 below) | before the ladder's first measured pass is registered | rulings |
| 18 | Rule on the multi-clock book certificates' five design questions (todo 748; section 18 below) | before the certificate blocks run in the heavy slot | rulings |
| 19 | Rule on retiring the trend HMM and dropping twelve of the thirteen HMM columns (section 19 below) | before the next re-pin that moves the rebuild key | rulings |
| 20 | Put Cloudflare Access (or remove the ingress) in front of the published web hostnames, and change the default Grafana admin password (section 20 below) | after the 442 read (todo 833) | security |

## 1. Split feed auditor timer (todo 650, was 649)

Done 2026-11-26: unit and timer installed and enabled (`production/systemd/indicagent-split-feed-auditor.*`).

## 2. Massive plan (todo 600)

Settled by the owner (2026-11-26 and 2026-11-27): no renewal; nothing for the owner. The plan runs to 2027-01-09 (owner correction 2026-12-19). Vendor facts: `docs/reference/massive-plan-entitlements.md`.

## 3. Alert credentials

Closed 2026-12-05 (owner): no alert receiver. One person reads the Claude Code CLI often, so the temperature guards and the sessions' status lines are the channel.

## 4. Cooling

State: on 2026-11-23 a 16-worker run took the DIMMs to 114 to 118 C against a critical 85 C and corrupted memory (ledger 2026-11-24b; `docs/operations/operations-infrastructure.md`, host thermal cap). Software is in place: boost off, `balance_performance` (`indicagent-host-thermal-cap.service`), a 20-second DIMM watchdog, a 75 C start gate (`GATE_C` in `scripts/ops/guarded_run_common.sh`) and 8 battery workers (APR `infra.stepm_battery.workers`). The gate was 60 C and the workers 4 until the owner relaxed them on 2026-12-23. The DIMM sensors are critical at 85 C and the watchdog stops a job only at 92 C, so nothing acts between the two. The last sample in `logs/family10_dimm_temp.log` (2026-11-25 12:47Z, a live run) read 44 C.

Order of work (lead): clean the unit and the fan path; add airflow over the SODIMMs; then lower the BIOS power limit; then repaste the CPU. Change one thing at a time so a reading can be attributed. Keep the software cap and the 75 C gate through all of it.

Verify: after a change, run a battery job and compare `max_c` in `logs/family10_dimm_temp.log` for its whole duration with the earlier readings (4-worker blocks peaked at 70 C; 80 C was the 2026-12-23 peak with E17, a tape pull and test suites). Never 16 workers.

Recommendation: the cooling work is optional with no deadline; throughput is no longer capped at 4 workers.

## 5. Rulings

Moot since 2026-12-03 (ledger 2026-12-03b deleted the counted looks these vetoes concerned).

## 6. Open owner questions in one list (addendum 2026-11-25)

Closed: 6.1 and 6.3 are moot since 2026-12-03 (ledger 2026-12-03b), 6.4 was confirmed 2026-11-28; 6.5 is a lead ruling with the veto reserved (ledger 2026-11-25e).

6.2 needs no ruling: todo 586 closes when todo 669's statistic fix passes the ten cells. `wip/586-persistence-statistic` was archived and deleted 2026-12-16; its statistic is on main (`hac_persistence.py`, `timing_persistence.py`).

6.6 open: the 27 `compute_eligible_1d = false` names and the entity classes stay excluded from the E21 lift until the owner rules (ledger 2026-11-22); the lead names the set first (33,886 instruments carried the flag on 2026-11-28).

## 7. Auditor units as bg (todo 479)

Done 2026-11-28: the regime coverage auditor unit runs as `bg`.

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

Verify in a new session (a declared look is written `# -- forward_look: <reason, ledger id>` at the end of the command, or `-- forward_look: ...` inside the SQL): `psql -U postgres -h localhost -d indicagent -c "select count(*) from feature_vectors"` is refused with a message that starts `forward-span guard (todo 536)`, and the same query with `where bar_ts < '2025-01-01'` runs. Undo: delete the object and start a new session.

Cost, measured: a command that cannot reach the database adds about 50 ms (interpreter start) and never touches the database, so an outage never blocks Bash; a command that can reach it refreshes the cached table list about once per ten minutes (about 0.8 s), and with the database down it is judged on the last cached list. Replayed against 15,542 distinct recorded Bash commands of this project, 1.31 percent would be refused, 56 of them genuinely unbounded reads of a signal-side table; every refusal message names its fix in one line.


## 11. Alpaca batched-ask probe

Closed 2026-12-23: the owner dropped the Alpaca feed (todo 650), so the probe is not run. The Alpaca nightly is on again since
2026-12-25, but the probe script is deleted and nobody has asked for the probe; its questions are in
`docs/plans/archive/2026-12-02-alpaca-batched-ask-g0-measurement.md`.

## 12. Objectives (2026-12-05)

Done 2026-12-05: O5 is not adopted (find edge first; capital is a future state) and O1's revised done-criterion stands. Todo 745 is deferred to the capital phase.

## 13. Amendment to the unified design, section 16 (2026-12-05)

Done 2026-12-05: the owner ruled a rewrite of the design, not an amendment (todo 749).

## 14. CLAUDE.md lines in tension with the 2026-12-05 rulings

Done 2026-12-05: the frozen-verdict rule is refined and applied; the independent-review rule stays as written.

## 15. The generated_family grammar's five design questions (todo 440, 2026-12-06)

The design and preregistration draft (`docs/plans/2026-12-06-generated-family-grammar-prereg-draft.md`, on `wip/440-grammar-design`, reviewed by indicagent-68) fixes everything except five questions that are the owner's. Recommendations are the lane's; none is resolved by any session. Decide before the grammar's registration entry is filed (the re-pin window after the scope-all compute).

1. Hard cap or count-and-price for emitted proposals. E18 and migration 516 removed the refusal past `alpha.research.budget_m` = 30: M is now the book-version power bar divisor and a disclosure count, and StepM prices every attempt. Should the machine's emitted families face the hard budget instead? Lead lane recommendation: current law; a cap on generated families while named families pass unpriced treats evidence asymmetrically.
2. Intraday terminals in grammar v1. The design scopes v1 to daily OHLCV; intraday terminals would arrive as grammar v2 behind todo 748's book certificates. Recommendation: daily only in v1.
3. SCH sector aggregate terminals. SCH holds 1,551 symbols; sector coverage of the panel names and the point-in-time rule need a check before sector terminals register. Recommendation: exclude from v1 if coverage is under 95 percent.
4. Corpus terminals. May the grammar use scope-all computed columns as terminals, or only raw primitives? Recommendation: raw primitives only; reuse couples the grammar's multiplicity to another run's output.
5. Emission authority. Who names a generated candidate into a family pre-registration? Recommendation: the standing rule of design 6.1.6 (a selected member with lasting contribution earns the emission), the owner's veto per family as everywhere.

## 16. Four design questions from the combined-feature book and segment disclosure (todos 442 and 747, 2026-12-06)

The combined-feature book's design draft (`docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`, on `wip/442-ridge-book-design`) and the segment disclosure draft (`docs/plans/2026-12-06-segment-disclosure-design.md`) fix everything except these. Each has a default that applies unless you say otherwise, so nothing waits on this sheet. Decide before the book's certificate battery is queued (after the counted answer).

1. The memory standard for the combined-feature book. The timing statistic gives a book the memory of its longest member. 74 of the book's 199 members declare more than two years of memory because recursive smoothers declare at float precision (40 e-folds; `rsi_slow` declares 1,120 sessions for a period of 28). The design's own reach standard elsewhere is a thousandth of the weight, about 7 e-folds: under it the longest member is 396 sessions and none exceeds two years, with no stored value changed. Consequence: today's rule puts the book's first testable session near 2014 and admits no name before its sixth year of listing; the reach standard puts it near 2008 and under three years. Default: adopt the reach standard for warmup masking, the test's memory and the certificates, by a ledger entry with battery evidence in the re-pin window; exact memory stays for the recompute audit.
2. Missing members in the combined-feature book. With 199 members of uneven coverage, a member absent on a name-day enters the fold's moments at its standardized mean and adds no term to that forecast; a cell with fewer than 100 members present has no forecast. The alternative, complete cases only, leaves the fold nothing to fit. Default: accept, and record per-cell coverage.
3. The books from the selection set. The path to the first frozen book specifies them as equal weight with in-fold signs. You said on 2026-12-06 that equal weights are arbitrary. Default: once the fitted combiner is certified, those books use it over the selected cells, and the equal-weight form stays a reported comparison.
4. The size segment. You ruled three segments: liquidity, size and idiosyncratic volatility. There is no point-in-time market capitalization in the project, and the one size-like column is a smoothed log dollar volume, so a size tercile would restate the liquidity tercile under another name. Default: report liquidity and idiosyncratic volatility now, both point in time from data the runner already holds; open the size segment when a point-in-time shares history exists (a data source to acquire). The alternative is reporting the dollar-volume column as size with an overlap matrix beside it.

## 17. The scouting ladder's five design questions (todo 603, 2026-12-06)

The design and preregistration draft (`docs/plans/2026-12-06-scouting-ladder-design-prereg-draft.md`, on `wip/603-ladder-design`) fixes the walk, the nine admission gates, the counting composition with the grammar's design, and the one-owner-per-step boundary. Five questions are the owner's; recommendations are the lane's. Decide before the first measured pass is registered (the re-pin window).

1. Open again (2026-12-19): the plan is live to 2027-01-09, not lapsed about 2026-12-10 (owner correction; the tape listing returns sessions to 2026-12-17), and the sweep was not run (`docs/reference/data-adjacency-register.md`). Original question, the dated ticker overview sweep: shares outstanding and market cap as of past dates, about 362,010 requests and about 50 minutes at the measured 122 requests per second, against a plan then thought to lapse about 2026-12-10. Recommendation: run it before the plan ends on 2027-01-09; it is the only dated shares source in sight (the biotech charter's market-cap gap).
2. The ladder's v1 clocks: daily only for symmetry with grammar v1, 60-minute and 15-minute walks behind todo 748's certificates. Recommendation: daily only in v1.
3. The blind model proposer (allowed by the 2026-11-09 ruling): design now, open after the first mechanical pass proves the pipeline. Recommendation: open in v2.
4. Extended-hours summary features: bars stay raw per the 2026-11-09 ruling; the summaries need a kernel over raw. Recommendation: behind todo 748, like the grammar's intraday terminals.
5. Composition ownership: the grammar enumerates products exhaustively, the ladder proposes motivated depth-1 pairs, and the shared canonical hash space makes the overlap harmless. Recommendation: keep the split.

## 18. The multi-clock book certificates' five design questions (todo 748, 2026-12-06)

The design and preregistration draft (`docs/plans/archive/2026-12-06-multiclock-book-certificates-prereg-draft.md`, on main) fixes the three new route blocks (15m book, 5m book, the 5m-to-daily slow route) under the shared battery rule, the counting rule of one attempt per route, and the sizing with its basis named. Five questions are the owner's; recommendations are the lane's. Decide before the blocks run in the heavy slot (after the counted answer).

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

## 20. Access control on the published hostnames (security)

Deferred by the owner until after the 442 read (2026-12-24, todo 833); this supersedes "now" below.

`production/cloudflare/tunnels.yml` publishes the API, dashboard, Grafana, Prometheus and Alertmanager; none of them but Grafana asks for a login, and Grafana and PostgreSQL are set up with default credentials (`docs/operations/operations-security.md`). This repository does not record whether Cloudflare Access fronts the hostnames, and the deployed ingress can differ from the file.

Owner ruling 2026-12-12 (relayed by the lead): keep the `api.<domain>` route.

Steps: in the Cloudflare dashboard, check for an Access application on each web hostname, and add one where it is missing. To remove a hostname instead, delete its ingress line from `tunnels.yml`, run `.venv/bin/python scripts/ops/cloudflare/apply_tunnel_ingress.py --dry-run ubuntu1`, compare what it would change with the dashboard (it prints only the rule counts), then run the same command without `--dry-run`. Name the tunnel: without a name every tunnel is overwritten and ssh access can be lost. The apply replaces the whole ubuntu1 ingress with the file's, so a hostname removed only in the dashboard comes back. Change the default Grafana admin password. The PostgreSQL password is LAN-only and baked into every unit and script; change it only in a planned window with no run in flight, as its own todo. Recommendation: do the Access check now, before anything else on this sheet.

## 21. Recorded owner confirmations (moved from STATE)

- CLAUDE.md edit 2026-12-19 (Version 5.64.12): the "Determinism proof" paragraph names `tools/gate.py`'s capture replay, not `repro_frozen`. Owner confirmation 2026-12-19 09:37Z via the chief, quoted: "ues", read by the chief as "yes" to a question about exactly this step; lead 81bcd1 ruled it counts under the relay rule.
- CLAUDE.md edit 2026-12-22 (Version 5.64.13): dedupe of the lead session paragraph and the guard sentence in Role and ownership (draft `logs/lead/claude-md-dedupe-DRAFT-1219.md`, no rule removed: the timer and step 7 window clause stays). Owner confirmation typed in the lead window 2026-12-22 shortly before 09:18Z (exact time not read): "dedup claude.md".
- Migration 689 (APR guarded-key table and `config_history` trigger, todo 812) applied live 2026-12-19. Owner replies relayed by the chief, exact: "yes if its what jim simons would demand" and, after the chief described the step plainly, "yes fix it as jim.simkns and renaissance weould demand" (no clock time given; the chief's turn ended 17:27 host time). Applied as built; hardening is todo 818.
