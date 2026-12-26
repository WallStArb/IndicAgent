# Documentation System

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-26

---

## Purpose

This document is the complete design specification for how documentation is structured, written, and maintained. It covers where each kind of document lives and when it is trusted.

The documentation system is not a style guide. It is a specification of what kinds of documents exist, where each kind lives, what a document must prove before it is trusted, and what happens when it decays.

What to keep, stub or delete at the end of a phase is `.claude/rules/doc-disposition.md`.

---

## 1. Philosophy

### The Core Principle

**A wrong document is worse than no document.**

At Renaissance, dirty data does not lower model quality — it actively destroys it. A corrupted data series introduces false signal that dominates real signal. The same applies to documentation: a doc marked `current` with one wrong claim misleads every engineer who reads it. They act on the false signal. The cost is not zero — it is negative.

The documentation system exists to maximize the ratio of verified claims to total claims in the `current` corpus. Every structural decision follows from this.

### The Invariant

> **A document earns `Status: current` if and only if every factual claim in it can be traced to a specific source — a file path, a line number, a table schema, a systemd unit listing — and that source was verified at the time of writing.**

Unverified claims are noise. `Status: current` is a precision claim, not an age claim. A three-year-old doc with all claims verified is `current`. A doc written yesterday with claims from memory is `draft`.

### The Decay Model

Documentation decays at rates determined by what it describes. Different document types have different half-lives. This determines how aggressively a document must be re-verified before retaining `current` status.

| Document type | Decay rate | Re-verification trigger |
|--------------|-----------|------------------------|
| `foundation/` — principles, naming, standards | Slow — changes only on deliberate redesign | Version bump or architectural phase |
| `operations/` — deployment, monitoring runbooks | Fast — changes on infrastructure changes | Infrastructure or systemd changes |
| `reference/` — cheatsheets, gotchas | Medium — commands and patterns drift | Periodic, or when gotcha resolved |

When a doc's described system changes, the doc's status drops to `draft` automatically until re-verified. This is a process rule, not optional.

### Bad Data Is Quarantined, Not Tolerated

At Renaissance, bad data is removed from the training set. A doc that fails verification is immediately downgraded to `draft` and flagged. It is not left as `current` with an inline caveat. Inline accuracy warnings are noise annotations on noise — they do not fix the problem.

The workspace folders (`ideas/`, `plans/`, `research/`) are not trusted without checking. `foundation/` docs carry no such escape hatch.

### Shadow Mode for Documentation

A doc earns trust the same way any system component earns production status: it starts in shadow mode (`draft`), accumulates evidence (verification against code), and graduates to `current` only when the verification criterion is met. Reverting from `current` to `draft` on staleness detection is not a failure — it is the system working correctly.

---

## 2. Where documents live

```
docs/
  foundation/     Canonical: principles, designs as built, registries, vocabulary
  operations/     Sysadmin runbooks: deployment, monitoring, disaster recovery
  development/    Developer how: setup, testing, alerting
  reference/      Quick lookup: cheatsheet, gotchas, API notes
  plans/          Operative designs, the methodology ledger, preregistrations
  ideas/          Living workspace, not authoritative
  research/       Verdict records and research notes, filename-stable
  analysis/       Outputs of past measurements
  superpowers/    Two legacy specs that source comments cite
```

`foundation/` is the trusted set: a `current` doc there is verified against the code. `ideas/`, `plans/` and `research/` are thinking space, where forward-looking content is permitted and nothing is trusted without checking. A doc in `research/` is edited in place, so check for a stale dated fork before citing one.

One claim lives in one place; other docs link to it. File names are kebab-case, links between docs are relative (`../foundation/glossary.md`), and backticked citations of repo files are repo-root paths, which `tests/unit/test_no_dangling_references.py` resolves. Plan docs are named `YYYY-MM-DD-<description>.md`. A `current` doc carries `**Last Updated:** YYYY-MM-DD` and cites its sources; a source citation may sit in an HTML comment (`<!-- src: production/migrations/099_signal_ledger_split.sql -->`).

---

## 3. Document lifecycle

```
draft  →  design  →  current  →  archived
```

| Status | Meaning | Verification state |
|--------|---------|-------------------|
| `draft` | Work in progress or staleness-quarantined | No verification required or failed |
| `design` | Design complete, implementation may not match | Describes intent; caveated at top |
| `current` | Verified against codebase at Last Updated | All claims cited, all sources read |
| `archived` | Superseded or described system no longer exists | Not read; referenced for history only |

**`current` is a precision claim.** An uncited claim in a `current` doc is a measurement without error bars — it looks precise but is not. Downgrade to `draft` until the claim is verified and cited.

**Graduating to `current`:** Read every factual claim. Find its source in code. Add the citation. Set `Last Updated` to today. Only then change the status.

**Downgrading on staleness:** When a PR changes a subsystem described by a `current` doc, the doc status drops to `draft` on the same PR. The doc author (or PR author) schedules re-verification. A `current` doc whose source has changed and which has not been re-verified is worse than no doc — it is corrupted data.

---

## 4. Enforcement

Documentation quality is only durable if violations are visible.

### Enforced checks (2026-12-26 state)

- **Glossary enforcement (blocking):** `tools/check_glossary.py` against
  `tools/glossary_baseline.json` runs as pre-commit guard 7 (`tools/pre-commit.hook`, opt-in
  install) and as the CI job "Glossary enforcement" (`.github/workflows/ci.yml`); new hits of
  retired terms fail the build.
- **Doc-consuming unit tests (blocking in CI):** `tests/unit/test_doc_schema_numbers.py`
  (the `feature_vectors` column counts typed into docs),
  `tests/unit/test_no_dangling_references.py` (a cited repo path or unit exists),
  `tests/unit/test_layer_map.py` (every table a migration creates is placed once in `layer-map.md`) and
  `tests/unit/test_todo_priorities_link_integrity.py` (every pending todo has a PRIORITIES row
  and every link resolves).
- **Advisory, not wired:** the two greps below are the intended advisory checks; they are not
  installed in any hook or CI job today.

```bash
# Docs claiming `current` status with no citations
grep -l "Status: current" docs/foundation/*.md | xargs grep -L "<!-- src:"
```

```bash
# Docs missing Last Updated
grep -rL "Last Updated" docs/foundation/
```

### Code Review Gate

Every PR that modifies a file in a path covered by a `foundation/` doc must either:
1. Update the doc, re-verify affected claims, and set `Last Updated`, or
2. Explicitly downgrade the doc to `draft` in the same PR

Leaving a `current` doc unmodified when its described code changes is a review rejection — same category as leaving a broken test.

---

## See Also

- **Design Principles:** `docs/foundation/design-principles.md` — Component and code principles
- **Naming System:** `docs/foundation/naming-system.md` — Vocabulary conventions
- **Glossary:** `docs/foundation/glossary.md` — Canonical terminology

