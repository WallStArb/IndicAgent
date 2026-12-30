---
objective: O2
status: pending
priority: P2
filed: 2026-12-30
source: lead ruling 2026-12-30, after the vendor changed issuer CIKs between four reference captures
owner: lead
claimable: false
---

# A cleared identity row cannot follow a vendor that alternates issuer CIKs

## What

`config/bars/identity_cleared.csv` holds one row a name, for one exact set of listing identifiers. Where the vendor
alternates the issuer CIK between `tickers_active` captures, a released name is held again on the next change, and its
canonical bars come and go. Twelve preferred classes stay held for this reason; this replaces the 2026-12-27 ruling to
release them.

## Captures

"Ours" is the CIK `security_identifier` holds for the name.

| names | ours | 12-26 | 12-27 | 12-28 | 12-30 |
|---|---|---|---|---|---|
| PCGpA, B, C, D, E, G, H, I, X | 0001004980 | 0000075488 | 0001004980 | 0000075488 | 0000075488 |
| CMSpB~201533, CMSpC~201533 | 0000201533 | 0000811156 | 0000201533 | 0000811156 | 0000201533 |
| EPpC | 0000887396 | 0001506307 | 0000887396 | 0001506307 | 0000887396 |

PCGpX's listing names PG&E Corporation, not Pacific Gas and Electric Company, and needs its own look.

## Scope

A cleared row may hold a reviewed set of issuer IDs for one name. An ID outside the set still holds the name; a change
inside the set changes nothing. After the 442 read, with the identity repair group (851, 848, 810, 857).

## Done when

The twelve stay released across a capture that changes their CIK.
