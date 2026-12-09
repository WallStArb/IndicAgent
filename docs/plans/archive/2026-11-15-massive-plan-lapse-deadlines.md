# Massive plan lapse: dated checklist (archive stub)

Date: 2026-11-15 (condensed 2026-11-26). Outcome: the plan lapses (owner 2026-11-26); renew only if go-live needs it, since the plan's purpose (20-plus years of history for all stocks) is met. No HX370 copy.
Operative pointer: commands and remaining order are in `docs/operations/massive-final-capture.md`; the owner-side items are in `docs/operations/owner-action-sheet.md`.
Full text: `git log --follow -- docs/plans/2026-11-15-massive-plan-lapse-deadlines.md`; last commit holding it is 08d0382ae.

## Dates kept

- 2026-11-30: last NYSE month-end inside the plan. Its ticker list is raw evidence only (the stage 2 membership list stays 2026-11-09, ruling 2026-11-16).
- 2026-12-01 or 12-02: final pass (reference capture, file catch-up, verification) on the day the 2026-11-30 list is served.
- About 2026-12-10: the plan lapses; the final pass runs before it.

## On disk at 2026-11-15 (read-only check)

- Flat files: 5,833 day and 5,833 minute files, 2003-09-10 to 2026-11-13; inventory (11,666 keys) equals the manifest; 87.9 GB; ETag, Last-Modified and sha256 on every manifest record.
- Reference capture of 2026-11-10: 332,019 responses over 36,869 ticker keys (overview, events, short interest, short volume, statements, ratios, float) plus list endpoints and the exchange, condition, ticker-type and holiday tables; 56 minutes end to end.
- Point-in-time ticker lists: 6,132 files, NYSE month-ends 2003-09 to 2026-11-09 (captured 2026-11-13).
- Backups: reference tarball of 2026-11-10 (555 MB) and the ubuntu2 mirror; no off-site copy (owner 2026-11-15, todo 618 closed as accepted risk).
- Not captured: EDGAR index, 8-K, Form 4, news. Corporate actions are as of 2026-11-10 only; a later capture is a new dated directory, never an overwrite.

## What cannot be recaptured after the lapse

- Files posted after the last download (the bucket is expected to list but not serve; unverified for a lapsed paid plan).
- A vendor restatement of an existing key (superseded bytes are kept only while the plan is live).
- Dated as-of snapshots (short interest, short volume, float, overview, ratios, statements): one capture as of 2026-11-10.
- The 2026-11-30 and later month-end ticker lists.
- Massive corporate actions announced after 2026-11-10 (Alpaca and the dividend scrape remain, not witnesses of the same kind).

Not at risk: everything in the on-disk list (two copies, ETag-verifiable) and the stage 2 5m tier (it reads the archive already acquired).

## Disposition of the lapse items (todo 600, items 5, 7, 9, 10)

- Item 5: nightly consolidation onto Massive is moot; the Alpaca nightly stays. Post-2016 consolidation was decided by step 7 (Massive to the archive end, Alpaca after, no fallback). Trade count and average trade size need no vendor (`transactions` is in the day and minute files).
- Item 7, filings: the owner's 2026-11-26 order to capture every entitled dataset superseded the 2026-11-15 no-filings ruling. Massive statements key on filing date only, which leaks restatements; EDGAR direct (free, acceptance timestamps, does not lapse) is the clean source if ever needed.
- Item 9: restat, file catch-up, verification and the reference capture ran or are scheduled in the final-capture doc. The 2026-11-20 entitlement probe stands (`data/massive/reference/probe_20261120.jsonl`).
- Item 10: `scripts/ops/bars/ops_massive_nightly.py` and its unit and timer are on main; the timer was never installed. Under a lapse the leaf is deleted; under a renewal install per `docs/operations/operations-database.md` (scope ruled 2026-11-14: new days only, a vendor repost is reported and never reloaded).
