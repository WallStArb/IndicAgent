"""S6 ledger: the sole writer of research run records and construction identity rows.

This module is the only code that writes `research_run` rows (migration 366), rows of
`concept_registry` in the research domains (family, member, combiner, construction_rule, book;
migration 530), their `concept_recipe` versions, and the `concept_parent` edges between them
(phase 183, D-05; enforced by tests/unit/research/test_ledger_sole_writer.py).

Writer contract (migrations 283 and 366): every write transaction here takes
`pg_advisory_xact_lock(LEDGER_LOCK_KEY)` as its first statement, then counts and inserts in
the same transaction. That makes the spec-once check (D-02) and the vintage budget count
(D-08) race-free between concurrent runners, and satisfies concept_parent's cycle-guard
contract for a non-seed writer.

This module never updates `concept_registry.status`: identity rows are inserted as
`candidate` and left alone (UCR Invariant 1, only ConceptRegistryService flips status).

The database enforces the append-only rules itself (migration 366 triggers): a row is
inserted as `started`, moves exactly once to a terminal status, and is never deleted. Budget
parameters (M, alpha) always come from the RunRequest; the runner reads them from APR.

Every connection comes from `connect_with_codecs`, so jsonb columns round-trip as dicts. Each
method opens its own connection and closes it, so a long run never holds an idle one.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from src.core.database_manager import connect_with_codecs
from src.intelligence.research.legacy_cards import LEGACY_VINTAGE, LegacyCard
from src.intelligence.research.recipe import RecipeContent

# Fixed advisory-lock key covering research_run, construction identity rows and their
# concept_parent edges. A schema identifier, APR-exempt.
LEDGER_LOCK_KEY: int = 183366
# An IC sweep attempt (E21, services/ic_sweep_recorder.py) records its canonical JSON spec in
# `spec_blob` under a path with this prefix; every other attempt is a committed YAML spec whose
# `spec_blob` is a git blob sha. Readers that resolve a blob through git key on the prefix.
SWEEP_SPEC_PATH_PREFIX = "research/sweeps"

TERMINAL_STATUSES: tuple[str, ...] = ("completed", "guard_failed", "refused", "failed")
UNCHARGED_STATUSES: tuple[str, ...] = ("refused", "guard_failed")

# A run that computed a statistic counts even when it then failed (design 7.1).
SERIES_STATUSES: tuple[str, ...] = ("completed", "failed")

# A killed run (an OOM kill, a dropped session) that was closed `failed` with no snapshot, no
# statistic and no series recorded no result, so no retry of it can be conditioned on one; it does
# not use up its spec hash. (A killed process cannot say how far it got: the exemption rests on
# nothing having been recorded.) A failed run with a snapshot, a statistic or a stored series, and
# any completed run, still counts. Spec-once is enforced twice: by the guard query below under the
# ledger lock, and by the partial unique index research_run_real_spec_once (migration 611), which
# repeats RESULTLESS_FAILURE_SQL exactly (a test ties the two). The index sees one row only, so the
# guard also keeps a failed row that has a series row or whose run_group holds a subset refit, or a
# sibling with a snapshot or a statistic (a book test killed in contribution accounting has already
# computed its statistic); the guard runs first, so it is the authority and the index a backstop.
# The run stays charged to the vintage budget (UNCHARGED_STATUSES is unchanged).
RESULTLESS_FAILURE_SQL = (
    "(status = 'failed' AND snapshot_hash IS NULL AND decision_t IS NULL AND decision_p IS NULL "
    "AND gross_sharpe IS NULL AND span_start IS NULL)"
)
PRIOR_REAL_RUN_SQL = (
    "SELECT EXISTS (SELECT 1 FROM research_run "
    "WHERE spec_hash = $1 AND kind <> 'subset_refit' AND NOT ("
    f"{RESULTLESS_FAILURE_SQL} "
    "AND NOT EXISTS (SELECT 1 FROM research_run_series s WHERE s.run_id = research_run.run_id) "
    "AND NOT EXISTS (SELECT 1 FROM research_run g WHERE g.run_group = research_run.run_group "
    "AND g.run_id <> research_run.run_id "
    "AND (g.kind = 'subset_refit' OR g.snapshot_hash IS NOT NULL OR g.decision_t IS NOT NULL))))"
)

# Typed research domains (migration 530). A pod is a book; its metadata kind says pod.
_RESEARCH_DOMAINS = ("family", "member", "combiner", "construction_rule", "book")
# A sweep cell is recorded against the feature's own concept row (E21 rule 3, ledger 2026-11-24i).
# The lookup is qualified by domain, never merged into _RESEARCH_DOMAINS: a name can exist in both
# (`ctf_momentum` is a family and a feature), so one merged lookup would be ambiguous.
_FEATURE_DOMAINS = ("feature",)
_ADDED_PHASE = "183"


class LedgerRefusal(Exception):
    """A run the ledger will not start: a prior real run exists for the spec hash (D-02),
    or the vintage's book-test budget is exhausted (D-08)."""


@dataclass(frozen=True)
class Identity:
    """A research-domain concept_registry row. `parents` are identity names; edges run
    child -> parent in concept_parent. A pod lands in the book domain."""

    name: str
    kind: Literal["family", "member", "combiner", "construction_rule", "book", "pod"]
    description: str
    metadata: dict = field(default_factory=dict)
    parents: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunRequest:
    kind: Literal["evidence", "book_test", "pod_book"]
    spec_path: str
    spec_hash: str
    spec_blob: str
    code_commit: str
    vintage: str
    budget_m: int | None = None
    screen_alpha: float | None = None
    # E18 (phase 187): exploration is counted like any real-data attempt but may repeat a spec.
    mode: Literal["real", "exploration"] = "real"
    # Plan 187-11: the recipe of each concept the run touches (written as a new version when its
    # hash is new), the attempt that prompted this one, and the author the recipe records.
    recipes: Mapping[str, RecipeContent] = field(default_factory=dict)
    informed_by: str | None = None
    author: str | None = None


@dataclass(frozen=True)
class SubsetRefit:
    """A diagnostic refit of a book on a subset of its families (plan 187-14): a counted attempt.
    `recipe` is its own recipe (the parent's recipe hash, the canonical subset and the accounting
    method are in its params), written through S6 before the attempt starts."""

    subset: tuple[str, ...]
    recipe: RecipeContent


@dataclass(frozen=True)
class AttemptSeries:
    """An attempt's tested sessions and their E17 D_s (finite only, session order). An attempt
    scored on the persistence-widened statistic also carries its influence series over the scored
    sessions (todo 669): StepM studentizes it on that series, the one its statistic used."""

    sessions: np.ndarray  # datetime64[D]
    values: np.ndarray  # float64
    influence_sessions: np.ndarray | None = None  # datetime64[D], scored sessions
    influence: np.ndarray | None = None  # float64
    overlap_lags: int | None = None  # the lags the influence series is tested at
    persistence_lags: int | None = None

    @classmethod
    def from_timing(
        cls,
        sessions: np.ndarray,
        d_s: np.ndarray,
        influence: np.ndarray | None = None,
        lags: tuple[int, int] | None = None,
    ) -> AttemptSeries | None:
        """Keep the tested sessions (finite D_s); None when no session was tested. `influence`
        (one value per session, NaN where not scored) keeps its scored sessions and needs its
        (overlap, persistence) `lags`."""
        if (influence is None) != (lags is None):
            raise ValueError("an influence series and its lags come together")
        tested = np.isfinite(d_s)
        if not tested.any():
            return None
        dates = np.asarray(sessions, dtype="datetime64[D]")
        extra = {}
        if influence is not None and lags is not None:  # together, checked above
            scored = np.isfinite(influence)
            extra = dict(
                influence_sessions=dates[scored],
                influence=np.asarray(influence, dtype=np.float64)[scored],
                overlap_lags=int(lags[0]),
                persistence_lags=int(lags[1]),
            )
        return cls(
            sessions=dates[tested], values=np.asarray(d_s, dtype=np.float64)[tested], **extra
        )

    def influence_dates(self) -> list | None:
        return (
            None
            if self.influence_sessions is None
            else self.influence_sessions.astype(object).tolist()
        )

    def influence_values(self) -> list | None:
        return None if self.influence is None else self.influence.tolist()

    def sessions_as_dates(self) -> list:
        return self.sessions.astype(object).tolist()


PERSISTENT_STATISTIC = "hac_timing_t_e17_persistent"


def series_from_row(row) -> AttemptSeries:
    """An AttemptSeries from a research_run_series row; influence is None where the row has none
    (every row written before migration 624, and every e17 attempt)."""
    has = row["influence"] is not None
    return AttemptSeries(
        sessions=np.array(row["sessions"], dtype="datetime64[D]"),
        values=np.array(row["d_s"], dtype=np.float64),
        influence_sessions=(
            np.array(row["influence_sessions"], dtype="datetime64[D]") if has else None
        ),
        influence=np.array(row["influence"], dtype=np.float64) if has else None,
        overlap_lags=row["influence_overlap_lags"] if has else None,
        persistence_lags=row["influence_persistence_lags"] if has else None,
    )


def check_persistent_series(payload: dict, status: str, series: AttemptSeries | None) -> None:
    """A completed attempt scored on the persistence-widened statistic must carry its influence
    series: StepM can select it only on that series (todo 669). Refused loudly, never written."""
    decision = payload.get("decision") if isinstance(payload, dict) else None
    statistic = decision.get("statistic") if isinstance(decision, dict) else None
    if statistic == PERSISTENT_STATISTIC and status == "completed":
        if series is None or series.influence is None:
            raise ValueError(
                f"a {PERSISTENT_STATISTIC} attempt needs its influence series "
                "(research_run_series.influence, migration 624)"
            )
    if series is not None and series.influence is not None:
        # the migration 624 constraint, checked before the write so it never fails the transaction
        if (
            len(series.influence) < 2
            or series.overlap_lags is None
            or series.persistence_lags is None
        ):
            raise ValueError(
                "an influence series needs at least 2 scored sessions and its two lags"
            )


def _sweep_cell_status(series: AttemptSeries | None) -> str:
    """A sweep cell with a series is `completed`; one without is `failed` (still charged)."""
    return "completed" if series is not None else "failed"


@dataclass(frozen=True)
class PinnedRun:
    """A recorded attempt read by run_id, as a pod pins it (plan 187-10)."""

    run_id: str
    kind: str
    status: str
    spec_hash: str
    vintage: str
    evidence: dict
    series: AttemptSeries | None  # None when no series was stored


def _headline(payload: dict, series: AttemptSeries | None) -> tuple:
    """(t, p, gross Sharpe, mean session P&L, turnover, n sessions, span start, span end)."""
    decision = payload.get("decision") or {}

    def num(value: Any) -> float | None:
        return None if value is None else float(value)

    span = (None, None) if series is None else tuple(series.sessions_as_dates()[i] for i in (0, -1))
    n = decision.get("n_sessions")
    return (
        num(decision.get("t")),
        num(decision.get("p")),
        num(decision.get("annualized_sharpe")),
        num(decision.get("mean_session_pnl")),
        num(payload.get("turnover_per_session")),
        None if n is None else int(n),
        *span,
    )


_CONTRIBUTION_COLUMNS = (
    "n_families",
    "effective_breadth",
    "top_group_share",
    "lofo_max_t_drop",
    "sign_stability_min",
)


def _contribution_headline(payload: dict) -> tuple:
    """The five typed headline columns of the evidence's contribution block (plan 187-14), None
    where the block or a number is absent."""
    block = (payload.get("contribution") or {}).get("headline") or {}
    out = []
    for column in _CONTRIBUTION_COLUMNS:
        value = block.get(column)
        out.append(
            None if value is None else (int(value) if column == "n_families" else float(value))
        )
    return tuple(out)


def _domain_of(kind: str) -> str:
    return "book" if kind == "pod" else kind


def jsonable(value: Any) -> Any:
    """Convert `value` to strict-JSON-safe Python: numpy scalars to Python scalars, numpy
    arrays via tolist, NaN and +-inf to None, tuples to lists, dict keys to str. Raises
    TypeError on any other non-JSON type (183-RESEARCH pitfall 8)."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        as_float = float(value)
        return as_float if math.isfinite(as_float) else None
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    raise TypeError(f"not JSON-serializable: {type(value).__name__}")


class PostgresLedger:
    """Ledger over the live (or test) database at `dsn`."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    async def has_real_run(self, spec_hash: str) -> bool:
        """Whether the spec has any real-data run that could have recorded an outcome, real or
        exploration: a spec searched in exploration cannot then take its one real run as if it
        were unlooked. A result-less failed run (RESULTLESS_FAILURE_SQL) does not count."""
        conn = await connect_with_codecs(self._dsn)
        try:
            return bool(await conn.fetchval(PRIOR_REAL_RUN_SQL, spec_hash))
        finally:
            await conn.close()

    async def pinned_run(self, run_id: str) -> PinnedRun | None:
        """The attempt `run_id` with its stored series, or None when no such run exists."""
        conn = await connect_with_codecs(self._dsn)
        try:
            row = await conn.fetchrow(
                "SELECT r.run_id::text AS run_id, r.kind, r.status, r.spec_hash, r.vintage, "
                "r.evidence, s.sessions, s.d_s, s.influence_sessions, s.influence, "
                "s.influence_overlap_lags, s.influence_persistence_lags "
                "FROM research_run r "
                "LEFT JOIN research_run_series s USING (run_id) WHERE r.run_id = $1",
                uuid.UUID(run_id),
            )
        finally:
            await conn.close()
        if row is None:
            return None
        series = None
        if row["sessions"] is not None:
            series = series_from_row(row)
        return PinnedRun(
            row["run_id"],
            row["kind"],
            row["status"],
            row["spec_hash"],
            row["vintage"],
            row["evidence"] or {},
            series,
        )

    async def charged_book_tests(self, vintage: str) -> int:
        conn = await connect_with_codecs(self._dsn)
        try:
            return int(
                await conn.fetchval(
                    "SELECT count(*) FROM research_run "
                    "WHERE kind = 'book_test' AND vintage = $1 AND NOT (status = ANY($2::text[]))",
                    vintage,
                    list(UNCHARGED_STATUSES),
                )
            )
        finally:
            await conn.close()

    async def start_runs(
        self,
        request: RunRequest,
        identities: Sequence[Identity],
        run_concepts: Sequence[str],
    ) -> dict[str, str]:
        """Write identity rows, lineage edges and one `started` research_run row per name in
        `run_concepts`, all sharing one new run_group, in one locked transaction. Returns
        {concept name: run_id}. Raises LedgerRefusal on a prior real-data run (real or exploration)
        of the spec hash, in real mode only. Since E18 the book-test budget no longer refuses: every attempt is recorded
        and selection prices them all (StepM, design 7.3); budget_m stays on book_test rows as
        the power bar's M and as disclosure."""
        if request.kind == "book_test" and (
            request.budget_m is None or request.screen_alpha is None
        ):
            raise ValueError("a book_test run needs budget_m and screen_alpha")
        if not run_concepts:
            raise ValueError("start_runs needs at least one run concept")

        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1)", LEDGER_LOCK_KEY)
                await self._check_recipes(conn, request, identities, run_concepts)

                if request.mode == "real":
                    prior = await conn.fetchval(PRIOR_REAL_RUN_SQL, request.spec_hash)
                    if prior:
                        raise LedgerRefusal(f"spec already run: {request.spec_hash}")

                concept_ids: dict[str, Any] = {}
                for identity in identities:
                    metadata = {**identity.metadata, "kind": identity.kind}
                    await conn.execute(
                        "INSERT INTO concept_registry "
                        "(domain, name, description, status, enabled, metadata, added_phase) "
                        "VALUES ($5, $1, $2, 'candidate', false, $3, $4) "
                        "ON CONFLICT (domain, name) DO NOTHING",
                        identity.name,
                        identity.description,
                        jsonable(metadata),
                        _ADDED_PHASE,
                        _domain_of(identity.kind),
                    )
                    concept_ids[identity.name] = await self._concept_id(conn, identity.name)

                for identity in identities:
                    for parent in identity.parents:
                        parent_id = concept_ids.get(parent)
                        if parent_id is None:
                            parent_id = await self._concept_id(conn, parent)
                        await conn.execute(
                            "INSERT INTO concept_parent (child_concept_id, parent_concept_id) "
                            "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                            concept_ids[identity.name],
                            parent_id,
                        )

                recipe_hashes = await self._write_recipes(
                    conn,
                    request.recipes,
                    concept_ids,
                    request.code_commit,
                    request.author or "unknown",
                )

                run_group = uuid.uuid4()
                run_ids: dict[str, str] = {}
                for name in run_concepts:
                    concept_id = concept_ids.get(name)
                    if concept_id is None:
                        concept_id = await self._concept_id(conn, name)
                    run_id = await self._insert_started_run(
                        conn, request, concept_id, run_group, recipe_hashes.get(name)
                    )
                    run_ids[name] = str(run_id)
                return run_ids
        finally:
            await conn.close()

    @staticmethod
    async def _insert_started_run(
        conn: Any,
        request: RunRequest,
        concept_id: Any,
        run_group: uuid.UUID,
        recipe_hash: str | None,
    ) -> Any:
        """One `started` research_run row (the only INSERT into the table); returns its run_id."""
        return await conn.fetchval(
            "INSERT INTO research_run (run_group, concept_id, kind, mode, "
            "spec_path, spec_hash, spec_blob, code_commit, vintage, budget_m, "
            "screen_alpha, recipe_hash, informed_by) "
            "VALUES ($1, $2, $3, $11, $4, $5, $6, $7, $8, $9, $10, $12, $13) "
            "RETURNING run_id",
            run_group,
            concept_id,
            request.kind,
            request.spec_path,
            request.spec_hash,
            request.spec_blob,
            request.code_commit,
            request.vintage,
            request.budget_m,
            request.screen_alpha,
            request.mode,
            recipe_hash,
            None if request.informed_by is None else uuid.UUID(request.informed_by),
        )

    @staticmethod
    async def _check_recipes(
        conn: Any, request: RunRequest, identities: Sequence[Identity], run_concepts: Sequence[str]
    ) -> None:
        """Every refusal about a recipe or the informing attempt, before anything is written."""
        named = {i.name for i in identities}
        for name in request.recipes:
            if name not in named:
                raise LedgerRefusal(f"recipe for {name}, which is not an identity of this run")
        for name in run_concepts:
            if request.recipes and name not in request.recipes:
                raise LedgerRefusal(f"run concept {name} has no recipe")
        await PostgresLedger._check_cvr_codes(conn, request.recipes)
        if request.informed_by is not None:
            try:
                informing = uuid.UUID(request.informed_by)
            except ValueError as error:
                raise LedgerRefusal(
                    f"informed_by {request.informed_by!r} is not a run id"
                ) from error
            status = await conn.fetchval(
                "SELECT status FROM research_run WHERE run_id = $1", informing
            )
            if status not in TERMINAL_STATUSES:
                raise LedgerRefusal(
                    f"informed_by {request.informed_by} is not a terminal research_run"
                )

    @staticmethod
    async def _check_cvr_codes(conn: Any, recipes: Mapping[str, RecipeContent]) -> None:
        codes = {(ns, code) for r in recipes.values() for ns, code in r.cvr_codes.items()}
        if not codes:
            return
        known = {
            (r["namespace"], r["code"])
            for r in await conn.fetch(
                "SELECT namespace, code FROM controlled_vocabulary "
                "WHERE namespace = ANY($1::text[]) AND NOT is_deprecated",
                sorted({ns for ns, _ in codes}),
            )
        }
        unknown = sorted(codes - known)
        if unknown:
            raise LedgerRefusal(f"controlled-vocabulary codes not registered: {unknown}")

    @staticmethod
    async def _write_recipes(
        conn: Any,
        recipes: Mapping[str, RecipeContent],
        concept_ids: Mapping[str, Any],
        code_commit: str,
        author: str,
    ) -> dict[str, str]:
        """Insert a recipe version for each concept whose recipe hash is new; return
        {concept name: recipe hash}. A known hash is reused, so a re-run of the same definition
        at a new commit adds no version (concept_recipe.code_commit is the commit that first
        recorded it; research_run.code_commit is the code behind each attempt)."""
        hashes: dict[str, str] = {}
        for name, recipe in recipes.items():
            concept_id = concept_ids[name]
            digest = recipe.recipe_hash
            hashes[name] = digest
            if await conn.fetchval("SELECT 1 FROM concept_recipe WHERE recipe_hash = $1", digest):
                continue
            version = await conn.fetchval(
                "SELECT coalesce(max(version), 0) + 1 FROM concept_recipe WHERE concept_id = $1",
                concept_id,
            )
            await conn.execute(
                "INSERT INTO concept_recipe (concept_id, version, recipe_hash, code_pointer, "
                "code_commit, params, apr_values, inputs, universe_selector, cvr_codes, "
                "mechanism, sources, author) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)",
                concept_id,
                version,
                digest,
                recipe.code_pointer,
                code_commit,
                jsonable(recipe.params),
                jsonable(recipe.apr_values),
                jsonable(list(recipe.inputs)),
                jsonable(recipe.universe_selector),
                jsonable(recipe.cvr_codes),
                recipe.mechanism,
                list(recipe.sources),
                author,
            )
        return hashes

    @staticmethod
    async def _concept_id(conn: Any, name: str, domains: Sequence[str] = _RESEARCH_DOMAINS) -> Any:
        concept_id = await conn.fetchval(
            "SELECT concept_id FROM concept_registry WHERE domain = ANY($1::text[]) AND name = $2",
            list(domains),
            name,
        )
        if concept_id is None:
            raise LedgerRefusal(f"unknown {'/'.join(domains)} identity: {name}")
        return concept_id

    async def seed_recipes(
        self,
        domain: str,
        recipes: Mapping[str, RecipeContent],
        *,
        code_commit: str,
        author: str,
    ) -> dict[str, str]:
        """Write a recipe version for concepts registered outside a run (the HMM feature columns,
        187-12): the same insert as a run's, under the same lock, for existing concept_registry
        rows of `domain`. Refuses an unregistered concept or CVR code before any write. Returns
        {concept name: recipe hash}."""
        mismatched = sorted(name for name, recipe in recipes.items() if recipe.concept != name)
        if mismatched:
            raise LedgerRefusal(
                f"recipe content names a different concept than its key: {mismatched}"
            )
        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1)", LEDGER_LOCK_KEY)
                await self._check_cvr_codes(conn, recipes)
                rows = await conn.fetch(
                    "SELECT name, concept_id FROM concept_registry "
                    "WHERE domain = $1 AND name = ANY($2::text[])",
                    domain,
                    list(recipes),
                )
                concept_ids = {row["name"]: row["concept_id"] for row in rows}
                missing = sorted(set(recipes) - set(concept_ids))
                if missing:
                    raise LedgerRefusal(f"recipes for unregistered {domain} concepts: {missing}")
                return await self._write_recipes(conn, recipes, concept_ids, code_commit, author)
        finally:
            await conn.close()

    async def start_subset_refits(
        self, parent_run_id: str, refits: Sequence[SubsetRefit], author: str
    ) -> dict[tuple[str, ...], str]:
        """Write one `started` subset_refit attempt per refit, sharing the parent book run's
        run_group, mode, spec, vintage and code, in one locked transaction; each gets its own
        recipe version first and a spec_hash of sha256(parent spec_hash + the sorted subset), so a
        subset is never mistaken for its parent's spec (and never trips spec-once). Returns
        {subset: run_id}. Refuses an unknown or non-book parent and a repeated subset."""
        if not refits:
            raise ValueError("start_subset_refits needs at least one refit")
        subsets = [tuple(sorted(r.subset)) for r in refits]
        if len(set(subsets)) != len(subsets):
            raise LedgerRefusal("a subset refit is listed twice")
        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1)", LEDGER_LOCK_KEY)
                parent = await conn.fetchrow(
                    "SELECT r.run_group, r.concept_id, r.kind, r.mode, r.spec_path, r.spec_hash, "
                    "r.spec_blob, r.code_commit, r.vintage, c.name AS concept "
                    "FROM research_run r JOIN concept_registry c USING (concept_id) "
                    "WHERE r.run_id = $1",
                    uuid.UUID(parent_run_id),
                )
                if parent is None or parent["kind"] not in ("book_test", "pod_book"):
                    raise LedgerRefusal(f"{parent_run_id} is not a book run")
                await self._check_cvr_codes(conn, {r.recipe.concept: r.recipe for r in refits})
                run_ids: dict[tuple[str, ...], str] = {}
                for subset, refit in zip(subsets, refits, strict=True):
                    hashes = await self._write_recipes(
                        conn,
                        {parent["concept"]: refit.recipe},
                        {parent["concept"]: parent["concept_id"]},
                        parent["code_commit"],
                        author,
                    )
                    spec_hash = hashlib.sha256(
                        (parent["spec_hash"] + "|" + ",".join(subset)).encode()
                    ).hexdigest()
                    run_id = await conn.fetchval(
                        "INSERT INTO research_run (run_group, concept_id, kind, mode, spec_path, "
                        "spec_hash, spec_blob, code_commit, vintage, recipe_hash) "
                        "VALUES ($1, $2, 'subset_refit', $3, $4, $5, $6, $7, $8, $9) "
                        "RETURNING run_id",
                        parent["run_group"],
                        parent["concept_id"],
                        parent["mode"],
                        parent["spec_path"],
                        spec_hash,
                        parent["spec_blob"],
                        parent["code_commit"],
                        parent["vintage"],
                        hashes[parent["concept"]],
                    )
                    run_ids[subset] = str(run_id)
                return run_ids
        finally:
            await conn.close()

    async def import_legacy_card(self, card: LegacyCard) -> str | None:
        """Write one summary card as a completed `legacy_verdict` attempt (plan 187-13), or return
        None when the card is already imported (idempotent by card_id). The card's concept is its
        retyped family row when one exists, else a new `family` identity: an old verdict is a
        tested idea. The row goes started -> completed in one locked transaction like any
        attempt; it has no series, no recipe and no headline numbers, never joins the selection
        universe (vintage `legacy`) and is never re-scored. Returns the new run_id."""
        evidence = jsonable(card.evidence)
        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1)", LEDGER_LOCK_KEY)
                if await conn.fetchval(
                    "SELECT 1 FROM research_run "
                    "WHERE kind = 'legacy_verdict' AND evidence->>'card_id' = $1",
                    card.card_id,
                ):
                    return None
                await conn.execute(
                    "INSERT INTO concept_registry "
                    "(domain, name, description, status, enabled, metadata, added_phase) "
                    "VALUES ('family', $1, $2, 'candidate', false, $3, $4) "
                    "ON CONFLICT (domain, name) DO NOTHING",
                    card.concept_name,
                    card.title,
                    {"kind": "family", "legacy_card": card.card_id},
                    _ADDED_PHASE,
                )
                concept_id = await conn.fetchval(
                    "SELECT concept_id FROM concept_registry WHERE domain = 'family' AND name = $1",
                    card.concept_name,
                )
                run_id = await conn.fetchval(
                    "INSERT INTO research_run (run_group, concept_id, kind, mode, spec_path, "
                    "spec_hash, spec_blob, code_commit, vintage) "
                    "VALUES ($1, $2, 'legacy_verdict', 'real', $3, $4, $5, $6, $7) "
                    "RETURNING run_id",
                    uuid.uuid4(),
                    concept_id,
                    card.spec_path,
                    card.spec_hash,
                    card.spec_blob,
                    card.code_commit,
                    LEGACY_VINTAGE,
                )
                await conn.execute(
                    "UPDATE research_run SET status = 'completed', evidence = $2, "
                    "finished_at = now() WHERE run_id = $1",
                    run_id,
                    evidence,
                )
                return str(run_id)
        finally:
            await conn.close()

    async def backfill_series(self, run_id: str, series: AttemptSeries) -> None:
        """Write the series of a run recorded before migration 515 (phase 187 plan 03). Only the
        series table is written: the run row is terminal and stays as recorded, so its headline
        columns stay NULL. The caller proves the replay reproduced the recorded decision."""
        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1)", LEDGER_LOCK_KEY)
                await conn.execute(
                    "INSERT INTO research_run_series (run_id, sessions, d_s) VALUES ($1, $2, $3)",
                    uuid.UUID(run_id),
                    series.sessions_as_dates(),
                    series.values.tolist(),
                )
        finally:
            await conn.close()

    async def record_sweep_block(
        self,
        request: RunRequest,
        cells: Mapping[str, tuple[AttemptSeries | None, dict]],
    ) -> dict[str, str]:
        """Record one sweep block (E21: every measured IC cell is a counted `evidence` attempt,
        ledger 2026-11-24i): one terminal `research_run` row per feature concept in `cells`, all
        sharing one new run_group, in ONE transaction under the ledger lock, so a crash leaves no
        `started` orphan and a rerun is refused, never half-written. `cells` maps a feature
        concept name (its own `feature` domain row) to (series, evidence); a cell with a series
        is `completed`, a cell with none is `failed` (a statistic was attempted; it stays
        charged). Raises LedgerRefusal when the spec hash already has a real run (E18's
        no-silent-repeat rule) and ValueError on a request that is not a real-mode evidence run.
        Returns {feature name: run_id}."""
        if request.kind != "evidence" or request.mode != "real":
            raise ValueError("a sweep block is a real-mode evidence run")
        if not cells:
            raise ValueError("record_sweep_block needs at least one cell")
        # Serialize and check every payload before any write: a bad payload or a persistent cell
        # without its influence series refuses the whole block before a row exists.
        payloads: dict[str, dict] = {}
        for name, (series, evidence) in cells.items():
            payload = jsonable(evidence)
            json.dumps(payload, allow_nan=False)
            check_persistent_series(payload, _sweep_cell_status(series), series)
            payloads[name] = payload

        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1)", LEDGER_LOCK_KEY)
                if await conn.fetchval(PRIOR_REAL_RUN_SQL, request.spec_hash):
                    raise LedgerRefusal(f"spec already run: {request.spec_hash}")
                run_group = uuid.uuid4()
                run_ids: dict[str, str] = {}
                for name, (series, _evidence) in cells.items():
                    concept_id = await self._concept_id(conn, name, _FEATURE_DOMAINS)
                    run_id = str(
                        await self._insert_started_run(conn, request, concept_id, run_group, None)
                    )
                    result = await self._write_terminal(
                        conn,
                        run_id,
                        _sweep_cell_status(series),
                        None,
                        payloads[name],
                        series,
                        None,
                    )
                    if result != "UPDATE 1":
                        raise LookupError(f"research_run {run_id} not found")
                    run_ids[name] = run_id
                return run_ids
        finally:
            await conn.close()

    @staticmethod
    async def _write_terminal(
        conn: Any,
        run_id: str,
        status: str,
        snapshot_hash: str | None,
        payload: dict,
        series: AttemptSeries | None,
        universe_hash: str | None,
    ) -> str:
        """The terminal UPDATE of a started run and, for a completed or failed run that carries
        its series, the series INSERT, inside the caller's transaction. Returns the UPDATE status
        ("UPDATE 1" when the run existed). The headline columns come from the payload."""
        headline = _headline(payload, series) + _contribution_headline(payload)
        result: str = await conn.execute(
            "UPDATE research_run SET status = $2, snapshot_hash = $3, evidence = $4, "
            "finished_at = now(), decision_t = $5, decision_p = $6, gross_sharpe = $7, "
            "mean_session_pnl = $8, turnover_per_session = $9, n_sessions = $10, "
            "span_start = $11, span_end = $12, n_families = $13, "
            "effective_breadth = $14, top_group_share = $15, lofo_max_t_drop = $16, "
            "sign_stability_min = $17, universe_hash = $18 WHERE run_id = $1",
            uuid.UUID(run_id),
            status,
            snapshot_hash,
            payload,
            *headline,
            universe_hash,
        )
        if result == "UPDATE 1" and series is not None and status in SERIES_STATUSES:
            if series.influence is None:  # every e17 attempt: the columns of migration 515 only
                await conn.execute(
                    "INSERT INTO research_run_series (run_id, sessions, d_s) VALUES ($1, $2, $3)",
                    uuid.UUID(run_id),
                    series.sessions_as_dates(),
                    series.values.tolist(),
                )
            else:
                await conn.execute(
                    "INSERT INTO research_run_series (run_id, sessions, d_s, influence_sessions, "
                    "influence, influence_overlap_lags, influence_persistence_lags) "
                    "VALUES ($1, $2, $3, $4, $5, $6, $7)",
                    uuid.UUID(run_id),
                    series.sessions_as_dates(),
                    series.values.tolist(),
                    series.influence_dates(),
                    series.influence_values(),
                    series.overlap_lags,
                    series.persistence_lags,
                )
        return result

    async def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        snapshot_hash: str | None,
        evidence: dict,
        series: AttemptSeries | None = None,
        universe_hash: str | None = None,
    ) -> None:
        """Move a started run to its terminal status, once. Evidence is converted and
        serialized strictly before the write; if that fails, the row is written as 'failed'
        with the error and the error re-raised, so no row stays started because the final
        write crashed (pitfall 8).

        `universe_hash` (todo 491) is the sha256 over the S0 snapshot's symbol list, the
        promoted universe the attempt ran on; it lands with snapshot_hash, NULL-to-value
        once, so a changed universe changes the run's identity.

        The headline numbers come from the evidence's decision block. A completed or failed
        run that carries its D_s series writes it to research_run_series in the same
        transaction (migration 515): the series is the attempt's entry in the StepM selection
        universe (E18), so it is never written apart from the terminal row."""
        if status not in TERMINAL_STATUSES:
            raise ValueError(f"not a terminal status: {status}")

        serialization_error: Exception | None = None
        persistent_error: Exception | None = None
        try:  # on the caller's status and statistic, before any fallback replaces them
            check_persistent_series(evidence, status, series)
        except ValueError as error:
            persistent_error = error
        try:
            payload = jsonable(evidence)
            json.dumps(payload, allow_nan=False)
        except (TypeError, ValueError) as error:
            serialization_error = error
            status = "failed"
            payload = {"error": f"evidence not serializable: {error}"}
        if persistent_error is not None:
            # a persistent attempt with no usable influence series cannot be selected on its
            # statistic: written failed and without a series, so select_books refuses the universe
            serialization_error = persistent_error
            status = "failed"
            payload = {"error": str(persistent_error)}
            series = None

        conn = await connect_with_codecs(self._dsn)
        try:
            async with conn.transaction():
                result = await self._write_terminal(
                    conn, run_id, status, snapshot_hash, payload, series, universe_hash
                )
        finally:
            await conn.close()
        if result != "UPDATE 1":
            raise LookupError(f"research_run {run_id} not found")

        if serialization_error is not None:
            raise serialization_error
