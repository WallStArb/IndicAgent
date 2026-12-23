# Batched capture and forward identity (todo 650, phase 2 item P2-2)

**2026-12-23:** superseded for the vendor: Alpaca pulls stopped (owner) and Massive daily files are the forward feed (todo 650). The identity and month-end design may still apply.

Status: design, docs only (2026-11-29, indicagent-91 under lead indicagent-3d). Code waits for todo 700's nightly edits, which land with the re-pin batch after the 1d IC measure. Todo: `.planning/todos/pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md`. Restored to the tree 2026-12-05 from `3667505bc`: the file had left main without a stub while `docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md` cites it as the parent design. The phase 2 plan it precedes is on the path to the first frozen book (`docs/plans/2026-12-05-path-to-first-frozen-book.md`).

## 1. Requirement (Musk step 1)

The forward feed asks for the capture universe every night: 11,439 names at 1d and 6,146 at 5m (the `capture_universe` module, built on the branch `wip/650-capture-universe` and not on main until its consumer lands). Every answer has to be recorded per symbol, because two readers depend on it: the membership writer's capture guard (`services/universe_membership_writer.py`, `capture_gap_problem`) and the nightly's `--skip-complete` resume. Each answer must also be for the right security, on the day it is asked. Two requirements follow from that:

1. Ask in batches. One symbol per request costs 17,395 requests and 91 to 191 minutes a night; batched, it is about 230 requests and a few minutes. The ledger must still say, per symbol, "answered with n bars" or "answered with none".
2. Resolve each name's ticker as of the night it is asked. Our ticker register stops at L: `ticker_event` has no span starting after 2026-11-09, the Massive ticker events were captured on 2026-11-10, and the Massive plan lapses about 2026-12-10. A ticker held over from L can come back empty after a rename. Worse, after a reassignment it can come back with another security's bars, which the capture would then store under our symbol without any error.

## 2. Measured facts

Batching, from nightly run e3bc57a8 (2026-11-28, 1,529 names, one symbol per ask):

| Timeframe | Bars per ask | Pages per ask | Vendor latency |
|---|---|---|---|
| 1d | 4.0 mean | 1 | 23 ms mean |
| 5m | 330 mean, 732 max | 1 | 33 ms mean |

The run is bound by the 190 a minute pace (`infra.alpaca.rate_limit_max_requests`), not by latency. `/v2/stocks/bars` accepts a symbol list and keys its answer by symbol. The leaf already parses that keyed form (`_flatten_bars` in `src/providers/alpaca.py`, measured 2026-10-26), but it sends one symbol per request.

Not yet measured, and measured in G0:
- the largest symbol list one request takes;
- whether the 10,000-bar `limit` counts across all symbols in the request;
- whether a page boundary can split one symbol's bars;
- the latency of a full 10,000-bar page.

Ticker drift after L, from the Massive day files for the 12 sessions 2026-11-10 to 2026-11-25 against the 1d capture set (read-only):

| Measure | Count |
|---|---|
| Capture names whose security id differs from the ticker they trade under (`AAAP~230LKZ04` trades as `AAAP`) | 1,443 of 11,439 |
| Capture tickers absent from every post-L day file | 21 |
| Capture tickers that stopped before 2026-11-25 (delisting, merger or rename) | 214 |
| New tickers with no live span after L | 132 |
| Of those, tickers an ended span once held (reuse) | 16 |
| One-to-one rename candidates (a capture ticker stops; a new ticker opens the next session within 2 percent of its last close) | 9 (BKH to HZN, NXXT to CRMN, SROI to DIVA, EBMT to OBMT, ASTN to TXR, FPRO to BWLB, WLYB to SONN, JACS to QSPC, HVT.A to ANTZ) |

That is about 20 renames a month and a steady flow of reused tickers. Within one vendor's register, the schema already rules out the two-securities case: `ticker_event` has exclusion constraints making one security per (vendor, ticker, date) and one ticker per (vendor, symbol, date).

## 3. Forward identity: the ticker as of the ask date

Massive's register is the authority through L, and through the overlap until the plan lapses. After that, the only identity source we can query is the vendor we capture from. The design pins every capture symbol to Alpaca's asset id and follows that id.

1. **Register.** Each night, before any bar ask, fetch the Alpaca asset list (`/v2/assets`, one request). Store it in `reference_raw` under (alpaca, assets, as_of), as capture law 528 requires: every vendor answer is stored.
2. **Pin.** Pin a capture symbol to the Alpaca asset whose symbol equals the symbol's Massive ticker on a session where the Massive span is live (L itself, for every name today). Record the pin as a `ticker_event` span with vendor `alpaca`, ticker = Alpaca's symbol, and the Alpaca asset id in `evidence`. The table's exclusion constraints then hold for Alpaca as they do for Massive.
3. **Resolve.** Each night, resolve each capture symbol through its pinned asset id to that night's Alpaca symbol, and ask with it. Store bars and ledger rows under our symbol.
4. **Rename.** If the pinned asset's symbol changed, close the old Alpaca span, open a new one from the register's date, and ask with the new ticker. A security keeps its id across a rename; G1 confirms this on the nine rename candidates above.
5. **Refusals.** These are hard refusals. The name is not asked, and its ledger row records `unresolved` with the reason, so the guard refuses the month until a ruling. A refused name is never asked with a fallback ticker.
   - The pinned asset id is missing from the register.
   - The ticker the night resolves to is held by an asset other than the pinned one: a reassignment.
   - Two capture symbols are pinned to one asset id.
   - A capture symbol has no pin, and the Alpaca asset holding its Massive ticker was created after the span's end. That is a reused ticker, not our security.
6. **Handover date.** The Massive final pass (retired checklist, summarized in `docs/plans/archive/2026-12-12-retired-reference-docs.md`; 2026-12-01 or 12-02) re-captures the reference data, ticker events included, and the 2026-11-30 ticker list, as raw evidence dated the pass day. Massive's register is therefore the authority through that day. `alpaca_identity` takes over from the pass day, and its pins are made against the Massive ticker live on that day. That raw evidence reaches `ticker_event` only through the pit-anchor install, so the pins wait for the install, or read the pass-day snapshot directly. A pin never reads a span older than the pass when a newer Massive answer exists.
7. **Overlap check.** Until the Massive plan lapses, also check the Alpaca register against Massive's day files for the overlap sessions. A pin whose Alpaca symbol disagrees with the Massive ticker on a shared session is a refusal, not a choice between the two.

The resolver is pure: (pins, register, capture set, date) in, then {symbol: ticker} plus the refusals out. It sits in the leaf's vendor ring for the register parse and in a pure module for the decision. Its single writer is a new oneshot stage that runs before the nightly, `alpaca_identity` (naming per `docs/foundation/naming-system.md`). The writer of `ticker_event` for vendor `alpaca` is that stage alone.

## 4. Ledger for a batched ask

The per-symbol ledger keeps its meaning. `ohlcv_request` holds one row per symbol per ask, and `ohlcv_ask_current` (complete, has_partial, ask_start, ask_end per symbol) is unchanged. The guard, the resume rule and canonical lineage therefore read what they read today.

1. **New table `ohlcv_batch_page`.** One row per vendor request: batch_id, page_index, symbols asked (a sorted array and its sha256), timeframe, window, route, http status, served_at, the content digest of the page body, and the bars it carried. This is the request-level record, the evidence that one request answered many names.
2. **Per-symbol rows at the batch's end.** When a batch's terminal page arrives, write one `ohlcv_request` row per symbol asked, in the same transaction as that symbol's bars:
   - a new ask_id per symbol, so `UNIQUE (ask_id, page_index)` still holds;
   - page_index 0 and terminal true;
   - n_bars for that symbol;
   - outcome `bars`, or `no_data` for a symbol the batch returned nothing for;
   - that symbol's partial bars from the complete-bar gate;
   - a new nullable column `batch_id`.

   Raw rows carry that symbol's request_id, so lineage stays per symbol.
3. **A batch that fails before its terminal page** writes one row per symbol with outcome `failed`, terminal false. Every symbol is then incomplete in `ohlcv_ask_current`, the night fails as `unfinished`, and `--skip-complete` re-asks exactly those symbols.
4. **Buffering.** Bars are buffered per symbol in memory until the batch ends. A batch is sized to a few pages: the symbols per request are APR keys, `infra.alpaca.batch_symbols_1d` and `infra.alpaca.batch_symbols_5m`, seeded from G0's measurements. At the measured 330 bars per 5m name, a 30-name batch is about one page, so buffering is trivial.

The migration adds `ohlcv_batch_page` and `ohlcv_request.batch_id`, and it seeds the two APR keys through `config_schema`, `config_history` and `config_state` in one transaction (the migration 632 guard). No existing row moves.

## 5. Leaf protocol

`HistoryRequest` gains `vendor_symbol`: the ticker the vendor is asked with, defaulting to `symbol`. `HistoryProvider` gains a batched fetch that takes a list of requests sharing a window and returns a `HistoryPage` per symbol. Its default implementation loops over `fetch_ohlcv`, so any leaf without batching is still correct. The Alpaca leaf overrides it with one request per symbol chunk, maps answers back through `vendor_symbol`, and treats an answer keyed by a ticker it did not ask for as a loud error. Vendor mechanics stay in the leaf (CI: `tests/unit/test_provider_leaf_boundary.py`).

## 6. Gates

- **G0** (needs the lead's window): two batched asks stored to raw, 1d for 1,000 capture names and 5m for 100. They measure the symbol cap, how the page limit counts and splits, and page latency, then seed the APR batch sizes.
- **G1**: a 50-name stratified apply (ETF, CS, ADRC; inactive names; names whose symbol differs from their ticker). It measures:
  - Alpaca's answer rate;
  - Alpaca's spelling of class shares, units, warrants and preferreds against Massive tickers (`BRK.B`, `AAC.U`, `BIPFpA`);
  - whether a rename keeps its asset id, on the nine candidates in section 2.
- **G2**: the catch-up from 2026-11-16, with Massive raw for 2026-11-16 to 2026-11-18 as the second witness, and the Massive final pass (2026-12-01/02) witnessing the later sessions.
- **G3**: `scripts/ops/bars/ops_selection_gate.py --compare` and D7.
- **G4**: the 2026-11-30 membership build, which the capture guard enforces.

## 7. Failure modes designed against

| Failure | Where it is stopped |
|---|---|
| A reassigned ticker returns another security's bars | Pinned asset id; a reassignment is a hard refusal (section 3.5) |
| A rename returns `no_data`, and the guard reads it as "did not trade" | The pin follows the asset id to the new ticker; a missing id refuses |
| A batched page splits a symbol, and a half-answered symbol reads as complete | Per-symbol rows are written only at the batch's terminal page (section 4.2) |
| A failed batch reads as `no_data` for many names | A failed batch writes `failed`, terminal false, per symbol (section 4.3) |
| An answer keyed by a ticker that was not asked is stored | The leaf raises (section 5) |
| An unanswered name passes the guard | The guard needs a complete per-symbol ask, and `unresolved` is not one |
| The asset register itself is lost | Stored in `reference_raw` each night (law 528) |

## 8. Not decided here

- Whether a pinned name that Alpaca drops from its register should become an end of span in our own records. A delisting with no Massive witness after the lapse is a question for the forward runner (todo 536's design), not for capture.
- Whether 5m capture should also batch the catch-up re-ask. It should if G0's page latency holds; the same code path serves both.
