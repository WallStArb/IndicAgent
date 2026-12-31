---
status: pending
objective: O1
priority: P1
filed: 2026-09-26
source: adopted unified design (todo 436), sections 4.1 and 4.5; Fable review items 3 and 6
---

# The combined-feature ridge book: the first book candidate

## What

One ridge book over the 199 admitted daily features (the 1d sweep's 203 recorded columns less the four canaries),
walk-forward, in-fold signs, judged as one counted attempt on the 1d attempts only (owner 2026-12-22 waived the
all-timeframe condition). Design and preregistration: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`.

The certificate (E17, at cd838941f) and the book smoke passed (2026-12-24). The split-segment and recipe fixes and the
bind rule are on main. Part C passed both blocks on 2026-12-26 at 578452d18 (ledger 2026-12-26e), after the
rehearsal of 25d. Since 2026-12-30 (ledger 2026-12-30a) those Part C records and the E17 certificate are void: both run
again at the rebuild head, E17 under a new declaration.

Dividends follow option A (owner 2026-12-24, [846](846-dividend-data-fix.md)): no feature rebuild comes first. The
charged-attempt hold of 2026-12-22 stands: the owner's bar is the read script fixed and reviewed, the 442 path rehearsed
uncharged, Part C passing, and a question to him first.

## Owner ruling 2026-12-25 10:49 EST: launch check approved

Relayed by the chief, exact: "approve the launch check for 442". Step as the chief described it: "Let the 442 launch
check accept the newer book code? The newer version adds your price-only dividend rule, the practice run and a narrower
code fingerprint. The certified statistic is unchanged. This does loosen a launch gate. Yes: about 35 hours of
synthetic testing on the new version, once a practice run passes. No look is charged and it can be reversed. It does not
start the counted run or lift your hold. No: re-certify first (about 2 days), or the book can't run." The chief also
told the owner the practice run that counts is the repeat. So, in order: the repeat rehearsal passes, true merge of rule
commit `578452d18`, ledger entry 25d (filed) with this quote, then Part C. The hold
on charged attempts stays.

## Order

Lanes and estimates: T1, T2 and T10 to T13 of [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md).

1. Option A (846) and [820](../completed/820-narrow-the-persistent-stepm-closure-to-named-functions.md) merge (both merged).
2. Rehearsal at that head (ledger 2026-12-24e; its full tier builds S0 at full width), then Part C, both blocks,
   re-declared. Never launch Part C at `0470dc76e`.
3. Final full dry S0 of the book's exact panel (snapshot and memory only), after any
   [650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) canonical write. No membership month is built
   before the read: S0 would refuse the new names. The landing window closes here.
4. Bind commit, registration entry, migration 692 and the live guard audit, the owner lifts the hold, one run, one
   `select_books` read, then migration 691.

## Bind under the launch rule (checked 2026-12-24)

`book_launch_check._bind_base` accepts only certificate commit, fix head, one rule commit, bind commit, and every path
changed between `cd838941f` and the fix head must be in `FIX_PATHS`. Main is over 1,000 files past `0470dc76e`, so no
head on main can be the fix head.

- [ ] A new fix head grown from `0470dc76e` with the option A files: the family spec and its generator; `dividends.py`,
      `runner.py`, `spec.py`, `recipe.py`; their tests (`git diff --name-only` of the branch, planning files left out).
- [ ] The whole of `rehearse_book.py` and its test go in too (absent at `0470dc76e`), with main's `select_books.py` and
      its three tests (`test_select_books.py`, `test_select_books_book_series.py`, `test_select_books_guard.py`): the
      rehearsal's read step passes `last_session_attempt`, which `0470dc76e` lacks. Rule on 820's files if it merges
      first.
- [ ] One published rule commit on it, touching only `book_launch_check.py` and its test: the new `APPROVED_FIX_HEAD` and
      `FIX_PATHS` (21 paths before 820).
- [ ] The rehearsal runs at or after the rule commit, whose file is in the rehearsal's key. Its record fits neither the
      chain nor the bind commit today: commit it on main, or widen the rule.
- [ ] The bind commit holds only the certificate, its record copy and one added pass record.
- [ ] Ledger entry: the owner's option A quote and a separate owner yes to loosen the launch gate; new fix head and paths;
      old and new family and book spec hashes; E17 key `fc1ee3ddb8ed` and certified fingerprint unchanged; the persistent
      StepM hash re-measured on the final chain and Part C re-declared; 198 informative members against 199 certified
      (the battery input hash does not see `blanked`); the option A tilt and the defects listed in 846.

## Scope (checkable)

- [x] Certificate plan, tasks 1 to 5: multi-input ridge with in-fold lambda and the missing-member rule, refit calendar,
      battery module, second fitted-book certificate, declared run and binding (E17 passed; void since ledger 2026-12-30a, it reruns).
- [x] Plan 2, the run: family module and power plant, route widening, streamed S2 to S7, generated 199-member spec (book
      smoke passed). The registration and the real run are the boxes below.
- [ ] Plan 3, a methodology change: exact memory beside statistical reach in the registry (74 of the 199 members declare
      more than two years under the float-precision rule).
- [ ] Rehearsal passed at the final head: `research/rehearsals/<book>_<key>.json` with `passed: true`. No launcher
      enforces it until [799](799-book-launch-check-compares-the-power-records-bar-inputs.md); check by hand. The
      record head and the command sheet are open (`logs/lead/442-bookrun-walk-1224.md`: the sheet cannot run as written).
- [x] S2 split-segment refusal fixed and on main (ledger 2026-12-24a, owner yes relayed).
- [ ] Part C passes, both blocks, at the rebuild head (ledger 2026-12-30a; the 2026-12-26e pass is void).
- [ ] Before the first record that carries the segment table, which is this run: a ledger entry registering the three
      bucket definitions (liquidity, market size where built, idiosyncratic volatility;
      [747](747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md)). The registration draft names the
      disclosure without defining it.
- [ ] The registration entry is confirmed by the owner, filed and on `origin/main`. It quotes the waiver, lists the ridge-floor refits by date,
      and carries the measured shares and the simple-return wording below.
- [ ] The registration draft (`logs/lead/442-registration-entry-DRAFT-1224.md`) takes the
      [changes since option A](../../../docs/plans/2026-12-25-442-registration-disclosures.md); its re-measure items are
      re-measured first.
- [ ] The driver for the member-only segment table (ledger 2026-12-25f) is written and tested before the read; the run's
      snapshot and worktree are kept until the table exists.
- [ ] Before the run, the owner's rerun rule ("one declared rerun when a run recorded no result", counted as an extra
      test) is in the ledger.
- [ ] The owner has lifted the hold on charged attempts.
- [ ] The registration entry and the result state the 0.5% to 1.9% a year option A tilt against dead names (846).
- [ ] The registration entry and the result state that 13 names are in no universe month (848, lead ruling 2026-12-24):
  1,212 name-months 2016 to 2026-10, 146 in 2025 (about 12 names a month of 5,576, 0.2%); the 1d run 9e302e3b omits the
  same 13.
- [ ] `tools/check_apr_guard.py --live` from the bind tree exits 0, right after migration 692 is applied and again just
      before launch (`--check book-run` skips this audit).
- [ ] `infra.research_runner.workers.book_run` is 1 and MemAvailable is at least 28 GiB (`--check book-run` skips the
      memory gate).

Until the run, apply no migration that writes or retires a guarded APR key beyond the files in the bind tree: its guard
audit would refuse, and the bind tree cannot be rebased. Migration 691 waits for the read and its replays (its header).

## Before the read

- [ ] Write down that promotion's net expectation is computed on simple returns of held positions, reported beside the
      log figure (the book sums log residual returns, which flatters a tilt toward rising volatility; size unmeasured).
- [ ] Put the measured shares in the registration entry, re-measured on the option A panel. Old-rule values
      (at `d89af426a`, cells from 2009-11-27; live and split statistics not re-reviewed): no exit inside the hold 0.255%
      of member cells, 0.071% of live cells; 5,550 of 12,857 names never dividend-covered (6.1M priced member cells
      outside, 10.37M inside; 59% of names listed-ended before 2025-12-23 uncovered against 39% of others); 2,214 names
      split, 28% of cells in split names. Disclosed, not a gate (ledger 2026-11-21d). Files:
      `logs/lead/442-noexit-counts-1224.json` and `442-noexit-counts-names-1224.json`.
- [ ] Count the member cells with no exit inside the hold, by cause (delisting, total-return segment break), and
      disclose; no fit, no look. Today they score zero. Counted once under the old rule; re-count on the option A panel.

## After the read

- [ ] A book on the open-to-open target must charge the open half-spread. `runner._execution_window_refusal` (fill entry, rule 9)
      ties only `mid_session` to a window target, so an open-to-open book that declares `close` still passes. Older than that
      check; the daily blend is not affected.

## Records moved from STATE (2026-12-25)

History as written at the time. The Order section above supersedes the order and head named here.

Ridge floor (2026-12-24): split columns raise the column count in the ridge's `min_obs_fraction` floor (`combiner_multi`). Measured on
the real panel at `d89af426a`: 25 of 194 scored refits (late 2009 to 2011) lose their cross-validation and take lambda 100,
7 more partly; none skipped. Ruled (lead, 2026-12-24): launch as
is and list the refits by date in the registration entry. The paired power check first planned would take 5.5 to 11 days,
and cross-validation picks 100 in about 70% of certified-draw refits anyway, so about 4% of refits would differ; no power
number had been seen. The launch hold on this question is lifted (not the charged-attempt hold above). The run's own power check (gate 0.5) still applies.

Before the 442 bind (lead 2026-12-23): a dry S0 build of the book's exact panel at the bind commit (snapshot only, no position or statistic; todo 442), because an S0 refusal at the counted run is charged.
Scope declaration, filed before the launch (lead 2026-12-24, ordered by the owner's "push in most effective way", relayed about 05:46 EST): dry S0 build of the 442 book's panel at `d89af426a`, repeated at `0470dc76e` (same S0 code): `runner._load_panel` on `combined_features_book_h5`'s one family, then every member read through `runner.member_input` (the S2b input alignment, inputs only, no member signal or guard). It reads membership, 1d bars, the 199 stored feature columns, dividend facts and S0's configs, and applies S0's refusals. No S1, weight, statistic, ledger row or look; only hashes, shape, time, memory and the snapshot manifest are printed. A second build is compared by per-file hash. Order after E17: pass check, book smoke, admission exercised uncharged with the real certificate (moved ahead of Part C, since a runner fix after Part C starts voids it), dry S0, Part C. The security window is off this path.

## Universe and fill time, proposed 2026-12-27 (draft, not ruled)

The hold-lift ask waits on a lead ruling about ETF and near-cash weight in the traded book. Proposal:
[2026-12-27-442-universe-and-fill-proposal](../../../docs/plans/2026-12-27-442-universe-and-fill-proposal.md).
