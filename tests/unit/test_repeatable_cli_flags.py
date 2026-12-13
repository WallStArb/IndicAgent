"""A list-valued CLI flag keeps every occurrence (todo 725).

argparse keeps only the last occurrence of a repeated `nargs="+"` flag, so
`--symbols A --symbols B` measured B alone and said nothing. Every flag that takes a list now
declares `action=RepeatableValues`, and a test over the source tree fails on one that does not.
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

import pytest

from src.core.cli_args import RepeatableValues

REPO = Path(__file__).resolve().parents[2]
_ROOTS = ("services", "scripts", "tools")
_LIST_NARGS = {"+", "*"}


def _parser(**kwargs: object) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--names", nargs="+", action=RepeatableValues, **kwargs)  # type: ignore[arg-type]
    return parser


def test_repeated_flag_keeps_every_name_in_order() -> None:
    args = _parser().parse_args(["--names", "A", "B", "--names", "C", "--names", "D", "E"])
    assert args.names == ["A", "B", "C", "D", "E"]


def test_a_value_given_twice_is_kept_once() -> None:
    args = _parser().parse_args(["--names", "A", "B", "--names", "B", "C", "C"])
    assert args.names == ["A", "B", "C"]


def test_comma_list_flags_keep_every_occurrence() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--jobs", type=lambda v: [j for j in v.split(",") if j], action=RepeatableValues
    )
    assert parser.parse_args(["--jobs", "a,b", "--jobs", "c"]).jobs == ["a", "b", "c"]


def test_single_flag_is_unchanged() -> None:
    assert _parser().parse_args(["--names", "A", "B"]).names == ["A", "B"]


def test_absent_flag_keeps_its_default() -> None:
    assert _parser().parse_args([]).names is None
    assert _parser(default=["x", "y"]).parse_args([]).names == ["x", "y"]


def test_given_flag_replaces_a_default_and_never_appends_to_it() -> None:
    parser = _parser(default=["1d", "5m"])
    assert parser.parse_args(["--names", "4h"]).names == ["4h"]
    assert parser.parse_args(["--names", "4h", "--names", "1m"]).names == ["4h", "1m"]


def test_a_second_parse_does_not_inherit_the_first() -> None:
    parser = _parser(default=["1d"])
    parser.parse_args(["--names", "A", "--names", "B"])
    assert parser.parse_args(["--names", "C"]).names == ["C"]
    assert parser.parse_args([]).names == ["1d"]


def test_typed_values_are_converted_per_occurrence() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", nargs="+", type=int, action=RepeatableValues)
    assert parser.parse_args(["--years", "2026", "--years", "2025"]).years == [2026, 2025]


def _unrepeatable_flags() -> list[str]:
    found: list[str] = []
    for root in _ROOTS:
        for path in sorted((REPO / root).rglob("*.py")):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "add_argument"
                ):
                    continue
                kwargs = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                first = node.args[0] if node.args else None
                if not (isinstance(first, ast.Constant) and str(first.value).startswith("-")):
                    continue  # a positional cannot be repeated
                nargs = kwargs.get("nargs")
                type_arg = kwargs.get("type")
                comma_list = isinstance(type_arg, ast.Lambda) and ".split" in ast.unparse(type_arg)
                if not comma_list and not (
                    isinstance(nargs, ast.Constant) and nargs.value in _LIST_NARGS
                ):
                    continue
                action = kwargs.get("action")
                if not (isinstance(action, ast.Name) and action.id == "RepeatableValues"):
                    found.append(f"{path.relative_to(REPO)}:{node.lineno}")
    return found


@pytest.mark.unit
def test_every_list_flag_in_the_source_tree_keeps_repeated_occurrences() -> None:
    assert _unrepeatable_flags() == []
