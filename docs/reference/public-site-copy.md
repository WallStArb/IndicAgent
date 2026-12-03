# Public site copy

**Version:** 1.0
**Status:** current
**Last Updated:** 2026-12-03

How the public landing page at `/` and its detail pages are written, where the copy lives and what guards it. Owner direction 2026-12-03.

## What the site is for

Visitors learn the process, the methodology and the reasoning for it, in the manner of deltainvestment.com: short declarative sentences, the failure each step guards against, no counts, no performance, no dated system state. The process in one line: small atomic features, put together on what the data shows, kept or dropped on the data of outcomes. The space of strategies built from them is potentially infinite, so every look is counted.

State belongs in `.planning/STATE.md` and the research ledger, not on the page: counts, ledger status, what was deleted or held go stale and are not material to a visitor. Fund and person names stay off the site; the README names the sources of the standard.

## Where it lives

- `dashboard/src/lib/copy/landing.ts`: every string. Components arrange copy and hold none.
- `dashboard/tests/copy-guard.test.ts`: the guard, run by `npm test`.
- Pages: `/` (hero with stacked points, principles, universe, method, atomic features, families, how we would be wrong, why the method changed), `/principles/1` to `/principles/22` (one per north-star truth, from `truths`), `/features` (how each group of atomic features is built, from `atomicCopy`).
- Atomic feature groups come from `concept_registry.group_name`, and how a feature is built from the `composition` vocabulary (base, interaction, external). Regime-origin and control groups are not shown as predictors. Calendar features are functions of the timestamp alone (glossary, calendar primitive).

## The guard

Banned in copy: em dashes and curly quotes, fund and person names, performance and returns language, investor language, retired glossary terms, and counted-result claims ("found an edge", "significant result", a number followed by "counted"). The agentic loop, forward runner, sealed shadow, shadow book and capital may not be described with a present-tense verb of operation unless the sentence is hedged ("designed to", "not yet", "being built"). The research machine itself may be described as generating, combining and selecting.

## Shipping a copy change

1. Edit in a detached worktree off `origin/main`; link `dashboard/node_modules` for tests, but a hardlinked copy (`cp -al`) for `next build`, which refuses a symlink.
2. `npx vitest run`, `npx tsc --noEmit`, `npm run lint`, `tools/check_glossary.py`; run `next build` when a route changes.
3. Push to `main`, fast-forward the shared checkout, then `sudo -n systemctl restart indicagent-dashboard` (its start runs the build). Confirm with a `curl` of the changed text on `localhost:3000`.
