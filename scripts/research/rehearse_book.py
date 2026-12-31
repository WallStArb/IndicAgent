"""Rehearse a book test before any battery certifies its code or any pin is set (design
docs/plans/2026-12-24-rehearse-before-certify-design.md, parts 1 to 3).

It calls the real `runner.run_book(mode="real")` on real inputs against a scratch database it
creates on the test cluster and drops afterwards. It takes no DSN: the live database is read through
connections that default to read-only, and the ledger is built only on the scratch database. It
is not a look: no real return reaches a test statistic, and nothing it prints or records is one.
One check does read real raw returns: the narrow step's E17 static-size check. The record keeps only
whether it is within or exceeds the gate, never its numbers.

Behaviour changes only through `SUBSTITUTIONS`, a closed list a test pins. Steps, cheapest first,
each stopping the rehearsal when it fails:
- records: the recipes and identities, checked read-only against the live registry;
- narrow: about 300 names (split, dividend-gap, late-listed, delisted, then by hash), S0 to S8 and the ledger;
- read: select_books' `build_report` over the scratch row and generated peers, up to StepM;
- full: the run's own memory budget at full width and the launcher's worker key, then S0 and every
  member input, reporting every coverage shortfall before failing.

The record is research/rehearsals/<book>_<closure key>.json. Rehearse at a committed head: the
runner's own provenance gate refuses uncommitted code.

    .venv/bin/python scripts/research/rehearse_book.py --spec research/specs/<book>.yaml
        --work-dir <disk volume> [--through records|narrow|full]

Exit codes: 0 when every step asked for passed, 1 when one failed. `passed` in the record is true
only when all four ran.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import functools
import hashlib
import importlib
import json
import os
import resource
import sys
import tempfile
import traceback
import uuid
from collections.abc import AsyncIterator, Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.research import run_spec, select_books  # noqa: E402
from services.batch_support.pool import make_worker_pool  # noqa: E402
from src.config.config_service import ConfigService  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core import code_identity  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402
from src.core.service_utils import format_iso_ts  # noqa: E402
from src.intelligence import position_cap  # noqa: E402
from src.intelligence.research import (  # noqa: E402
    certificate,
    feature_inputs,
    power,
    provenance,
    recipe,
    runner,
    snapshot,
)
from src.intelligence.research.evidence import TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY  # noqa: E402
from src.intelligence.research.ledger import PostgresLedger, RunRequest  # noqa: E402
from src.intelligence.research.spec import (  # noqa: E402
    BookSpec,
    FamilySpec,
    LoadedSpec,
    load_spec_from_head,
)

SCHEMA = "book_rehearsal_v1"
RECORD_DIR = "research/rehearsals"
STEPS = ("records", "narrow", "read", "full")
MEM_FLOOR_KEY = "infra.run_guarded.mem_floor_gib.book_run"
WORKERS_KEY = "infra.research_runner.workers.book_run"  # ic_sweep_launch.sh book-run's
# Said in every record: what a pass does not cover.
NOT_REHEARSED = (
    "the E17 static-size verdict at full width: the run can still end refused there, uncharged",
)
STUDENTIZE = "draw_overlap_kappa"  # the counted read's mode

POWER_REPLICATES = 2
BAR_NOISE_SEED, FWD_NOISE_SEED, PEER_NOISE_SEED = 24_122_401, 24_122_402, 24_122_403
NOISE_SD = 0.01  # a constant: a scale read from the real residuals would carry them
NARROW_NAMES = 300
NAMES_PER_CLASS = 50


class RehearsalRefused(Exception):
    """The rehearsal may not run as asked."""


@dataclasses.dataclass
class Step:
    name: str
    failures: list[str] = dataclasses.field(default_factory=list)
    info: dict[str, Any] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class Observed:
    """What the substitutions saw."""

    shortfalls: list[str] = dataclasses.field(default_factory=list)
    power: list[dict] = dataclasses.field(default_factory=list)
    static_sizes: dict[str, str] = dataclasses.field(default_factory=dict)
    split_columns: int = 0
    shape: list[int] = dataclasses.field(default_factory=list)


# --- the substitutions ------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Substitution:
    module: ModuleType
    attribute: str
    steps: frozenset[str]
    why: str

    @property
    def name(self) -> str:
        return f"{self.module.__name__.rpartition('.')[2]}.{self.attribute}"


SUBSTITUTIONS = (
    Substitution(
        runner, "compute_residuals", frozenset({"narrow"}), "real S1, then noise on both its masks"
    ),
    Substitution(runner, "static_gate", frozenset({"narrow"}), "no battery pass exists yet"),
    Substitution(
        runner,
        "static_precondition",
        frozenset({"narrow"}),
        "real check, its verdict recorded: the narrow names are odd by choice, not the book's panel",
    ),
    Substitution(
        certificate,
        "admission_refusal",
        frozenset({"narrow"}),
        "no certificate exists yet: the settings are compared with the battery's own config",
    ),
    Substitution(
        power, "estimate_power", frozenset({"narrow"}), "2 replicates, the decision forced"
    ),
    Substitution(runner, "_universe", frozenset({"narrow"}), "the narrow names"),
    Substitution(
        snapshot, "_coverage", frozenset({"narrow", "full"}), "record a shortfall, read on"
    ),
    Substitution(
        select_books, "_load", frozenset({"read"}), "the scratch row beside generated peers"
    ),
    Substitution(select_books, "run_stepm", frozenset({"read"}), "stop before StepM"),
)


@contextmanager
def substituted(step: str, make: Mapping[str, Callable]) -> Iterator[None]:
    """`make`'s functions in place of the substitutions listed for `step`, exactly those."""
    listed = {s.name: s for s in SUBSTITUTIONS if step in s.steps}
    if set(make) != set(listed):
        raise ValueError(f"{step} substitutions {sorted(make)} are not the list {sorted(listed)}")
    originals = {name: getattr(s.module, s.attribute) for name, s in listed.items()}
    try:
        for name, s in listed.items():
            setattr(s.module, s.attribute, make[name])
        yield
    finally:
        for name, s in listed.items():
            setattr(s.module, s.attribute, originals[name])


def _noise(seed: int, mask: np.ndarray) -> np.ndarray:
    values = np.random.default_rng(seed).standard_normal(mask.shape) * NOISE_SD
    values[~mask] = np.nan
    return values


def noise_residuals(real: runner.Residuals) -> runner.Residuals:
    """Noise where each array has a value. Both arrays: the lag term structure correlates the
    book's forecast with `bar` at later lags, so a real `bar` is a real forward return there."""
    return runner.Residuals(
        bar=_noise(BAR_NOISE_SEED, np.isfinite(real.bar)),
        fwd=_noise(FWD_NOISE_SEED, np.isfinite(real.fwd)),
    )


def recording_coverage(judge: Callable, observed: Observed) -> Callable:
    """S0's coverage check, with a refusal recorded instead of raised."""

    def coverage(counts, column: str, tf: str, floor: float) -> dict:
        try:
            return judge(counts, column, tf, floor)
        except ValueError as error:
            if not isinstance(error.__cause__, feature_inputs.FeatureInputRefused):
                raise
            observed.shortfalls.append(str(error))
            return {"feature": column, "tf": tf, "floor": floor, "below_floor": True}

    return coverage


def uncertified_admission(
    kind: str,
    kappa: float | None,
    mode: str,
    ridge: dict | None = None,
    features: tuple[str, ...] = (),
    in_fold: dict | None = None,
) -> str | None:
    """The certificate's own rule against the certificate a passing battery would write now: its
    config as the battery module holds it and its cells holding. A book on other settings, or one
    needing a cell the battery does not run, is refused as it would be later."""
    if not certificate.required_cells(kind, kappa, features):
        return None
    module = certificate.CERTIFIED_BATTERY.get(kind)
    config = None
    if module is not None:
        read = certificate.ridge_multi_config if kind == "ridge_multi" else certificate.ridge_config
        config = json.loads(json.dumps(read(importlib.import_module(module))))
    holds = {level: {"holds": True} for level in certificate.GATED_LEVELS}
    expected = {
        "schema": certificate.SCHEMA,
        "sessions": certificate.REAL_SESSIONS,
        "code": {},
        "ridge": config,
        "cells": dict.fromkeys(certificate.required_cells(kind, None), holds),
    }
    return certificate.fitted_book_refusal(
        kind, kappa, mode, expected, {}, ridge, features, in_fold
    )


def _narrow_substitutions(names: list[str], observed: Observed) -> dict[str, Callable]:
    compute, gate, precondition, estimate, universe = (
        runner.compute_residuals,
        runner.static_gate,
        runner.static_precondition,
        power.estimate_power,
        runner._universe,
    )

    def residuals(panel, **kwargs):
        observed.shape = [len(panel.timestamps), len(panel.symbols)]
        observed.split_columns = len(runner._segment_starts(panel))
        return noise_residuals(compute(panel, **kwargs))

    def static_gate(spec, *, require_pass: bool):
        return gate(spec, require_pass=False)

    def static_precondition(spec, panel, gate):
        block = precondition(spec, panel, gate)
        if any(reason.startswith("not measurable") for reason in block["exceeds"]):
            return block  # the check did not run: refused, as the run would be
        verdict = "within the gate" if block["passes"] else "exceeds the gate"
        observed.static_sizes[spec.family] = f"{verdict} at narrow width"
        return block | {"passes": True}

    def forced_power(problem, *, replicates: int, **kwargs):
        run = estimate(problem, replicates=POWER_REPLICATES, **kwargs)
        observed.power.append(
            {
                "replicates": POWER_REPLICATES,
                "forced": True,
                "declared_replicates": replicates,
            }
        )
        return dataclasses.replace(run, decision=dataclasses.replace(run.decision, powered=True))

    async def narrow_universe(dsn, spec):
        _, membership = await universe(dsn, spec)
        return list(names), membership

    return {
        "runner.compute_residuals": residuals,
        "runner.static_gate": static_gate,
        "runner.static_precondition": static_precondition,
        "certificate.admission_refusal": uncertified_admission,
        "power.estimate_power": forced_power,
        "runner._universe": narrow_universe,
        "snapshot._coverage": recording_coverage(snapshot._coverage, observed),
    }


# --- databases --------------------------------------------------------------------------------


def read_only(dsn: str) -> str:
    """`dsn` with every asyncpg session read-only by default (a query key is a server setting)."""
    return f"{dsn}{'&' if '?' in dsn else '?'}default_transaction_read_only=on"


async def _require_read_only(dsn: str) -> None:
    conn = await connect_with_codecs(dsn)
    try:
        if await conn.fetchval("SHOW default_transaction_read_only") != "on":
            raise RehearsalRefused("the live connection is not read-only")
    finally:
        await conn.close()


def _harness() -> tuple[ModuleType, ModuleType]:
    """The integration suite's (db, baseline) modules. `db` points DATABASE_URL at the test cluster
    when it is imported, and refuses one set to any other: the variable is put back as it was."""
    saved = os.environ.pop("DATABASE_URL", None)
    try:
        from tests.integration import baseline, db
    finally:
        os.environ.pop("DATABASE_URL", None)
        if saved is not None:
            os.environ["DATABASE_URL"] = saved
    return db, baseline


def scratch_ledger(dsn: str) -> PostgresLedger:
    """The only ledger this tool builds: on a session database of the test cluster."""
    db, _ = _harness()
    if not dsn.startswith(f"{db.TEST_CLUSTER}/{db.SESSION_PREFIX}"):
        raise RehearsalRefused("the ledger is not on a scratch database of the test cluster")
    return PostgresLedger(dsn)


@contextmanager
def scratch_database() -> Iterator[str]:
    """A new database with the migrated schema, dropped at the end. The lease keeps another
    session's sweep off it while the rehearsal runs."""
    db, baseline = _harness()
    name = f"{db.SESSION_PREFIX}{uuid.uuid4().hex[:8]}"
    with db.session_lease(name):
        try:
            with db.maintenance() as conn:
                fingerprint = db.server_fingerprint(conn)
            db.provision_session_database(
                db.template_hash(baseline.template_inputs(), fingerprint),
                baseline.build_template,
                name,
            )
            yield db.url_for(name)
        finally:
            with db.maintenance() as conn:
                db.drop_database(conn, name)


async def _apr_values(dsn: str, keys: Iterable[str]) -> dict:
    cfg = ConfigService(dsn)
    await cfg.initialize()
    try:
        return {key: await cfg.get(key) for key in keys}
    finally:
        await cfg.close()


def _recipe_apr(apr: dict) -> dict:
    return {key: apr[key] for key in ("alpha.research.budget_m", "alpha.research.screen_alpha")}


def run_context(
    loaded: LoadedSpec,
    root: Path,
    apr: dict,
    *,
    live_dsn: str,
    ledger: PostgresLedger | None,
    work: Path,
    workers: int = 1,
) -> runner.RunContext:
    """The context `run_spec` builds for a real book (a test compares the two)."""
    ridge_multi = run_spec._ridge_multi(loaded)
    blas = 1 if ridge_multi else int(apr["infra.blas_threads_per_worker"] or 1)
    floor = apr[MEM_FLOOR_KEY]
    return runner.RunContext(
        root=root,
        budget=runner.BudgetConfig(
            vintage_id=str(apr["alpha.research.vintage_id"]),
            budget_m=int(apr["alpha.research.budget_m"]),
            screen_alpha=float(apr["alpha.research.screen_alpha"]),
        ),
        workers=workers,
        pool_factory=functools.partial(make_worker_pool, blas_threads_per_worker=blas),
        ledger=ledger,
        dsn=live_dsn,
        snapshot_dir=work / "snapshots",
        apr_values=_recipe_apr(apr),
        segments=run_spec._segment_config(apr),
        net_expectation=position_cap.net_expectation(),
        term_structure_min_band_shifts=apr.get(TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY),
        contribution=(
            None
            if ridge_multi
            else runner.ContributionConfig(
                exact_max_families=int(
                    apr["alpha.research.contribution.shapley_exact_max_families"]
                )
            )
        ),
        member_store_dir=work,
        mem_floor_gib=None if floor is None else float(floor),
    )


# --- step 1: the records ----------------------------------------------------------------------


def recipe_failures(loaded: LoadedSpec, recipes: Mapping[str, recipe.RecipeContent]) -> list[str]:
    """Silent wrong records: member recipes that say the same thing, and feature members whose
    recipe does not say which column they read (unequal memories can hide that from the first)."""
    same: dict[str, list[str]] = {}
    unread = []
    for family in loaded.families:
        for m in family.model.members:
            name = f"member.{family.model.family}.{m.name}"
            content = {k: v for k, v in recipes[name].hashed().items() if k != "concept"}
            same.setdefault(json.dumps(content, sort_keys=True), []).append(name)
            if m.input is not None:
                if (recipes[name].params.get("input") or {}).get("column") != m.input.column:
                    unread.append(name)
    out = [
        f"{len(names)} member recipes are identical once their names are removed: {names[:3]}"
        for names in same.values()
        if len(names) > 1
    ]
    if unread:
        out.append(f"{len(unread)} member recipes do not record their input column: {unread[:3]}")
    return out


async def records_step(loaded: LoadedSpec, root: Path, apr_values: dict, live_dsn: str) -> Step:
    """The recipes and identities `start_runs` would write, through its own checks on the live
    registry: a scratch database has every migration's rows while the live one may not."""
    recipes = recipe.book_recipes(loaded, apr_values)
    request = RunRequest(
        kind="book_test",
        spec_path=loaded.path,
        spec_hash=loaded.spec_hash,
        spec_blob=loaded.blob_sha or "",
        code_commit=provenance.head_commit(root),
        vintage="rehearsal",
        recipes=recipes,
    )
    identities = runner.book_identities(loaded)
    conn = await connect_with_codecs(live_dsn)
    try:
        await PostgresLedger._check_recipes(
            conn, request, identities, [f"book.{loaded.model.book}"]
        )
    finally:
        await conn.close()
    return Step(
        "records",
        recipe_failures(loaded, recipes),
        {"recipes": len(recipes), "identities": len(identities)},
    )


# --- step 2: the narrow run -------------------------------------------------------------------

_SUSPECT_YIELD_SQL = """
SELECT DISTINCT symbol FROM dividend_events_reconciled
WHERE symbol = ANY($1) AND ex_date >= $2 AND ex_date < $3
  AND greatest(yahoo_yield, ibkr_yield, dividend_yield) > $4
"""
_DIVIDEND_GAP_SQL = """
SELECT DISTINCT symbol FROM dividend_event_coverage_gap
WHERE symbol = ANY($1) AND gap_to >= $2 AND gap_from < $3
"""
_DELISTED_SQL = """
SELECT symbol FROM listing_end_current
WHERE symbol = ANY($1) AND last_session >= $2 AND last_session < $3
"""


def pick_names(
    symbols: Iterable[str], classes: Mapping[str, Iterable[str]]
) -> tuple[list[str], dict[str, int]]:
    """(names, how many of them are in each class): up to NAMES_PER_CLASS of every class, then any
    name, all in the order of their symbols' hashes. A class with no name raises."""

    def by_hash(names: Iterable[str]) -> list[str]:
        return sorted(set(names), key=lambda s: hashlib.sha256(s.encode()).hexdigest())

    members = {name: by_hash(found) for name, found in classes.items()}
    for name, found in members.items():
        if not found:
            raise ValueError(f"no {name} name in the universe: the narrow run cannot test one")
    chosen = {s for found in members.values() for s in found[:NAMES_PER_CLASS]}
    for symbol in by_hash(symbols):
        if len(chosen) >= NARROW_NAMES:
            break
        chosen.add(symbol)
    return sorted(chosen), {name: len(chosen & set(found)) for name, found in members.items()}


async def narrow_names(dsn: str, spec: FamilySpec) -> tuple[list[str], dict[str, int]]:
    symbols, inputs = await runner._universe(dsn, spec)
    start, end = (date.fromisoformat(d) for d in (spec.panel.start, spec.panel.end_exclusive))
    conn = await connect_with_codecs(dsn)
    try:
        delisted = await conn.fetch(_DELISTED_SQL, symbols, start, end)
        classes = {"delisted": [r["symbol"] for r in delisted]}
        if spec.panel.total_return is not None:
            suspect = spec.panel.total_return.suspect_yield
            split = await conn.fetch(_SUSPECT_YIELD_SQL, symbols, start, end, suspect)
            gaps = await conn.fetch(_DIVIDEND_GAP_SQL, symbols, start, end)
            classes["split"] = [r["symbol"] for r in split]
            classes["dividend_gap"] = [r["symbol"] for r in gaps]
    finally:
        await conn.close()
    if inputs is not None:  # a point-in-time universe says when each name entered
        months = {d: names for d, names in inputs.members_by_as_of.items() if start <= d < end}
        first = months[min(months)]
        classes["late_listed"] = sorted(set().union(*months.values()) - first)
    return pick_names(symbols, classes)


def nested_errors(value: Any, path: str = "evidence") -> list[str]:
    """Every `error` entry of an evidence record. The runner turns a failed disclosure into one
    and still ends `completed`."""
    if isinstance(value, Mapping):
        out = []
        if value.get("error"):
            out.append(f"{path}.error: {value['error']}")
        elif value.get("status") == "error":
            out.append(f"{path}.status: error")
        for key, item in value.items():
            out += nested_errors(item, f"{path}.{key}")
        return out
    if isinstance(value, list):
        return [e for i, item in enumerate(value) for e in nested_errors(item, f"{path}[{i}]")]
    return []


def split_failures(observed: Observed, *, total_return: bool) -> list[str]:
    if total_return and not observed.split_columns:
        return ["the narrow panel holds no split segment: its names do not test one"]
    return []


def _ended(status: str, evidence: dict) -> str:
    """Why a run did not complete; a static-size refusal's text holds real-return sizes, so only its
    stage is said."""
    static = "static_sizes" in evidence
    reason = evidence.get("refusal") or evidence.get("error") or evidence.get("stage")
    return f"the run ended {status}: {'static-size precondition' if static else reason}"


async def run_step(loaded: LoadedSpec, ctx: runner.RunContext, names: list[str]) -> Step:
    """run_book in real mode over `names`, judged on what the ledger stored."""
    observed = Observed()
    with substituted("narrow", _narrow_substitutions(names, observed)):
        result = await runner.run_book(loaded, ctx, mode="real")
    assert ctx.ledger is not None
    stored = await ctx.ledger.pinned_run(result["run_id"])
    if stored is None:
        return Step("narrow", ["the ledger holds no row for the run"])
    if stored.status != "completed":
        return Step("narrow", [_ended(stored.status, stored.evidence)])
    book, family = loaded.model, loaded.families[0].model
    failures = nested_errors(stored.evidence)
    failures += split_failures(observed, total_return=family.panel.total_return is not None)
    if stored.series is None:
        failures.append("the ledger holds no series for the run")
    info: dict[str, Any] = {
        "names": len(names),
        "shape": observed.shape,
        "split_columns": observed.split_columns,
        "snapshot_hash": stored.evidence["hashes"]["snapshot_hash"],
        "power": observed.power,
        "static_sizes": observed.static_sizes,
        "coverage_shortfalls": observed.shortfalls,
    }
    lambdas = ((stored.evidence.get("diagnostics") or {}).get("lambda") or {}).get("per_refit")
    if lambdas is not None:
        # A refit with no usable inner block keeps the largest lambda, and the walker does not say
        # which did: this count bounds the refits without cross-validation from above.
        info["refits"] = len(lambdas)
        info["refits_at_largest_lambda"] = lambdas.count(max(book.combiner.lambda_grid))
    return Step("narrow", failures, info)


# --- step 3: the read -------------------------------------------------------------------------

# The columns of a counted row that are never selected; their values are generated or stay null.
PEER_NULLS = ("d_s", "influence")
# select_books' counted rows with their metadata, sessions and lags only. A result number keeps
# whether it is null (split_missing_series reads that) and nothing else.
PEER_SQL = """
SELECT r.run_id::text AS run_id, c.name AS concept, c.is_control, c.control_expectation,
       r.kind, r.status, r.spec_path, r.spec_blob, r.code_commit, r.mode,
       r.concept_id::text AS concept_id, r.spec_hash, r.snapshot_hash, r.span_start,
       CASE WHEN r.decision_t IS NULL THEN NULL ELSE 0.0 END AS decision_t,
       CASE WHEN r.decision_p IS NULL THEN NULL ELSE 0.0 END AS decision_p,
       CASE WHEN r.gross_sharpe IS NULL THEN NULL ELSE 0.0 END AS gross_sharpe,
       s.sessions, NULL AS d_s, s.influence_sessions, NULL AS influence,
       s.influence_overlap_lags, s.influence_persistence_lags,
       r.evidence->'decision'->>'statistic' AS statistic
FROM research_run r
JOIN concept_registry c USING (concept_id)
LEFT JOIN research_run_series s USING (run_id)
WHERE r.vintage = $1 AND NOT (r.status = ANY($2::text[]))
  AND r.kind IN ('evidence', 'book_test', 'pod_book', 'subset_refit')
ORDER BY r.started_at, c.name
"""


class _ReachedStepM(Exception):
    pass


async def live_universe(dsn: str, vintage: str) -> tuple[list[dict], list[str], dict]:
    """(counted rows without a result, other counted vintages, select_books' APR values)."""
    apr = await _apr_values(dsn, select_books.APR_KEYS)
    uncharged = list(select_books.UNCHARGED_STATUSES)
    conn = await connect_with_codecs(dsn)
    try:
        rows = [dict(r) for r in await conn.fetch(PEER_SQL, vintage, uncharged)]
        others = await conn.fetch(select_books._OTHER_VINTAGES_SQL, vintage, uncharged)
    finally:
        await conn.close()
    return rows, [r["vintage"] for r in others], apr


def fill_peers(rows: list[dict]) -> list[dict]:
    """The peer rows with a generated series on each one's own sessions."""
    out = []
    for k, row in enumerate(rows):
        rng = np.random.default_rng([PEER_NOISE_SEED, k])
        series = {
            name: None if row[dates] is None else rng.standard_normal(len(row[dates]))
            for name, dates in (("d_s", "sessions"), ("influence", "influence_sessions"))
        }
        out.append(row | series)
    return out


def _last_session(row: dict) -> date:
    return select_books._column(row)[0].max().item()


def _attesting_record(rows: list[dict], horizons: list[int], apr: dict) -> dict:
    """A StepM record that attests this universe, so a refusal left over is not the record's."""
    persistent = [r for r in rows if select_books.is_persistent(r)]
    battery, studentize = (
        (select_books.PERSISTENT_BATTERY, select_books.PERSISTENT_RECORD_STUDENTIZE[STUDENTIZE])
        if persistent
        else (select_books.ATTESTED_BATTERY, STUDENTIZE)
    )
    return {
        "synthetic": "rehearsal only, never a record",
        "battery": battery,
        "schema": "stepm_null_battery_v1",
        "complete": True,
        "sessions": select_books.REAL_SESSIONS,
        "failures": [],
        "stepm_sha256": select_books.stepm_source_sha256(bool(persistent), STUDENTIZE),
        "studentize": studentize,
        "fwer": float(apr["alpha.selection.stepm.fwer"]),
        "block_mean": float(apr["alpha.selection.stepm.block_mean_sessions"]),
        "persistent_attempts": len(persistent),
        "overlap_lags": sorted({r["influence_overlap_lags"] or 0 for r in persistent}),
        "max_persistence_lag": max(
            (r["influence_persistence_lags"] or 0 for r in persistent), default=0
        ),
        "horizons": sorted(set(horizons)),
    }


async def read_step(root: Path, scratch_dsn: str, live_dsn: str, vintage: str) -> Step:
    """The scratch row through select_books: read back by its own `_load`, then judged with the
    live universe's shape. Without a StepM record the one refusal is the missing record; with one
    that attests the universe, the report reaches StepM, which is never computed."""
    own, _, _, _ = await select_books._load(scratch_dsn, vintage)
    book = next((r for r in own if r["kind"] == "book_test"), None)
    if book is None or book["sessions"] is None:
        return Step("read", ["the scratch ledger holds no stored series for the book"])
    peers, others, apr = await live_universe(live_dsn, vintage)
    if peers and set(peers[0]) != set(book):
        moved = sorted(set(peers[0]) ^ set(book))
        return Step("read", [f"PEER_SQL's fields are not select_books' own: {moved}"])
    if any(row[column] is not None for row in peers for column in PEER_NULLS):
        raise RehearsalRefused("a peer row arrived with its real series")
    rows = fill_peers(peers) + own
    if broken := select_books.persistent_refusal(rows):  # no series to place on the calendar
        return Step("read", broken)
    with_series = [r for r in rows if r["sessions"] is not None]
    horizons, _, _ = select_books.attempt_universe(with_series, root)

    # The declaration: each horizon ends where its peers do, and the book is named when it does not.
    ends: dict[int, date] = {}
    for row, horizon in zip(with_series, horizons, strict=True):
        if row["kind"] != "book_test" or row["spec_hash"] != book["spec_hash"]:
            ends[horizon] = max(ends.get(horizon, date.min), _last_session(row))
    book_horizon = horizons[next(k for k, r in enumerate(with_series) if r is book)]
    ends.setdefault(book_horizon, _last_session(book))
    named = None
    if _last_session(book) != ends[book_horizon]:
        named = (book["spec_hash"], _last_session(book))

    reached: dict[str, Any] = {}

    async def load(_dsn, _vintage):
        return rows, others, apr, vintage

    def stop(rows, matrix, *, horizons, **_):
        reached.update(
            attempts=len(rows),
            persistent=sum(select_books.is_persistent(r) for r in rows),
            horizons={str(h): horizons.count(h) for h in sorted(set(horizons))},
        )
        raise _ReachedStepM

    async def refusals(battery: str | None) -> list[str]:
        report = await select_books.build_report(
            scratch_dsn,
            vintage,
            battery,
            diagnostic=False,
            declared_n_looks=len(rows),
            last_sessions=ends,
            studentize=STUDENTIZE,
            last_session_attempt=named,
        )
        return report["refusals"]

    failures: list[str] = []
    with (
        tempfile.TemporaryDirectory() as directory,
        substituted("read", {"select_books._load": load, "select_books.run_stepm": stop}),
    ):
        record = Path(directory) / "SYNTHETIC-never-a-record.json"
        record.write_text(json.dumps(_attesting_record(with_series, horizons, apr)))
        found = await refusals(None)
        if found != ["no StepM null-battery record (--battery)"]:
            failures.append(f"without a StepM record the read refuses on: {found}")
        try:
            failures.append(f"the attested read refuses: {await refusals(str(record))}")
        except _ReachedStepM:
            pass
    return Step("read", failures, reached)


# --- step 4: full width -----------------------------------------------------------------------


async def preflight_memory(book: BookSpec, family: FamilySpec, ctx: runner.RunContext) -> dict:
    """The refusal a ridge_multi run meets before its ledger row: `run_book`'s shape bound and
    budget on the real universe, at the context's workers and floor."""
    configs = await runner.preflight_member_memory(family, ctx)
    memories = {m.name: runner._member_memory(family, m, configs) for m in family.members}
    n, m, basis = await runner._preflight_book_shape(family, ctx, memories)
    block = runner._book_memory_budget(
        book,
        n,
        m,
        len(family.members),
        family.panel.bars_per_session,
        family.span_horizon,
        ctx,
        s0_names=basis["universe"],
        s0_read=(basis["chunk"], basis["column_block"]),
    )
    return {
        "shape": block["shape"],
        "workers": block["workers"],
        "estimated_peak_gib": round(block["estimated_peak_bytes"] / 2**30, 2),
        "mem_available_gib": round(block["mem_available_bytes"] / 2**30, 2),
        "floor_gib": ctx.mem_floor_gib,
        "refused": block["refused"],
    }


async def full_step(loaded: LoadedSpec, ctx: runner.RunContext) -> Step:
    """The run's memory budget, its own S0 and every member input at full width. Inputs only: no
    residual, forward return or statistic is computed. A book that does not fit stops before S0."""
    observed, family = Observed(), loaded.families[0].model
    info: dict[str, Any] = {}
    if run_spec._ridge_multi(loaded):
        info["memory"] = await preflight_memory(loaded.model, family, ctx)
        if info["memory"]["refused"]:
            return Step("full", [f"memory refused before the ledger: {info['memory']}"], info)
    judge = {"snapshot._coverage": recording_coverage(snapshot._coverage, observed)}
    with substituted("full", judge):
        panel, digest, _, _ = await runner._load_panel(family, ctx)
        failures = list(observed.shortfalls)
        unpriced = ~np.isfinite(panel.close)
        members = [m for m in family.members if m.input is not None and not m.blanked]
        for m in members:
            try:
                present = np.isfinite(runner.member_input(family, m, panel, None))  # type: ignore[arg-type]
            except Exception as error:  # noqa: BLE001 - every member is read before the step fails
                failures.append(f"member {m.name}: {type(error).__name__}: {error}")
                continue
            finally:
                runner._evict_member_index(panel, m.name)
            if not present.any():
                failures.append(f"member {m.name}: no finite input cell")
            elif (present & unpriced).any():
                failures.append(f"member {m.name}: an input on a cell with no close")
    info |= {
        "shape": [len(panel.timestamps), len(panel.symbols)],
        "split_columns": len(runner._segment_starts(panel)),
        "snapshot_hash": digest,
        "window_availability": panel.manifest.get("window_availability"),
        "window_price": panel.manifest.get("window_price"),
        "members_read": len(members),
        "members_blanked": [m.name for m in family.members if m.blanked],
    }
    return Step("full", failures, info)


# --- the rehearsal ----------------------------------------------------------------------------


def closure(loaded: LoadedSpec) -> tuple[str, ...]:
    """Every first-party module the run, the read and this tool reach, with no I/O boundary. The
    family and battery modules are imported by name, which the walker cannot see: entries."""
    entries = {
        "scripts.research.run_spec",
        "scripts.research.select_books",
        "scripts.research.rehearse_book",
    }
    for family in loaded.families:
        module = runner.family_module(family.model)
        entries |= {module.__name__, getattr(module, "NULL_BATTERY", module.__name__)}
    packages = ("src", "services", "scripts")
    return code_identity.import_closure(sorted(entries), packages=packages, io_boundary=())


async def _steps(
    root: Path, loaded: LoadedSpec, work: Path, live_dsn: str, through: str
) -> AsyncIterator[Step]:
    """The steps in order; a caller that stops iterating stops the rehearsal."""
    apr = await run_spec._apr(live_dsn) | await _apr_values(live_dsn, [MEM_FLOOR_KEY, WORKERS_KEY])
    if not apr[WORKERS_KEY]:
        raise RehearsalRefused(f"{WORKERS_KEY} is not set")
    yield await records_step(loaded, root, _recipe_apr(apr), live_dsn)
    if through == "records":
        return
    make = functools.partial(run_context, loaded, root, apr, live_dsn=live_dsn)
    with scratch_database() as scratch, tempfile.TemporaryDirectory(dir=work) as directory:
        ctx = make(ledger=scratch_ledger(scratch), work=Path(directory))
        names, classes = await narrow_names(live_dsn, loaded.families[0].model)
        step = await run_step(loaded, ctx, names)
        step.info["classes"] = classes
        yield step
        yield await read_step(root, scratch, live_dsn, ctx.budget.vintage_id)
    if through == "narrow":
        return
    with tempfile.TemporaryDirectory(dir=work) as directory:
        ctx = make(ledger=None, work=Path(directory), workers=int(apr[WORKERS_KEY]))
        yield await full_step(loaded, ctx)


async def rehearse(
    root: Path, loaded: LoadedSpec, work: Path, out: Path, live_dsn: str, through: str
) -> dict:
    """Run the steps, write the record under `out` and return it."""
    closure_key = code_identity.code_key(closure(loaded), io_boundary=())
    done: dict[str, dict] = {}
    failures: list[str] = []
    steps = _steps(root, loaded, work, live_dsn, through)
    try:
        async for step in steps:
            done[step.name] = step.info
            failures += [f"{step.name}: {f}" for f in step.failures]
            print(f"{step.name}: {'FAILED' if step.failures else 'ok'}", flush=True)
            if step.failures:
                break
    except (Exception, SystemExit) as error:  # noqa: BLE001 - any error is a failed rehearsal
        traceback.print_exc()
        at = STEPS[min(len(done), len(STEPS) - 1)]
        failures.append(f"{at}: {type(error).__name__}: {error}")
    finally:
        await steps.aclose()
    record = {
        "schema": SCHEMA,
        "book": loaded.model.book,
        "spec_path": loaded.path,
        "spec_hash": loaded.spec_hash,
        "closure_key": closure_key,
        "commit": provenance.head_commit(root),
        "finished_at": format_iso_ts(datetime.now(UTC)),
        "passed": not failures and set(done) == set(STEPS),
        "failures": failures,
        "steps": done,
        "substitutions": [s.name for s in SUBSTITUTIONS],
        "not_rehearsed": list(NOT_REHEARSED),
        "peak_rss_gib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2, 3),
    }
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{loaded.model.book}_{closure_key[:16]}.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(f"wrote {path}", flush=True)
    return record


async def _main(args: argparse.Namespace) -> int:
    root = provenance.repo_root(Path.cwd())
    if root != ROOT:
        raise RehearsalRefused(f"run from the checkout the code is in ({ROOT}), not {root}")
    live = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    db, _ = _harness()
    if live.startswith(db.TEST_CLUSTER):
        raise RehearsalRefused("the inputs are read from the live database, not the test cluster")
    live = read_only(live)
    await _require_read_only(live)
    loaded = load_spec_from_head(root, args.spec)
    if not isinstance(loaded.model, BookSpec):
        raise RehearsalRefused(f"{args.spec} is not a book spec")
    work = Path(args.work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    with run_spec._blas_pin(run_spec._ridge_multi(loaded)):
        record = await rehearse(root, loaded, work, root / RECORD_DIR, live, args.through)
    for failure in record["failures"]:
        print(f"FAILED {failure}", file=sys.stderr)
    return 1 if record["failures"] else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").split("\n\n")[0], allow_abbrev=False
    )
    parser.add_argument("--spec", required=True, help="repo-relative book spec path")
    parser.add_argument(
        "--work-dir",
        required=True,
        help="a disk volume for the snapshots and the member store (about 180 GB for `full`)",
    )
    parser.add_argument("--through", choices=("records", "narrow", "full"), default="full")
    return parser


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(_parser().parse_args())))
