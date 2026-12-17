---
objective: O1
status: completed
completed: 2026-12-17
priority: P1
filed: 2026-12-14
source: lead ruling 2026-12-14 on todo 781's re-derive step
---

# Canonical 5m still steps at the splits todo 781 records

## What

Todo 781 records splits that canonical 1d carries unadjusted and re-derives 1d. Canonical 5m is rescaled by
selection (`services/bar_selection.py`), not by the daily stage, so it keeps the old scale.

Measured read-only 2026-12-14 on the 180 rows (179 from `ops_split_record_gap.py`, 1 QTTB): 53 names, 61 rows
have 5m bars both sides of the split, and on all 61 the 5m step sits nearer the factor than no change.

Names: ALT~00FXML90, AMC~00TDCVT6, ARO, ARQQ, ARVL, BGZ, BTC~1NX635X7, CALM, CL~00BFQYY3, CONY, CTIC, CWEB,
DFDV, DQ, DRYS, DUST, DXPE, ELVN, ERY, ETFC, ETH, FFAI, FNSR, FTO, GROW, IRON, LENZ, MSTY, NVOX, ODFL, ORKA,
PIR, QBTX, RKLX, SHOO, SMCX, SMN~00QXJD09, SMST, SMX, SNDL, SPIP, SPTI, SYNA, TNDM~019V9M65, TSL, TWC, UCB, UL,
UXIN, WIMI, WKHS, XELA, YINN.

## Gate

A precondition of the intraday pin (5m, 15m, 1h). Not a precondition of the 1d re-record.

## Do

1. Find the existing command that re-selects 5m for named symbols after a new split row
   (`scripts/ops/bars/ops_canonical_rebuild.py` is the candidate; no new tool path without need).
2. Re-select 5m for the names, re-derive 15m and 1h (`services/bar_derivation.py --stage grid --symbols ...`).
3. Repeat the measurement: no 5m step nearer the factor than no change.
4. Extend the 781 pin check to 5m, or say why 1d coverage implies it.

## State 2026-12-14 (dry run; no writes)

- No existing command writes this: `ops_canonical_rebuild.py` refuses a non-empty table. The write
  is `select_and_write` per name over the stored 5m span (`logs/lead/786-reselect-1215.py`).
- Sized read-only with the 5m side of the volume floor: 84 names, plan and commands in
  `logs/lead/786-plan-1215.md`. Writes wait for the lead's go.
- Step 4 is `ops_split_record_gap.py --check --timeframe 5m`.

## Closed 2026-12-17 (written 2026-12-16 21:45-22:26Z, senior dev 0f15f1)

- 5m re-select: 84 names, 4,857,929 rows changed, equal to the dry run; the verify dry run reports every class 0.
- 15m and 1h grid: 84 derived, 114,973 rows new, 2,266,668 changed, 0 removed. A second dry run at 00:16Z on
  2026-12-17 reports 0 new, 0 changed, 0 removed over 7,396,888 rows.
- `ops_split_record_gap.py --check --timeframe 5m`: exit 0, 0 visible unrecorded splits in member sessions.
- Compression after the write: 92 of 96 chunks are compressed with uncompressed rows from the DML (status 9, 1.9 GB
  in the chunk relations). Compression policy job 1078 runs next at 07:33Z on 2026-12-17; no manual recompress.
- Logs: `logs/lead/786-*-121[567].*`.
