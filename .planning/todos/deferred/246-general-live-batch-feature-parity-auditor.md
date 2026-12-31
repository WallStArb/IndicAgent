---
objective: O2
gate: "streaming restarts, or a book needs intraday forward data faster than the nightly batch"
priority: P2
filed: 2026-08-03
source: user question ("should we build this into a real live/batch daemon/process?") during
  the todo 243/245 ctf_momentum investigation -- checked for existing infrastructure before
  answering, found the pattern is real and recurring but nothing systematic catches it
---

# Live and batch values agree: one rule set and one parity check

Absorbs 582.

## What it gets us

A live path, when it returns, cannot publish a second truth: derived bars come from one rule set, and live feature
values are compared with batch values by one check. The owner's own question.

## Order and gates

Streaming is dormant and no live feature producer exists (verified 2026-11-24), so there is nothing to compare. Live
against batch parity is a requirement of any future live producer. The bar rules come first, before any feed
reactivation.

## Done when

Live and batch values are compared by one check.

## The gap

Three incidents found the same class of bug by someone asking, not by a check: 221 (`vix_z`, `flight_quality`,
`yield_slope_z` permanently zero live; fixed, never verified against live data), 241 (`ctf_momentum` live computed a
different statistic than batch) and 243 (batch's own higher-timeframe join had lookahead). Each fix's test only proves
two code paths agree on synthetic inputs. The old `services/feature_parity_auditor.py` checked deleted tables and is
gone from the repo. This todo is also the parent of the live-streaming bucket deferred at triage (366, 177, 261, 264,
265, 344 which is now in 614, 258, 263 which is now in 844); 177 is a named case of live and batch divergence.

- [ ] One general daemon, shaped like the other `*_auditor.py` services, that on a schedule samples recent
      `(symbol, tf, bar_ts)` rows, re-derives what batch would have computed for the same bars (same code path as
      `backfill_feature_factory.py`) and compares with what live serving wrote to `feature_vectors`.
- [ ] Flag any column whose live against batch delta exceeds a per-column tolerance, via an OTel gauge.
- [ ] It replaces the manual "re-check when ingestion resumes" notes (221, 241), so verify those two cases in it.
- [ ] A revived live path runs `compute_kernels` over the buffered tail with the batch alignment builders (from closed
      todo 473).

Old text: `git show fe1ec86f3:.planning/todos/deferred/246-general-live-batch-feature-parity-auditor.md`.

## From 582: one higher-timeframe derivation rule set before a live feed

Owner question 2026-11-01: "why aren't batch and real-time sharing infrastructure, a bar is a bar". Storage is already
one plane: both paths land in `ohlcv_raw` through `write_raw`/`persist_chunk_atomically` and the same selection,
derivation and audit chain. The fork is derived bars: `src/core/bar_accumulator.py` does its own 1m to higher-timeframe
aggregation with its own session-break logic (`TradingSession`), while the batch 15m and 1h grid comes from
`bar_derivation --stage grid` over `src/intelligence/bars/session_grid.py`. The feed's return would silently diverge
from the canonical grid (scrub, complete-bar and session rules would not apply). Its unit is inactive.

- [ ] Either `BarAccumulator`'s completion boundary calls the batch derivation rules (shared library, streaming only
      triggers), or the real-time path is restricted to base bars and the grid stays batch-only. Decide by the recovery
      unlock keys (todo 497, deferred) so the feed never publishes a second truth.
- [ ] Done when one rule set constructs higher-timeframe bars for both paths, or the streaming path is documented
      base-bars-only in the reactivation note (todo 579 enables the units), with a test proving the boundary.

Old text: `git show fe1ec86f3:.planning/todos/deferred/582-one-htf-derivation-rule-set-before-the-feed-returns.md`.
