"""Admission of fitted books: a ridge combiner or a horizon rule with kappa < 1 (plan 187-08).

A book whose combiner is fitted (ridge) or whose positions are smoothed (kappa < 1) changes the
E17 statistic's memory, so it is admitted for a real run only when the E17 H0 battery has shown
its cells hold size. The evidence is a committed certificate (`CERTIFICATE_PATH`), written by
scripts/research/certify_fitted_books.py from a battery record: per cell, the book arm's
rejections against the bound at each level, the panel length, and a fingerprint of the code the
battery exercised. The fingerprint is a hash per function or class, read from source, so an
unrelated edit to a file does not void the certificate, while any edit to the statistic, the
combiner, the horizon rule, book_memory or the battery itself does.

Pure decisions plus file reads; the runner calls `fitted_book_refusal` before the ledger, and
the mode is a plain argument so other admission checks (phase 184's route check) reuse it.
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

CERTIFICATE_PATH = "research/certificates/e17_fitted_books.json"
# One certificate per fitted combiner kind: the 187-08 ridge (equal-weight signs, one input a
# member) and the multi-input ridge of todo 442. A kind is admitted only by its own file.
CERTIFICATE_PATHS = {
    "ridge": CERTIFICATE_PATH,
    "ridge_multi": "research/certificates/e17_fitted_books_ridge_multi.json",
}
# The battery module that certifies each kind; the writer refuses a record from another one.
CERTIFIED_BATTERY = {
    "ridge": "src.intelligence.research.null_battery",
    "ridge_multi": "src.intelligence.research.null_battery_combined_features",
}
SCHEMA = "e17_fitted_book_certificate_v1"
# null_battery_combined_features.MEMBER_SET_PATH (a test pins the two equal; certificate.py does
# not import the battery). It is the one certified entry that may be absent: an absent file
# fingerprints as `ABSENT`, so writing, editing or deleting it all move the fingerprint.
MEMBER_SET_FILE = "research/certificates/e17_member_set_ridge_multi.json"
OPTIONAL_FILES = frozenset({MEMBER_SET_FILE})
ABSENT = "absent"
# The panel length a battery is judged at (the owner's StepM decision of 2026-10-27, applied to
# the fitted-book cells: on 1,500-session panels E17 runs slightly above nominal everywhere).
REAL_SESSIONS = 4000
# The levels each certified cell's book arm must hold at (187-08 review amendment: 0.00167 is
# not resolvable at 1,000 simulations and is disclosed, not gated).
GATED_LEVELS = ("0.05", "0.01")

# Every top-level definition that sets a fitted book's statistic, its L or the battery that
# certifies it: (path, top-level name, a function, class or module-level constant), None for
# the whole module. The battery module is whole: any edit to it voids the certificate.
CERTIFIED_CODE = (
    ("src/intelligence/research/horizon.py", "REACH_CUTOFF"),
    ("src/intelligence/research/horizon.py", "_read_only"),
    ("src/intelligence/research/horizon.py", "HorizonRule"),
    ("src/intelligence/research/combiner.py", "EqualWeight"),
    ("src/intelligence/research/combiner.py", "RidgeSpec"),
    ("src/intelligence/research/combiner.py", "refit_positions"),
    ("src/intelligence/research/combiner.py", "_EXCHANGE"),
    ("src/intelligence/research/combiner.py", "exchange_sessions"),
    ("src/intelligence/research/combiner.py", "anchored_refit_positions"),
    ("src/intelligence/research/combiner.py", "SignFold"),
    ("src/intelligence/research/combiner.py", "_refit_grid"),
    ("src/intelligence/research/combiner.py", "_row_correlation"),
    ("src/intelligence/research/combiner.py", "in_fold_signs"),
    ("src/intelligence/research/combiner.py", "_prefix_moments"),
    ("src/intelligence/research/combiner.py", "_row_moments_kernel"),
    ("src/intelligence/research/combiner.py", "walk_forward_ridge"),
    ("src/intelligence/research/combiner.py", "_subset_forecast"),
    ("src/intelligence/research/timing.py", "MIN_HISTORY_SESSIONS"),
    ("src/intelligence/research/timing.py", "e17_memory"),
    ("src/intelligence/research/timing.py", "timing_series"),
    ("src/intelligence/research/timing.py", "timing_test"),
    ("src/intelligence/statistics/hac.py", "newey_west_lag"),
    ("src/intelligence/statistics/hac.py", "hac_mean_test"),
    ("src/intelligence/research/book.py", "BookMemory"),
    ("src/intelligence/research/book.py", "book_memory"),
    ("src/intelligence/research/book.py", "book_memory_rows"),
    ("src/intelligence/research/panel.py", "fwd_span"),
    ("src/intelligence/research/portfolio.py", "_check_r1_args"),
    ("src/intelligence/research/portfolio.py", "_rank_vol_neutral_rows"),
    ("src/intelligence/research/portfolio.py", "rank_vol_neutral_weights"),
    ("src/intelligence/research/portfolio.py", "average_ranks"),
    ("src/intelligence/research/portfolio.py", "trailing_vol"),
    ("src/intelligence/research/null_battery.py", None),
)


# The multi-input ridge's certified code (todo 442 plan task 4): the 187-08 list, unedited, then the
# new combiner, the new battery and its null world (whole modules, as the 187-08 precedent
# fingerprints its battery), the book timing path the cells call, and the definitions the new
# battery imports from modules the old list names only in part.
CERTIFIED_CODE_MULTI = CERTIFIED_CODE + (
    ("src/intelligence/research/combiner_multi.py", None),
    ("src/intelligence/research/null_battery_combined_features.py", None),
    ("src/intelligence/research/synthetic_daily.py", None),
    ("src/intelligence/research/null_panels.py", None),
    ("src/intelligence/research/static_sizes.py", None),
    ("src/intelligence/research/construction.py", "RankVolNeutral"),
    ("src/intelligence/research/construction.py", "scored_name_vol"),
    ("src/intelligence/research/construction.py", "floored_vol"),
    ("src/intelligence/research/families/features.py", "centred"),
    ("src/intelligence/research/families/common.py", "centred_rank"),
    ("src/intelligence/research/timing.py", "timing_influence"),
    ("src/intelligence/research/timing_persistence.py", "persistent_book_timing"),
    ("src/intelligence/research/timing_persistence.py", "persistent_timing_test"),
    ("src/intelligence/statistics/hac.py", "hac_total_test"),
    ("src/intelligence/statistics/hac_persistence.py", "weight_persistence_lags"),
    ("src/intelligence/statistics/hac_persistence.py", "persistent_total_test"),
    # The two hostile gating cells run S1 on the null prices (DailyScenario s1=True imports the
    # runner's residual path); a change to it changes those cells, so it is certified code.
    ("src/intelligence/research/runner.py", "compute_residuals"),
    ("src/intelligence/research/runner.py", "_s1_input"),
    ("src/intelligence/research/runner.py", "FACTOR_SPECS"),
    ("src/intelligence/research/factors.py", None),
    ("src/intelligence/research/transforms.py", None),
    ("src/intelligence/research/window_target.py", None),  # the book's target (todo 442)
    ("src/intelligence/research/panel.py", "forward_returns"),
    ("src/intelligence/research/panel.py", "bar_returns"),
    ("src/intelligence/statistics/correlation.py", "pairwise_corr"),
    # The resolved member set (count and longest memory) the cells and the certificate read: an
    # untracked or edited set file marks the battery record dirty, and a book whose set file moved
    # since the battery commit is refused. Absent until the resolver writes it (`OPTIONAL_FILES`).
    (MEMBER_SET_FILE, None),
)


def certified_code(kind: str = "ridge") -> tuple[tuple[str, str | None], ...]:
    """The code list a kind's certificate fingerprints (read at call time)."""
    return CERTIFIED_CODE_MULTI if kind == "ridge_multi" else CERTIFIED_CODE


def certified_paths(kind: str = "ridge") -> list[str]:
    """The files of a kind's list, for the battery driver's dirty check."""
    return sorted({path for path, _ in certified_code(kind)})


def kind_of_battery(battery: str) -> str | None:
    """The combiner kind a battery module certifies, None for a module no certificate names."""
    return next((k for k, module in CERTIFIED_BATTERY.items() if module == battery), None)


def _defines(node: ast.stmt, name: str) -> bool:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return node.name == name
    if isinstance(node, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
    if isinstance(node, ast.AnnAssign):
        return isinstance(node.target, ast.Name) and node.target.id == name
    return False


def _segment(text: str, name: str | None) -> str:
    """The source of one top-level definition, decorators included."""
    if name is None:
        return text
    lines = text.splitlines()
    for node in ast.parse(text).body:
        if _defines(node, name):
            first = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
            return "\n".join(lines[first - 1 : node.end_lineno])
    raise LookupError(f"{name} not found")


def ridge_config(battery_module) -> dict:
    """The one ridge configuration the battery's ridge cells ran (null_battery's book_v1 pins)."""
    return {
        "window_sessions": battery_module._RIDGE_WINDOW_SESSIONS,
        "refit_sessions": battery_module._RIDGE_REFIT_SESSIONS,
        "penalty": battery_module._RIDGE_PENALTY,
        "min_obs": battery_module._RIDGE_MIN_OBS,
    }


def ridge_multi_config(battery_module) -> dict:
    """The one multi-input ridge configuration the battery's cells ran (the registered book's),
    with the member count, the longest member memory and the cell's E17 L: a book of another
    width or reach is not the book the cells stood in for."""
    return {
        **battery_module.certified_inputs(),
        "window_sessions": battery_module.RIDGE_WINDOW_SESSIONS,
        "refit_sessions": battery_module.RIDGE_REFIT_SESSIONS,
        "lambda_grid": list(battery_module.LAMBDA_GRID),
        "inner_blocks": battery_module.INNER_BLOCKS,
        "min_obs_fraction": battery_module.MIN_OBS_FRACTION,
        "min_members": battery_module.MIN_MEMBERS,
        "vol_window_sessions": battery_module.VOL_WINDOW_SESSIONS,
        "coverage_floor": battery_module.COVERAGE_FLOOR,
        "scored_names_only": battery_module.SCORED_NAMES_ONLY,
        "vol_floor_quantile": battery_module.VOL_FLOOR_QUANTILE,
        # Bound by value (plan 2 T3): every cell runs anchored and warmed up the same way, so a
        # book with another anchor or warmup is not the book the cells stood in for. JSON-native
        # values only: fitted_book_refusal compares with != against the JSON round trip.
        "refit_anchor": battery_module._REFIT_ANCHOR.isoformat(),
        "warmup_sessions": battery_module._WARMUP_SESSIONS,
    }


def code_fingerprint(read: Callable[[str], str | None], kind: str = "ridge") -> dict[str, str]:
    """{"path:name": sha256 of its source} for every entry of the kind's certified code;
    `read(path)` returns a file's text (the working tree, or a commit through git show), or None
    when the file does not exist there. Only `OPTIONAL_FILES` may be absent (`ABSENT`)."""
    out = {}
    for path, name in certified_code(kind):
        text = read(path)
        if text is None:
            if path not in OPTIONAL_FILES:
                raise FileNotFoundError(f"certified file {path} does not exist")
            out[f"{path}:{name or '*'}"] = ABSENT
            continue
        out[f"{path}:{name or '*'}"] = hashlib.sha256(_segment(text, name).encode()).hexdigest()
    return out


def required_cells(
    combiner_kind: str, kappa: float | None, features: tuple[str, ...] = ()
) -> tuple[str, ...]:
    """The gating battery cells a fitted book needs; () for a plain equal-weight, unsmoothed
    book. `features` are the combiner's optional rules in use (plan 187-09: min_members,
    refit_anchor, in_fold_signs); each needs its own cell, `<kind>_<feature>`."""
    extra = tuple(f"{combiner_kind}_{f}" for f in features)
    return _base_cells(combiner_kind, kappa) + extra


def _base_cells(combiner_kind: str, kappa: float | None) -> tuple[str, ...]:
    if combiner_kind == "ridge_multi":
        if kappa is not None:
            return ("ridge_multi_kappa",)  # no cell combines the two; nothing certifies it
        from src.intelligence.research.null_battery_combined_features import GATING_CELLS

        return tuple(GATING_CELLS)
    if combiner_kind == "ridge" and kappa is not None:
        # Only a diagnostic cell (ridge_kappa_hostile) combines the two; nothing certifies it.
        return ("ridge_kappa",)
    if combiner_kind == "ridge":
        return ("ridge", "ridge_static")
    if kappa is not None:
        return (f"kappa_{kappa:g}", f"kappa_{kappa:g}_static")
    return ()


def fitted_book_refusal(
    combiner_kind: str,
    kappa: float | None,
    mode: str,
    certificate: dict | None,
    fingerprint: dict[str, str],
    ridge: dict | None = None,
    features: tuple[str, ...] = (),
    in_fold: dict | None = None,
) -> str | None:
    """Why a book may not run in `mode`, or None. Synthetic mode is always open, so the battery
    itself and power checks run. `ridge` is the book's ridge settings (window_sessions,
    refit_sessions, penalty, min_obs); a ridge book is admitted only at the configuration the
    battery certified. `in_fold` (sign_window_sessions, sign_refit_sessions) is the same for a
    book with in-fold signs."""
    cells = required_cells(combiner_kind, kappa, features)
    if not cells or mode == "synthetic":
        return None
    what = f"combiner {combiner_kind}, kappa {kappa if kappa is not None else 1}"
    if features:
        what += f", {', '.join(features)}"
    if certificate is None:
        return (
            f"{what}: no E17 fitted-book certificate "
            f"({CERTIFICATE_PATHS.get(combiner_kind, CERTIFICATE_PATH)})"
        )
    if certificate.get("schema") != SCHEMA:
        return f"{what}: certificate schema {certificate.get('schema')!r} is not {SCHEMA}"
    if certificate.get("sessions") != REAL_SESSIONS:
        return f"{what}: certificate battery ran at {certificate.get('sessions')} sessions"
    if certificate.get("code") != fingerprint:
        return f"{what}: the certified code has changed since the battery ran; rerun and recertify"
    if combiner_kind in ("ridge", "ridge_multi") and ridge != certificate.get("ridge"):
        return f"{what}: ridge settings {ridge} are not the certified {certificate.get('ridge')}"
    if "in_fold_signs" in features and in_fold != certificate.get("in_fold"):
        return (
            f"{what}: in-fold sign settings {in_fold} are not the certified "
            f"{certificate.get('in_fold')}"
        )
    for cell in cells:
        levels = certificate.get("cells", {}).get(cell)
        if levels is None:
            return f"{what}: no certified battery cell {cell}"
        failing = [a for a in GATED_LEVELS if not levels.get(a, {}).get("holds")]
        if failing:
            return f"{what}: battery cell {cell} exceeds size at {', '.join(failing)}"
    return None


# The checkout this module runs from: the code that executes, and the certificate committed
# beside it (never the spec's repository, which a test may point elsewhere).
CODE_ROOT = Path(__file__).resolve().parents[3]


def load_certificate(root: Path = CODE_ROOT, kind: str = "ridge") -> dict | None:
    path = root / CERTIFICATE_PATHS.get(kind, CERTIFICATE_PATH)
    return json.loads(path.read_text()) if path.exists() else None


def working_tree_fingerprint(root: Path = CODE_ROOT, kind: str = "ridge") -> dict[str, str]:
    def read(path: str) -> str | None:
        file = root / path
        return file.read_text() if path not in OPTIONAL_FILES or file.exists() else None

    return code_fingerprint(read, kind)


def admission_refusal(
    combiner_kind: str,
    kappa: float | None,
    mode: str,
    ridge: dict | None = None,
    features: tuple[str, ...] = (),
    in_fold: dict | None = None,
) -> str | None:
    """fitted_book_refusal against the running code's certificate and fingerprint, read only
    when a fitted book asks for a non-synthetic run."""
    if not required_cells(combiner_kind, kappa, features) or mode == "synthetic":
        return None
    return fitted_book_refusal(
        combiner_kind,
        kappa,
        mode,
        load_certificate(CODE_ROOT, combiner_kind),
        working_tree_fingerprint(kind=combiner_kind),
        ridge,
        features,
        in_fold,
    )
