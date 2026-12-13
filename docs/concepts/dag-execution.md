# DAG Execution

**Version:** 2.0
**Status:** current
**Last Updated:** 2026-12-12
**Tags:** dag, topological-sort, dependencies

> Dependencies are declared, not scheduled; a topological sort derives the execution order.

## The Problem It Solves

Manual sequencing requires the developer to know every transitive dependency. A misordering produces wrong results with no error, and each new node forces someone to find its place in a hand-maintained list.

## The Principle

Declare the inputs and outputs for each node. A topological sort (Kahn's algorithm) derives the execution order automatically. Parallelism emerges from the graph: nodes with no unsatisfied dependencies run concurrently without any explicit scheduling code.

Kahn's algorithm:
1. Compute the in-degree of every node (count of upstream dependencies)
2. Add all nodes with in-degree 0 (no dependencies) to a ready queue
3. Process the queue: execute the node, decrement in-degree of all downstream nodes
4. If any downstream node's in-degree reaches 0, add it to the queue
5. If the queue empties before all nodes are processed, a cycle exists — fail immediately

The acyclic constraint is the critical property: data always flows forward.

## How IndicAgent Applies It

**Kernel registry** (`src/intelligence/features/contract/registry.py`): each feature kernel declares its inputs, which may be other kernels' outputs, and its memory. The registry orders them topologically and refuses an input cycle.

**Service DAG** (`production/dag_manifest.yaml`, loaded as `_DAG_ORDER` by `services/service_auditor.py`): each unit has a layer, lower being upstream. The service auditor orders its report by it; it restarts nothing (todo 693).

The v2.x plugin DAG (I1 to I7, one topological sort per bar) was deleted with that pipeline.

## Invariants

The DAG invariants are in `CLAUDE.md`, section "DAG Invariants".

## See Also

- Principles: `docs/foundation/design-principles.md`
- Table-to-writer map: `docs/foundation/layer-map.md`
