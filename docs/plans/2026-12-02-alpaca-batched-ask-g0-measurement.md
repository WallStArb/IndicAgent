# G0: measuring Alpaca's batched bars ask (todo 650, P2-2)

**2026-12-23:** dead: the G0 probe is dropped with the Alpaca feed (owner).

**Status:** design only; no request sent and no tool built (lead indicagent-e2 ruling 2026-12-02). Alpaca requests are outward steps, so the owner rules once on this plan before the probe runs.
**Parent:** `docs/plans/archive/2026-11-29-batched-capture-and-forward-identity-design.md`, gate G0. The batch sizes in that design (`infra.alpaca.batch_symbols_1d`, `infra.alpaca.batch_symbols_5m`) are G0's output; nothing in P2-2 is built before it.

## What G0 answers

| # | Question | Why the design needs it |
|---|---|---|
| Q1 | The largest symbol list one `/v2/stocks/bars` request takes (an HTTP refusal, a URL length limit, or an answer that silently drops names) | Sets the requests per night: 11,439 names at 1d, 6,146 at 5m |
| Q2 | Whether the 10,000-bar `limit` counts across all symbols in a request or per symbol | Sets how many names fit one page; at 330 5m bars per name, 30 names is about one page |
| Q3 | Whether a page boundary can split one symbol's bars (page 1 ends mid-symbol, page 2 resumes it) | Decides the buffering rule: per-symbol ledger rows are written only at the batch's terminal page (design section 4.2) |
| Q4 | Latency of a full 10,000-bar page, and of a short one | Sets the nightly's wall time against the 60 minute deadline `infra.alpaca.nightly_deadline_minutes` |
| Q5 | Whether a symbol with no bars in the window is absent from the keyed answer or present with an empty list | The ledger must record `no_data` per symbol, not infer it |
| Q6 | Whether the batched answer for a symbol equals its single-symbol answer, bar for bar | A batched ask must change nothing a reader sees |

Q6 is the control: for 5 names per timeframe the probe also asks each symbol alone and compares the two answers by content digest.

## The probe

One read-only script, `ops_alpaca_batch_probe` (built 2026-12-02, never run, removed 2026-12-25 with the Alpaca feed; `--plan` sent nothing, `--run` needs `--approved-by`). It reads two candidate files that the lead cuts from the P2-1 `capture_universe` module (on `wip/650-capture-universe`, not yet on main) in one light read-only SELECT (the script itself opens no database connection), sends GETs only, and writes its measurements and the answers to files; it never opens a write connection and imports no module a timer runs.

Names (fixed before any request, never chosen on returns or on a previous answer): 1,000 names at 1d and 100 at 5m, taken from the capture universe in `sha256(symbol + "g0-2026-12")` order, restricted to names with a live Massive span at L so a ticker is not in doubt. The 1d set carries at least 100 inactive names and at least 20 names whose ticker differs from the security id; the lead flags an active name with no live span (asked by its security id, for example `AAAP~230LKZ04`) as `ticker_differs` so the stratum holds some, because one invalid symbol could make the vendor refuse a whole batch (Q1, Q5 read it from the answer). The candidate file also carries the asset class, and a non-equity name is never in the set. The 5m set is drawn from the tier.

Requests, in this order. Each step runs only if the previous one finished inside its stop rules.

1. Cap ladder, 1d, one session window: symbol counts 10, 50, 100, 200, 400, 800, 1,000 (7 requests, one page each). Record status, bytes, latency, number of symbols answered and any name missing from the answer. A refusal ends the ladder; the cap is the last count that answered fully (Q1, Q5).
2. Limit counting, 5m, 100 names, a 5-session window (about 39,000 bars): page through to the terminal page. Per page record the bar count, the symbols present and whether a symbol appears on two pages (Q2, Q3, Q4). Expected 4 to 5 requests.
3. Limit counting, 1d, the cap's worth of names, a window long enough to exceed 10,000 bars (about 30 sessions at the cap): page through (Q2, Q3). Expected 3 to 6 requests.
4. Control asks, 5 names per timeframe, one symbol each, same windows as steps 2 and 3 (10 asks, a few pages each; Q6).
5. A short-page latency sample: 20 repeats of a 10-name 1d ask (Q4).

Each step fixes its window once and reuses it for its controls (a 1d window ends at the last UTC midnight, so today's partial daily bar is never asked; a 5m window ends 20 minutes before the first ask). A failed or refused page leaves its ask marked incomplete and no Q2, Q3 or Q6 reading is made from it; a transient failure on the ladder is asked once more before it counts. Total expected 60 to 80 requests; the hard cap is 120.

## Stop rules (each one ends the probe and records why)

- Any HTTP 401 or 403: stop at once (the credential or plan changed); do not retry.
- Any HTTP 429: record `Retry-After` and stop; the probe never retries a rate limit, never sleeps through one and never ramps. The pace is the existing leaf pace at 60 requests a minute, a third of `infra.alpaca.rate_limit_max_requests` (190).
- Two consecutive 5xx or timeouts: stop.
- Total requests reach 120, or wall time reaches 15 minutes: stop.
- Any answer keyed by a symbol that was not asked: stop and record it (design section 5 treats this as a loud error).
- Any answer whose bars decode with a non-finite price or a non-UTC stamp: record it and continue; it is a finding, not a stop.

## Run window

Outside the nightly (04:40Z) and the 01:00 to 05:00Z span the guarded launchers keep clear, while no run holds the heavy slot (the probe is light, but it shares the vendor rate limit with nothing else, so it also avoids any window in which the nightly or a catch-up asks Alpaca), with the owner's ruling in hand. The sip feed is asked with its end held back by `infra.alpaca.sip_recent_lag_minutes` (20), the same rule the nightly follows, so no recent-SIP 403 is expected.

## Footprint

- Outward: GETs to `data.alpaca.markets/v2/stocks/bars` only, with the key the nightly already uses. No POST, no account, order or asset endpoint, nothing that costs money (free plan, commission 0).
- Raw tables: none written. Capture law 528 stores every vendor answer in `ohlcv_raw` with its `ohlcv_request` rows; a batched answer written before P2-2's ledger exists would have raw rows with no per-symbol request row, which breaks lineage. The probe therefore stores each answer body as a gzip file under `data/capture_probe/g0-<run id>/` with its sha256 in the record, which is as permanent as raw and carries no lineage claim. If the owner wants the answers in `ohlcv_raw`, that is a separate step after P2-2's `ohlcv_batch_page` migration exists.
- Disk: about 130,000 bars for steps 2 and 3, plus controls and samples, under 10 MB compressed.
- Database: one read-only SELECT for the name lists; nothing else.

## Outputs and how they become settings

The record `data/capture_probe/g0-<run id>/record.json` (per request: step, symbols asked, status, bytes, latency, bars, symbols answered, page index, next page token present) and a short summary pasted into todo 650. Derived values, each rounded down with margin and stated with its rule:

- `infra.alpaca.batch_symbols_1d` = min(measured cap x 0.8, names that fit one page at the measured bars per name x 0.8).
- `infra.alpaca.batch_symbols_5m` = names that fit one page at 330 bars per name x 0.8 (about 24), unless Q2 shows the limit is per symbol, in which case the cap rule applies.
- The nightly's request estimate (11,439 / batch 1d plus 6,146 / batch 5m, plus pages) against `infra.alpaca.nightly_max_requests` (4,000) and the 60 minute deadline.
- Q3 yes: the design's buffering rule stays as written. Q3 no: a batch can write per page, and section 4.2 relaxes.
- Q6 mismatch: P2-2 stops; the difference is the next finding.

## Pass and fail

G0 passes when Q1 to Q6 each have a recorded answer, Q6 shows identical content on all 10 control names, and no stop rule fired before step 3. A stop rule firing is not a failure of the design; it is the measurement. G1 (the 50-name stratified apply) follows only after the derived settings are on main as APR seeds.

## What this plan does not do

It writes nothing to the database, changes no code a timer runs, and does not touch the nightly, the leaf or any migration. Building the probe script, running it and every later P2-2 step wait for the owner's ruling and for the run hold to release.
