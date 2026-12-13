---
objective: O1
status: deferred
gate: "a spec names a 187-08 ridge or kappa book"
priority: P3
filed: 2026-12-06
source: independent review of todo 442 plan task 4 (indicagent-53); lead 1f ruling 2026-12-06
---

# Recertify the 187-08 fitted-book certificate before any ridge or kappa book is judged

## What

`research/certificates/e17_fitted_books.json` (commit 34af081ca) is stale against the working tree on main: 15 fingerprint entries differ (the combiner moved), so `fitted_book_refusal` refuses any 187-08 ridge or kappa book with "the certified code has changed". It predates todo 442 task 4, which does not touch it. Also name the fingerprint gap the same review found in the 187-08 list: `hac.hac_total_test` is not hashed.

## Scope

- [ ] Rerun the 187-08 battery on a committed tree and write the certificate with `certify_fitted_books.py` (kind `ridge`).
- [ ] Add `hac.hac_total_test` to the 187-08 list only with the recertification (the list and the certificate move together).
- [ ] Plan 2 of todo 442 builds the ridge_multi config dict in the shape of `ridge_multi_config` (lists, not tuples; book horizon, embargo, member count, member memory and refit anchor compared too), since the admission check compares only the configuration it is given.

## Gates

- Not on the pin path unless a book test needs a 187-08 book; the 208 core-hour run of todo 442 is a separate certificate.

## Done when

A 187-08 ridge or kappa book is admitted by a certificate that matches the tree, or the 187-08 books are retired.

## Merged from todo 639 (triage 2026-12-13)

- [ ] (639) The new certificate notes whether its cell counts match the voided one (book memory is unchanged for every existing spec).
