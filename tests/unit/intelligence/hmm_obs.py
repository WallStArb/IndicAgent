"""Observation matrices with their valid timestamps, for tests (todo 680).

The production path calls `_hmm._observations_trend` and `_observations_volatility`, which return
the matrix and the index where it starts. These wrappers add the timestamp slicing the deleted
`_build_obs_matrix` and `_build_obs_matrix_volatility` did, so the tests that build observations
keep one definition of "the valid rows".
"""

from __future__ import annotations

import numpy as np

from src.intelligence.features.kernels import _hmm

MOMENTUM_VOL_FLOOR = 1e-8  # the seed of alpha.hmm.momentum_vol_floor (migration 411)


def build_obs_matrix(
    timestamps: list,
    closes: list[float] | np.ndarray,
    volumes: list[float] | np.ndarray,
    vol_window: int,
    momentum_window: int,
    vol_of_vol_window: int,
    block_rows: int | None = None,
    momentum_vol_floor: float = MOMENTUM_VOL_FLOOR,
) -> tuple[np.ndarray, list]:
    """(obs, valid_timestamps) of the trend family: five columns, log_return, realized_vol,
    momentum, vol_of_vol, rel_volume."""
    obs, valid_start = _hmm._observations_trend(
        np.asarray(closes, dtype=float),
        np.asarray(volumes, dtype=float),
        vol_window,
        momentum_window,
        vol_of_vol_window,
        block_rows,
        momentum_vol_floor,
    )
    if len(obs) == 0:
        return obs, []
    return obs, timestamps[1:][valid_start:]


def build_obs_matrix_volatility(
    timestamps: list,
    closes: list[float] | np.ndarray,
    vol_window: int,
    vol_of_vol_window: int,
    block_rows: int | None = None,
) -> tuple[np.ndarray, list]:
    """(obs, valid_timestamps) of the volatility family: realized_vol, vol_of_vol."""
    obs, valid_start = _hmm._observations_volatility(
        np.asarray(closes, dtype=float), vol_window, vol_of_vol_window, block_rows
    )
    if len(obs) == 0:
        return obs, []
    return obs, timestamps[1:][valid_start:]
