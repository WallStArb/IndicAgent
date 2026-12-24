---
objective: O2
status: pending
priority: P1
filed: 2026-12-24
source: owner 2026-12-24, relayed by the chief of staff ("we need 10q"), SEC approval typed via the chief about 14:40
claimable: false
---

# 10-Q text from the SEC

Massive serves no 10-Q text; its filing index lists the filings with SEC links. Design and source order:
[843](843-whole-market-capture-and-one-freshness-monitor.md), "10-Q and the SEC". Owner, on SEC pulls: "yes xan we
understand how much data and format tobaave it and whst is expected soace need - iscit all xml?"

Owner gave the contact email 2026-12-24 (relayed by the chief); it is `SEC_CONTACT_EMAIL` in `.env`, sent only in the request
header and never committed, since the repo is public. Never use an address
found in the repo or git config.

- [ ] Report format and space before any bulk pull: size one quarter of 10-Q documents (843 estimates 60 to 150 GB compressed, unmeasured), and say which files are XML, HTML or JSON.
- [ ] Capture raw files as served, gzipped under `data/sec/`, with the same manifest as the Massive captures.
- [ ] Company facts and submissions bulk files first, then documents from the Massive filing index links.
- [ ] No database load without a consumer.
- [ ] Candidate for the statements gap (owner's own research, relayed by the chief 2026-12-24, unverified): the SEC's free quarterly "Financial Statement Data Sets" zips, delisted filers included. For statements, not to fill the dividend gap (846).
