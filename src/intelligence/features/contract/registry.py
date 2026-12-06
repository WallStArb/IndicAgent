"""Kernel registry: declared inputs, declared memory and dtype over pure compute functions.

D-25: a kernel module dropped into `kernels/` and exporting a `KERNELS` tuple is found by
`discover_kernels()`; nothing in this file is edited to register it.

D-26: `feature_memory_bars()` is the single source of feature-member memory (its reach). `book_memory()`
(phase 187) reads it; the rebuild warmup (186-25) reads `effective_memory_bars`, the seed-independence
span, which differs from the reach only for pass-throughs of external builders (todo 674).

Pure: no database, no ConfigService, no import-time registration side effects.
"""

from __future__ import annotations

import dataclasses
import enum
import functools
import importlib
import math
import pkgutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from src.intelligence.bars.vendor_kind import VOLUME_BASIS_CONSOLIDATED
from src.intelligence.features.contract.derived_inputs import DERIVED_INPUTS, build_derived_inputs

if TYPE_CHECKING:
    from src.intelligence.features.feature_factory_config import FeatureFactoryConfig

# Raw inputs every kernel may declare. Timestamps enter as int64 UTC nanoseconds. `volume_basis`
# (todo 555) is one small integer per bar saying what that bar's `volume` counts; a rolling
# volume statistic never spans a change of it.
BAR_FIELDS: tuple[str, ...] = ("ts", "open", "high", "low", "close", "volume", "volume_basis")

# `volume_basis` codes (none 0, consolidated 1, smart 2, mixed 3) and their (vendor, kind) mapping
# live in bars/vendor_kind.py, the one source.


def volume_basis_segment_starts(basis: np.ndarray) -> np.ndarray:
    """Row index where each row's volume-basis segment starts (todo 555).

    A segment is a run of rows on one volume basis. A bar with no volume (code 0) carries no
    basis, so it neither starts nor ends a segment: the basis it follows is the last nonzero one
    before it. A row starts a new segment when its nonzero code differs from the previous
    nonzero code, wherever that change falls in the series (per name and timeframe; never a
    date).
    """
    codes = np.asarray(basis, dtype=np.int64)
    n = len(codes)
    rows = np.arange(n)
    last_coded = np.maximum.accumulate(np.where(codes != 0, rows, -1))
    previous = np.concatenate([[-1], last_coded[:-1]])
    has_previous = previous >= 0
    changed = (codes != 0) & has_previous & (codes != codes[np.maximum(previous, 0)])
    return np.maximum.accumulate(np.where(changed, rows, 0))


def constant_volume_basis(n: int) -> np.ndarray:
    """A `volume_basis` array for a single-vendor input (the live stream, the probe fixtures, a
    research panel): every bar consolidated, so no segment boundary exists."""
    return np.full(n, VOLUME_BASIS_CONSOLIDATED, dtype=np.int64)


_DEFAULT_PACKAGE = "src.intelligence.features.kernels"


class KernelRegistryError(Exception):
    """The kernel set violates the registry contract."""


# The events a path-dependent kernel's state can be anchored to (Kernel.memory_anchor).
ANCHOR_SERIES_START = "series_start"  # an expanding window or a counter from the first row
ANCHOR_SESSION_OPEN = "session_open"  # accumulators reset at each regular session open
ANCHOR_WEEK_OPEN = "week_open"  # accumulators reset at each ISO week boundary
MEMORY_ANCHORS = frozenset({ANCHOR_SERIES_START, ANCHOR_SESSION_OPEN, ANCHOR_WEEK_OPEN})

_TF_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
_SESSIONS_PER_WEEK = 5


def bars_per_session(config: FeatureFactoryConfig, tf: str) -> int:
    """Bars of one regular session on `tf`: the configured New York session (UTC start to end,
    390 minutes) over the bar length, rounded up; a daily bar is one session."""
    if tf == "1d":
        return 1
    if tf not in _TF_MINUTES:
        raise KernelRegistryError(f"no bar length for timeframe {tf!r}")
    start = config.ny_session_start_utc_hour * 60 + config.ny_session_start_utc_minute
    minutes = config.ny_session_end_utc_hour * 60 - start
    return -(-minutes // _TF_MINUTES[tf])


def anchor_period_bars(anchor: str, config: FeatureFactoryConfig, tf: str) -> int:
    """Bars of one session or one week (five sessions) on `tf`."""
    if anchor == ANCHOR_SESSION_OPEN:
        return bars_per_session(config, tf)
    if anchor == ANCHOR_WEEK_OPEN:
        return _SESSIONS_PER_WEEK * bars_per_session(config, tf)
    raise KernelRegistryError(f"anchor {anchor!r} has no calendar period")


def anchored_warmup(anchor: str, config: FeatureFactoryConfig, tf: str, periods: int) -> int:
    """Rows from the series start until a session- or week-anchored output that needs `periods`
    complete periods can exist. 0 for a running accumulator of the current period (it exists
    from the first bar); otherwise periods + 1 periods of bars, since the series may start one
    bar into a period whose partial state is excluded (row 0 exclusion)."""
    if periods == 0:
        return 0
    return (periods + 1) * anchor_period_bars(anchor, config, tf)


@dataclass(frozen=True)
class Kernel:
    """A pure feature computation.

    `compute(inputs, config)` returns one array per declared output, each the length of the
    input; output row i depends only on input rows 0..i. `origin` and `module` are stamped by
    `discover_kernels` (186-14 hashes `module` for the per-kernel code key, D-23).
    """

    name: str
    outputs: tuple[str, ...]
    inputs: tuple[str, ...]
    memory: Callable[[FeatureFactoryConfig], int]
    compute: Callable[[Mapping[str, np.ndarray], FeatureFactoryConfig], Mapping[str, np.ndarray]]
    dtype: np.dtype = dataclasses.field(default_factory=lambda: np.dtype(np.float32))
    origin: str = ""
    module: str = ""
    # The output at row t depends on where the series starts (a refresh cadence counted from
    # row 0, an anchor at the first close), so no finite memory reproduces it. The rebuild
    # computes such a kernel from the series start (D-26: a wrong warmup is a silent wrong
    # answer, so `feature_memory_bars` raises for it).
    path_dependent: bool = False
    path_dependent_reason: str = ""
    # Memory is the seed-independence span: rows after which the output no longer depends on
    # where the series starts (the rebuild stores rows inside it as missing, no_fill). The
    # definition is earlier: `definition(config, tf)` is the number of rows after the kernel's
    # inputs are defined before its own output can first exist (an int, or one int per output),
    # derived from its own code. Default: the memory. A path-dependent kernel has unbounded memory
    # by design, so it must declare the event its state is anchored to (MEMORY_ANCHORS) and its
    # definition from the series start. `KernelRegistry.definition_warmup` composes definitions
    # over the inputs each column reads; the corpus gates measure stored rows from the writer's
    # first storable row (backfill_feature_factory.stored_first_row).
    memory_anchor: str | Mapping[str, str] = ""  # one anchor, or one per output
    # Per anchored output, the complete anchor periods its value needs (0: a running accumulator
    # of the current period; 1: the prior session's or week's levels).
    anchor_periods: Mapping[str, int] = field(default_factory=dict)
    # A path-dependent kernel whose dependence on the series start is only through its anchor: the
    # probe (tests/unit/intelligence/test_anchored_start_independence.py) shows, bit for bit, that
    # a replay from a later start agrees with the full replay once `anchored_reach` bars have
    # passed. The rebuild still computes it from the series start (path_dependent stays true); the
    # research member path admits it with that reach on a timeframe whose period is known.
    anchored_start_independent: bool = False
    # A pass-through of an external builder declares memory 0 (the writer feeds the builder the
    # full source history), so it is not itself path dependent. Where the builder is (its grid
    # kernel declares path_dependent), the pass-through names the output and the reason here: the
    # value still depends on where the builder's series starts, so the research member path
    # refuses it (todo 674). A declaration only: no registry computation reads it.
    builder_path_dependent: Mapping[str, str] = field(default_factory=dict)
    # A pass-through of an external builder whose value depends only on the builder's last `n` rows
    # (a rolling window or a finite chain of them) declares that reach here, in the builder's rows:
    # output to a function of the config giving the rows reached back (names are checked when the
    # registry is built, each value, an int at least 0, when read). It is read only by `feature_memory_bars`
    # (the member reach); the pass-through's memory stays 0 and its `definition` stays the screen's
    # first-row clock, so `stored_first_row` and the corpus gates do not move (todo 601 design,
    # docs/plans/2026-12-06-builder-passthrough-columns-design.md). An output is here or in
    # `builder_path_dependent`, never both.
    builder_reach: Mapping[str, Callable[[FeatureFactoryConfig], int]] = field(default_factory=dict)
    definition: Callable[[FeatureFactoryConfig, str], int | Mapping[str, int]] | None = None
    # Absolute float32 tolerance at which the declared memory holds. 0.0 means exact. A non-zero
    # value needs a comment in the kernel module giving the source of the last-bit difference
    # (cumsum-based rolling statistics, Wilder recursions).
    memory_atol: float = 0.0
    # A deliberate lookahead positive control: the causality probe must fail it.
    acausal_control: bool = False
    # The kernel handles a volume-basis change itself, or does not read the volume level. Any
    # other volume kernel runs per basis segment with the rows whose window spans a segment start
    # masked (`_guard_volume`, todo 560): a window across a basis change carries a level shift.
    # No kernel sees a non-finite volume: `compute_kernels` raises on one (todo 564).
    volume_basis_safe: bool = False
    # Outputs undefined by construction on whole timeframes (a session flag on 1d, a
    # minute-of-hour encoding on 1h): `compute_kernels` writes them NaN there, in one place,
    # and `applicable_outputs` leaves them out (design D1 rule 3, todo 584). A kernel with a
    # declaration is scheduled only when the caller supplies the `tf` external input, the same
    # refusal a volume kernel gets without `volume_basis`.
    not_applicable: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # Outputs where 0.0 is the measured state (an event flag or a count over a fully observed
    # window): the pilot gate's fill audit skips them (design D1 rule 4, todo 584).
    zero_is_state: frozenset[str] = frozenset()
    # Outputs whose object (a level, a node, a value area, a gap, a swing, a zone, an event in
    # the window) may not exist at a row of real data: NaN there by design (D1 rule 2, todo 584
    # 4b-2 group 4). Each carries its none mask (`_<output>_is_none`): 1 where the kernel's own
    # object or validity state is false. The rebuild writer counts, per unit, the rows where it is
    # 0 (present) and of those the NaN ones; the corpus gate's G6 judges that share (186-31).
    object_dependent: frozenset[str] = frozenset()
    # zero_is_state outputs that are NaN (present, unmeasured) on a degenerate input row, never a
    # measured 0.0: a detection tolerance that scales by an invalid ATR (a count over an empty
    # set would read as measured, 186-31 review round 6), or a ratio over a zero bar range or an
    # invalid ATR. The single declaration the contract tests and the kernels'
    # `invalid_input_fallback(nan_state_keys=...)` both read.
    degenerate_input_state: frozenset[str] = frozenset()


class Alignment(enum.Enum):
    """When a caller-supplied value is available relative to the row it is aligned to.

    Part of the causality contract: the probe truncates inputs it is given, so it cannot see
    how the caller aligned an external. Each member needs a builder in features.external_inputs
    (`_BUILT_ALIGNMENTS`) and a raw-input truncation runner in tests/unit/intelligence/
    test_macro_alignment.py.
    """

    # One value for the whole series, known before the first row (the symbol).
    CONSTANT_PER_SERIES = "constant_per_series"
    # A daily record available from the 16:00 ET close of its date, aligned with
    # kernels.macro.daily_asof_indices: a row reads only records closed by its bar end.
    DAILY_ASOF_CLOSE = "daily_asof_close"
    # A daily close on a daily reference grid (one row per date, the union of the symbols' 1d
    # dates, NaN where a symbol has no bar): value final at that date's 16:00 ET close. Only the
    # daily-grid kernels (cross_asset_daily, factor_beta_daily) read it; it is never aligned to
    # intraday rows, which read the kernels' records through DAILY_ASOF_CLOSE.
    DAILY_REFERENCE_GRID = "daily_reference_grid"
    # A higher-timeframe value keyed by its bar's close time (the next HTF bar's start) and read
    # with kernels.cross_tf.ctf_row_inputs: a row reads only HTF bars closed by its bar start.
    HTF_ASOF_CLOSE = "htf_asof_close"


@dataclass(frozen=True)
class ExternalInput:
    """A caller-supplied per-row input on the row grid (a symbol string, daily macro values).

    `alignment` is part of the causality contract; the registry refuses one that is not an
    `Alignment` member.
    """

    name: str
    dtype: np.dtype
    alignment: Alignment


def _where(kernel: Kernel) -> str:
    return f"{kernel.name!r} ({kernel.module or 'unstamped'})"


def _check_memory(kernel: Kernel, config: FeatureFactoryConfig) -> int:
    value = kernel.memory(config)
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 0:
        raise KernelRegistryError(
            f"kernel {_where(kernel)} declares invalid memory {value!r}; need a non-negative int"
        )
    return int(value)


@dataclass(frozen=True)
class KernelRegistry:
    kernels: tuple[Kernel, ...]
    external_inputs: tuple[ExternalInput, ...] = ()
    # Lookup and plan caches, filled by `from_kernels` (the registry is immutable afterwards).
    _by_name: dict[str, Kernel] = field(init=False, repr=False, compare=False, default_factory=dict)
    _by_output: dict[str, Kernel] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )
    _upstream_cache: dict[str, list[Kernel]] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )
    _plans: dict[tuple[str, ...] | None, tuple[Kernel, ...]] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )

    @classmethod
    def from_kernels(
        cls,
        kernels: tuple[Kernel, ...] | list[Kernel],
        external_inputs: tuple[ExternalInput, ...] | list[ExternalInput] = (),
    ) -> KernelRegistry:
        kernels = tuple(kernels)
        external_inputs = tuple(external_inputs)
        external_names: set[str] = set()
        for external in external_inputs:
            if external.name in external_names:
                raise KernelRegistryError(f"duplicate external input {external.name!r}")
            if external.name in BAR_FIELDS:
                raise KernelRegistryError(
                    f"external input {external.name!r} collides with a bar field"
                )
            if not isinstance(external.alignment, Alignment):
                raise KernelRegistryError(
                    f"external input {external.name!r} alignment {external.alignment!r} is not "
                    "an Alignment member"
                )
            external_names.add(external.name)
        by_name: dict[str, Kernel] = {}
        by_output: dict[str, Kernel] = {}
        for kernel in kernels:
            if kernel.name in by_name:
                raise KernelRegistryError(
                    f"duplicate kernel name {kernel.name!r}: {_where(by_name[kernel.name])} "
                    f"and {_where(kernel)}"
                )
            by_name[kernel.name] = kernel
            for output in kernel.outputs:
                if output in by_output:
                    raise KernelRegistryError(
                        f"duplicate output {output!r}: {_where(by_output[output])} "
                        f"and {_where(kernel)}"
                    )
                by_output[output] = kernel
        for name in sorted(external_names & set(by_output)):
            raise KernelRegistryError(
                f"external input {name!r} equals the output of {_where(by_output[name])}"
            )
        for kernel in kernels:
            marked = set(kernel.builder_path_dependent)
            if marked - set(kernel.outputs) or not all(kernel.builder_path_dependent.values()):
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} builder_path_dependent {sorted(marked)} must name "
                    "its own outputs, each with a reason"
                )
            if kernel.builder_reach:
                reach_keys = set(kernel.builder_reach)
                if reach_keys - set(kernel.outputs) or reach_keys & marked:
                    raise KernelRegistryError(
                        f"kernel {_where(kernel)} builder_reach {sorted(reach_keys)} must name "
                        "its own outputs and none that builder_path_dependent also names"
                    )
            if marked and kernel.path_dependent:
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} is path dependent itself; builder_path_dependent is "
                    "for pass-throughs of a path-dependent builder"
                )
        for kernel in kernels:
            unmasked = {o for o in kernel.object_dependent if f"_{o}_is_none" not in kernel.outputs}
            if unmasked:
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} declares object_dependent {sorted(unmasked)} without "
                    "their none masks (the per-row presence the rebuild writer counts)"
                )
            for field_name in (
                "not_applicable",
                "zero_is_state",
                "object_dependent",
                "degenerate_input_state",
            ):
                stray = set(getattr(kernel, field_name)) - set(kernel.outputs)
                if stray:
                    raise KernelRegistryError(
                        f"kernel {_where(kernel)} declares {field_name} {sorted(stray)}, which "
                        "are not among its outputs"
                    )
            ungated = kernel.degenerate_input_state - kernel.zero_is_state
            if ungated:
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} declares degenerate_input_state {sorted(ungated)} outside "
                    "zero_is_state (the contract tests' exemption and the G3 fill audit's skip "
                    "both key on zero_is_state membership)"
                )
            if kernel.path_dependent and not kernel.path_dependent_reason.strip():
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} is path_dependent without a path_dependent_reason"
                )
            for name in kernel.inputs:
                if (
                    name not in BAR_FIELDS
                    and name not in DERIVED_INPUTS
                    and name not in by_output
                    and name not in external_names
                ):
                    raise KernelRegistryError(
                        f"kernel {_where(kernel)} input {name!r} is not a bar field, a declared "
                        "external input or another kernel's output"
                    )
        registry = cls(kernels=kernels, external_inputs=external_inputs)
        registry._by_name.update(by_name)
        registry._by_output.update(by_output)
        registry.topological_order()  # raises on an input cycle and caches the full order
        return registry

    def _external_names(self) -> frozenset[str]:
        return frozenset(external.name for external in self.external_inputs)

    def _upstream(self, kernel: Kernel) -> list[Kernel]:
        cached = self._upstream_cache.get(kernel.name)
        if cached is None:
            seen: dict[str, Kernel] = {}
            external = self._external_names()
            for name in kernel.inputs:
                if name not in BAR_FIELDS and name not in DERIVED_INPUTS and name not in external:
                    producer = self.by_output(name)
                    seen[producer.name] = producer
            cached = self._upstream_cache[kernel.name] = [seen[key] for key in sorted(seen)]
        return cached

    def by_name(self, name: str) -> Kernel:
        try:
            return self._by_name[name]
        except KeyError:
            raise KernelRegistryError(f"unknown kernel {name!r}") from None

    def by_output(self, output: str) -> Kernel:
        try:
            return self._by_output[output]
        except KeyError:
            raise KernelRegistryError(f"unknown feature output {output!r}") from None

    def _walk(self, roots: list[Kernel]) -> dict[str, Kernel]:
        """Depth-first post-order from `roots`: each kernel after its upstream. Raises on a cycle."""
        done: dict[str, Kernel] = {}
        visiting: set[str] = set()

        def visit(kernel: Kernel, path: tuple[str, ...]) -> None:
            if kernel.name in done:
                return
            if kernel.name in visiting:
                raise KernelRegistryError("input cycle: " + " -> ".join((*path, kernel.name)))
            visiting.add(kernel.name)
            for up in self._upstream(kernel):
                visit(up, (*path, kernel.name))
            visiting.discard(kernel.name)
            done[kernel.name] = kernel

        for root in roots:
            visit(root, ())
        return done

    def topological_order(
        self, outputs: list[str] | tuple[str, ...] | None = None
    ) -> tuple[Kernel, ...]:
        """Kernels upstream first, ties by name. With `outputs`, only the kernels producing them
        and their upstream, in the same relative order. Memoized per `tuple(outputs)`."""
        key = None if outputs is None else tuple(outputs)
        plan = self._plans.get(key)
        if plan is not None:
            return plan
        full = self._plans.get(None)
        if full is None:
            full = tuple(self._walk(sorted(self.kernels, key=lambda k: k.name)).values())
            self._plans[None] = full
        if key is None:
            return full
        needed = self._walk([self.by_output(output) for output in key])
        plan = self._plans[key] = tuple(k for k in full if k.name in needed)
        return plan

    def _path_dependent_source(self, kernel: Kernel) -> Kernel | None:
        """The kernel (itself or the first upstream) declared path dependent, else None."""
        if kernel.path_dependent:
            return kernel
        for up in self._upstream(kernel):
            source = self._path_dependent_source(up)
            if source is not None:
                return source
        return None

    def is_path_dependent(self, output: str) -> bool:
        return self._path_dependent_source(self.by_output(output)) is not None

    def is_anchored_member(self, output: str) -> bool:
        """True when the kernel producing `output` is itself a certified anchored kernel and every
        path-dependent kernel it reads is certified too. A downstream kernel that only reads an
        anchored output is not a member: it declares its own reach or stays refused."""
        kernel = self.by_output(output)
        if not (kernel.path_dependent and kernel.anchored_start_independent):
            return False
        stack, seen = list(self._upstream(kernel)), {kernel.name}
        while stack:
            k = stack.pop()
            if k.name in seen:
                continue
            seen.add(k.name)
            if k.path_dependent and not k.anchored_start_independent:
                return False
            stack.extend(self._upstream(k))
        return True

    def anchored_reach(self, output: str, config: FeatureFactoryConfig, tf: str) -> int:
        """Bars after which `output` of a certified anchored kernel no longer depends on where the
        series starts: its own anchored warmup (the periods it needs plus the partial period the
        series may start in) or the largest effective memory of the finite-memory kernels it reads
        (the ATR normalizer, the rolling POC), whichever is longer: the anchored state is rebuilt
        from the bars of its own period and the normalizer from its own window. A timeframe with no period, or an uncertified output,
        raises."""
        if not self.is_anchored_member(output):
            raise KernelRegistryError(f"{output!r} is not a certified anchored output")
        if self.declares_builder_reach(output):
            # the anchored reach counts bars of the anchor period; a builder reach counts the
            # builder's daily rows, and feature_memory_bars would return the anchored reach alone
            raise KernelRegistryError(
                f"{output!r} is anchored and also declares or reads a builder_reach: its reach is "
                "not declared (a certified anchored kernel reads no builder pass-through)"
            )
        kernel = self.by_output(output)
        anchor = self.anchor_of_kernel(kernel, output)
        if anchor not in (ANCHOR_SESSION_OPEN, ANCHOR_WEEK_OPEN):
            raise KernelRegistryError(f"kernel {_where(kernel)} anchor {anchor!r} has no period")
        if any(up.path_dependent for up in self._upstream(kernel)):
            raise KernelRegistryError(
                f"kernel {_where(kernel)} reads a path-dependent kernel: its reach is not declared"
            )
        periods = int(kernel.anchor_periods.get(output, 0))
        # the periods it needs, the partial period the series may start in, and one bar: the first
        # bar of the next period still reads the previous period's accumulator (measured, above_wk_vwap)
        own = (periods + 1) * anchor_period_bars(anchor, config, tf) + 1
        upstream = [self.effective_memory_bars(up.name, config) for up in self._upstream(kernel)]
        return max([own, *upstream])

    def builder_path_dependent_reason(self, output: str) -> str | None:
        """Why `output`, a pass-through of an external builder, depends on where the builder's
        series starts (its kernel's `builder_path_dependent`); None when it does not."""
        return self.by_output(output).builder_path_dependent.get(output)

    def builder_path_dependent_source(self, output: str) -> tuple[str, str] | None:
        """(marked output, reason) for the first output `output` is, or reads through its kernel
        inputs, that is a marked pass-through of a path-dependent builder; None when none is.
        A consumer of a marked output inherits its dependence on the builder's series start."""
        seen: set[str] = set()
        external = self._external_names()

        def walk(name: str) -> tuple[str, str] | None:
            if name in seen:
                return None
            seen.add(name)
            kernel = self.by_output(name)
            reason = kernel.builder_path_dependent.get(name)
            if reason is not None:
                return name, reason
            for inp in kernel.inputs:
                if inp not in BAR_FIELDS and inp not in DERIVED_INPUTS and inp not in external:
                    found = walk(inp)
                    if found is not None:
                        return found
            return None

        return walk(output)

    def effective_memory_bars(self, name: str, config: FeatureFactoryConfig) -> int:
        kernel = self.by_name(name)
        source = self._path_dependent_source(kernel)
        if source is not None:
            raise KernelRegistryError(
                f"kernel {_where(kernel)} has no finite memory: {_where(source)} is path "
                f"dependent ({source.path_dependent_reason}); compute it from the series start"
            )
        own = _check_memory(kernel, config)
        upstream = [self.effective_memory_bars(up.name, config) for up in self._upstream(kernel)]
        return own + (max(upstream) if upstream else 0)

    def declares_builder_reach(self, output: str) -> bool:
        """True when `output` or any registry output it reads declares a `builder_reach`: its
        reach is counted in the builder's daily rows, so it is no member on a source that is not
        daily (a numeric reach-versus-memory test would admit it when a window changes)."""
        external = self._external_names()
        kernel = self.by_output(output)
        return output in kernel.builder_reach or any(
            self.declares_builder_reach(name)
            for name in kernel.inputs
            if name not in BAR_FIELDS and name not in DERIVED_INPUTS and name not in external
        )

    def builder_reach_bars(self, output: str, config: FeatureFactoryConfig) -> int:
        """The rows `output` reaches back through the declared `builder_reach` of a pass-through
        (its own or an upstream one): a kernel's own memory plus the largest reach of the
        registry outputs it reads, never below its own declaration. 0 when nothing in its
        ancestry declares one."""
        external = self._external_names()
        kernel = self.by_output(output)
        own = kernel.builder_reach.get(output)
        declared = 0 if own is None else own(config)
        if not isinstance(declared, int) or isinstance(declared, bool) or declared < 0:
            raise KernelRegistryError(
                f"kernel {_where(kernel)} declares invalid builder_reach {declared!r} for "
                f"{output!r}; need an int >= 0"
            )
        upstream = [
            self.builder_reach_bars(name, config)
            for name in kernel.inputs
            if name not in BAR_FIELDS and name not in DERIVED_INPUTS and name not in external
        ]
        return max(declared, _check_memory(kernel, config) + max(upstream, default=0))

    def definition_warmup(self, output: str, config: FeatureFactoryConfig, tf: str) -> int:
        """The first row `output` can exist on `tf`, from the series start: the producing
        kernel's declared definition (its memory when it declares none) plus the largest
        definition warmup of the inputs it reads. A path-dependent kernel without a
        memory_anchor and definition raises."""
        return self._definition(self.by_output(output), config, tf, output)

    def _definition(
        self, kernel: Kernel, config: FeatureFactoryConfig, tf: str, output: str
    ) -> int:
        if kernel.path_dependent and (
            kernel.definition is None or self.anchor_of_kernel(kernel, output) not in MEMORY_ANCHORS
        ):
            raise KernelRegistryError(
                f"kernel {_where(kernel)} is path dependent without a memory_anchor in "
                f"{sorted(MEMORY_ANCHORS)} and a definition"
            )
        if kernel.definition is None:
            own = _check_memory(kernel, config)
        else:
            declared = kernel.definition(config, tf)
            own = declared[output] if isinstance(declared, Mapping) else declared
            if not isinstance(own, int) or isinstance(own, bool) or own < 0:
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} declares invalid definition {own!r}; need an int >= 0"
                )
        external = self._external_names()
        upstream = [
            self._definition(self.by_output(name), config, tf, name)
            for name in kernel.inputs
            if name not in BAR_FIELDS and name not in DERIVED_INPUTS and name not in external
        ]
        # A path-dependent definition counts from the series start (an absolute row); any other
        # counts from where its inputs are defined.
        if kernel.path_dependent:
            return max([own, *upstream])
        return own + (max(upstream) if upstream else 0)

    @staticmethod
    def anchor_of_kernel(kernel: Kernel, output: str) -> str:
        anchor = kernel.memory_anchor
        return anchor.get(output, "") if isinstance(anchor, Mapping) else anchor

    def anchor_of(self, output: str) -> str:
        """The anchor of the path-dependent source behind `output` ("" when none)."""
        source = self._path_dependent_source(self.by_output(output))
        if source is None:
            return ""
        if source.name == self.by_output(output).name:
            return self.anchor_of_kernel(source, output)
        anchors = source.memory_anchor
        return anchors if isinstance(anchors, str) else max(anchors.values())

    def outputs(self) -> tuple[str, ...]:
        return tuple(sorted(o for kernel in self.kernels for o in kernel.outputs))

    def feature_columns(self) -> tuple[str, ...]:
        """Outputs that are feature columns; a leading underscore marks an intermediate."""
        return tuple(o for o in self.outputs() if not o.startswith("_"))

    def applicable_outputs(self, tf: str) -> frozenset[str]:
        """Feature columns meaningful on `tf`: those not declared not_applicable on it."""
        columns = frozenset(self.feature_columns())
        return columns - self.not_applicable_outputs(tf)

    def object_dependent_outputs(self) -> frozenset[str]:
        """Every output declared object dependent, across all kernels."""
        return frozenset(o for kernel in self.kernels for o in kernel.object_dependent)

    def not_applicable_outputs(self, tf: str) -> frozenset[str]:
        """Every output name declared not applicable on `tf`, across all kernels."""
        return frozenset(
            output
            for kernel in self.kernels
            for output, tfs in kernel.not_applicable.items()
            if tf in tfs
        )


def constant_value(values: np.ndarray, what: str) -> str:
    """The one value of a per-row external input that is constant over the series.

    Raises ValueError for no rows or a value that changes across rows: a kernel that branches
    on it must not silently mix two series.
    """
    column = np.asarray(values, dtype=object)
    if len(column) == 0:
        raise ValueError(f"a kernel that reads {what} needs at least one row")
    first = column[0]
    if not all(v == first for v in column):
        raise ValueError(
            f"the {what} input changes across rows; a kernel runs one series at a time"
        )
    return str(first)


def constant_tf(tf_values: np.ndarray) -> str:
    """The one timeframe of a series from the per-row `tf` external input."""
    return constant_value(tf_values, "tf")


def discover_kernels(package: str = _DEFAULT_PACKAGE) -> KernelRegistry:
    """Import every non-underscore module in `package` and collect its `KERNELS` tuple."""
    pkg = importlib.import_module(package)
    found: list[Kernel] = []
    externals: list[ExternalInput] = []
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        module_path = f"{package}.{info.name}"
        module = importlib.import_module(module_path)
        module_externals = getattr(module, "EXTERNAL_INPUTS", ())
        if not isinstance(module_externals, tuple) or not all(
            isinstance(e, ExternalInput) for e in module_externals
        ):
            raise KernelRegistryError(
                f"{module_path}.EXTERNAL_INPUTS must be a tuple of ExternalInput"
            )
        externals.extend(module_externals)
        kernels = getattr(module, "KERNELS", None)
        if kernels is None:
            continue
        if not isinstance(kernels, tuple) or not all(isinstance(k, Kernel) for k in kernels):
            raise KernelRegistryError(f"{module_path}.KERNELS must be a tuple of Kernel")
        found.extend(dataclasses.replace(k, origin=info.name, module=module_path) for k in kernels)
    return KernelRegistry.from_kernels(found, externals)


@functools.lru_cache(maxsize=1)
def default_registry() -> KernelRegistry:
    return discover_kernels()


# Registry feature columns the legacy FeatureVector (the dormant streaming contract) does not
# carry, each with the reason: only the kernel path computes them and only feature_vectors stores
# them. The legacy contract is not extended, so a test that holds the registry against
# FeatureVector subtracts exactly these.
KERNEL_ONLY_COLUMNS: Mapping[str, str] = {
    "high_low_spread": "todo 553: added after 186-24 (migration 526)",
    "roll_spread": "todo 553: added after 186-24 (migration 526)",
    "market_residual_return": "todo 584 item 8 (D2): add-list, migration 559",
    "idiosyncratic_volatility": "todo 584 item 8 (D2): add-list, migration 559",
    "market_residual_z": "todo 584 item 8 (D2): add-list, migration 559",
    "market_residual_lag1_acf": "todo 584 item 8 (D2): add-list, migration 559",
    "residual_beta_stability": "todo 584 item 8 (D2): add-list, migration 559",
    "max_daily_return": "todo 584 item 8 (D2): add-list, migration 559",
    "max_drawdown": "todo 584 item 8 (D2): add-list, migration 559",
    "downside_deviation": "todo 584 item 8 (D2): add-list, migration 559",
    "size_proxy": "todo 584 item 8 (D2): add-list, migration 559",
    "dividend_yield": "todo 584 item 8 (D2): add-list, migration 559",
    "flight_quality_trailing": "todo 601: trailing-window sibling of flight_quality, migration 656",
}


def feature_memory_bars(
    output: str,
    config: FeatureFactoryConfig,
    registry: KernelRegistry | None = None,
    tf: str = "1d",
) -> int:
    """The reach in bars of the stored column `output` as a feature member (D-26, the one source):
    the larger of the producing kernel's effective memory and the first row its value can exist
    (`definition_warmup` on `tf`).

    The effective memory is the seed-independence span the rebuild masks. A pass-through of an
    external builder declares it 0 (the writer feeds the builder the full source history, so a
    stored value does not depend on where the row grid starts), but the value still reaches back
    over the builder's window, which the kernel's `definition` states. A member's certificate bound,
    warmup mask and E17 memory read this reach (todo 674). For every other kernel the definition
    defaults to the memory, so nothing changes."""
    reg = registry if registry is not None else default_registry()
    if reg.is_anchored_member(output):
        return max(
            reg.anchored_reach(output, config, tf), reg.definition_warmup(output, config, tf)
        )
    memory = reg.effective_memory_bars(reg.by_output(output).name, config)
    return max(
        memory, reg.definition_warmup(output, config, tf), reg.builder_reach_bars(output, config)
    )


def _is_none_mask(name: str) -> bool:
    return name.startswith("_") and name.endswith("_is_none")


def require_finite_volume(
    volume: np.ndarray, where: str, ts: Sequence[object] | np.ndarray | None = None
) -> None:
    """Raise when a non-finite volume (a NULL-volume bar) reaches compute (todo 564).

    Since migration 543 the tradeable view nulls volume only for kind `venue`, which canonical
    does not hold, so no timeframe serves a NULL volume and the dropped-bar masking of todos
    560/563 was deleted. A NULL volume reaching a kernel means an input changed: it is loud.
    """
    bad = ~np.isfinite(np.asarray(volume, dtype=float))
    if bad.any():
        first = int(np.argmax(bad))
        at = f" (ts {ts[first]})" if ts is not None and len(ts) == len(bad) else ""
        raise KernelRegistryError(
            f"{where}: {int(bad.sum())} non-finite volume value(s), first at row {first}{at}; "
            "a NULL volume must not reach compute"
        )


def _guard_volume(
    kernel: Kernel, cut: Mapping[str, np.ndarray], basis: np.ndarray, config: object
) -> tuple[Mapping[str, np.ndarray], np.ndarray]:
    """Run a volume-reading kernel that is not basis-safe per volume-basis segment (todo 555/560).

    A window spanning a basis change carries a level shift, so the kernel runs on each basis
    segment alone and an output row is NaN (a none-mask row is 1) when its trailing `memory + 1`
    bars span a segment start: the declared memory then still holds, and the seam is loud
    (tests/unit/intelligence/test_basis_guard_invariant.py proves both ways).

    A path-dependent kernel runs through the whole series unmasked: it weights by volume (VWAP,
    volume profile) rather than reading its level, so a basis change shifts weights by the basis
    ratio (at most about 5% of a sigma on the synthetic seam probe), while a restart at the seam
    lost the accumulated state and erred by up to 3 sigma.
    """
    starts = volume_basis_segment_starts(basis)
    n = len(starts)
    if kernel.path_dependent or not starts.any():
        return kernel.compute(cut, config), np.zeros(n, dtype=bool)  # type: ignore[arg-type]
    bounds = np.unique(starts)
    out: dict[str, np.ndarray] = {}
    for lo, hi in zip(bounds, [*bounds[1:], n], strict=True):
        part = {
            k: v[lo:hi] if getattr(v, "ndim", 0) >= 1 and len(v) == n else v for k, v in cut.items()
        }
        for name, column in kernel.compute(part, config).items():  # type: ignore[arg-type]
            column = np.asarray(column)
            if name not in out:
                out[name] = (
                    np.full(n, np.nan) if column.dtype.kind == "f" else np.empty(n, column.dtype)
                )
            out[name][lo:hi] = column
    memory = int(kernel.memory(config))  # type: ignore[arg-type]
    rows = np.arange(n)
    # A segment start s splits the windows that hold both s - 1 and s: rows s .. s + memory - 1.
    masked = _trailing_hits((starts == rows) & (rows > 0), memory - 1)
    for name, column in out.items():
        if column.dtype.kind != "f":
            raise KernelRegistryError(
                f"kernel {_where(kernel)} output {name!r} has dtype {column.dtype}; the volume "
                "basis guard can only mask float outputs"
            )
        if _is_none_mask(name):
            # a segment's own row 0 is NaN in a none-mask column; the writer reads NaN as neither
            # present nor missing, so it reads as missing (1)
            column[np.isnan(column)] = 1.0
        column[masked] = 1.0 if _is_none_mask(name) else np.nan
    return out, masked


def _trailing_hits(event: np.ndarray, reach: int) -> np.ndarray:
    """Rows whose trailing `reach + 1` bars hold an event row."""
    rows = np.arange(len(event))
    counts = np.cumsum(event)
    before = np.where(rows - reach - 1 >= 0, counts[np.maximum(rows - reach - 1, 0)], 0)
    return counts - before > 0


def _guard_downstream(
    kernel: Kernel,
    cut: Mapping[str, np.ndarray],
    dirty: Mapping[str, np.ndarray],
    config: object,
) -> tuple[Mapping[str, np.ndarray], np.ndarray]:
    """Run a kernel that reads a guarded kernel's masked output (todo 560, transitive).

    The guard's masked rows arrive as NaN, and a cumulative or cumsum-based statistic downstream
    turns one NaN into 0.0 on every later row, or reads NaN as "no event". So a masked input row
    enters as 0.0 and an output row is masked (NaN, 1 for a none-mask column) when its trailing
    `memory + 1` input rows hold a masked row. The output's own masked rows feed the next kernel.
    """
    if kernel.path_dependent:
        raise KernelRegistryError(
            f"kernel {_where(kernel)} is path dependent and reads a volume-guarded output; a "
            "path-dependent kernel has no trailing memory to mask by"
        )
    event = np.logical_or.reduce([dirty[name] for name in kernel.inputs if name in dirty])
    clean = {
        name: (
            np.where(dirty[name], 0.0, np.asarray(column, dtype=float)) if name in dirty else column
        )
        for name, column in cut.items()
    }
    out = {name: np.array(column) for name, column in kernel.compute(clean, config).items()}  # type: ignore[arg-type]
    masked = _trailing_hits(event, int(kernel.memory(config)))  # type: ignore[arg-type]
    for name, column in out.items():
        if column.dtype.kind != "f":
            raise KernelRegistryError(
                f"kernel {_where(kernel)} output {name!r} has dtype {column.dtype}; the volume "
                "basis guard can only mask float outputs"
            )
        column[masked] = 1.0 if _is_none_mask(name) else np.nan
    return out, masked


def compute_kernels(
    registry: KernelRegistry,
    inputs: Mapping[str, np.ndarray],
    config: FeatureFactoryConfig,
    outputs: list[str] | tuple[str, ...] | None = None,
) -> dict[str, np.ndarray]:
    """Run kernels in topological order and return one array per output, each of length n.

    With `outputs`, only the kernels producing them and their upstream run. Arrays keep the
    dtype the kernel computed in (float64 for the moved feature_factory kernels); the kernel's
    declared `dtype` is the persistence dtype, applied by the writer and by the probe.
    """
    order = registry.topological_order(outputs)
    external = registry._external_names()
    produced = {o for kernel in order for o in kernel.outputs}
    derived = {name for kernel in order for name in kernel.inputs if name in DERIVED_INPUTS}
    for kernel in order:
        for name in kernel.inputs:
            if name not in produced and name not in inputs and name not in derived:
                kind = "external input" if name in external else "bar field"
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} needs {kind} {name!r}, which the caller did not supply"
                )
    if any("volume" in k.inputs for k in order):
        require_finite_volume(inputs["volume"], "compute_kernels", inputs.get("ts"))
    guarded = [k for k in order if "volume" in k.inputs and not k.volume_basis_safe]
    if guarded and "volume_basis" not in inputs:
        raise KernelRegistryError(
            f"kernels {sorted(k.name for k in guarded)} read volume and need the bar field "
            "'volume_basis', which the caller did not supply"
        )
    declared = [k for k in order if k.not_applicable]
    series_tf: str | None = None
    if declared:
        tf_column = inputs.get("tf")
        if tf_column is None or len(tf_column) == 0:
            raise KernelRegistryError(
                f"kernels {sorted(k.name for k in declared)} declare not_applicable outputs "
                "and need the 'tf' external input, which the caller did not supply"
            )
        try:
            series_tf = constant_tf(tf_column)
        except ValueError as error:
            raise KernelRegistryError(str(error)) from None
    n = next((len(inputs[f]) for f in BAR_FIELDS if f in inputs), None)
    if n is None:
        raise KernelRegistryError("compute_kernels needs at least one bar field in inputs")
    values: dict[str, np.ndarray] = dict(inputs)
    for name in derived:
        for needed in DERIVED_INPUTS[name][0]:
            if needed not in inputs:
                raise KernelRegistryError(
                    f"derived input {name!r} needs bar field {needed!r}, which the caller did not supply"
                )
    values.update(build_derived_inputs(derived, inputs))
    result: dict[str, np.ndarray] = {}
    dirty: dict[str, np.ndarray] = {}  # output -> rows the volume guard masked
    for kernel in order:
        # None only when no kernel declared anything; `None in tfs` is False, so `undefined`
        # is then the empty set and every kernel runs.
        undefined = {name for name, tfs in kernel.not_applicable.items() if series_tf in tfs}
        if undefined and set(kernel.outputs) <= undefined:
            # wholly not applicable here: never run. The per-output write below makes a fresh
            # NaN array per output, so the placeholder values are never read.
            out, masked = dict.fromkeys(kernel.outputs, math.nan), None
        else:
            cut = {name: values[name] for name in kernel.inputs}
            if "volume" in kernel.inputs and not kernel.volume_basis_safe:
                out, masked = _guard_volume(kernel, cut, values["volume_basis"], config)
            elif any(name in dirty for name in kernel.inputs):
                out, masked = _guard_downstream(kernel, cut, dirty, config)
            else:
                out, masked = kernel.compute(cut, config), None
        if masked is not None and masked.any():
            dirty.update({name: masked for name in kernel.outputs})
        for name in kernel.outputs:
            if name not in out:
                raise KernelRegistryError(f"kernel {_where(kernel)} did not return output {name!r}")
            # the one place a declared-not-applicable output becomes NaN on this timeframe
            arr = np.full(n, np.nan) if name in undefined else np.asarray(out[name])
            if arr.shape[0] != n:
                raise KernelRegistryError(
                    f"kernel {_where(kernel)} output {name!r} has {arr.shape[0]} rows for {n} "
                    "input rows"
                )
            values[name] = arr
            result[name] = arr
    return result
