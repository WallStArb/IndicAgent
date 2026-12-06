"""A null LedgerPort for determinism captures (todo 746): the runner computes everything and
records nothing. A capture is evidence of deterministic computation, never a counted attempt, so
research_run is never written for one (lead 45, 2026-12-05: non-negotiable).

The capture wrapper activates it with CAPTURE_NULL_LEDGER=1 on the child environment; run_spec's
own paths never set it, so normal runs always write the ledger.
"""

from __future__ import annotations

from typing import Any


class NullLedger:
    """Every port answers without touching the database: has_real_run False (a capture never
    skips because a real run exists), start_runs mints throwaway ids, finish_run discards."""

    async def has_real_run(self, spec_hash: str) -> bool:
        return False

    async def start_runs(self, request: Any, identities: Any, run_concepts: Any) -> dict[str, str]:
        return {identity: f"capture-{i}" for i, identity in enumerate(identities)}

    async def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        snapshot_hash: str,
        evidence: Any,
        series: Any = None,
        universe_hash: Any = None,
    ) -> None:
        return None

    async def pinned_run(self, run_id: str) -> None:
        return None

    async def start_subset_refits(self, parent_run_id: str, refits: Any, author: str) -> dict:
        return {refit: f"capture-refit-{i}" for i, refit in enumerate(refits)}


def install() -> None:
    """Swap PostgresLedger for NullLedger in run_spec's module: called from
    scripts/research/determinism/capture_run.py's child via a -c bootstrap, never by run_spec
    itself."""
    import scripts.research.run_spec as run_spec

    run_spec.PostgresLedger = NullLedger
