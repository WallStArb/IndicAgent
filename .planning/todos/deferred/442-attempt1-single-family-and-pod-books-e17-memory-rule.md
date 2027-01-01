---
gate: "a book design under todo 847 reuses this path, or the owner reopens it"
objective: O1
priority: P1
filed: 2026-09-26
source: adopted unified design (todo 436), sections 4.1 and 4.5; Fable review items 3 and 6
---

# The combined-feature ridge book: the first book candidate

Absorbs none. Todo 747's ledger entry for the segment buckets stays here; the rest of 747 is in
[847](../pending/847-next-tradeable-daily-book.md).

## Parked (owner 2027-01-01)

Owner, chief window, relayed to the lead at about 14:55 EST: "park yes, push those". Parked, not ruled out; no real result of this book was
read and no look was charged.

- Power gate not met on made-up data: at planted rank IC 0.01, 43 of 64 runs pass t 2.94 (80 of 100 needed), mean t 3.40, sd 1.21;
  at 0.005, 0 of 21, mean t 0.71. Record: `logs/lead/442-chain-1231/power-study-ic0.005-0.01-gate-not-met-20270101.json`,
  sha256 `e2b05b32efd3a8cfd0651846ad720feb8dd03ab9dcd6bb14b6a409dff8f15ff1`.
- A better version (two years of learning, a shorter memory rule) is forecast at 14 to 27% at the mark of 5.56, under the lead's 50% floor.
- Built and kept: the window price table (28,005,820 rows, migration 717; the 5m supplement follows), the two-form plant
  (`wip/87dd49-two-form-plant`), the plan for the better version. Any later power study starts with a zero-signal check at its own settings.
- The sections below describe the path as it stood; the landing freeze for this book is lifted.

## What it gets us

The daily blend is the first counted book: one ridge book over the 199 certified daily features (198 informative, since
`dividend_yield` is blanked), walk-forward, in-fold signs, judged as one counted attempt on the 1d attempts only (owner
2026-12-22 waived the all-timeframe condition). If it is selected, its sealed forward test starts
([745](../pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md)). If not, the next book is 847.

- Preregistration: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`.
- Universe and weights: `docs/plans/2026-12-27-442-universe-and-fill-proposal.md`, page 1, built on main: common stock and ADR
  by an `eligibility` predicate, weights on scored names only, a volatility floor.
- Fill: ledger 2026-12-31c. Entry and exit at the mean 5-minute close from the open plus 30 minutes to the close minus 30.
- Step sheet: `logs/lead/442-runbook-1231.md`, updated by `logs/lead/442-runbook-check-1231b.md`. Where they differ from an
  older sheet, they are the newer.

## Holds and rulings in force

- The hold on charged attempts stands. Owner 2026-12-22, exact: "no attempts count against us until we dial this in". The
  owner's bar, relayed by the chief: "yes, lift the hold only after the read script is fixed and reviewed, the 442 path is
  rehearsed uncharged, and Part C passes, and after you ask me". The 2026-12-31 fill answer is not a hold lift.
- Ledger 2026-12-30a: the E17 certificate at `cd838941f` and both 2026-12-26 Part C records are void. Both run again at the
  battery head, E17 under a new declaration. There is no fallback to the old certificate.
- One declared rerun is allowed when a run recorded no result, and it counts as an extra test (ledger 2026-12-25g). A data
  refusal is not rerun.
- Dividends follow option A (owner 2026-12-24, [846](../pending/846-dividend-data-fix.md)): the price return where no dividend is on
  record, and no feature rebuild first.
- 2026 stays unseen (owner 2026-12-22).
- Until the run, apply no migration that writes or retires a guarded APR key beyond the files in the bind tree: its guard
  audit would refuse, and the bind tree cannot be rebased. Migration 691 waits for the read and its replays (its header).
- No split is applied from the price build until the segment replay's S0 is done, and no new membership month is built
  before the read: S0 would refuse the new names.

## Steps to the run, in order

State at 2026-12-31 13:20 EST: the writer, migration 714 and the 442 code are on main; the determinism proof for `f7dbd0a00`
is ledger 2026-12-31b; the power study is running; the price table is empty. One heavy job at a time.

- [ ] The power study ends powered. The old record was removed (293439b10) because it covered another universe and power code.
      If neither planted IC is powered there is no record, and the path stops with the lead.
- [ ] The window price table (`session_window_price`) is built and `--verify` exits 0. The lead reads its coverage report
      against the 2% limit.
- [ ] The specs are regenerated with the stock-only predicate and committed with the power record; the battery head is
      published after review.
- [ ] Rehearsal passed at the final head (ledger 2026-12-24e; its full tier builds S0 at full width):
      `research/rehearsals/<book>_<key>.json` with `passed: true`, committed. No launcher enforces it until
      [799](../pending/799-book-launch-check-compares-the-power-records-bar-inputs.md); check by hand.
- [ ] Ledger entry: the E17 declaration at the battery head, after the rehearsal passes.
- [ ] Ledger entry: ledger 2026-12-26c (the full-width static-size check) amended to the new head and panel before any
      static-size verdict is read; then the check, once, before E17, and again only if the price snapshot's hash moves.
- [ ] E17 passes at the battery head, before Part C starts (24b).
- [ ] Ledger entry: Part C's pinned hash moves to the battery head. 30a pins `1bea3fb2`, and the code at `f7dbd0a00`
      measures `19783e6c3875`, so Part C cannot start on 30a alone. Re-measure at the run commit before block 1.
- [ ] Part C passes, both blocks, at the battery head (ledger 2026-12-30a; the 2026-12-26e pass is void). From block 1's
      start, nothing that moves the hash lands until the read is done. Each record is compared with the 12-26 record of its
      seed base, and any difference beyond `stepm_sha256` and `seconds` is disclosed with its cause.
- [ ] Final full dry S0 of the book's exact panel, after any
      [650](../pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) canonical write: snapshot and memory only, inputs
      only, no position or statistic. An S0 refusal at the counted run is charged, so this must pass first, both limits of
      ledger 31c rule 7 included (late exits 0.5% and unpriced name-days 2%, by calendar year; neither is revised
      afterwards). The landing window closes here.
- [ ] The bind commit holds only the certificate, its record copy and one added pass record; its one parent is the
      certificate's commit (`scripts/ops/book_launch_check.py`).
- [ ] Ledger entry: the launch commit. 30a approves none.
- [ ] The owner confirms the registration and lifts the hold.
- [ ] Migration 692 on the owner's word. `tools/check_apr_guard.py --live` from the bind tree exits 0, right after migration
      692 is applied and again just before launch (`--check book-run` skips this audit).
- [ ] The 1d member verdicts are rerun over all names, exit 0, within 30 h before the counted run
      (`scripts/ops/bars/ops_member_verdicts_1d.py --apply`, ledger 2026-12-26a).
- [ ] `infra.research_runner.workers.book_run` is 1 and MemAvailable is at least 28 GiB (`--check book-run` skips the
      memory gate).
- [ ] One counted run, one `select_books` read, one ledger result entry.

## The registration entry

Drafts: `logs/lead/442-registration-DRAFT.md` (rule text) merged into `logs/lead/442-registration-entry-DRAFT-1224.md`.

- [ ] The registration entry is confirmed by the owner, filed and on `origin/main`. It quotes the waiver, lists the
      ridge-floor refits by date, and carries the measured shares and the simple-return wording below.
- [ ] From [859](../pending/859-test-cadence-certified-shapes.md): the read rule for the look of ledger 2026-12-26f, which has no
      `research_run` row. It is written in the registration draft (section 12) and must be in the filed entry before the read;
      it does not bind before that. The read declares `--declared-n-looks 1898 --unstored-looks 1`, and an attempt is selected
      only if its `adjusted_p` is at most 0.05 x 1,897 / 1,898. If the one rerun is used, the counts are 1,899 and 1, and
      the limit is 0.05 x 1,898 / 1,899. The output must show the three values before the result is accepted.
- [ ] Ledger entry on how a look with no stored series enters the read, filed before the registration (the code is on
      main, 85a6c3736; the entry is a draft in `logs/lead/442-ledger-drafts-1231.md`).
- [x] Segment buckets registered before the first record that carries them: ledger 2026-12-25f, corrected by 25h. Liquidity
      and idiosyncratic volatility are defined; market size is not built (no point-in-time share counts) and no table carries it.
      The registration cites both entries.
- [ ] The draft takes the [changes since option A](../../../docs/plans/2026-12-25-442-registration-disclosures.md); its
      re-measure items are re-measured on the final panel first, and its hashes are replaced by those of the regenerated specs.
- [ ] Ridge floor: the refits that lose their cross-validation (`min_obs_fraction` in `combiner_multi`) are counted again on
      the final panel and listed by date. Lead ruling 2026-12-24: launch as is and list them.
- [ ] Write down that promotion's net expectation is computed on simple returns of held positions, reported beside the log
      figure (the book sums log residual returns, which flatters a tilt toward rising volatility; size unmeasured).
- [ ] The measured shares, re-measured on the final panel: priced member cells outside dividend coverage, price-only cells,
      names split and their share of cells. Disclosed, not a gate (ledger 2026-11-21d). The old-rule counts are in
      `logs/lead/442-noexit-counts-1224.json` and `442-noexit-counts-names-1224.json`.
- [ ] Count the member cells by exit case and by year (on time, same-day close, delayed close, segment end, halted, stopped
      trading) from the dry S0, and disclose; no fit, no look. This replaces the count of cells with no exit, which scored zero
      before ledger 31c gave them an exit price.
- [ ] The registration entry and the result state the 0.5% to 1.9% a year option A tilt against dead names, and the
      dividend defects listed in 846.
- [ ] The registration entry and the result state that 13 names are in no universe month (todo 848, now in 851; lead ruling
      2026-12-24): 1,212 name-months 2016 to 2026-10, 146 in 2025 (about 12 names a month of 5,576, 0.2%); the 1d run 9e302e3b
      omits the same 13. Re-count on the stock-only universe.
- [ ] It states that `security_type` is not point in time, that the certificate covers 199 members against 198 informative
      ones, and that the E17 and Part C nulls build targets open to open (ledger 31c).

## After the read

- [ ] The segment replay runs at the bind commit and the member-only segment table is written (ledgers 2026-12-25f and 25h;
      `scripts/research/replay_segment_table.py`). A kept snapshot does not
      work for this (25h): no bar or dividend write comes between the read and the replay. Keep the bind
      worktree until the member-only table is written.
- [ ] Migration 691, then the freeze on canonical data and the stopped timers are released.
- [ ] A book on the open-to-open target must charge the open half-spread. `runner._execution_window_refusal` (fill entry,
      rule 9) ties only `mid_session` to a window target, so an open-to-open book that declares `close` still passes, and a book
      with no position limit is not reached at all. Older than that check; the daily blend is not affected.
- [ ] Before promotion: the spread re-measured on every full quote day held, at least 30 with at least 2 stress days
      (ledgers 2026-12-26b condition 3 and 31c), and the net positive under each safeguard the registration states.
- [ ] Plan 3, a methodology change: exact memory beside statistical reach in the registry (74 of the 199 members declare
      more than two years under the float-precision rule).

## Done when

One counted run, one read and a ledger result entry exist.

Old text: `git show fe1ec86f3:.planning/todos/pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md`.
