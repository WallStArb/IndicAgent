"""The integration conftest distributes by class under xdist (todo 717)."""

from types import SimpleNamespace

import pytest

from tests.integration import conftest


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("load", "loadscope"),
        ("loadgroup", "loadscope"),
        ("worksteal", "loadscope"),
        ("loadscope", "loadscope"),
        ("loadfile", "loadfile"),
        ("each", "each"),
        ("no", "no"),
    ],
)
def test_the_controller_keeps_each_class_on_one_worker(given: str, kept: str) -> None:
    config = SimpleNamespace(option=SimpleNamespace(dist=given))
    conftest.pytest_configure(config)
    assert config.option.dist == kept


def test_the_controller_sends_its_final_mode_to_each_worker() -> None:
    node = SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(dist="loadscope")))
    node.workerinput = {}
    conftest.pytest_configure_node(node)
    assert node.workerinput == {conftest._DIST_KEY: "loadscope"}


def test_a_worker_leaves_its_own_option_alone() -> None:
    config = SimpleNamespace(option=SimpleNamespace(dist="no"), workerinput={})
    conftest.pytest_configure(config)
    assert config.option.dist == "no"


@pytest.mark.parametrize(
    ("workerinput", "refused"),
    [
        (None, False),  # no xdist
        ({}, True),  # the controller never loaded this conftest
        ({conftest._DIST_KEY: "load"}, True),
        ({conftest._DIST_KEY: "loadgroup"}, True),
        ({conftest._DIST_KEY: "loadscope"}, False),
        ({conftest._DIST_KEY: "loadfile"}, False),
    ],
)
def test_a_worker_refuses_a_mode_that_splits_a_class(
    workerinput, refused: bool
) -> None:  # noqa: ANN001
    config = SimpleNamespace() if workerinput is None else SimpleNamespace(workerinput=workerinput)
    refusal = conftest.class_scheduling_refusal(config)
    assert (refusal is not None) == refused
    if refused:
        assert "--dist loadscope" in refusal
