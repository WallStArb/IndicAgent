---
objective: O2
status: deferred
gate: "price and time strategies make alpha (owner 2026-12-25)"
priority: P2
filed: 2026-12-24
source: owner 2026-12-24, relayed by the chief of staff ("we need 10q"), SEC approval typed via the chief about 14:40
claimable: false
---

# 10-Q text from the SEC

Massive serves no 10-Q text; its filing index lists the filings with SEC links. Design and source order:
[843](../pending/843-whole-market-capture-and-one-freshness-monitor.md), "10-Q and the SEC". Owner, on SEC pulls: "yes xan we
understand how much data and format tobaave it and whst is expected soace need - iscit all xml?"

Owner gave the contact email 2026-12-24 (relayed by the chief); it is `SEC_CONTACT_EMAIL` in `.env`, sent only in the request
header and never committed, since the repo is public. Never use an address
found in the repo or git config.

- [x] Report format and space before any bulk pull: size one quarter of 10-Q documents (843 estimates 60 to 150 GB compressed, unmeasured), and say which files are XML, HTML or JSON.
- [ ] Capture raw files as served, gzipped under `data/sec/`, with the same manifest as the Massive captures.
- [ ] Company facts and submissions bulk files first, then documents from the Massive filing index links.
- [ ] No database load without a consumer.
- [ ] Candidate for the statements gap (owner's own research, relayed by the chief 2026-12-24, unverified): the SEC's free quarterly "Financial Statement Data Sets" zips, delisted filers included. For statements, not to fill the dividend gap (846).

## Sizing, 2026-12-25

Method: counts from EDGAR `form.idx`; random samples of full submission files, 298 of 2024 Q2 and 150 of 2010 Q2,
gzip level 6. Sample and script: `logs/lead/845-10q-sizes-20261225.json`, `logs/lead/845-size10q.py`. The "from the
Massive index" route was not used: that index is not captured yet (843, family `sec_index`).

2024 Q2, 5,704 10-Q filings (4,460 from CIKs that Massive types as common stock or ADR):

| What is stored | Raw | Gzipped | Format |
|---|---|---|---|
| Primary 10-Q document only | 9.5 GB | 0.6 GB | HTML with inline XBRL |
| Full submission file | 51 GB | 7.0 GB (95% interval 5.6 to 8.9) | SGML wrapper around the parts below |
| of which HTML | 24 GB | 1.9 GB | the document, exhibits, XBRL viewer pages |
| of which XML | 17 GB | 1.1 GB | XBRL schema, linkbases, instance |
| of which JSON | 4.5 GB | 0.4 GB | filing metadata |
| of which images, zip, xlsx | 5.6 GB | 3.9 GB | copies and pictures, already compressed |

It is not all XML: the text is HTML, the numbers are XBRL tagged inside it and repeated as XML files. 2010 Q2: full
7.3 GB raw, 0.8 GB gzipped; primary 0.4 GB gzipped; 142 of 150 primary documents HTML, 8 plain text.

10-Q filings per calendar year: 18,000 to 29,000 from 2002 to 2024. Company facts and submissions bulk files: 1.4 and
1.6 GB zipped. Whole history since 2002, extrapolated from the two sampled quarters and so rough: primary documents
about 40 GB gzipped, full submissions 200 to 300 GB. 843's 60 to 150 GB sits between the two.

Recommendation: primary documents plus the two bulk files (under 50 GB). The bulk files carry the reported numbers, so
the full submission adds mostly duplicate renderings and binary copies. Exhibits can be fetched later by link.

## Owner 2026-12-25: capture for all securities

Owner 2026-12-25 about 10:59 EST, relayed by the chief, exact (as typed): "we shpuld be getting prices for all securuties which are not just our active compute - we will want all sec data and all financials etc as well so we can use thatvdata across securities down the riad"

## Owner 2026-12-25: price and time first
Typed in the edge lane's window, relayed by that session: "we should concentrate strategies and data that is primarily time/price related (quantitative) initially and as we look to expand into fundamental or regulatory filings we want solid strategies already generating alpha". Lead: priority P2. Raw capture due by 01-09 is unaffected (843).
