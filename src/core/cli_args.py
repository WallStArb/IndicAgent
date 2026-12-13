"""Command-line helpers shared by the services and scripts.

argparse keeps only the last occurrence of a repeated `nargs="+"` flag, so
`--symbols A --symbols B` measured B alone with no message (todo 725). `RepeatableValues` keeps
every occurrence, in order, each value once (a name given twice would weigh twice in a
cross-sectional statistic); a flag given at least once replaces its default, never extends it.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Any


class RepeatableValues(argparse.Action):
    """`action=` for a list-valued flag: each occurrence adds its values."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        current = getattr(namespace, self.dest, None)
        # The parser seeds the namespace with the default object itself, so identity marks the
        # first occurrence: it starts a fresh list instead of appending to the default.
        kept: list[Any] = [] if current is self.default or current is None else list(current)
        added = [values] if isinstance(values, str) or values is None else values
        kept.extend(value for value in added if value not in kept)
        setattr(namespace, self.dest, kept)
