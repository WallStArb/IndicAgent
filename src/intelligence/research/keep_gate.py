"""The keep gate and the trade-slot mask (todo 457, design 2026-12-22 family1-slot-subset).

Pure numpy and no import from another research module except the construction protocol's
pieces: nothing existing imports this module, so no recorded key closure contains it. A spec
with `construction.keep` and `trade_slots` unset resolves to construction.resolve_rule's own
rule object, so every earlier spec runs the same arithmetic.

keep_gate_weights keeps the names whose rank fraction lies within `keep` of either end and
scales each side to 0.5 (dollar neutral, gross 1). Every input to row t is known at row t:
ranks and the cut are taken across names on that row only.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import os
import zipfile
from pathlib import Path
from typing import ClassVar

import numpy as np

from src.intelligence.research.construction import ConstructionRule, resolve_rule
from src.intelligence.research.portfolio import RANK_VOL_NEUTRAL_ARM, CovariancePlan
from src.intelligence.research.spec import BookSpec, FamilySpec


def _average_ranks(values: np.ndarray) -> np.ndarray:
    """0-based ranks, ties share the mean of their positions."""
    order = np.argsort(values, kind="stable")
    sorted_values = values[order]
    rank = np.empty(values.size)
    start = 0
    while start < values.size:
        stop = start + 1
        while stop < values.size and sorted_values[stop] == sorted_values[start]:
            stop += 1
        rank[order[start:stop]] = 0.5 * (start + stop - 1)
        start = stop
    return rank


def keep_gate_weights(
    alpha: np.ndarray, vol: np.ndarray, *, keep: float, coverage_floor: int, direction: float
) -> tuple[np.ndarray, np.ndarray]:
    """(weights [n, m], has_position [n]). Centred rank / vol on names with finite alpha and
    positive finite vol, names strictly between rank fractions `keep` and 1 - keep dropped, each
    side scaled to 0.5. A row with fewer than `coverage_floor` valid names, or an empty side,
    holds no position: zero weights, has_position False."""
    n, m = alpha.shape
    weights = np.zeros((n, m))
    has_position = np.zeros(n, dtype=bool)
    ok = np.isfinite(alpha) & np.isfinite(vol) & (vol > 0)
    for t in np.flatnonzero(ok.sum(axis=1) >= coverage_floor):
        idx = np.flatnonzero(ok[t])
        k = idx.size
        rank = _average_ranks(alpha[t, idx])
        raw = direction * (rank / (k - 1) - 0.5) / vol[t, idx]
        rank_frac = rank / (k - 1)
        raw[(rank_frac > keep) & (rank_frac < 1.0 - keep)] = 0.0
        pos = raw[raw > 0].sum()
        neg = -raw[raw < 0].sum()
        if pos <= 0 or neg <= 0:
            continue
        weights[t, idx] = np.where(raw > 0, 0.5 * raw / pos, 0.5 * raw / neg)
        has_position[t] = True
    return weights, has_position


@dataclasses.dataclass(frozen=True)
class KeepGated:
    """The rank arm restricted to the top and bottom `keep` fraction of names; ignores `fwd`
    and `plan`."""

    reads_plan: ClassVar[bool] = False

    direction: float
    coverage_floor: int
    keep: float
    name: str = RANK_VOL_NEUTRAL_ARM

    def weights(
        self,
        forecast: np.ndarray,
        *,
        vol: np.ndarray,
        fwd: np.ndarray | None,
        plan: CovariancePlan | None,
    ) -> tuple[np.ndarray, np.ndarray]:
        return keep_gate_weights(
            forecast,
            vol,
            keep=self.keep,
            coverage_floor=self.coverage_floor,
            direction=self.direction,
        )

    def returns(
        self, forecast: np.ndarray, fwd: np.ndarray, plan: CovariancePlan | None, *, vol: np.ndarray
    ) -> dict[str, np.ndarray]:
        """Per-row gross return, NaN on a row without a position; a name with a missing target
        adds nothing, as the rank arm's kernel does."""
        w, has_position = self.weights(forecast, vol=vol, fwd=None, plan=None)
        r = np.where(np.isfinite(fwd), w * np.nan_to_num(fwd), 0.0).sum(axis=1)
        return {self.name: np.where(has_position, r, np.nan)}


def resolve(spec: FamilySpec | BookSpec, bars_per_session: int) -> ConstructionRule:
    """construction.resolve_rule's rule, the identical object, unless `keep` is set."""
    c = spec.construction
    if c.keep is None:
        return resolve_rule(spec, bars_per_session)
    return KeepGated(float(c.direction), c.coverage_floor, c.keep)


def slot_rows(n_rows: int, bars_per_session: int, slots: tuple[int, ...]) -> np.ndarray:
    """True on the row before each listed slot: row mod bars_per_session == (2j - 1) mod
    bars_per_session. Slot j covers rows 2j and 2j + 1; its alpha sits on the bar before.

    Array row 0 must be session row 0: the mask counts rows from the start of the array, so an
    array that begins inside a session (or after a dropped row) shifts every slot. Panel refuses a
    row count that is not a whole number of sessions, so a panel's own arrays always qualify."""
    row = np.arange(n_rows) % bars_per_session
    mask = np.zeros(n_rows, dtype=bool)
    for j in slots:
        mask |= row == (2 * j - 1) % bars_per_session
    return mask


_ZIP_STAMP = (
    1980,
    1,
    1,
    0,
    0,
    0,
)  # a fixed member time: the file's bytes never depend on the clock


def write_weights_file(
    path: Path,
    *,
    timestamps: np.ndarray,
    symbols: tuple[str, ...] | list[str],
    weights: np.ndarray,
    member: str,
    spec_hash: str,
    snapshot_hash: str,
    code_commit: str,
) -> str:
    """Write the per-session weights of one gated member as an .npz (np.load reads it) and return
    its sha256. The zip is written by hand with a fixed member time and no compression, so the
    same arrays give the same bytes (np.savez stamps each member with the wall clock).

    `timestamps` are the decision rows (the bar the weights were computed on and the position is
    entered after): for slot 0 that is the previous session's last bar, so its date labels the
    prior session, not the session the hold trades in."""
    arrays = {
        "timestamps": np.asarray(timestamps, dtype="datetime64[ns]"),
        "symbols": np.asarray(list(symbols), dtype=str),
        "weights": np.ascontiguousarray(weights, dtype=np.float64),
        "member": np.asarray(member),
        "spec_hash": np.asarray(spec_hash),
        "snapshot_hash": np.asarray(snapshot_hash),
        "code_commit": np.asarray(code_commit),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name, array in arrays.items():
            body = io.BytesIO()
            np.lib.format.write_array(body, array, allow_pickle=False)
            archive.writestr(zipfile.ZipInfo(f"{name}.npy", _ZIP_STAMP), body.getvalue())
    data = buffer.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_bytes(data)
    os.replace(partial, path)
    return hashlib.sha256(data).hexdigest()
