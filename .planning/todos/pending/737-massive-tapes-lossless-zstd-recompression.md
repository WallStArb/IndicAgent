---
objective: O1
status: pending
priority: P3
filed: 2026-12-05
source: ubuntu1 lean audit (indicagent-48, 2026-12-05); lead indicagent-e2 ruling 2026-12-05 (file with the verify-then-replace design; no I/O before the loads end)
claimable: false
---

# Lossless zstd recompression of the Massive tapes

## What

`data/massive/tapes` is 452 GB (`quotes_v1` 350 GB, `trades_v1` 102 GB) on a 1.9 TB disk at 45%. Not urgent. The owner's standing line is lossless zstd recompression, never deletion. Tick data usually shrinks 2 to 3x, so 150 to 250 GB is the lever if the disk ever needs it.

## Scope

1. Measure first: zstd -19 --long=27 on three files per tape kind (size, ratio, seconds). Stop here if the ratio is under 1.5x.
2. Per file: compress to a sibling temp file, decompress it back through a pipe, compare the sha256 byte for byte with the original's recorded sha256, and only then swap it in place and update the manifest (`data/massive/tapes/manifest.jsonl`) in the same step. A mismatch leaves the original untouched and logs loudly.
3. Readers: every reader of the tapes decompresses transparently or is updated first (grep `tapes`, `quotes_v1`, `trades_v1`); the ubuntu2 mirror and the `--verify` and `--mirror-verify` tools judge the new files and sizes. Land the readers before the first swap.
4. A launcher under the heavy slot with `setsid`, resumable per file, one file at a time.

## Gates and sequencing

After the loads and after the Massive final passes (the 12-08 and 12-09 verifies and the mirror check); never while a tier load or a chain holds the slot. The mirror copy on ubuntu2 is recompressed only after the ubuntu1 result verifies. Heavy I/O, so lead-assigned. Needs a design review before the first swap.
