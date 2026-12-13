"""Determinism sample re-check of a recorded IC sweep, 1d or intraday (ledger 2026-11-27a; design
note logs/lead/design-ic-sweep-recheck.md, lead e2 2026-12-03; `--tf`, plan
docs/plans/2026-12-04-post-alltf-ic-sequence.md piece 2).

Read-only. It recomputes a deterministic sample of whole recorded fetch blocks with the recorded
code and compares two things exactly against what the ledger stored:

1. panels: `panels_digest` of the rebuilt 1d session equals the `panels` field of every recorded
   block's spec blob;
2. cells: for every column of the sampled fetch blocks, at every recorded horizon and both
   directions, the series (`cell_series` of `session_rank_ic`) equals `research_run_series`
   (sessions as int64 days, values as float64) byte for byte, and a cell measured on one side
   only is a mismatch.

Whole fetch blocks, never lone columns: `session_rank_ic` ranks the columns finite on every name
together, so a column measured inside another block could in principle move a last bit. The
blocks are `feature_blocks(admitted names, alpha.ic.feature_block_columns)` exactly as the
recorder formed them. The sample is `sample_blocks`: the k blocks with the smallest
sha256("<index>:<run_group of the first horizon's long block>"), printed before any compute.

The measurement code must be the recorded code: run it with PYTHONPATH set to a clean worktree
detached at the blocks' `code_commit`; the script refuses when an imported measurement module
resolves outside that worktree or the worktree's HEAD is not the recorded commit:

    PYTHONPATH=/home/bg/dev/indicagent-wt-sweep setsid -f nice -n 10 .venv/bin/python \\
        /home/bg/dev/indicagent/scripts/research/determinism/ic_sweep_recheck.py \\
        --worktree /home/bg/dev/indicagent-wt-sweep --code-commit <sha> --blocks 3

`--tf` (default 1d; 1h, 15m, 5m) picks the recorded sweep: only blocks whose spec path is
`<prefix>/<tf>_h...` are read, every block's `tf` must equal it, and an intraday block's
`min_bar_fraction` must equal APR's (a 1d block carries none). The 1d path is unchanged. An
intraday sweep is recomputed by one call of the recorded recorder's own `measure_chunked` over the
sampled fetch blocks, which must re-split into exactly those blocks (the session mean of the
per-bar rank IC, whole-session time chunks), and compared the same way, cell by cell, with that
call's panels digest; the recompute reads bars and features, never a stored series.

`--features a,b` (todo 771) rechecks a record the recorder made with `--features`: the columns are
narrowed the same way before the fetch blocks are formed, and only the recorded blocks whose columns
all lie in the list are read, since another record can share the commit and timeframe.

`--replay-head` (todo 746, the K-head proof): `--worktree` may be at a LATER commit than `--code-commit`,
which must be an ancestor of the worktree's HEAD (clean tree); every `src.*` and `services.*` module
loaded must resolve inside the worktree. The rest is unchanged, so the same records are replayed under
newer code, and a difference is the newer code's. `--exclude-columns FILE` and `--exclude-anchored`
drop admitted columns the newer code adds (one name per line, or the registry's anchored members
that the record's era refused): each must be admitted now and absent from the record, and the kept
set must then pass the recorded-layout test below. `--features-digest` (1d only) also fetches every
admitted column, recomputes the record's `features` digest and requires it equal, which separates
input drift from code drift. Exit 2 and exit 3 are failures of the proof, never passes.

It writes one JSON report and nothing else: no ledger, APR or research_run write. Exit 0 when
every comparison is equal, 1 on any mismatch, 2 on a refusal before compute, 3 on any other error (a traceback is
never read as a mismatch). A heavy job (it
builds the whole panel of its tf): scripts/ops/heavy_jobs.txt lists it; start it after host_gate.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import subprocess
import sys
import time
import traceback
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

TF = "1d"  # the default clock
INTRADAY_TFS = ("1h", "15m", "5m")
TFS = (TF, *INTRADAY_TFS)  # argparse choices: read before the recorded code is imported
VERDICT_EQUAL = "equal"


class Refusal(Exception):
    """A precondition failed before any compute: nothing was compared."""


@dataclasses.dataclass(frozen=True)
class RecordedBlock:
    """One recorded sweep block (tf, horizon, direction) as the ledger holds it."""

    horizon: int
    direction: str
    spec_hash: str
    blob: Mapping[str, Any]
    code_commit: str
    run_group: str
    cells: Mapping[str, tuple[np.ndarray, np.ndarray]]  # feature -> (sessions [D], values f8)


def sample_blocks(n_blocks: int, run_group: str, k: int) -> list[int]:
    """The k fetch-block indices with the smallest sha256("<index>:<run_group>"), ascending. A pure
    function of the recorded run_group, so the sample is fixed before any value is seen."""
    if not 0 < k <= n_blocks:
        raise ValueError(f"cannot sample {k} of {n_blocks} blocks")
    ranked = sorted(
        range(n_blocks), key=lambda i: hashlib.sha256(f"{i}:{run_group}".encode()).hexdigest()
    )
    return sorted(ranked[:k])


def require_inside(modules: Iterable[ModuleType], worktree: Path) -> None:
    """Refuse unless every module's file lies inside the worktree (the recorded code)."""
    root = worktree.resolve()
    outside = [
        f"{m.__name__} ({m.__file__})"
        for m in modules
        if m.__file__ is None or not Path(m.__file__).resolve().is_relative_to(root)
    ]
    if outside:
        raise Refusal(f"modules outside {root}: {outside}")


def modules_outside(worktree: Path, modules: Mapping[str, Any] | None = None) -> list[str]:
    """Loaded `src.*` and `services.*` modules whose file is outside the worktree. A namespace
    package (no `__file__`) is skipped: it holds no code of its own."""
    root = worktree.resolve()
    loaded = sys.modules if modules is None else modules
    outside = []
    for name, module in sorted(loaded.items()):
        if name.split(".")[0] not in ("src", "services"):
            continue
        file = getattr(module, "__file__", None)
        if file is not None and not Path(file).resolve().is_relative_to(root):
            outside.append(f"{name} ({file})")
    return outside


def apply_exclusions(
    names: Sequence[str], excluded: Iterable[str], measured: set[str]
) -> list[str]:
    """`names` without the excluded columns. Refuses an excluded name that is not admitted now or
    that the record holds: an exclusion may only remove a column the newer code adds."""
    drop = set(excluded)
    absent = sorted(drop - set(names))
    if absent:
        raise Refusal(f"excluded columns not among the admitted: {absent[:10]}")
    recorded = sorted(drop & measured)
    if recorded:
        raise Refusal(f"excluded columns the record holds: {recorded[:10]}")
    return [n for n in names if n not in drop]


def anchored_columns(rec: ModuleType, names: Sequence[str]) -> list[str]:
    """The admitted columns that are anchored members of the registry: the 26 that commit 1f3291c71
    admitted after the 2026-12-06 record."""
    registry = rec.default_registry()
    out = []
    for name in names:
        try:
            if registry.is_anchored_member(name):
                out.append(name)
        except Exception:  # noqa: BLE001  a name the registry does not know is not anchored
            continue
    return out


def recorded_identity(blocks: Sequence[RecordedBlock]) -> dict[str, Any]:
    """The values every block must share (one commit, one panels digest, one floor and oos), the
    reference run_group (the smallest horizon's long block) and the horizons. Refuses a
    disagreement or a missing (horizon, direction) block."""
    if not blocks:
        raise Refusal("no recorded block")

    def one(field: str, values: Iterable[Any]) -> Any:
        distinct = set(values)
        if len(distinct) != 1:
            raise Refusal(f"recorded blocks disagree on {field}: {sorted(map(str, distinct))}")
        return distinct.pop()

    horizons = sorted({b.horizon for b in blocks})
    have = {(b.horizon, b.direction) for b in blocks}
    want = {(h, d) for h in horizons for d in ("long", "short")}
    if have != want or len(blocks) != len(want):
        raise Refusal(f"recorded blocks are not one per (horizon, direction): {sorted(have)}")
    ref = next(b for b in blocks if b.horizon == horizons[0] and b.direction == "long")
    return {
        "code_commit": one("code_commit", (b.code_commit for b in blocks)),
        "panels": one("panels", (b.blob["panels"] for b in blocks)),
        "min_names": one("min_names", (b.blob["min_names"] for b in blocks)),
        "oos_start": one("oos_start", (b.blob["oos_start"] for b in blocks)),
        "tf": one("tf", (b.blob["tf"] for b in blocks)),
        "horizons": horizons,
        "run_group": ref.run_group,
    }


def recorded_features(blocks: Sequence[RecordedBlock]) -> str | None:
    """The `features` digest every block's blob holds (one value), or a refusal."""
    distinct = {b.blob.get("features") for b in blocks}
    if len(distinct) != 1 or None in distinct:
        raise Refusal(
            f"recorded blocks do not share one features digest: {sorted(map(str, distinct))}"
        )
    return distinct.pop()


def require_tf(blocks: Sequence[RecordedBlock], tf: str, min_bar_fraction: float | None) -> None:
    """Refuse unless every block was recorded on `tf` with the floor of that clock: a 1d block
    carries no `min_bar_fraction`, an intraday block carries exactly `min_bar_fraction` (APR's).
    So a 1d record is never rechecked as intraday, nor the reverse."""
    other = sorted({str(b.blob.get("tf")) for b in blocks} - {tf})
    if other:
        raise Refusal(f"recorded blocks on tf {other}, not the requested {tf}")
    floors = {b.blob.get("min_bar_fraction") for b in blocks}
    if tf == TF:
        if floors != {None}:
            raise Refusal(f"a 1d block carries an intraday floor: {sorted(map(str, floors))}")
    elif floors != {min_bar_fraction}:
        raise Refusal(
            f"recorded min_bar_fraction {sorted(map(str, floors))} is not APR's {min_bar_fraction}"
        )


def select_features(blocks: Sequence[RecordedBlock], features: set[str]) -> list[RecordedBlock]:
    """The blocks of a --features record: every column of the block lies in the list."""
    picked = [b for b in blocks if set(b.blob["feature_names"]) <= features]
    if not picked:
        raise Refusal("no recorded block lies within --features")
    return picked


def admitted_names(rec: ModuleType, session_names: Sequence[str], concepts: set[str]) -> list[str]:
    """The recorder's measured column list, in its order: registered names minus the refused."""
    registered = [n for n in session_names if n in concepts]
    refused = rec._inadmissible(registered, rec.default_registry())
    return [n for n in registered if n not in refused]


def _compare(recomputed: Any, stored: tuple[np.ndarray, np.ndarray] | None) -> str:
    if recomputed is None and stored is None:
        return VERDICT_EQUAL
    if recomputed is None:
        return "recorded_only"
    if stored is None:
        return "recomputed_only"
    days = np.asarray(recomputed.sessions, dtype="datetime64[D]").astype("<i8")
    stored_days = np.asarray(stored[0], dtype="datetime64[D]").astype("<i8")
    same = days.tobytes() == stored_days.tobytes() and (
        np.asarray(recomputed.values, dtype="<f8").tobytes()
        == np.asarray(stored[1], dtype="<f8").tobytes()
    )
    return VERDICT_EQUAL if same else "differs"


def _sampled(
    rec: ModuleType,
    session: Any,
    blocks: Sequence[RecordedBlock],
    names: Sequence[str],
    k: int,
    announce: Any,
    admitted_count: int | None = None,
) -> tuple[dict[str, Any], list[tuple[str, ...]], list[int], int, list[str]]:
    """(identity, fetch blocks, sampled indices, block width, unrecorded admitted columns): the admitted set must be the
    recorded one exactly, and the sample is announced before any compute. Shared by both clocks.

    `admitted_count` is the recorded admitted-column count (n_looks bound / (2 x horizons)). An
    admitted column with no recorded cell is accepted only when the admitted set is exactly that
    size: the recorder's list held columns it could not measure, so the layout is the recorded
    one, and a sampled block that now measures such a column fails as `recomputed_only`. Without
    it every unrecorded column is refused.
    """
    ident = recorded_identity(blocks)
    measured = set().union(*(b.blob["feature_names"] for b in blocks))
    # The fetch blocks are rebuilt from today's concept rows and feature columns: a column or
    # concept added since the record shifts every later block, so the admitted set must be the
    # recorded one exactly (n_looks = 2 x admitted columns x horizons; a recorded admitted column
    # may have no cell when it was unmeasurable, which `admitted_count` accounts for).
    unknown = sorted(measured - set(names))
    if unknown:
        raise Refusal(f"recorded cells not in the admitted columns: {unknown[:10]}")
    added = sorted(set(names) - measured)
    layout_is_recorded = admitted_count is not None and len(names) == admitted_count
    if added and not layout_is_recorded:
        raise Refusal(
            f"{len(added)} admitted columns were not recorded (added since the record?): "
            f"{added[:10]}; the block layout would differ"
            + (
                f" ({len(names)} admitted, {admitted_count} recorded)"
                if admitted_count is not None
                else ""
            )
        )
    block_size = max(int(session.run.apr[rec._BLOCK_COLUMNS_KEY]), 1)
    fetch_blocks = rec.feature_blocks(list(names), block_size)
    picked = sample_blocks(len(fetch_blocks), ident["run_group"], k)
    announce(
        f"sample: blocks {picked} of {len(fetch_blocks)} (width {block_size}, run_group "
        f"{ident['run_group']}): {[list(fetch_blocks[i]) for i in picked]}"
    )
    return ident, fetch_blocks, picked, block_size, added


def _report(
    ident: dict[str, Any],
    panels: str,
    picked: list[int],
    n_blocks: int,
    block_size: int,
    cells: list[dict[str, Any]],
    t0: float,
    features: str | None = None,
    recorded_features_digest: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    bad = [c for c in cells if c["verdict"] != VERDICT_EQUAL]
    features_equal = features is None or features == recorded_features_digest
    return {
        "ok": panels == ident["panels"] and features_equal and not bad,
        "panels": {"recorded": ident["panels"], "recomputed": panels},
        "identity": ident,
        "sample": {"blocks": picked, "of": n_blocks, "width": block_size},
        "cells_compared": len(cells),
        "mismatches": bad,
        "cells": cells,
        "compute_seconds": round(time.monotonic() - t0, 1),
        **(
            {}
            if features is None
            else {"features_digest": {"recorded": recorded_features_digest, "recomputed": features}}
        ),
        **extra,
    }


def recheck(
    rec: ModuleType,
    session: Any,
    blocks: Sequence[RecordedBlock],
    names: Sequence[str],
    k: int,
    oos_start: datetime,
    announce: Any = print,
    admitted_count: int | None = None,
    check_features: bool = False,
) -> dict[str, Any]:
    """Recompute the sampled fetch blocks on `session` (the rebuilt 1d session at the recorded
    code) and compare with the recorded blocks. Returns the report; `report["ok"]` is the verdict.
    With `check_features` every admitted column is also fetched and the record's `features`
    digest recomputed (as the recorder formed it) and required equal.
    """
    ident, fetch_blocks, picked, block_size, added = _sampled(
        rec, session, blocks, names, k, announce, admitted_count
    )
    ctx = session.ctx
    t0 = time.monotonic()
    panels = rec.panels_digest(ctx.grid, ctx.panels)
    by_key = {(b.horizon, b.direction): b for b in blocks}
    sessions = ctx.grid.timestamps.astype("datetime64[D]")
    exists = rec.existing_rows(ctx.grid.valid_grid(), ctx.present)
    min_names = int(ident["min_names"])
    targets = {h: ctx.stack(h).targets for h in ident["horizons"]}  # once, as measure() does
    cells: list[dict[str, Any]] = []
    # Every unrecorded column is recomputed whether or not a sampled block holds it: each must
    # measure nothing at every horizon and direction (a stored cell is absent), else it is a
    # `recomputed_only` mismatch. That is what makes the count-only layout test sound.
    to_compute = [(index, fetch_blocks[index]) for index in picked]
    to_compute += [(f"added-{i}", b) for i, b in enumerate(rec.feature_blocks(added, block_size))]
    for index, block in to_compute:
        grid = session.fetch(block)
        for horizon in ident["horizons"]:
            ic = rec.session_rank_ic(grid, targets[horizon], exists, min_names=min_names)
            for j, name in enumerate(block):
                for direction in ("long", "short"):
                    series = rec.cell_series(
                        sessions, ic[:, j], direction=direction, oos_start=oos_start
                    )
                    stored = by_key[(horizon, direction)].cells.get(name)
                    cells.append(
                        {
                            "block": index,
                            "feature": name,
                            "horizon": horizon,
                            "direction": direction,
                            "verdict": _compare(series, stored),
                        }
                    )
    features = recorded = None
    if check_features:
        recorded = recorded_features(blocks)
        digests: dict[str, str] = {}
        for block in fetch_blocks:
            grid = session.fetch(block)
            for i, name in enumerate(block):
                digests[name] = rec.column_digest(name, grid[:, :, i])
        features = rec.features_digest(digests, ctx.present)
    return _report(
        ident,
        panels,
        picked,
        len(fetch_blocks),
        block_size,
        cells,
        t0,
        features=features,
        recorded_features_digest=recorded,
    )


def recheck_intraday(
    rec: ModuleType,
    session: Any,
    blocks: Sequence[RecordedBlock],
    names: Sequence[str],
    k: int,
    oos_start: datetime,
    min_bar_fraction: float,
    announce: Any = print,
    admitted_count: int | None = None,
) -> dict[str, Any]:
    """The intraday counterpart of `recheck`: one call of the recorded recorder's own
    `measure_chunked` over the sampled fetch blocks' columns, which it splits back into exactly
    those blocks (refused otherwise, so each column is ranked beside the columns the record's
    was), and every cell of every recorded (horizon, direction) is compared with the stored
    series. The panels digest is the one that call computes, as the recorder's was. Every admitted
    column with no recorded cell is recomputed too and must measure nothing (a `recomputed_only`
    mismatch otherwise), which makes the count-only layout test sound here as on 1d."""
    ident, fetch_blocks, picked, block_size, added = _sampled(
        rec, session, blocks, names, k, announce, admitted_count
    )
    t0 = time.monotonic()
    sampled = [tuple(fetch_blocks[i]) for i in picked]
    columns = [name for block in sampled for name in block]
    if [tuple(b) for b in rec.feature_blocks(columns, block_size)] != sampled:
        raise Refusal(f"the sampled blocks {sampled} do not re-split into themselves")
    m = rec.measure_chunked(session, set(columns), int(ident["min_names"]), min_bar_fraction)
    if list(m.names) != columns:  # after compute, so an error (exit 3), not a refusal
        raise RuntimeError(f"recomputed columns {list(m.names)}, not the sampled {columns}")
    block_of = {name: index for index, block in zip(picked, sampled) for name in block}
    cells: list[dict[str, Any]] = []
    for horizon in ident["horizons"]:
        for direction in rec.DIRECTIONS:
            series, _unmeasured = rec.measured_cells(
                m, horizon, direction=direction, oos_start=oos_start
            )
            stored = next(b for b in blocks if (b.horizon, b.direction) == (horizon, direction))
            cells.extend(
                {
                    "block": block_of[name],
                    "feature": name,
                    "horizon": horizon,
                    "direction": direction,
                    "verdict": _compare(series.get(name), stored.cells.get(name)),
                }
                for name in columns
            )
    if added:
        extra = rec.measure_chunked(session, set(added), int(ident["min_names"]), min_bar_fraction)
        for horizon in ident["horizons"]:
            for direction in rec.DIRECTIONS:
                series, _unmeasured = rec.measured_cells(
                    extra, horizon, direction=direction, oos_start=oos_start
                )
                cells.extend(
                    {
                        "block": "added",
                        "feature": name,
                        "horizon": horizon,
                        "direction": direction,
                        "verdict": _compare(series.get(name), None),
                    }
                    for name in added
                )
    return _report(
        ident,
        m.panels_key,
        picked,
        len(fetch_blocks),
        block_size,
        cells,
        t0,
        min_bar_fraction=min_bar_fraction,
    )


# ---------------------------------------------------------------------------
# Database and session (the thin edge; the logic above is tested on fixtures)
# ---------------------------------------------------------------------------

_RECORDED_SQL = """
SELECT r.spec_hash, r.spec_blob, r.code_commit, r.run_group::text, c.name, s.sessions, s.d_s
  FROM research_run r
  JOIN concept_registry c ON c.concept_id = r.concept_id
  LEFT JOIN research_run_series s ON s.run_id = r.run_id
 WHERE r.kind = 'evidence' AND r.mode = 'real' AND r.status = 'completed'
   AND r.code_commit = %s AND r.spec_path LIKE %s
"""


def read_recorded(conn: Any, code_commit: str, prefix: str, tf: str = TF) -> list[RecordedBlock]:
    with conn.cursor() as cur:
        cur.execute(_RECORDED_SQL, (code_commit, f"{prefix}/{tf}_h%"))
        rows = cur.fetchall()
    grouped: dict[str, dict[str, Any]] = {}
    for spec_hash, blob, commit, run_group, name, days, values in rows:
        entry = grouped.setdefault(
            spec_hash, {"blob": json.loads(blob), "commit": commit, "group": run_group, "cells": {}}
        )
        if days is not None:
            entry["cells"][name] = (
                np.asarray(days, dtype="datetime64[D]"),
                np.asarray(values, dtype=np.float64),
            )
    return [
        RecordedBlock(
            horizon=int(e["blob"]["horizon"]),
            direction=str(e["blob"]["direction"]),
            spec_hash=spec_hash,
            blob=e["blob"],
            code_commit=e["commit"],
            run_group=e["group"],
            cells=e["cells"],
        )
        for spec_hash, e in grouped.items()
    ]


def _require_worktree_at(worktree: Path, commit: str, replay_head: bool = False) -> str:
    """The worktree is at the recorded commit; with `replay_head`, at a descendant of it. Returns
    the HEAD that was judged (the report records it)."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(worktree), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    head = git("rev-parse", "HEAD")
    if replay_head:
        ancestor = subprocess.run(
            ["git", "-C", str(worktree), "merge-base", "--is-ancestor", commit, head],
            capture_output=True,
            text=True,
            check=False,
        )
        if ancestor.returncode == 1:
            raise Refusal(f"recorded commit {commit} is not an ancestor of {worktree} HEAD {head}")
        if ancestor.returncode != 0:
            raise Refusal(f"cannot judge ancestry of {commit} in {worktree}: {ancestor.stderr}")
    elif head != commit:
        raise Refusal(f"{worktree} is not at the recorded commit {commit}")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise Refusal(f"{worktree} has tracked changes")
    return head


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--worktree", type=Path, required=True, help="the recorded code, on PYTHONPATH"
    )
    parser.add_argument("--code-commit", required=True, help="the blocks' research_run.code_commit")
    parser.add_argument("--blocks", type=int, default=3, help="fetch blocks to recompute")
    parser.add_argument("--tf", choices=TFS, default=TF, help="the recorded sweep's clock")
    parser.add_argument(
        "--admitted-columns",
        type=int,
        default=None,
        help="the recorded admitted-column count (sweep-n-looks.txt admitted_columns); lets columns "
        "the recorder could not measure stand without a recorded cell",
    )
    parser.add_argument(
        "--features",
        type=lambda v: [f for f in v.split(",") if f],
        default=None,
        help="the --features list the record was made with (comma separated)",
    )
    parser.add_argument(
        "--replay-head",
        action="store_true",
        help="the worktree may be a descendant of --code-commit (the K-head proof, todo 746)",
    )
    parser.add_argument(
        "--exclude-columns",
        type=Path,
        default=None,
        help="file of admitted columns (one per line) the newer code adds and the record lacks",
    )
    parser.add_argument(
        "--exclude-anchored",
        action="store_true",
        help="exclude the anchored registry members not in the record (needs --replay-head)",
    )
    parser.add_argument(
        "--features-digest",
        action="store_true",
        help="1d only: fetch every admitted column and require the record's features digest",
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if (args.exclude_columns or args.exclude_anchored) and not args.replay_head:
        parser.error("--exclude-columns and --exclude-anchored need --replay-head")
    if args.features_digest and args.tf != TF:
        parser.error("--features-digest is 1d only (the intraday digest covers the sample)")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    tag = "" if args.tf == TF else f"{args.tf}_"
    out = args.out or Path(f"logs/lead/ic_sweep_recheck_{tag}{stamp}.json")
    intraday = args.tf != TF
    try:
        from services import ic_measure
        from services import ic_sweep_recorder as rec
        from src.intelligence.measure import session_ic
        from src.intelligence.research import ledger

        modules: tuple[ModuleType, ...] = (rec, ic_measure, session_ic, ledger)
        if intraday:
            try:
                from src.intelligence.measure import chunked
            except ImportError as error:
                raise Refusal(f"the code at {args.worktree} has no intraday path") from error
            modules = (*modules, chunked)
        require_inside(modules, args.worktree)
        if args.replay_head:
            outside = modules_outside(args.worktree)
            if outside:
                raise Refusal(f"loaded modules outside {args.worktree}: {outside[:10]}")
        if intraday and not hasattr(rec, "measure_chunked"):
            raise Refusal(f"the recorder at {args.worktree} has no intraday path")
        worktree_head = _require_worktree_at(args.worktree, args.code_commit, args.replay_head)
        dsn = rec.Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
        with rec.short_lived_conn(dsn) as conn:
            conn.autocommit = True
            blocks = read_recorded(conn, args.code_commit, ledger.SWEEP_SPEC_PATH_PREFIX, args.tf)
            if args.features:
                blocks = select_features(blocks, set(args.features))
            ident = recorded_identity(blocks)
            cfg = rec.load_config_service_sync(conn)
            missing = object()
            keys = {
                rec._OOS_START_KEY,
                rec._VINTAGE_KEY,
                rec.MIN_NAMES_KEY,
                *rec.apr_keys_read(args.tf),
            }
            if intraday:
                keys.add(rec.MIN_BAR_FRACTION_KEY)
            apr = {k: v for k in keys if (v := cfg.get_sync(k, missing)) is not missing}
            if intraday and rec.MIN_BAR_FRACTION_KEY not in apr:
                raise Refusal(f"APR has no {rec.MIN_BAR_FRACTION_KEY}")
            min_bar_fraction = float(apr[rec.MIN_BAR_FRACTION_KEY]) if intraday else None
            require_tf(blocks, args.tf, min_bar_fraction)
            oos_start = rec.parse_oos(apr[rec._OOS_START_KEY])
            if rec.format_iso_ts(oos_start) != ident["oos_start"]:
                raise Refusal(f"APR oos_start {oos_start} is not the recorded {ident['oos_start']}")
            if int(apr[rec.MIN_NAMES_KEY]) != int(ident["min_names"]):
                raise Refusal("APR min_names differs from the recorded floor")
            concepts = rec._concept_names(conn)
            if args.features:
                unknown = sorted(set(args.features) - concepts)
                if unknown:
                    raise Refusal(f"--features {unknown} have no feature concept row")
                concepts = set(args.features)
        measure_args = argparse.Namespace(
            symbols=None,
            start=None,
            # the recorder's own default table, read from its parser: the re-check names no table
            feature_table=rec._parse_args([]).feature_table,
            dry_run=True,
            allow_absent_digests=False,
            run_id=None,
        )
        t0 = time.monotonic()
        runner = rec.IcMeasure(measure_args, dsn)
        with runner.open_tf(apr, args.tf, oos_start) as session:
            session = dataclasses.replace(
                session,
                run=dataclasses.replace(session.run, horizons=tuple(ident["horizons"])),
            )
            build = round(time.monotonic() - t0, 1)
            names = admitted_names(rec, session.names, concepts)
            excluded: list[str] = []
            if args.exclude_columns:
                excluded += args.exclude_columns.read_text().split()
            measured = set().union(*(b.blob["feature_names"] for b in blocks))
            if args.exclude_anchored:
                excluded += [n for n in anchored_columns(rec, names) if n not in measured]
            if excluded:
                names = apply_exclusions(names, sorted(set(excluded)), measured)
            if intraday:
                report = recheck_intraday(
                    rec,
                    session,
                    blocks,
                    names,
                    args.blocks,
                    oos_start,
                    min_bar_fraction,
                    admitted_count=args.admitted_columns,
                )
            else:
                report = recheck(
                    rec,
                    session,
                    blocks,
                    names,
                    args.blocks,
                    oos_start,
                    admitted_count=args.admitted_columns,
                    check_features=args.features_digest,
                )
        if args.replay_head:  # modules imported lazily during the compute are judged too
            outside = modules_outside(args.worktree)
            if outside:
                raise Refusal(
                    f"modules loaded during compute outside {args.worktree}: {outside[:10]}"
                )
    except Refusal as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    stored = {(name, b.horizon, b.direction) for b in blocks for name in b.cells}
    compared = {(c["feature"], c["horizon"], c["direction"]) for c in report["cells"]}
    report |= {
        "recorded_cells": len(stored),
        "recorded_cells_compared": len(stored & compared),
        "panel_build_seconds": build,
        "worktree": str(args.worktree),
        "worktree_head": worktree_head,
        "replay_head": args.replay_head,
        "excluded_columns": sorted(set(excluded)),
    }
    if args.features:
        report["features"] = sorted(args.features)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=str))
    print(
        f"{'PASS' if report['ok'] else 'FAIL'}: panels "
        f"{'equal' if report['panels']['recorded'] == report['panels']['recomputed'] else 'DIFFER'}, "
        f"{report['cells_compared']} cells compared, {len(report['mismatches'])} mismatches; {out}"
    )
    return 0 if report["ok"] else 1


def _entry() -> int:
    """main() with an unexpected error mapped to exit 3: Python's own exit code for an uncaught
    exception is 1, which a caller would read as a mismatch."""
    try:
        return main()
    except Exception:  # noqa: BLE001  any error that is not a verdict or a refusal
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    sys.exit(_entry())
