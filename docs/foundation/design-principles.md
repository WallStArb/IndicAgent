# Design principles

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-26

How code and components are shaped here. What we believe and why is `principles.md`; the binding DAG
invariants, the Done-Coding SOP and the pre-design questions are in root `CLAUDE.md`, which wins over
this file; the order of thinking (question, delete, simplify, accelerate, automate) is
`musk-5-step-process.md`.

## Components

### 1. Modules behind a defined interface

A new capability is a new module that conforms to an existing interface (a kernel, a family, a
writer), with no change to core infrastructure. If one change needs three components touched, the
boundary is in the wrong place.

### 2. Coupled by records, not by calls

Services meet at tables and topics, never by calling each other. The one exception is CLAUDE.md, DAG
invariant 5: read APIs, and requests to the service that owns a record. A stage can then fail, rerun
and resume without the next one knowing.

### 3. Compute, persistence and transport are separate

A compute component never persists its own output rows; a dedicated writer does. It may read the
database for its own inputs (CLAUDE.md, DAG invariants 2 and 3). Each table has the writers
`layer-map.md` names and no others.

### 4. Order comes from declared dependencies

Execution order is derived from declared inputs and outputs, and a cycle is an error at startup. A
hand-kept startup list breaks when the next component arrives.

### 5. Schema is the contract

Components exchange explicit schemas. "Pass a dict and hope the fields match" fails silently; a
changed schema must fail loudly at the boundary.

### 6. Complete emission

What a component writes is complete and usable as written. A gate belongs upstream of the write, not
in a later enrichment step.

### 7. Fail loudly

No swallowed exception, no default value that hides an error. Services report their own health
(`BaseDaemon`, the auditors); restarts belong to systemd.

## Code

### 8. Names

One definition per term (`glossary.md`), one `snake_case` concept name from which every layer's name
is derived (`naming-system.md`).

### 9. No magic numbers

Tunable numbers live in the Adaptive Parameter Registry (`adaptive-parameter-registry.md`, with its
list of what stays in code).

### 10. Simple over clever

Code is read more often than written. Write the obvious form.

### 11. Comments say why

Code shows what. A comment gives the reason, the rejected alternative or the failure it guards
against.

### 12. One responsibility per function

A function that does two things is split.

### 13. Variable names say what the thing is

`active_contracts`, not `items`, `data`, `values` or `temp`.

### 14. Scripts explain themselves

A script has a docstring with its usage and answers `--help`.

### 15. Abstract on the second case

One implementation is a concrete class. Extract the shared form when a second real case exists.

## Hygiene

- Generated files are not committed; a temporary file is removed before the work moves on.
- Nothing writes runtime state or logs under `.git/`; logs go to `logs/`.
- Dead code is deleted, not commented out; git history keeps it.
- A merged worktree is removed (rules for what may be removed: root `CLAUDE.md`, "Cleanup").
- When an algorithm is being improved, change one thing at a time, or the cause of a difference is
  unknown.
- A doc is fixed in the commit that changes what it describes (`documentation-system.md`).
