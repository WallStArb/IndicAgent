# Russell 3000 sourcing schema and delisted-constituent feasibility (stub)

Status: stub 2026-12-18. Phase 174, Plan 04, written 2026-09-15. The sourcing schema was confirmed against the real download; the delisted-data verdict is UNRESOLVED, not NOT OBTAINABLE. The full prior text is in git history: `git log --follow -- docs/research/russell3000-sourcing-and-delisted-feasibility.md`; last full commit `438872b97`. The live topic is survivorship bias in `.planning/todos/completed/376-survivorship-bias-active-only-universe-no-owner.md` (todo 376); this doc answered its action item 1.

## Russell 3000 population sourcing

- Source: the iShares IWV holdings export. The real file is `https://www.ishares.com/us/products/239714/ishares-russell-3000-etf/latest-holdings.csv` (`DEFAULT_URL` in `scripts/infrastructure/universe_expansion_fetch_iwv_holdings.py`). The guessed `.ajax?fileType=csv` endpoint returns HTTP 200 with a CSV content type but an HTML shell, because of a bot-mitigation layer.
- Content-Type does not tell them apart (the shell claims `text/csv`, the real file `text/plain`). The check that works is a body sniff for a leading `<html` in the first 512 bytes (`_validate_response()`).
- Schema observed 2026-09-15: 9 leading lines (8 metadata lines and a blank) before the header row; columns `Ticker, Name, Sector, Asset Class, Market Value, Weight (%), Notional Value, Quantity, Price, Location, Exchange, Currency, FX Rate, Market Currency, Accrual Date`. 2,580 data rows: 5 non-equity filler rows (futures overlay, money market, cash) dropped and counted, 11 rejected by the ticker regex or a non-positive market value, 2,564 accepted.
- Market cap: `Market Value` is used directly. For a cap-weighted fund it is proportional to each constituent's market cap by one constant (fund AUM over index cap), so decile ranks are identical. It is the wrong number for any use that needs absolute company market cap.

## Delisted-constituent feasibility

- Test names: SIVB (bank failure, 2023-03), TWTR (acquired, 2022-10), ATVI (acquired, 2023-10).
- The live IBKR test was not attempted (the gateway was down and Plan 10 owned the restart). An unqualifiable delisted contract most likely fails qualification outright, but whether IBKR still serves bars for it was never answered.
- Yahoo's free chart API returned the same 404 "symbol may be delisted" for all three, so free sources drop delisted history by design. stooq sat behind a proof-of-work JavaScript challenge and could not be evaluated.
- Survivorship-free equity history is a paid-vendor category (CRSP, Norgate Data, premium Polygon.io and EODHD tiers); none was trialled.

Verdict UNRESOLVED. Next steps as written: (1) when a gateway is available, run contract qualification and a bounded bar fetch for SIVB, TWTR and ATVI and record the literal response; (2) if that fails, evaluate one paid vendor's delisted coverage on a trial tier (Norgate Data or Polygon.io) before concluding NOT OBTAINABLE. Step 1 assumes IBKR, which `.claude/rules/market-data.md` records as removed, so check the current provider matrix first.

Per D-03 the verdict did not change Phase 174's pilot scope, which stayed active-only. An OBTAINABLE result would be an input to a later decision on adding a delisted sample and re-running a closed construction (todo 376 action item 2).

## Cross-references

- `scripts/infrastructure/universe_expansion_fetch_iwv_holdings.py`: `fetch_holdings()` and `parse_holdings()`.
- `.planning/milestones/v3.4-phases/174-universe-expansion-single-name-breadth-scaling-targeted-etf-/174-RESEARCH.md`: Open Question 1 and Pitfall 4.
