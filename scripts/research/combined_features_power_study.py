"""The combined-feature book's power study (todo 442, plan 2 T18; prereg 9).

Through the guarded launcher only (BLAS pinned, the heavy slot, stage label `power_study`):

    bash scripts/ops/ic_sweep_launch.sh power-study <batch_worktree> - \\
        --grid <s0_grid.npz> --masks <mask_dir> --signal-share <ruled value> \\
        --work-dir <volume> --report <study.json> [--workers 1]

For each planted rank IC of the pre-registered grid, ascending, it calibrates the member plant
(T11) on T17's presence masks and runs the pre-registered replicates through the walker and
statistic of the counted run, curtailed at power `MIN_STUDY_POWER`. The first powered IC is
frozen: the study stops there and writes T18's power record (`generate_combined_feature_spec.
POWER_RECORD`), which the generator, `book_launch_check` and the battery head read. When no IC is
powered it writes the report only and exits 1: the numbers go to the lead (plan T18).

Nothing is reimplemented here: the book is the generator's own text for this member set and grid,
and the problem (mask unpacking, calibration, `MemberPowerProblem`) is `runner.
_member_power_problem` on a member store that holds availability only. Synthetic members on real
availability: no return, price or feature value is read, so no look is taken.

R1's vol is masked by T17's residual-bar availability and the target by its target mask, both with
S1 warm-up; both remain upper bounds, and the record carries the masks' own rules.

Exit 0 record written, 2 refused input, 4 no powered IC or a calibration that did not converge
(1 is a crash, 3 the launcher's refusal).
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import functools
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import threadpoolctl

sys.path.insert(0, ".")

from scripts.ops import extract_member_masks as masks  # noqa: E402
from scripts.research import generate_combined_feature_spec as gen  # noqa: E402
from scripts.research.run_spec import _apr  # noqa: E402
from services.batch_support.pool import make_worker_pool  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.intelligence.research import null_battery_combined_features as nb  # noqa: E402
from src.intelligence.research import power, runner, synthetic_members  # noqa: E402
from src.intelligence.research.families import combined_features  # noqa: E402
from src.intelligence.research.member_store import AVAILABILITY_FILE  # noqa: E402
from src.intelligence.research.spec import BookSpec, FamilySpec, parse_spec_text  # noqa: E402

GUARDED_STAGE = "power_study"
EXIT_REFUSED = 2
EXIT_STOPPED = 4  # apart from a crash (1): a stop goes to the lead as a design finding
# Pre-registered study constants (gate-defining, exempt from APR). The IC grid, replicate count,
# calibration panels and tolerance are the generator's (`PLANTED_IC_GRID`, `POWER`).
MIN_STUDY_POWER = 0.8  # prereg 9; lead ruling L4 2026-12-14
STUDY_SEED = 6_452_000  # plan 2 section 10: replicates seed + r, and the plant's loadings
STUDY_CALIBRATION_SEED = 6_453_000


class StudyRefused(RuntimeError):
    """An input the study will not run on."""


class StudyStopped(RuntimeError):
    """The study ran and cannot freeze an IC; the report holds the numbers."""


@dataclasses.dataclass(frozen=True)
class Inputs:
    member_set: nb.MemberSet
    projection_hash: str
    sessions: np.ndarray  # datetime64[ns]
    symbols: list[str]
    mask_dir: Path
    manifest: dict[str, Any]
    manifest_sha256: str


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def load_inputs(root: Path, grid: Path, mask_dir: Path) -> Inputs:
    """The member set, grid and T17 masks, each checked against what the others say about it."""
    member_path = root / nb.MEMBER_SET_PATH
    if not member_path.is_file():  # the plant would fall back to the legacy set without saying so
        raise StudyRefused(f"no member-set file {member_path}: run the resolver (T1) first")
    raw = json.loads(member_path.read_text())
    member_set = nb.MemberSet.from_json(raw)
    if member_set != nb.active_member_set():
        raise StudyRefused(f"{member_path} is not the member set this code's plant reads")
    pin = gen.member_set_pin(raw)
    sessions, symbols, _member, s0 = masks.load_grid(grid)
    manifest_path = mask_dir / "manifest.json"
    if not manifest_path.is_file():  # written last: absent means a partial extraction
        raise StudyRefused(f"no {manifest_path}: the mask extraction did not finish")
    manifest = json.loads(manifest_path.read_text())
    expected = {
        "member_set_sha256": _sha256(member_path),
        "grid_sha256": masks.grid_hash(sessions, symbols),
        "shape": [len(sessions), len(symbols)],
        "horizon": nb.HORIZON,
        "exit_wait_sessions": nb.TARGET_WINDOW["exit_wait_sessions"],
        "coverage_floor": nb.COVERAGE_FLOOR,
        "s0": s0,
    }
    wrong = [name for name, value in expected.items() if manifest.get(name) != value]
    wrong += [name for name in ("target_mask", "resid_bar_mask") if not manifest.get(name)]
    if wrong:
        raise StudyRefused(f"{manifest_path} does not fit the member set and grid: {wrong}")
    span = (gen.PANEL_START.isoformat(), gen.END_EXCLUSIVE.isoformat(), pin)
    built = (s0.get("start"), s0.get("end_exclusive"), s0.get("config_projection_hash"))
    if built != span:
        raise StudyRefused(f"the grid was built on {built}, the book's span and pin are {span}")
    for name in (*member_set.columns, masks.TARGET_NAME, masks.RESID_BAR_NAME):
        path = mask_dir / f"{name}{masks.MASK_SUFFIX}"
        if not path.is_file() or _sha256(path) != manifest["files"].get(name):
            raise StudyRefused(f"mask {path} is absent or is not the one the manifest names")
    return Inputs(member_set, pin, sessions, symbols, mask_dir, manifest, _sha256(manifest_path))


def _bit_rows(packed: np.ndarray, lo: int, hi: int, m: int) -> np.ndarray:
    """Rows [lo, hi) of a `masks.pack` bitstream of m columns, without unpacking the rest."""
    first, stop = lo * m, hi * m
    bits = np.unpackbits(packed[first // 8 : (stop + 7) // 8])
    return bits[first % 8 : first % 8 + stop - first].astype(bool).reshape(hi - lo, m)


def write_availability(
    mask_dir: Path, columns: Sequence[str], shape: tuple[int, int], out: Path, block_rows: int
) -> SimpleNamespace:
    """T17's per-column masks as a member store's availability file (`member_store.MemberStore.
    finish`'s layout, members in `columns` order), which is all `_member_power_problem` reads of
    a store."""
    n, m = shape
    k = len(columns)
    packed = [
        np.memmap(mask_dir / f"{c}{masks.MASK_SUFFIX}", dtype=np.uint8, mode="r") for c in columns
    ]
    bits = np.lib.format.open_memmap(
        out / AVAILABILITY_FILE, mode="w+", dtype=np.uint8, shape=(n, m, (k + 7) // 8)
    )
    for lo in range(0, n, block_rows):
        hi = min(lo + block_rows, n)
        block = np.empty((hi - lo, m, k), dtype=bool)
        for j, column in enumerate(packed):
            block[:, :, j] = _bit_rows(column, lo, hi, m)
        bits[lo:hi] = np.packbits(block, axis=2)
    bits.flush()
    return SimpleNamespace(shape=(n, m, k), directory=out)


def study_family(inputs: Inputs) -> FamilySpec:
    """The generator's family for this member set and grid: the universe and target the masks
    stand for. A grid built with another eligibility predicate is refused."""
    days = [d.item() for d in inputs.sessions.astype("datetime64[D]")]
    text, _book, _rules = gen.generate(
        inputs.member_set, inputs.projection_hash, days, None, gen.PLANTED_IC_GRID[0]
    )
    family = parse_spec_text(text)
    declared = family.panel.eligibility
    want = None if declared is None else declared.model_dump(mode="json")
    built = ((inputs.manifest.get("s0") or {}).get("membership") or {}).get("eligibility")
    if built != want:
        raise StudyRefused(f"the grid was built with eligibility {built}, the family's is {want}")
    return family


def study_book(inputs: Inputs, signal_share: float, planted_ic: float) -> tuple[BookSpec, int]:
    """(the study's book, E17's L): the generator's book for this member set and grid, so the
    combiner, construction and scoring are the counted spec's, at the study's seeds, share and IC.
    """
    days = [d.item() for d in inputs.sessions.astype("datetime64[D]")]
    _family, text, rules = gen.generate(
        inputs.member_set, inputs.projection_hash, days, None, smoke_planted_rank_ic=planted_ic
    )
    book = parse_spec_text(text)
    if not isinstance(book, BookSpec):
        raise StudyRefused("the generator did not write a book spec")
    study_power = book.power.model_copy(
        update={
            "signal_share": signal_share,
            "seed": STUDY_SEED,
            "calibration_seed": STUDY_CALIBRATION_SEED,
        }
    )
    return book.model_copy(update={"power": study_power}), rules.memory_sessions


def _check_resources(book: BookSpec, inputs: Inputs, work_dir: Path, workers: int) -> None:
    """Refuse before the hours: the calibration and power phases of the run's own memory estimate
    against MemAvailable, and the unpacked masks against the work volume's free space."""
    n, m, k = len(inputs.sessions), len(inputs.symbols), inputs.member_set.members
    ctx = runner.RunContext(
        root=work_dir,
        budget=runner.BudgetConfig("power_study", 1, 0.05),  # unread by the estimate
        workers=workers,
    )
    estimate = runner._book_memory_budget(book, n, m, k, 1, nb.HORIZON, ctx, after_s0=True)
    need = max(estimate["terms"]["calibration"], estimate["terms"]["power"])
    if need > estimate["mem_available_bytes"]:
        raise StudyRefused(
            f"{workers} worker(s) need {need / 2**30:.1f} GiB, "
            f"{estimate['mem_available_bytes'] / 2**30:.1f} available"
        )
    disk = n * m * (k + (k + 7) // 8 + 2)
    free = shutil.disk_usage(work_dir).free
    if disk > free:
        raise StudyRefused(
            f"the masks need {disk / 2**30:.1f} GiB under {work_dir}, {free / 2**30:.1f} free"
        )


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".tmp")
    partial.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    partial.replace(path)


def check_share(signal_share: float) -> None:
    """The record's own parser refuses a share it will not take (the smoke value or one outside
    (0, 1]), before the run rather than after it."""
    gen.PowerRecord.from_json(
        {"book": gen.BOOK, "signal_share": signal_share, "planted_rank_ic": gen.PLANTED_IC_GRID[0]}
    )


def run_study(
    inputs: Inputs,
    *,
    signal_share: float,
    log_vol_spread: float,
    bar: float,
    workers: int,
    work_dir: Path,
    record_path: Path,
    report_path: Path,
    provenance: dict[str, Any],
    pool_factory: Callable[[int], Any] | None,
) -> dict[str, Any]:
    """The ascending study. Writes `report_path` after every IC and `record_path` once, for the
    first powered IC; returns the record, or raises StudyStopped when there is none."""
    check_share(signal_share)
    # Under a spread above zero both forms run at every IC (which the market has is not known);
    # zero is the equal-volatility plant, one run.
    forms = [synthetic_members.VolPlant(f, log_vol_spread) for f in synthetic_members.VOL_FORMS]
    plants = forms if log_vol_spread > 0 else [None]
    if record_path.exists():
        raise StudyRefused(f"{record_path} exists: the study's IC is frozen, never rerun over it")
    book, memory_sessions = study_book(inputs, signal_share, gen.PLANTED_IC_GRID[0])
    family = study_family(inputs)
    plant = combined_features.make_plant(book.power, None, 1)
    block_rows = runner._store_block_rows(book, 1)
    combiner = runner._stored_combiner(
        runner._combiner(book, list(inputs.member_set.columns), 1, nb.HORIZON), block_rows
    )
    shape = (len(inputs.sessions), len(inputs.symbols))
    study: dict[str, Any] = {
        "book": gen.BOOK,
        "signal_share": signal_share,
        "log_vol_spread": log_vol_spread,
        "bar": bar,
        "min_power": MIN_STUDY_POWER,
        "replicates": book.power.replicates,
        "seed": STUDY_SEED,
        "calibration_seed": STUDY_CALIBRATION_SEED,
        "calibration_panels": book.power.calibration_panels,
        "calibration_tolerance": book.power.calibration_tolerance,
        "memory_sessions": memory_sessions,
        "members": inputs.member_set.members,
        "shape": list(shape),
        "scope": gen.power_scope(book, [family]),
        "mask_manifest_sha256": inputs.manifest_sha256,
        "mask_commit": inputs.manifest.get("commit"),
        "target_mask": inputs.manifest.get("target_mask"),
        "vol_mask": inputs.manifest["resid_bar_mask"],
        "workers": workers,
        **provenance,
        "grid": [],
    }
    work_dir.mkdir(parents=True, exist_ok=True)
    _check_resources(book, inputs, work_dir, workers)
    scratch = Path(tempfile.mkdtemp(prefix="power_study_", dir=work_dir))
    try:
        stored = write_availability(
            inputs.mask_dir, inputs.member_set.columns, shape, scratch, block_rows
        )
        target_mask, bar_mask = (
            _bit_rows(
                np.fromfile(inputs.mask_dir / f"{name}{masks.MASK_SUFFIX}", dtype=np.uint8),
                0,
                *shape,
            )
            for name in (masks.TARGET_NAME, masks.RESID_BAR_NAME)
        )
        panel = SimpleNamespace(
            timestamps=inputs.sessions, valid=np.ones(shape[0], dtype=bool), bars_per_session=1
        )
        for planted_ic in gen.PLANTED_IC_GRID:  # ascending: the first powered IC is the smallest
            book, _ = study_book(inputs, signal_share, planted_ic)
            results = {}
            for unequal in plants:
                label = f"IC {planted_ic}" + (f" {unequal.form}" if unequal else "")
                print(f"{label}: calibrating", flush=True)
                try:
                    problem, calibration = runner._member_power_problem(
                        book,
                        plant,
                        stored,  # type: ignore[arg-type]
                        bar_mask,
                        target_mask,
                        panel,  # type: ignore[arg-type]
                        bar,
                        combiner,
                        memory_sessions,
                        runner._horizon_rule(book),
                        inputs.sessions.astype("datetime64[D]"),
                        unequal=unequal,
                    )
                except ValueError as error:
                    study["grid"].append({"planted_rank_ic": planted_ic, "error": str(error)})
                    _write_json(report_path, study)
                    raise StudyStopped(f"{label}: {error}") from error
                print(f"{label}: plant {calibration.plant_coef:.6g}, replicates", flush=True)
                run = power.estimate_power(
                    problem,
                    replicates=book.power.replicates,
                    min_power=MIN_STUDY_POWER,
                    seed=STUDY_SEED,
                    workers=workers,
                    pool_factory=pool_factory,
                )
                d = run.decision
                print(
                    f"{label}: powered={d.powered} {d.passes}/{d.decided_after} "
                    f"in {run.seconds:.0f} s",
                    flush=True,
                )
                results[unequal.form if unequal else None] = {
                    **dataclasses.asdict(calibration),
                    **dataclasses.asdict(d),
                    "seconds": run.seconds,
                    "outcomes": [dataclasses.asdict(o) for o in run.outcomes],
                }
            powered = all(r["powered"] for r in results.values())  # the lower form decides
            entry = {"powered": powered, "forms": results} if plants[0] else results[None]
            study["grid"].append({"planted_rank_ic": planted_ic, **entry})
            _write_json(report_path, study)
            if powered:
                record = {**study, "planted_rank_ic": planted_ic}
                gen.PowerRecord.from_json(record)
                _write_json(record_path, record)
                return record
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    raise StudyStopped(
        f"no planted IC on {gen.PLANTED_IC_GRID} reaches power {MIN_STUDY_POWER}: the numbers go "
        "to the lead before anything else (plan T18)"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--grid", required=True, help="the S0 grid .npz (build_s0_grid.py)")
    parser.add_argument("--masks", required=True, help="extract_member_masks.py's --out directory")
    parser.add_argument(
        "--signal-share",
        type=float,
        required=True,
        help="the member plant's summed signal share (R16): a ruled value, no default",
    )
    parser.add_argument(
        "--log-vol-spread",
        type=float,
        required=True,
        help="spread of the names' log volatility: a measured value, 0 for equal volatility; "
        "above 0 both signal forms run and an IC is powered only if both are",
    )
    parser.add_argument("--work-dir", required=True, help="scratch volume for the unpacked masks")
    parser.add_argument("--report", required=True, help="the study's numbers, written per IC")
    parser.add_argument("--workers", type=int, default=1, help="power replicates in parallel")
    args = parser.parse_args(argv)
    masks.require_heavy_slot(Settings().guarded_stage, GUARDED_STAGE)
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    root = Path(__file__).resolve().parents[2]
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    apr = asyncio.run(_apr(dsn))
    budget_m = int(apr["alpha.research.budget_m"])
    alpha = float(apr["alpha.research.screen_alpha"])
    commit = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    try:
        check_share(args.signal_share)
        synthetic_members.VolPlant(synthetic_members.VOL_FORMS[0], args.log_vol_spread)
        inputs = load_inputs(root, Path(args.grid), Path(args.masks))
    except (StudyRefused, masks.MaskExtractionRefused, ValueError) as error:  # bad input
        print(f"REFUSED {error}", file=sys.stderr, flush=True)
        return EXIT_REFUSED
    try:
        with threadpoolctl.threadpool_limits(limits=1):  # as the counted run pins it
            record = run_study(
                inputs,
                signal_share=args.signal_share,
                log_vol_spread=args.log_vol_spread,
                bar=alpha / budget_m,
                workers=args.workers,
                work_dir=Path(args.work_dir),
                record_path=root / gen.POWER_RECORD,
                report_path=Path(args.report),
                provenance={
                    "commit": commit,
                    "power_code_key": power.power_code_key(),
                    "screen_alpha": alpha,
                    "budget_m": budget_m,
                },
                pool_factory=functools.partial(make_worker_pool, blas_threads_per_worker=1),
            )
    except StudyRefused as error:  # the record exists, or memory or disk is short
        print(f"REFUSED {error}", file=sys.stderr, flush=True)
        return EXIT_REFUSED
    except StudyStopped as error:
        print(f"STOPPED {error}", file=sys.stderr, flush=True)
        return EXIT_STOPPED
    print(f"RESULT planted_rank_ic={record['planted_rank_ic']} record={gen.POWER_RECORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
