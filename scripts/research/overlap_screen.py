"""How much of a candidate book member is already inside a held book, from inputs only
(head-quant skill, stage 2; todo 847).

The held members are the held spec's own, one at a time on the runner's member path (as
`stream_members` computes them, the membership mask included). A candidate is a residual-bar
member of another spec, computed on the held book's own panel from S1's bar residuals. Nothing
else is read: no target, no forward return, no write outside the work directory. The one database
read is the snapshot loader's check of the distribution rows, on a read-only connection.

On every `stride`-th session of the held book's declared tested span, over the names with a finite
candidate:

- the rank correlation with each held member (both are centred ranks, so Pearson on the names
  where both are finite);
- the spanned share: the share of the candidate's cross-sectional variance about its mean inside
  the linear span of the held members. A held value missing on a name sits at that member's mean
  over the candidate's names, about where the fitted combiner puts it (over its fitting cells). Its square root bounds
  the candidate's correlation with any weighting of the held members on that session;
- the same share for the candidate shuffled across names, the noise level on that session (about
  the held rank over the name count);
- the lag-1 persistence: the mean cross-sectional correlation of the candidate's ranks between
  consecutive sessions.

The book line treats the candidate's Sharpe as spread evenly over its variance, so only the
unspanned part adds: `sqrt(book^2 + member^2 * (1 - share))`. `STOP_SPANNED_SHARE` is the rule
written before any measurement: at or above it the candidate stops as a member of that book. A
later number is a new rule, written before a new measurement.

    .venv/bin/python -m scripts.research.overlap_screen --snapshot <panel_dir> [--json record]
    .venv/bin/python -m scripts.research.overlap_screen --smoke-panel <panel_dir> --stride 400
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import math
import resource
import sys
import tempfile
import warnings
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from scripts.research.book_power_screen import power
from scripts.research.earnings_premium_power import bar
from src.config.settings import get_settings
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import runner, transforms
from src.intelligence.research.evaluate import sub_period_masks
from src.intelligence.research.ledger import jsonable
from src.intelligence.research.panel import Panel
from src.intelligence.research.spec import FamilySpec, load_spec_from_file

STOP_SPANNED_SHARE = 0.75
RANK_TOL = 1e-10
PERMUTATION_SEED = 183
CLOSEST = 15
PERSISTENCE_ROWS = 256
RANK_EDGE = 0.5 + 1e-6
SPAN_KEYS = ("mean", "median", "p10", "p90", "null_mean", "overlap_bound")


class OverlapRefused(ValueError):
    """An input the screen will not measure."""


@dataclasses.dataclass(frozen=True)
class SessionOverlap:
    names: int
    rho: np.ndarray  # [members]; NaN where a member has no variance or fewer than three names
    spanned: float
    spanned_null: float


def _pearson(x: np.ndarray, y: np.ndarray, kept: np.ndarray, axis: int) -> np.ndarray:
    """Correlation along `axis` over the entries where `kept`, `x` and `y` being zero elsewhere;
    NaN where fewer than three entries are kept or either variance is zero."""
    count = kept.sum(axis=axis)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_x, mean_y = x.sum(axis=axis) / count, y.sum(axis=axis) / count
        var_x = (x * x).sum(axis=axis) / count - mean_x**2
        var_y = (y * y).sum(axis=axis) / count - mean_y**2
        cov = (x * y).sum(axis=axis) / count - mean_x * mean_y
        rho = cov / np.sqrt(var_x * var_y)
    return np.where((count >= 3) & (var_x > 0) & (var_y > 0), rho, np.nan)


def session_overlap(
    candidate: np.ndarray, held: np.ndarray, *, min_names: int, rng: np.random.Generator
) -> SessionOverlap | None:
    """None when fewer than `min_names` names carry a finite candidate, when the candidate is
    constant, or when no held member has a value on those names."""
    ok = np.isfinite(candidate)
    names = int(ok.sum())
    if names < min_names:
        return None
    c = np.asarray(candidate[ok], dtype=np.float64)
    c = c - c.mean()
    total = float(c @ c)
    if total == 0.0:
        return None
    values = np.asarray(held[ok], dtype=np.float64)
    present = np.isfinite(values)
    count = present.sum(axis=0)
    used = count > 0
    if not used.any():
        return None
    present_values = np.where(present, values, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        means = present_values.sum(axis=0) / count
    filled = np.where(present, values - means, 0.0)
    rho = _pearson(filled, np.where(present, c[:, None], 0.0), present, axis=0)
    rho = np.where(count >= min_names, rho, np.nan)  # fewer names than the session's floor
    span = filled if used.all() else filled[:, used]
    left, singular, _ = np.linalg.svd(span, full_matrices=False)
    basis = left[:, singular > singular[0] * RANK_TOL]

    def share(vector: np.ndarray) -> float:
        projected = basis @ (basis.T @ vector)
        return float(projected @ projected / total)

    return SessionOverlap(names, rho, share(c), share(c[rng.permutation(names)]))


def persistence(candidate: np.ndarray) -> float | None:
    """Mean lag-1 cross-sectional correlation of the ranks over every consecutive pair of the
    panel's sessions with at least three names finite on both; None without such a pair. Row by
    row in blocks, so a full panel's arrays are never all resident."""
    values = np.asarray(candidate, dtype=np.float64)
    parts = []
    for start in range(0, len(values) - 1, PERSISTENCE_ROWS):
        block = values[start : start + PERSISTENCE_ROWS + 1]
        earlier, later = block[:-1], block[1:]
        both = np.isfinite(earlier) & np.isfinite(later)
        rho = _pearson(np.where(both, earlier, 0.0), np.where(both, later, 0.0), both, axis=1)
        parts.append(rho[np.isfinite(rho)])
    every = np.concatenate(parts) if parts else np.empty(0)
    return float(every.mean()) if every.size else None


def book_with_member(book_sharpe: float, member_sharpe: float, spanned: float) -> float:
    """The book's Sharpe with the candidate's unspanned part added as an independent member."""
    return math.sqrt(book_sharpe**2 + member_sharpe**2 * (1.0 - spanned))


def residual_bars(panel: Panel, factor_spec) -> np.ndarray:
    """S1's residual bar returns, the members' input: past returns only, never the target."""
    return transforms.IDENTITY.s1_bar(runner._s1_input(panel), factor_spec)


def sampled_rows(panel: Panel, scoring, *, stride: int) -> np.ndarray:
    """Every `stride`-th valid row inside the held book's declared sub-periods. For the daily
    blend that is the sessions after its memory; the runner's own trade mask starts at the
    trading start instead."""
    if stride < 1:
        raise OverlapRefused(f"stride must be at least 1, got {stride}")
    tested = np.logical_or.reduce(sub_period_masks(panel.timestamps, scoring.sub_periods))
    return np.flatnonzero(tested & panel.valid)[::stride]


def _context(root: Path, snapshot: Path | None = None) -> runner.RunContext:
    return runner.RunContext(
        root=root,
        budget=runner.BudgetConfig("overlap-screen", 0, 0.0),
        snapshot=snapshot,
    )


def read_only_dsn() -> str:
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    return f"{dsn}{'&' if '?' in dsn else '?'}default_transaction_read_only=on"


async def load_snapshot(snapshot: Path, spec: FamilySpec, root: Path) -> tuple[Panel, str]:
    """A real S0 snapshot: content hash verified and checked against the spec by the runner's own
    loader, which refuses a panel that is not this spec's. Returns it with the hash."""
    ctx = dataclasses.replace(_context(root, Path(snapshot)), dsn=read_only_dsn())
    panel, digest, _, _ = await runner._load_panel(spec, ctx)
    return panel, digest


async def load_smoke(panel_dir: Path, spec: FamilySpec, root: Path) -> tuple[Panel, str]:
    """A synthetic panel from `write_book_smoke_panel.py`, attached as `run_spec` attaches it.
    Returns it with the directory's name (its content hash)."""
    directory = Path(panel_dir)
    panel = panel_mod.load(directory)
    if any(m.input is not None for m in spec.members):
        panel = dataclasses.replace(
            panel, sources=runner.InputSources(directory, tuple(panel.symbols), {})
        )
    prepared, _, _, _ = await runner._analysis_panel(spec, _context(root), real=False, panel=panel)
    return prepared, directory.name


def cgroup_peak_gib(cgroup_dir: Path | None = None) -> float | None:
    """The cgroup's `memory.peak` in GiB, what a memory cap bounds (the default is this process's
    own cgroup); None where the cgroup has no such file."""
    if cgroup_dir is None:
        own = next(
            (
                line
                for line in Path("/proc/self/cgroup").read_text().splitlines()
                if line[:1] == "0"
            ),
            "",
        )
        cgroup_dir = Path("/sys/fs/cgroup") / own.partition("::")[2].lstrip("/")
    try:
        peak = (cgroup_dir / "memory.peak").read_text()
    except FileNotFoundError:
        return None
    return int(peak.split()[0]) / 2**30


def _check_centred_rank(values: np.ndarray, name: str) -> None:
    finite = values[np.isfinite(values)]
    if finite.size and (finite.min() < -RANK_EDGE or finite.max() > RANK_EDGE):
        raise OverlapRefused(
            f"member {name} is not a centred rank; the screen measures correlation between ranks"
        )


def _sampled_member(
    spec: FamilySpec, member, panel: Panel, bars: np.ndarray | None, rows: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """(the member's full-panel values, the same at `rows`), computed on the runner's member path
    one member at a time, with its aligned index then dropped from the sources cache."""
    one = spec.model_copy(update={"members": [member]})
    alpha = runner.compute_members(one, bars, bars_per_session=panel.bars_per_session, panel=panel)[
        member.name
    ]
    runner._evict_member_index(panel, member.name)
    sampled = np.asarray(alpha[rows])
    _check_centred_rank(sampled, member.name)
    return alpha, sampled


def held_stack(panel: Panel, held: FamilySpec, rows: np.ndarray, path: Path) -> np.ndarray:
    """float32 [members, sessions, names]: each held member at the sampled sessions, one member
    at a time, written to `path` as one contiguous block a member."""
    stack = np.lib.format.open_memmap(
        path,
        mode="w+",
        dtype=np.float32,
        shape=(len(held.members), len(rows), len(panel.symbols)),
    )
    for j, member in enumerate(held.members):
        stack[j] = _sampled_member(held, member, panel, None, rows)[1]
    return stack


def peak_rss_gib() -> float:
    """This process's peak resident memory so far, in GiB."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20


def _candidate_report(
    name: str,
    sessions: list[SessionOverlap],
    sampled: int,
    held_names: Sequence[str],
    lag1: float,
    assumed: dict,
) -> dict:
    line = {key: assumed[key] for key in ("book_sharpe", "member_sharpe", "years", "without")}
    if not sessions:
        return {
            "candidate": name,
            "sessions": 0,
            "sessions_skipped": sampled,
            "names_median": None,
            "spanned": dict.fromkeys(SPAN_KEYS),
            "persistence_lag1": lag1,
            "rho": dict.fromkeys(held_names),
            "members_abs_rho_ge_0_5": 0,
            "closest": [],
            "power": {**line, "with": None},
            "stops_as_member": False,
        }
    spanned = np.array([s.spanned for s in sessions])
    share = float(spanned.mean())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a member absent everywhere has no mean
        rho = np.nanmean(np.array([s.rho for s in sessions]), axis=0)
    by_name = dict(zip(held_names, rho, strict=True))
    pairs = [(member, float(r)) for member, r in by_name.items() if np.isfinite(r)]
    return {
        "candidate": name,
        "sessions": len(sessions),
        "sessions_skipped": sampled - len(sessions),
        "names_median": float(np.median([s.names for s in sessions])),
        "spanned": {
            "mean": share,
            "median": float(np.median(spanned)),
            "p10": float(np.percentile(spanned, 10)),
            "p90": float(np.percentile(spanned, 90)),
            "null_mean": float(np.mean([s.spanned_null for s in sessions])),
            "overlap_bound": float(np.sqrt(spanned).mean()),
        },
        "persistence_lag1": lag1,
        "rho": by_name,
        "members_abs_rho_ge_0_5": sum(abs(r) >= 0.5 for _, r in pairs),
        "closest": sorted(pairs, key=lambda pair: -abs(pair[1]))[:CLOSEST],
        "power": {
            **line,
            "with": power(
                book_with_member(assumed["book_sharpe"], assumed["member_sharpe"], share),
                assumed["years"],
                assumed["critical"],
            ),
        },
        "stops_as_member": share >= STOP_SPANNED_SHARE,
    }


def check_specs(held: FamilySpec, candidate: FamilySpec) -> None:
    """Refuse, before any panel is read, what this screen cannot measure."""
    stored = [m.name for m in candidate.members if m.input is not None or m.blanked]
    if stored:
        raise OverlapRefused(
            f"candidate members {stored[:3]} read a stored feature; every candidate must be a "
            "residual-bar member"
        )
    field = [
        m.name
        for m in candidate.members
        if m.panel_source is not None or m.orthogonalize is not None
    ]
    if field:
        raise OverlapRefused(
            f"candidate members {field[:3]} read a panel field or another stage; every candidate "
            "must be a residual-bar member"
        )
    residual = [m.name for m in held.members if m.input is None or m.orthogonalize is not None]
    if residual:
        raise OverlapRefused(
            f"held members {residual[:3]} read the residual bars or another stage; this screen "
            "holds books of stored-feature members"
        )
    if held.panel.members_universe is not None:
        raise OverlapRefused(
            f"the held spec narrows its members' universe ({held.panel.members_universe}), which "
            "the runner reads from the database"
        )


def screen(
    panel: Panel,
    held: FamilySpec,
    candidate: FamilySpec,
    *,
    stride: int,
    min_names: int,
    rng: np.random.Generator,
    work_dir: Path,
    book_sharpe: float,
    member_sharpe: float,
    years: float,
    looks: int,
) -> dict:
    """The overlap of each candidate member with the held members on `panel`. Only the candidate
    spec's members are read; the panel and the tested span are the held book's."""
    if panel.bars_per_session != 1:
        raise OverlapRefused(
            f"the overlap screen needs the daily book clock, got {panel.bars_per_session}"
        )
    check_specs(held, candidate)
    rows = sampled_rows(panel, held.scoring, stride=stride)
    if rows.size == 0:
        raise OverlapRefused("the held spec has no tested session on this panel")
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    bars = residual_bars(panel, runner.FACTOR_SPECS[held.factor_spec])
    stages = {"residual_bars": peak_rss_gib()}
    measured = []
    for member in candidate.members:
        alpha, sampled = _sampled_member(candidate, member, panel, bars, rows)
        measured.append((member.name, sampled, persistence(alpha)))
        del alpha
    del bars
    stages["candidates"] = peak_rss_gib()
    stack = held_stack(panel, held, rows, work_dir / "held.npy")
    stages["held_members"] = peak_rss_gib()
    assumed = {
        "book_sharpe": book_sharpe,
        "member_sharpe": member_sharpe,
        "years": years,
        "critical": bar(looks, 0.05, 0, estimated_sd=False),
    }
    assumed["without"] = power(book_sharpe, years, assumed["critical"])
    held_names = [m.name for m in held.members]
    reports = []
    for name, sampled, lag1 in measured:
        found = [
            session_overlap(sampled[s], np.asarray(stack[:, s, :]).T, min_names=min_names, rng=rng)
            for s in range(len(rows))
        ]
        sessions = [one for one in found if one is not None]
        reports.append(_candidate_report(name, sessions, len(rows), held_names, lag1, assumed))
    stages["sessions"] = peak_rss_gib()
    days = np.asarray(panel.timestamps).astype("datetime64[D]")
    return {
        "stage_peaks_gib": stages,
        "sessions": {
            "sampled": int(len(rows)),
            "first": str(days[rows[0]]),
            "last": str(days[rows[-1]]),
        },
        "candidates": reports,
    }


def _spec(text: str, root: Path) -> FamilySpec:
    path = Path(text)
    loaded = load_spec_from_file(path if path.exists() else root / text, root=root)
    if not isinstance(loaded.model, FamilySpec):
        raise OverlapRefused(f"{text} is a book spec; name its family spec")
    return loaded.model


def _number(value, digits: int = 3) -> str:
    return "none" if value is None or not np.isfinite(value) else f"{value:.{digits}f}"


def _print(record: dict) -> None:
    run = record["sessions"]
    print(
        f"held {record['held_spec']} ({record['held_members']} members); panel {record['panel']}; "
        f"every {record['stride']}th of {run['sampled']} sampled sessions, {run['first']} to "
        f"{run['last']}"
    )
    print(
        f"rule, written before measurement: a candidate stops as a member of this book at a mean "
        f"spanned share of {STOP_SPANNED_SHARE} or more"
    )
    for row in record["candidates"]:
        share = row["spanned"]
        print(
            f"\n{row['candidate']}: {row['sessions']} sessions ({row['sessions_skipped']} skipped), "
            f"median {_number(row['names_median'], 1)} names"
        )
        print(
            f"  spanned share mean {_number(share['mean'])}, median {_number(share['median'])}, "
            f"p10 {_number(share['p10'])}, p90 {_number(share['p90'])}; shuffled null "
            f"{_number(share['null_mean'])}; overlap with any weighting at most "
            f"{_number(share['overlap_bound'])}"
        )
        print(
            f"  lag-1 rank persistence {_number(row['persistence_lag1'])}; held members with "
            f"|rho| >= 0.5: {row['members_abs_rho_ge_0_5']}"
        )
        print(
            "  closest: "
            + (", ".join(f"{name} {value:+.3f}" for name, value in row["closest"]) or "none")
        )
        line = row["power"]
        print(
            f"  power at the bar over {line['years']} years: book {line['book_sharpe']} alone "
            f"{_number(line['without'])}; with this member at {line['member_sharpe']}: "
            f"{_number(line['with'])}"
        )
        print(f"  stops as a member of this book: {'yes' if row['stops_as_member'] else 'no'}")
    print(
        "peak resident memory by stage, GiB: "
        + ", ".join(
            f"{name} {_number(value, 2)}" for name, value in record["stage_peaks_gib"].items()
        )
    )
    print(
        f"peak resident memory {_number(record['peak_rss_gib'], 2)} GiB; cgroup peak "
        f"{_number(record['cgroup_peak_gib'], 2)} GiB"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--snapshot", type=Path, help="a real S0 snapshot directory")
    source.add_argument(
        "--smoke-panel", type=Path, help="a synthetic panel from write_book_smoke_panel.py"
    )
    parser.add_argument("--held", default="research/specs/combined_features_h5.yaml")
    parser.add_argument("--candidate", default="research/specs/daily_residual_h5_price_only.yaml")
    parser.add_argument(
        "--stride", type=int, default=10, help="sample every stride-th tested session"
    )
    parser.add_argument(
        "--min-names",
        type=int,
        default=500,
        help="fewest names with a finite candidate on a session",
    )
    parser.add_argument("--seed", type=int, default=PERMUTATION_SEED, help="the shuffle's seed")
    parser.add_argument(
        "--book-sharpe", type=float, default=1.0, help="assumed annual Sharpe of the held book"
    )
    parser.add_argument(
        "--member-sharpe",
        type=float,
        default=0.45,
        help="assumed annual Sharpe of the candidate, halved",
    )
    parser.add_argument("--years", type=float, default=20.0, help="tested years")
    parser.add_argument("--looks", type=int, default=1898, help="counted looks")
    parser.add_argument("--json", type=Path, help="write the record here")
    parser.add_argument(
        "--work-dir",
        default=str(Path(__file__).resolve().parents[2] / "data" / "scratch" / "overlap-screen"),
        help="disk directory for the held members' work file (/tmp is memory-backed here)",
    )
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    held, candidate = _spec(args.held, root), _spec(args.candidate, root)
    check_specs(held, candidate)
    load = load_snapshot if args.snapshot else load_smoke
    panel, identity = asyncio.run(load(args.snapshot or args.smoke_panel, held, root))
    work_root = Path(args.work_dir)
    work_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="overlap-screen-", dir=work_root) as work:
        report = screen(
            panel,
            held,
            candidate,
            stride=args.stride,
            min_names=args.min_names,
            rng=np.random.default_rng(args.seed),
            work_dir=Path(work),
            book_sharpe=args.book_sharpe,
            member_sharpe=args.member_sharpe,
            years=args.years,
            looks=args.looks,
        )
    record = {
        "held_spec": args.held,
        "held_members": len(held.members),
        "candidate_spec": args.candidate,
        "panel": identity,
        "stride": args.stride,
        "min_names": args.min_names,
        "seed": args.seed,
        "stop_spanned_share": STOP_SPANNED_SHARE,
        "peak_rss_gib": peak_rss_gib(),
        "cgroup_peak_gib": cgroup_peak_gib(),
        **report,
    }
    _print(record)
    if args.json:
        args.json.write_text(json.dumps(jsonable(record), indent=2, allow_nan=False))
    if any(row["sessions"] == 0 for row in record["candidates"]):
        print("a candidate had no session with enough names: lower --min-names", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
