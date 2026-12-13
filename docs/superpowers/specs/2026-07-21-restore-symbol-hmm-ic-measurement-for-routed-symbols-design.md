# Restore per-symbol HMM IC measurement for routed symbols

**Status:** closed. `ic_engine` is deleted.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/superpowers/specs/2026-07-21-restore-symbol-hmm-ic-measurement-for-routed-symbols-design.md`

## Finding worth keeping

Routing a symbol to a cross-sectional regime group replaced its per-symbol HMM measurement instead of adding to it, so the two labels could never be compared. A new conditioning label is added beside the existing one, never in place of it.
